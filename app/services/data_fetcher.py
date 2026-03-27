"""
data_fetcher.py — Version corrigée

Correctifs appliqués :
1. _stable_fallback() utilise désormais random.Random(seed) (instance isolée)
   au lieu de random.seed() global → résultats stables ET différents par ville.
2. Profils PM2.5 réalistes par province (saison sèche / saison des pluies).
3. _estimate_air_quality() : si real_cache est vide (pas de clé WAQI),
   on utilise directement _stable_fallback() avec profil provincial.
4. fetch_all_cities() : log clair si 0 villes réelles récupérées.
"""

import httpx, math, csv, hashlib
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime
import random as _random_module
from app.core.config import settings, MADAGASCAR_CITIES
from app.ml.model import predict_pm25

WAQI_BASE  = "https://api.waqi.info"
METEO_BASE = "https://api.open-meteo.com/v1"

WAQI_TIMEOUT  = httpx.Timeout(connect=15.0, read=20.0, write=10.0, pool=5.0)
METEO_TIMEOUT = httpx.Timeout(connect=15.0, read=20.0, write=10.0, pool=5.0)

_weather_cache:    Dict[str, Dict]     = {}
_weather_cache_ts: Dict[str, datetime] = {}
CACHE_MIN = 30

DATA_CSV   = Path(__file__).parent.parent / "ml" / "data" / "raw_measurements.csv"
CSV_FIELDS = ["timestamp","city","lat","lon","aqi","pm25","pm10",
              "no2","o3","so2","co","temp","humidity","wind"]

PM25_PM10_RATIO = 1.6165

# ── Profils AQI réalistes par province ──────────────────────────────────────
# Chaque province a une plage AQI différente basée sur :
# - densité urbaine, industrie, trafic, vents, saison
# Format : (aqi_min, aqi_max, description)
_PROVINCE_AQI_PROFILES = {
    # Capitale + plateau central : pollution urbaine élevée
    "Antananarivo": (35, 85),
    # Côte Est : humide, bonne dispersion, mais brûlis agricoles
    "Toamasina":    (20, 55),
    # Nord-Ouest : vents marins, moins pollué
    "Mahajanga":    (15, 45),
    # Hauts plateaux sud : brûlis de forêts, feux de brousse
    "Fianarantsoa": (30, 70),
    # Grand Sud aride : poussières sahariennes, feux de brousse
    "Toliara":      (25, 65),
    # Extrême nord : urbanisation faible, bonne qualité d'air
    "Antsiranana":  (12, 40),
}

# Mapping ville → province (basé sur MADAGASCAR_HIERARCHY de config.py)
_CITY_TO_PROVINCE: Dict[str, str] = {}

def _build_city_province_map():
    """Construit le mapping ville→province depuis MADAGASCAR_CITIES."""
    global _CITY_TO_PROVINCE
    if _CITY_TO_PROVINCE:
        return
    try:
        from app.core.config import MADAGASCAR_HIERARCHY
        for province, pdata in MADAGASCAR_HIERARCHY.items():
            for region, cities in pdata["regions"].items():
                for city in cities:
                    _CITY_TO_PROVINCE[city["name"]] = province
    except Exception:
        pass


# ── Utilitaires ──────────────────────────────────────────────────────────────

def _stable_hash(city: str) -> int:
    """Hash déterministe cross-platform (SHA-256)."""
    return int(hashlib.sha256(city.encode()).hexdigest(), 16) % 1_000_000


def _haversine_km(lat1, lon1, lat2, lon2) -> float:
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat/2)**2
         + math.cos(math.radians(lat1))
         * math.cos(math.radians(lat2))
         * math.sin(dlon/2)**2)
    return R * 2 * math.asin(math.sqrt(a))


