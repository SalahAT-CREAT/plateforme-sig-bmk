import os
import glob
from pathlib import Path
import geopandas as gpd

# Détection dynamique et portable du dossier CleanData
script_dir = Path(__file__).resolve().parent
project_root = script_dir.parent.parent

candidates = [
    project_root / "CleanData",
    Path("/app/CleanData"),
    Path.cwd() / "CleanData",
]
data_dir = next((str(p.resolve()) for p in candidates if p.is_dir()), None)

if not data_dir:
    raise FileNotFoundError("Dossier CleanData introuvable à la racine du projet.")

# Trouver tous les fichiers .shp dans le dossier
files_to_inspect = glob.glob(os.path.join(data_dir, "*.shp"))

print(f"Trouvé {len(files_to_inspect)} fichiers Shapefile à analyser...\n")

for filepath in files_to_inspect:
    file = os.path.basename(filepath)
    try:
        # Lire seulement la première ligne pour être très rapide
        gdf = gpd.read_file(filepath, rows=1)
        print(f"--- Colonnes pour {file} ---")
        print(list(gdf.columns))
        print("-" * 40)
    except Exception as e:
        print(f"Erreur avec {file}: {e}")

