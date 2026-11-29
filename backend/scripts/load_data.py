"""
Script d'ingestion directe des données géospatiales (CleanData) dans PostGIS.
Permet d'éliminer les fichiers dumps .sql volumineux (comme 02_data.sql de 83 Mo).

Traitements automatiques effectués :
  - Reprojection systématique en EPSG:4326 (WGS84 standard GPS/WebSIG).
  - Nettoyage des géométries invalides ou vides.
  - Normalisation des noms de colonnes en minuscules et géométrie nommée 'geom'.
  - Filtrage optimisé des routes (primary, secondary, et liaisons) pour éviter la saturation.
  - Nettoyage des artefacts de texte (caractères '?' ou problèmes d'encodage).
  - Création automatique des index spatiaux GiST dans PostGIS pour des performances maximales.
"""

import os
import sys
import glob
import time
import argparse
import geopandas as gpd
from sqlalchemy import create_engine, text

from pathlib import Path

# Mapping déterministe entre le nom du fichier Shapefile et le nom de table PostGIS
TABLE_MAPPINGS = {
    "regionBMK.shp": "regionbmk",
    "BMKprovinces.shp": "bmkprovinces",
    "BMKcommunes.shp": "bmkcommunes",
    "BMKgis_osm_roads_free_1.shp": "roads",
    "BMKgis_osm_water_a_free_1.shp": "water",
    "BMKgis_osm_waterways_free_1.shp": "waterways",
    "BMKgis_osm_buildings_a_free_1.shp": "buildings",
    "BMKgis_osm_landuse_a_free_1.shp": "landuse",
    "BMKgis_osm_places_free_1.shp": "places",
    "BMKgis_osm_protected_areas_a_free_1.shp": "protectedreas",
    "BMKgis_osm_natural_free_1.shp": "natural",
    "BMKgis_osm_pofw_free_1.shp": "pofw",
    "BMKgis_osm_pois_free_1.shp": "pois",
    "BMKgis_osm_pois_a_free_1.shp": "pois_a",
}

# Classes de routes conservées pour le réseau structurant
ROADS_ALLOWED_CLASSES = {'primary', 'secondary', 'primary_link', 'secondary_link'}


def get_default_database_url() -> str:
    """Détecte l'URL de connexion PostGIS (interne Docker ou hôte local)."""
    db_url = os.getenv("SYNC_DATABASE_URL") or os.getenv("DATABASE_URL")
    if db_url:
        # S'assurer que le driver psycopg2 est explicitement utilisé (pas psycopg v3)
        db_url = db_url.replace("postgresql+asyncpg://", "postgresql+psycopg2://")
        if db_url.startswith("postgresql://"):
            db_url = db_url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return db_url
    # Fallback par défaut vers le port exposé de PostGIS
    return "postgresql+psycopg2://postgres:postgres@localhost:5433/sig_benimellal"


def find_cleandata_dir(user_dir: str = None) -> str:
    """
    Localise dynamiquement le dossier CleanData de manière 100% portable.
    Fonctionne automatiquement sur n'importe quel ordinateur (Windows, Linux, macOS, Docker).
    """
    script_dir = Path(__file__).resolve().parent          # .../backend/scripts
    backend_dir = script_dir.parent                      # .../backend
    project_root = backend_dir.parent                    # racine du projet

    candidates = [
        Path(user_dir) if user_dir else None,
        Path(os.getenv("CLEANDATA_DIR")) if os.getenv("CLEANDATA_DIR") else None,
        # 1. Racine du projet (CleanData/)
        project_root / "CleanData",
        # 2. Conteneur Docker (monté dans /app/CleanData)
        Path("/app/CleanData"),
        # 3. Répertoire d'exécution courant
        Path.cwd() / "CleanData",
        backend_dir / "CleanData",
    ]

    for candidate in candidates:
        if candidate and candidate.is_dir():
            resolved = str(candidate.resolve())
            print(f"[CleanData] Dossier localisé : {resolved}")
            return resolved

    raise FileNotFoundError(
        "Impossible de localiser le dossier CleanData.\n"
        "Assurez-vous que le dossier 'CleanData' est placé à la racine du projet, "
        "ou définissez la variable d'environnement CLEANDATA_DIR, "
        "ou utilisez l'option --data-dir."
    )


