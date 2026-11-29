# 🗺️ Plateforme SIG — Béni Mellal-Khénifra

> Plateforme d'aide à la décision territoriale pour la région Béni Mellal-Khénifra (Maroc).  
> Construite avec **React**, **FastAPI**, **PostGIS** et **Docker**.

---

## ✨ Fonctionnalités

- 🗺️ **Carte interactive** avec 10 couches géographiques (Provinces, Communes, Plans d'eau, Routes principales…)
- 🛣️ **Réseau routier optimisé** : affichage instantané des routes nationales et régionales (RN & RR)
- 🔄 **Fond de carte switchable** : Sombre / Satellite / Clair
- 📊 **Statistiques dynamiques** : les KPIs changent selon la province ou commune cliquée
- 🍩 **Graphiques SVG** : Donut (hommes/femmes), Barres (top communes/provinces), Jauges (urbanisation)
- 🔍 **Recherche de commune** avec zoom automatique sur la carte
- 🐳 **100% Dockerisé** : un seul `docker compose up` pour tout démarrer
- 📦 **Ingestion directe des Shapefiles** : script ETL automatisé à partir du dossier `CleanData`

---

## 🚀 Démarrage rapide (Docker)

### Prérequis

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installé et démarré
- Le dossier `CleanData/` contenant les fichiers Shapefiles, placé à la racine du projet

### Étape 1 — Cloner le projet

```bash
git clone https://github.com/votre-utilisateur/plateforme-sig-bmk.git
cd plateforme-sig-bmk
```

> ✅ Le dossier `CleanData/` contenant les 14 couches géospatiales (Shapefiles) est **déjà inclus dans le dépôt**. Aucune manipulation supplémentaire n'est nécessaire.

### Étape 2 — Construire et démarrer les conteneurs

```bash
docker compose up -d --build
```

> ⏳ **Première fois** : ~5-10 minutes (téléchargement des images Docker + compilation React)  
> ⚡ **Les fois suivantes** : ~5 secondes (les images sont déjà construites)

### Étape 3 — Charger les données géospatiales dans PostGIS

```bash
docker compose exec backend python scripts/load_data.py
```

> **Ce que fait le script automatiquement :**
> - Détecte le dossier `CleanData` monté dans le conteneur
> - Lit chaque Shapefile, nettoie les géométries invalides et reprojette en EPSG:4326
> - Filtre les routes pour ne conserver que les axes structurants (primary, secondary)
> - Insère les données dans PostGIS et crée les index spatiaux GiST
>
> ⚠️ **Cette commande n'est nécessaire qu'une seule fois** (ou lorsque vous mettez à jour les fichiers dans `CleanData`). Les données sont persistées dans un volume Docker et survivent aux redémarrages.

### Étape 4 — Accéder à l'application

| Service | URL | Description |
|---------|-----|-------------|
| 🌐 **Application Web** | http://localhost | Interface cartographique |
| 📖 **API Swagger** | http://localhost:8000/docs | Documentation interactive de l'API |
| 🗄️ **Base de données** | localhost:5433 | PostgreSQL + PostGIS |

---

## 🛑 Commandes Docker utiles

Toutes les commandes s'exécutent depuis la **racine du projet** (`plateforme-sig-bmk/`).

```bash
# Démarrer les services (sans reconstruire les images)
docker compose up -d

# Voir l'état des conteneurs
docker compose ps

# Voir les logs du backend en temps réel
docker compose logs -f backend

# Relancer l'ingestion après mise à jour des données
docker compose exec backend python scripts/load_data.py

# Reconstruire après modification du code
docker compose up -d --build

# Arrêter les services (données conservées)
docker compose down

# ⚠️ Tout supprimer, y compris la base de données
docker compose down -v
```

---

## 💻 Mode développement (frontend)

Si vous souhaitez travailler sur le frontend avec rechargement automatique :

```bash
# 1. Démarrer le backend et PostGIS via Docker
docker compose up -d postgis backend

# 2. Lancer le frontend en mode développement
cd frontend
npm install
npm start
# → http://localhost:3000
```

---

## 🏗️ Architecture

```
┌──────────────────────────────────────────────────────┐
│                  sig_network (Docker)                 │
│                                                      │
│  ┌─────────────────┐     ┌────────────────────────┐  │
│  │  sig_frontend   │────▶│     sig_backend        │  │
│  │  nginx:80       │     │     FastAPI:8000        │  │
│  │                 │     └──────────┬─────────────┘  │
│  │  React Build    │                │                │
│  │  + Proxy /api/  │     ┌──────────▼─────────────┐  │
│  └─────────────────┘     │     sig_postgis        │  │
│                          │     PostgreSQL:5432     │  │
│                          │     + PostGIS           │  │
│                          └────────────────────────┘  │
└──────────────────────────────────────────────────────┘

         CleanData/ ──► load_data.py ──► PostGIS (volume persistant)
```

**Flux de données :**
1. Les fichiers Shapefiles de `CleanData/` sont ingérés une seule fois par le script `load_data.py`
2. Les données sont stockées de manière persistante dans PostGIS (volume Docker)
3. Le navigateur accède à `http://localhost` (nginx)
4. Les requêtes `/api/` sont proxiées par nginx vers FastAPI (`:8000`)
5. FastAPI exécute des requêtes SQL spatiales sur PostGIS
6. Les données GeoJSON retournées s'affichent sur la carte Leaflet

---

## 📡 API Endpoints

| Méthode | Endpoint | Description |
|---------|----------|-------------|
| `GET` | `/api/spatial/geojson/{layer}` | GeoJSON d'une couche spatiale |
| `GET` | `/api/spatial/stats/overview` | Statistiques régionales globales |
| `GET` | `/api/spatial/stats/provinces` | Population par province |
| `GET` | `/api/spatial/stats/top-communes?limit=7` | Top communes par population |
| `GET` | `/api/spatial/search/communes?q=` | Recherche de communes |

**Couches disponibles :**  
`regionbmk` · `bmkprovinces` · `bmkcommunes` · `water` · `waterways` · `landuse` · `places` · `buildings` · `protectedreas` · `roads`

---

## 🔧 Stack technique

| Composant | Technologie | Version |
|-----------|-------------|---------|
| Frontend | React | 18 |
| Carte | Leaflet / React-Leaflet | — |
| Backend | FastAPI + SQLAlchemy async | — |
| Base de données | PostgreSQL + PostGIS | 15 / 3.3 |
| Ingestion | GeoPandas + psycopg2 | — |
| Serveur web | nginx | 1.25 |
| Conteneurisation | Docker + Docker Compose | — |

---

## 📁 Structure du projet

```
plateforme-sig-bmk/
├── docker-compose.yml          # Orchestration des 3 services
├── README.md
├── .gitignore
│
├── CleanData/                  # Données géospatiales brutes (Shapefiles)
│   ├── regionBMK.shp
│   ├── BMKprovinces.shp
│   ├── BMKcommunes.shp
│   ├── BMKgis_osm_roads_free_1.shp
│   ├── BMKgis_osm_water_a_free_1.shp
│   └── ...                    # (14 couches au total)
│
├── database-seed/              # Initialisation PostGIS (extension uniquement)
│   └── 01_init.sql            # CREATE EXTENSION postgis
│
├── backend/                    # API FastAPI
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── scripts/
│   │   ├── load_data.py       # Script d'ingestion ETL (CleanData → PostGIS)
│   │   └── inspect_shp.py    # Utilitaire d'inspection des Shapefiles
│   └── app/
│       ├── main.py            # Point d'entrée FastAPI + CORS
│       ├── api/endpoints/
│       │   └── spatial.py     # Routes spatiales (GeoJSON, stats, search)
│       ├── core/
│       │   └── security.py    # Authentification JWT + Argon2
│       └── db/
│           ├── session.py     # Connexion async PostGIS
│           └── models.py      # Modèles SQLAlchemy / GeoAlchemy2
│
└── frontend/                   # Interface React
    ├── Dockerfile              # Build multi-stage (Node → nginx)
    ├── nginx.conf              # Proxy /api/ → backend
    ├── package.json
    └── src/
        ├── App.js
        ├── App.css             # Design system complet
        └── components/map/
            └── MapComponent.jsx  # Composant cartographique principal
```

---

## ⚙️ Configuration

### Variables d'environnement (docker-compose.yml)

| Variable | Valeur par défaut | Description |
|----------|-------------------|-------------|
| `POSTGRES_USER` | `postgres` | Utilisateur PostgreSQL |
| `POSTGRES_PASSWORD` | `postgres` | Mot de passe PostgreSQL |
| `POSTGRES_DB` | `sig_benimellal` | Nom de la base de données |
| `DATABASE_URL` | (auto) | URL de connexion async (backend) |
| `SYNC_DATABASE_URL` | (auto) | URL de connexion sync (ingestion) |
| `CLEANDATA_DIR` | (auto) | Chemin alternatif vers CleanData |

> 💡 Pour changer les identifiants, modifiez `docker-compose.yml` avant le premier `docker compose up`.

### Conflit de port PostgreSQL

Si vous avez déjà PostgreSQL installé localement sur le port 5432, le port est déjà mappé sur `5433` dans `docker-compose.yml` :
```yaml
ports:
  - "5433:5432"
```

---

## 🙏 Données

- Données administratives : [OpenStreetMap](https://www.openstreetmap.org/) (licence ODbL)
- Données démographiques : Recensement Général de la Population et de l'Habitat (RGPH 2014)
- SIG-MAROC : https://www.sig-maroc.com/
- Région : Béni Mellal-Khénifra, Maroc