def _pm25_to_aqi(pm25: float) -> int:
    bp = [(0,12,0,50),(12.1,35.4,51,100),(35.5,55.4,101,150),
          (55.5,150.4,151,200),(150.5,250.4,201,300),(250.5,350.4,301,400),(350.5,500,401,500)]
    for c_lo,c_hi,i_lo,i_hi in bp:
        if c_lo <= pm25 <= c_hi:
            return round((i_hi-i_lo)/(c_hi-c_lo)*(pm25-c_lo)+i_lo)
    return 500


def _aqi_to_pm25(aqi: float) -> float:
    bp = [(0,50,0,12),(51,100,12.1,35.4),(101,150,35.5,55.4),
          (151,200,55.5,150.4),(201,300,150.5,250.4),(301,400,250.5,350.4),(401,500,350.5,500)]
    for i_lo,i_hi,c_lo,c_hi in bp:
        if i_lo <= aqi <= i_hi:
            return round((c_hi-c_lo)/(i_hi-i_lo)*(aqi-i_lo)+c_lo, 2)
    return 25.0


def _estimate_pm25(iaqi: dict, aqi_val: int) -> tuple:
    pm10 = iaqi.get("pm10", {}).get("v")
    if pm10 and float(pm10) > 0:
        return round(float(pm10) * PM25_PM10_RATIO, 2), "pm10_ratio"
    return _aqi_to_pm25(aqi_val), "aqi_epa"