def clean_and_prepare_gdf(gdf: gpd.GeoDataFrame, table_name: str) -> gpd.GeoDataFrame:
    """Applique les règles de validation, nettoyage et filtrage spatial."""
    # 1. Suppression des géométries nulles ou vides
    gdf = gdf[gdf.geometry.notnull() & ~gdf.geometry.is_empty].copy()

    # 2. Vérification et conversion du SRID vers EPSG:4326
    if gdf.crs is None:
        gdf = gdf.set_crs(epsg=4326)
    elif gdf.crs.to_epsg() != 4326:
        print(f"    -> Reprojection depuis {gdf.crs} vers EPSG:4326...")
        gdf = gdf.to_crs(epsg=4326)

    # 3. Normalisation des colonnes
    gdf.columns = [col.lower() for col in gdf.columns]
    if gdf.active_geometry_name != 'geom':
        gdf = gdf.rename_geometry('geom')

    # 4. Filtrage spécifique pour la couche 'roads' (routes principales)
    if table_name == 'roads' and 'fclass' in gdf.columns:
        initial_len = len(gdf)
        gdf = gdf[gdf['fclass'].isin(ROADS_ALLOWED_CLASSES)].copy()
        print(f"    -> Filtrage réseau structurant (RN/RR) : {len(gdf)} conservées sur {initial_len} entités.")

    # 5. Nettoyage des chaînes de caractères (suppression de '?' ou espaces parasites)
    for col in gdf.select_dtypes(include='object').columns:
        if col != 'geom':
            gdf[col] = gdf[col].astype(str).str.replace('?', '', regex=False).str.strip()
            # Remplacer 'nan' ou 'None' résiduels par None SQL
            gdf[col] = gdf[col].replace({'nan': None, 'None': None, '': None})

    # 6. Suppression des doublons géométriques éventuels
    gdf = gdf.drop_duplicates(subset=['geom'])

    return gdf


def ingest_shapefile(engine, filepath: str, table_name: str):
    """Charge un shapefile nettoyé dans PostGIS et crée son index spatial GiST."""
    filename = os.path.basename(filepath)
    print(f"\n[Traitement] {filename} -> table '{table_name}'")
    t0 = time.time()

    # Lecture avec gestion d'encodage robuste
    try:
        gdf = gpd.read_file(filepath, encoding='utf-8')
    except Exception:
        gdf = gpd.read_file(filepath, encoding='latin1')

    count_init = len(gdf)
    gdf = clean_and_prepare_gdf(gdf, table_name)
    count_final = len(gdf)

    # Écriture dans PostGIS
    gdf.to_postgis(
        name=table_name,
        con=engine,
        if_exists='replace',
        index=True,
        index_label='id'
    )

    # Création de l'index spatial GiST
    with engine.connect() as conn:
        conn.execute(text(f'CREATE INDEX IF NOT EXISTS "idx_{table_name}_geom" ON "{table_name}" USING GIST (geom);'))
        conn.execute(text(f'ANALYZE "{table_name}";'))
        conn.commit()

    duration = time.time() - t0
    print(f"  [SUCCÈS] {count_final} entités insérées (sur {count_init} d'origine) en {duration:.2f}s.")


def main():
    parser = argparse.ArgumentParser(description="Ingestion automatisée de CleanData dans PostGIS")
    parser.add_argument("--data-dir", type=str, default=None, help="Chemin vers le dossier CleanData")
    parser.add_argument("--db-url", type=str, default=None, help="URL SQLAlchemy PostgreSQL")
    args = parser.parse_args()

    data_dir = find_cleandata_dir(args.data_dir)
    db_url = args.db_url or get_default_database_url()

    print("==================================================================")
    print("      INGESTION DIRECTE DES DONNÉES GÉOSPATIALES DANS POSTGIS     ")
    print("==================================================================")
    print(f"Dossier source : {data_dir}")
    print(f"Cible PostGIS  : {db_url.split('@')[-1] if '@' in db_url else db_url}")
    print("------------------------------------------------------------------")

    engine = create_engine(db_url)

    # Vérification de la connexion
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
            conn.commit()
            print("[PostGIS] Connexion établie et extension spatiale active.\n")
    except Exception as e:
        print(f"[ERREUR] Impossible de se connecter à la base : {e}")
        sys.exit(1)

    # Ingestion des fichiers
    processed = 0
    for filename, table_name in TABLE_MAPPINGS.items():
        shp_path = os.path.join(data_dir, filename)
        if os.path.isfile(shp_path):
            ingest_shapefile(engine, shp_path, table_name)
            processed += 1
        else:
            print(f"[Ignoré] Fichier non trouvé : {filename}")

    print("\n==================================================================")
    print(f" Ingestion terminée avec succès ! {processed} couches intégrées.")
    print("==================================================================")


if __name__ == "__main__":
    main()
