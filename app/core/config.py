from pydantic_settings import BaseSettings
from typing import Dict, List, Any

class Settings(BaseSettings):
    WAQI_API_KEY: str = "YOUR_WAQI_API_KEY"
    APP_ENV: str = "development"
    class Config:
        env_file = ".env"

settings = Settings()

# ── Madagascar : Province → Région → Villes ──
MADAGASCAR_HIERARCHY: Dict[str, Dict] = {
    "Antananarivo": {
        "color": "#38bdf8",
        "regions": {
            "Analamanga": [
                {"name": "Antananarivo",    "lat": -18.9137, "lon": 47.5361},
                {"name": "Ambohidratrimo",  "lat": -18.8333, "lon": 47.3667},
                {"name": "Anjozorobe",      "lat": -18.4167, "lon": 47.8667},
                {"name": "Andramasina",     "lat": -19.1833, "lon": 47.6500},
                {"name": "Manjakandriana",  "lat": -18.9167, "lon": 47.7833},
            ],
            "Vakinankaratra": [
                {"name": "Antsirabe",       "lat": -19.8659, "lon": 47.0333},
                {"name": "Ambatolampy",     "lat": -19.3833, "lon": 47.4167},
                {"name": "Faratsiho",       "lat": -19.4000, "lon": 46.9500},
                {"name": "Betafo",          "lat": -19.8333, "lon": 46.8500},
                {"name": "Mandoto",         "lat": -19.5667, "lon": 46.2833},
            ],
            "Itasy": [
                {"name": "Miarinarivo",     "lat": -18.9833, "lon": 46.9167},
                {"name": "Arivonimamo",     "lat": -19.0167, "lon": 47.1833},
                {"name": "Soavinandriana",  "lat": -19.1667, "lon": 46.7333},
            ],
            "Bongolava": [
                {"name": "Tsiroanomandidy", "lat": -18.7697, "lon": 46.0544},
                {"name": "Fenoarivobe",     "lat": -17.9000, "lon": 46.3333},
            ],
        }
    },
    "Toamasina": {
        "color": "#22c55e",
        "regions": {
            "Atsinanana": [
                {"name": "Toamasina",       "lat": -18.1492, "lon": 49.4023},
                {"name": "Mahanoro",        "lat": -19.9000, "lon": 48.8000},
                {"name": "Vatomandry",      "lat": -19.3333, "lon": 48.9833},
                {"name": "Marolambo",       "lat": -20.0500, "lon": 48.0833},
                {"name": "Brickaville",     "lat": -18.8167, "lon": 49.0667},
            ],
            "Alaotra-Mangoro": [
                {"name": "Moramanga",       "lat": -18.9333, "lon": 48.2167},
                {"name": "Ambatondrazaka",  "lat": -17.8333, "lon": 48.4167},
                {"name": "Andilamena",      "lat": -17.0167, "lon": 48.5833},
                {"name": "Anosibe An'ala",  "lat": -19.4167, "lon": 48.5167},
                {"name": "Amparafaravola",  "lat": -17.6167, "lon": 48.2167},
            ],
            "Analanjirofo": [
                {"name": "Fenerive Est",    "lat": -17.3667, "lon": 49.4167},
                {"name": "Soanierana Ivongo","lat":-16.9000, "lon": 49.5833},
                {"name": "Mananara Nord",   "lat": -16.1667, "lon": 49.7667},
                {"name": "Maroantsetra",    "lat": -15.4333, "lon": 49.7333},
                {"name": "Sainte Marie",    "lat": -17.0000, "lon": 49.8667},
            ],
        }
    },
    "Mahajanga": {
        "color": "#f97316",
        "regions": {
            "Boeny": [
                {"name": "Mahajanga",       "lat": -15.7167, "lon": 46.3167},
                {"name": "Marovoay",        "lat": -16.1000, "lon": 46.6333},
                {"name": "Mitsinjo",        "lat": -16.0167, "lon": 45.8667},
                {"name": "Soalala",         "lat": -16.1000, "lon": 45.3167},
                {"name": "Ambato Boeny",    "lat": -16.4667, "lon": 46.7167},
            ],
            "Sofia": [
                {"name": "Port Berger",     "lat": -15.5667, "lon": 47.6167},
                {"name": "Analalava",       "lat": -14.6333, "lon": 47.7667},
                {"name": "Bealanana",       "lat": -14.5500, "lon": 48.7333},
                {"name": "Mandritsara",     "lat": -15.8333, "lon": 48.8333},
                {"name": "Befandriana Nord","lat": -15.2333, "lon": 48.5167},
            ],
            "Betsiboka": [
                {"name": "Maevatanana",     "lat": -16.9333, "lon": 46.8333},
                {"name": "Kandreho",        "lat": -17.4833, "lon": 45.7333},
                {"name": "Tsaratanana",     "lat": -16.1000, "lon": 47.6500},
            ],
            "Melaky": [
                {"name": "Maintirano",      "lat": -18.0500, "lon": 44.0167},
                {"name": "Morafenobe",      "lat": -17.8333, "lon": 44.9167},
                {"name": "Besalampy",       "lat": -16.7500, "lon": 44.4833},
            ],
        }
    },
    "Fianarantsoa": {
        "color": "#a855f7",
        "regions": {
            "Haute Matsiatra": [
                {"name": "Fianarantsoa",    "lat": -21.4528, "lon": 47.0861},
                {"name": "Ambalavao",       "lat": -21.8333, "lon": 46.9333},
                {"name": "Ikalamavony",     "lat": -21.6500, "lon": 46.4167},
                {"name": "Isandra",         "lat": -21.2667, "lon": 46.9000},
            ],
            "Amoron'i Mania": [
                {"name": "Ambositra",       "lat": -20.5333, "lon": 47.2500},
                {"name": "Fandriana",       "lat": -20.2333, "lon": 47.3833},
                {"name": "Manandriana",     "lat": -19.9333, "lon": 47.3000},
                {"name": "Ambohimahasoa",   "lat": -20.8833, "lon": 47.2167},
            ],
            "Ihorombe": [
                {"name": "Ihosy",           "lat": -22.4000, "lon": 46.1333},
                {"name": "Ivohibe",         "lat": -22.5000, "lon": 46.9333},
                {"name": "Iakora",          "lat": -23.0667, "lon": 46.1167},
            ],
            "Vatovavy-Fitovinany": [
                {"name": "Manakara",        "lat": -22.1333, "lon": 48.0167},
                {"name": "Mananjary",       "lat": -21.2167, "lon": 48.3500},
                {"name": "Ifanadiana",      "lat": -21.3000, "lon": 47.6333},
                {"name": "Ikongo",          "lat": -21.8833, "lon": 47.4500},
            ],
            "Atsimo-Atsinanana": [
                {"name": "Farafangana",     "lat": -22.8167, "lon": 47.8333},
                {"name": "Vangaindrano",    "lat": -23.3500, "lon": 47.6000},
                {"name": "Midongy Atsimo",  "lat": -23.5833, "lon": 47.0167},
                {"name": "Befotaka",        "lat": -23.8167, "lon": 47.0000},
            ],
        }
    },
    "Toliara": {
        "color": "#eab308",
        "regions": {
            "Atsimo-Andrefana": [
                {"name": "Toliara",         "lat": -23.3568, "lon": 43.6917},
                {"name": "Betioky",         "lat": -23.7167, "lon": 44.3833},
                {"name": "Ampanihy",        "lat": -24.7000, "lon": 44.7500},
                {"name": "Sakaraha",        "lat": -22.9000, "lon": 44.5333},
                {"name": "Morombe",         "lat": -21.7333, "lon": 43.3667},
            ],
            "Androy": [
                {"name": "Ambovombe",       "lat": -25.1667, "lon": 46.0833},
                {"name": "Bekily",          "lat": -24.2333, "lon": 45.3000},
                {"name": "Beloha",          "lat": -25.1667, "lon": 45.0500},
                {"name": "Tsihombe",        "lat": -25.3167, "lon": 45.4833},
            ],
            "Anosy": [
                {"name": "Taolagnaro",      "lat": -25.0333, "lon": 46.9833},
                {"name": "Betroka",         "lat": -23.2667, "lon": 46.1000},
                {"name": "Amboasary",       "lat": -25.0333, "lon": 46.3833},
            ],
            "Menabe": [
                {"name": "Morondava",       "lat": -20.2833, "lon": 44.2833},
                {"name": "Manja",           "lat": -21.4167, "lon": 44.8667},
                {"name": "Miandrivazo",     "lat": -19.5167, "lon": 45.4500},
                {"name": "Mahabo",          "lat": -20.6667, "lon": 44.6833},
            ],
        }
    },
    "Antsiranana": {
        "color": "#ef4444",
        "regions": {
            "Diana": [
                {"name": "Antsiranana",     "lat": -12.3482, "lon": 49.2958},
                {"name": "Nosy Be",         "lat": -13.3334, "lon": 48.2666},
                {"name": "Ambanja",         "lat": -13.6667, "lon": 48.4500},
                {"name": "Ambilobe",        "lat": -13.1833, "lon": 49.0500},
                {"name": "Nosy Mitsio",     "lat": -12.8833, "lon": 48.5833},
            ],
            "Sava": [
                {"name": "Sambava",         "lat": -14.2667, "lon": 50.1667},
                {"name": "Antalaha",        "lat": -14.8833, "lon": 50.2667},
                {"name": "Vohémar",         "lat": -13.3667, "lon": 50.0000},
                {"name": "Andapa",          "lat": -14.6500, "lon": 49.6500},
            ],
        }
    },
}

# Dictionnaire plat city→data pour compatibilité avec les routes existantes
MADAGASCAR_CITIES: Dict[str, Dict] = {
    city["name"]: {"lat": city["lat"], "lon": city["lon"]}
    for prov_data in MADAGASCAR_HIERARCHY.values()
    for cities in prov_data["regions"].values()
    for city in cities
}

AQI_LEVELS = [
    {"range": (0,   50),  "label": "Bon",          "color": "#22c55e"},
    {"range": (51,  100), "label": "Modéré",        "color": "#eab308"},
    {"range": (101, 150), "label": "Mauvais (GS)",  "color": "#f97316"},
    {"range": (151, 200), "label": "Mauvais",       "color": "#ef4444"},
    {"range": (201, 300), "label": "Très mauvais",  "color": "#a855f7"},
    {"range": (301, 500), "label": "Dangereux",     "color": "#7f1d1d"},
]

def get_aqi_level(aqi: int) -> Dict:
    for level in AQI_LEVELS:
        if level["range"][0] <= aqi <= level["range"][1]:
            return level
    return AQI_LEVELS[-1]