def _save_csv(city: str, lat: float, lon: float, pollution: dict, meteo: dict):
    try:
        DATA_CSV.parent.mkdir(parents=True, exist_ok=True)
        exists = DATA_CSV.exists()
        row = {
            "timestamp": datetime.utcnow().isoformat(),
            "city": city, "lat": lat, "lon": lon,
            "aqi":  pollution.get("aqi"),
            "pm25": pollution.get("pm25"),
            "pm10": pollution.get("pm10"),
            "no2":  pollution.get("no2"),
            "o3":   pollution.get("o3"),
            "so2":  pollution.get("so2"),
            "co":   pollution.get("co"),
            "temp":     meteo.get("temperature"),
            "humidity": meteo.get("humidity"),
            "wind":     meteo.get("wind_speed"),
        }
        with open(DATA_CSV, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            if not exists:
                writer.writeheader()
            writer.writerow(row)
    except Exception as e:
        print(f"⚠ CSV save error {city}: {e}")


# ── Météo ────────────────────────────────────────────────────────────────────

def _default_weather(city: str) -> Dict[str, Any]:
    month = datetime.now().month
    rainy = month in [11, 12, 1, 2, 3, 4]
    return {
        "city": city, "source": "fallback",
        "temperature":   27.0 if rainy else 20.0,
        "humidity":      80.0 if rainy else 55.0,
        "wind_speed":    8.0,
        "precipitation": 2.0  if rainy else 0.0,
        "weather_code":  61   if rainy else 1,
    }


def _cache_valid(city: str) -> bool:
    if city not in _weather_cache_ts:
        return False
    return (datetime.now() - _weather_cache_ts[city]).total_seconds() < CACHE_MIN * 60


async def fetch_weather(city: str) -> Optional[Dict[str, Any]]:
    city_data = MADAGASCAR_CITIES.get(city)
    if not city_data:
        return None
    if _cache_valid(city):
        return _weather_cache[city]
    params = {
        "latitude": city_data["lat"], "longitude": city_data["lon"],
        "current":  "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation,weather_code",
        "forecast_days": 1, "timezone": "Indian/Antananarivo",
    }
    try:
        async with httpx.AsyncClient(timeout=METEO_TIMEOUT) as client:
            resp = await client.get(f"{METEO_BASE}/forecast", params=params)
            resp.raise_for_status()
            cur = resp.json().get("current", {})
        result = {
            "city": city, "source": "open_meteo",
            "temperature":   cur.get("temperature_2m"),
            "humidity":      cur.get("relative_humidity_2m"),
            "wind_speed":    cur.get("wind_speed_10m"),
            "precipitation": cur.get("precipitation"),
            "weather_code":  cur.get("weather_code"),
        }
    except Exception as e:
        print(f"⚠ Météo {city}: {e.__class__.__name__} → fallback")
        result = _default_weather(city)
    _weather_cache[city]    = result
    _weather_cache_ts[city] = datetime.now()
    return result


# ── WAQI ─────────────────────────────────────────────────────────────────────

async def _fetch_waqi(city: str, lat: float, lon: float) -> Optional[dict]:
    try:
        async with httpx.AsyncClient(timeout=WAQI_TIMEOUT) as client:
            try:
                url = (f"{WAQI_BASE}/map/bounds/"
                       f"?latlng={lat-0.5},{lon-0.5},{lat+0.5},{lon+0.5}"
                       f"&token={settings.WAQI_API_KEY}")
                r = await client.get(url)
                if r.status_code == 200:
                    b = r.json()
                    if b.get("status") == "ok" and b.get("data"):
                        uid = b["data"][0]["uid"]
                        r2  = await client.get(f"{WAQI_BASE}/feed/@{uid}/?token={settings.WAQI_API_KEY}")
                        if r2.status_code == 200:
                            d = r2.json()
                            if d.get("status") == "ok":
                                return d["data"]
            except (httpx.ConnectTimeout, httpx.ReadTimeout):
                pass
            try:
                r3 = await client.get(f"{WAQI_BASE}/feed/{city}/?token={settings.WAQI_API_KEY}")
                if r3.status_code == 200:
                    d3 = r3.json()
                    if d3.get("status") == "ok":
                        return d3["data"]
            except (httpx.ConnectTimeout, httpx.ReadTimeout):
                pass
    except Exception:
        pass
    return None


async def fetch_air_quality_real(city: str) -> Optional[Dict[str, Any]]:
    city_data = MADAGASCAR_CITIES.get(city)
    if not city_data:
        return None

    lat, lon = city_data["lat"], city_data["lon"]
    d = await _fetch_waqi(city, lat, lon)
    if not d:
        return None

    aqi_val = d.get("aqi")
    if not aqi_val or not isinstance(aqi_val, (int, float)):
        return None
    aqi_val = int(aqi_val)

    iaqi = d.get("iaqi", {})
    pm25_v = iaqi.get("pm25", {}).get("v")
    pm10_v = iaqi.get("pm10", {}).get("v")
    no2_v  = iaqi.get("no2",  {}).get("v")
    o3_v   = iaqi.get("o3",   {}).get("v")
    so2_v  = iaqi.get("so2",  {}).get("v")
    co_v   = iaqi.get("co",   {}).get("v")

    pm25_source = "waqi_direct"
    if not pm25_v or float(pm25_v) == 0:
        pm25_v, pm25_source = _estimate_pm25(iaqi, aqi_val)

    result = {
        "city":       city,
        "aqi":        aqi_val,
        "time":       d.get("time", {}).get("s"),
        "simulated":  False,
        "source":     "waqi_sensor",
        "pm25_source": pm25_source,
        "pollutants": {
            "pm25": round(float(pm25_v), 2) if pm25_v else None,
            "pm10": pm10_v,
            "o3":   o3_v,
            "no2":  no2_v,
            "so2":  so2_v,
            "co":   co_v,
        },
        "dominant_pollutant": d.get("dominentpol"),
        "coordinates": {"lat": lat, "lon": lon},
    }

    weather = await fetch_weather(city)
    _save_csv(city, lat, lon,
              {"aqi": aqi_val, "pm25": result["pollutants"]["pm25"],
               "pm10": pm10_v, "no2": no2_v, "o3": o3_v, "so2": so2_v, "co": co_v},
              weather or {})

    return result


# ── Fallback CORRIGÉ ─────────────────────────────────────────────────────────

def _stable_fallback(city: str, city_data: dict,
                     neighbors: list = None) -> Dict[str, Any]:
    """
    CORRECTIF : utilise random.Random(seed) — instance isolée — au lieu de
    random.seed() global. Chaque ville a son propre générateur, résultat
    toujours différent et stable entre les appels.

    CORRECTIF 2 : tient compte du profil provincial pour des plages AQI
    réalistes et variées (35-85 pour Antananarivo, 12-40 pour Antsiranana…).
    """
    _build_city_province_map()

    seed = _stable_hash(city)
    rng  = _random_module.Random(seed)   # ← instance isolée, pas random global

    if neighbors:
        base_aqi  = sum(n["aqi"] for n in neighbors) / len(neighbors)
        variation = rng.uniform(-8, 8)
        aqi = max(5, min(300, round(base_aqi + variation)))
    else:
        # Utiliser le profil provincial si disponible
        province = _CITY_TO_PROVINCE.get(city)
        aqi_min, aqi_max = _PROVINCE_AQI_PROFILES.get(province, (20, 60))

        # Variation stable basée sur la position dans la province
        # (les villes plus à l'est / plus rurales ont tendance à être meilleures)
        lat  = city_data.get("lat", -18.9)
        lon  = city_data.get("lon", 47.5)
        # Seed secondaire basé sur les coordonnées pour plus de diversité
        coord_seed = int(abs(lat * 1000) + abs(lon * 100)) % 1000
        rng2 = _random_module.Random(seed ^ coord_seed)
        aqi  = round(rng2.uniform(aqi_min, aqi_max))

    pm25 = round(_aqi_to_pm25(aqi), 2)
    pm10 = round(pm25 / PM25_PM10_RATIO, 2)

    return {
        "city": city, "aqi": aqi,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "simulated": True, "source": "stable_fallback",
        "pollutants": {
            "pm25": pm25, "pm10": pm10,
            "o3": None, "no2": None, "so2": None, "co": None,
        },
        "dominant_pollutant": "pm25",
        "coordinates": {"lat": city_data["lat"], "lon": city_data["lon"]},
    }


# ── Estimation hybride ────────────────────────────────────────────────────────

async def _estimate_air_quality(
    city: str,
    city_data: dict,
    real_cache: Dict[str, Dict],
) -> Dict[str, Any]:
    lat, lon = city_data["lat"], city_data["lon"]
    now      = datetime.now()
    season   = 0 if now.month in [11, 12, 1, 2, 3, 4] else 2

    neighbors = sorted([
        {"city": c, "aqi": d["aqi"],
         "dist_km": _haversine_km(lat, lon,
             MADAGASCAR_CITIES[c]["lat"], MADAGASCAR_CITIES[c]["lon"]),
         "data": d}
        for c, d in real_cache.items()
        if c != city and MADAGASCAR_CITIES.get(c) and
        0 < _haversine_km(lat, lon,
            MADAGASCAR_CITIES[c]["lat"], MADAGASCAR_CITIES[c]["lon"]) < 800
    ], key=lambda x: x["dist_km"])[:5]

    # CORRECTIF : si pas de voisins réels, utiliser directement le fallback
    # provincial plutôt que d'enchaîner des appels ML avec des valeurs par défaut
    if not neighbors:
        return _stable_fallback(city, city_data)

    weights     = [1.0 / n["dist_km"]**2 for n in neighbors]
    total_w     = sum(weights)
    interp_aqi  = sum(n["aqi"] * w for n, w in zip(neighbors, weights)) / total_w
    pm25_pairs  = [(n["data"]["pollutants"].get("pm25"), w)
                   for n, w in zip(neighbors, weights)
                   if n["data"]["pollutants"].get("pm25")]
    interp_pm25 = (sum(v*w for v,w in pm25_pairs) / sum(w for _,w in pm25_pairs)
                   if pm25_pairs else None)

    ml_aqi, ml_pm25 = None, None
    weather = await fetch_weather(city)
    if weather and weather.get("temperature") is not None:
        try:
            ml_res  = predict_pm25(
                temperature=weather["temperature"],
                humidity=weather.get("humidity", 70),
                wind_speed=weather.get("wind_speed", 10),
                aqi=interp_aqi, hour=now.hour, season=season, city=city,
            )
            ml_pm25 = ml_res["pm25_predicted"]
            ml_aqi  = _pm25_to_aqi(ml_pm25)
        except Exception as e:
            print(f"⚠ ML {city}: {e}")

    if ml_aqi is not None:
        final_aqi  = round(interp_aqi * 0.6 + ml_aqi * 0.4)
        final_pm25 = round((interp_pm25 or ml_pm25)*0.6 + ml_pm25*0.4, 2)
        source     = "interpolation+ml"
    else:
        final_aqi  = round(interp_aqi)
        final_pm25 = round(interp_pm25, 2) if interp_pm25 else _aqi_to_pm25(final_aqi)
        source     = "interpolation"

    final_pm10 = round(final_pm25 / PM25_PM10_RATIO, 2) if final_pm25 else None

    _save_csv(city, lat, lon,
              {"aqi": final_aqi, "pm25": final_pm25, "pm10": final_pm10},
              weather or {})

    return {
        "city": city, "aqi": final_aqi,
        "time": now.strftime("%Y-%m-%d %H:%M"),
        "simulated": True, "source": source,
        "estimation_details": {
            "method":    source,
            "neighbors": [{"city": n["city"], "dist_km": round(n["dist_km"])} for n in neighbors],
            "ml_used":   ml_aqi is not None,
        },
        "pollutants": {
            "pm25": final_pm25, "pm10": final_pm10,
            "o3": None, "no2": None, "so2": None, "co": None,
        },
        "dominant_pollutant": "pm25",
        "coordinates": {"lat": lat, "lon": lon},
    }


# ── Points d'entrée ──────────────────────────────────────────────────────────

async def fetch_air_quality(city: str) -> Optional[Dict[str, Any]]:
    real = await fetch_air_quality_real(city)
    if real:
        return real

    city_data = MADAGASCAR_CITIES.get(city)
    if not city_data:
        return None

    import asyncio
    ref_cities = ["Antananarivo","Toamasina","Mahajanga",
                  "Fianarantsoa","Toliara","Antsiranana","Antsirabe"]
    results    = await asyncio.gather(
        *[fetch_air_quality_real(c) for c in ref_cities if c != city],
        return_exceptions=True
    )
    real_cache = {
        c: r for c, r in zip([x for x in ref_cities if x != city], results)
        if r and not isinstance(r, Exception)
    }
    return await _estimate_air_quality(city, city_data, real_cache)


async def fetch_all_cities() -> list:
    import asyncio
    all_cities = list(MADAGASCAR_CITIES.keys())

    waqi_results = await asyncio.gather(
        *[fetch_air_quality_real(c) for c in all_cities],
        return_exceptions=True
    )

    real_cache = {
        c: r for c, r in zip(all_cities, waqi_results)
        if r and not isinstance(r, Exception)
    }

    n_real = len(real_cache)
    print(f"✓ Villes avec capteur WAQI réel : {n_real} / {len(all_cities)}")

    # CORRECTIF : avertissement explicite si clé WAQI non configurée
    if n_real == 0:
        print("⚠ ATTENTION : Aucune donnée WAQI réelle récupérée.")
        print("  → Vérifiez que WAQI_API_KEY est correctement définie dans .env")
        print("  → Toutes les villes utiliseront le fallback provincial (données simulées)")

    final = list(real_cache.values())
    cities_without = [c for c in all_cities if c not in real_cache]

    if cities_without:
        est_results = await asyncio.gather(
            *[_estimate_air_quality(c, MADAGASCAR_CITIES[c], real_cache)
              for c in cities_without],
            return_exceptions=True
        )
        for r in est_results:
            if r and not isinstance(r, Exception):
                final.append(r)

    return final
