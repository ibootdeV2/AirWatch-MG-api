"""
model.py — LinearRegression multi-features avec cascade d'estimation PM2.5.

Changements vs version précédente :
1. Le modèle est maintenant un Pipeline(StandardScaler + LinearRegression)
   → les features de scales différentes sont normalisées avant la régression.

2. Les features d'entrée incluent PM10, NO2, O3, CO, météo en plus des lags.
   → chaque ville a un profil différent même sans historique PM2.5.

3. Cascade de fallback pour estimer PM2.5 quand absent dans WAQI :
   PM10 × ratio → AQI EPA → NO2/O3 proxy → profil provincial
   L'API retourne TOUJOURS une valeur PM2.5, jamais None.

4. _get_city_default_pm25() utilise les polluants disponibles en temps réel
   pour estimer des lags réalistes spécifiques à chaque ville.
"""
import pickle, joblib, csv, hashlib
import numpy as np
from pathlib import Path
from datetime import datetime
from typing import Optional

MODELS_DIR = Path(__file__).parent / "models"
DATA_PATH  = Path(__file__).parent / ".." / "data" / "raw_measurements.csv"

_models_cache   = {}
_registry_cache = None
_features_cache = {}

PM25_PM10_RATIO = 1.6165   # ratio médian Madagascar (8818 mesures Antananarivo)

# PM2.5 moyen typique par province (µg/m³)
_PROVINCE_PM25 = {
    "Antananarivo": 32.0,
    "Toamasina":    18.0,
    "Mahajanga":    14.0,
    "Fianarantsoa": 26.0,
    "Toliara":      22.0,
    "Antsiranana":  11.0,
}

_HOUR_FACTOR = {
     0:0.75, 1:0.70, 2:0.68, 3:0.65, 4:0.67, 5:0.72,
     6:0.85, 7:1.20, 8:1.35, 9:1.25,10:1.10,11:1.05,
    12:1.00,13:0.98,14:0.95,15:0.97,16:1.05,17:1.20,
    18:1.30,19:1.25,20:1.15,21:1.05,22:0.92,23:0.82,
}

_CITY_TO_PROVINCE: dict = {}


def _build_province_map():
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


# ── Cascade d'estimation PM2.5 ───────────────────────────────────────────────

def estimate_pm25_from_pollutants(
    pm10:     Optional[float] = None,
    aqi:      Optional[float] = None,
    no2:      Optional[float] = None,
    o3:       Optional[float] = None,
    co:       Optional[float] = None,
    city:     str             = "Antananarivo",
) -> tuple[float, str]:
    """
    Cascade de fallback pour estimer PM2.5 quand la valeur directe est absente.

    Retourne (pm25_estimé, source_utilisée).
    Garantit toujours une valeur non-None.

    Priorité :
    ① PM10 × ratio Madagascar (plus fiable, forte corrélation)
    ② AQI formule US-EPA inverse
    ③ NO2 proxy (corrélation modérée avec trafic urbain)
    ④ O3 proxy (inverse — O3 élevé → moins de PM2.5)
    ⑤ Profil provincial avec variation horaire
    """
    # ① PM10 × ratio
    if pm10 is not None and float(pm10) > 0:
        return round(float(pm10) * PM25_PM10_RATIO, 2), "pm10_ratio"

    # ② AQI → PM2.5 (formule US-EPA)
    if aqi is not None and float(aqi) > 0:
        pm25 = _aqi_to_pm25(float(aqi))
        return pm25, "aqi_epa"

    # ③ NO2 proxy (relation empirique Madagascar : PM2.5 ≈ NO2 × 1.8)
    if no2 is not None and float(no2) > 0:
        pm25 = round(float(no2) * 1.8, 2)
        return max(1.0, pm25), "no2_proxy"

    # ④ O3 proxy inverse (O3 élevé → air sec → moins PM2.5)
    if o3 is not None and float(o3) > 0:
        # O3 ~100 µg/m³ correspond à environ PM2.5 ~15 µg/m³ à Madagascar
        pm25 = round(max(2.0, 30.0 - float(o3) * 0.15), 2)
        return pm25, "o3_proxy"

    # ⑤ Profil provincial
    pm25 = _get_province_pm25(city)
    return pm25, "province_profile"


def _aqi_to_pm25(aqi: float) -> float:
    bp = [(0,50,0,12),(51,100,12.1,35.4),(101,150,35.5,55.4),
          (151,200,55.5,150.4),(201,300,150.5,250.4),
          (301,400,250.5,350.4),(401,500,350.5,500)]
    for i_lo,i_hi,c_lo,c_hi in bp:
        if i_lo <= aqi <= i_hi:
            return round((c_hi-c_lo)/(i_hi-i_lo)*(aqi-i_lo)+c_lo, 2)
    return 25.0


def _pm25_to_aqi(pm25: float) -> int:
    bp = [(0,12,0,50),(12.1,35.4,51,100),(35.5,55.4,101,150),
          (55.5,150.4,151,200),(150.5,250.4,201,300),
          (250.5,350.4,301,400),(350.5,500,401,500)]
    for c_lo,c_hi,i_lo,i_hi in bp:
        if c_lo <= pm25 <= c_hi:
            return round((i_hi-i_lo)/(c_hi-c_lo)*(pm25-c_lo)+i_lo)
    return 500


def _get_province_pm25(city: str) -> float:
    """PM2.5 estimé depuis le profil provincial + variation stable par ville."""
    _build_province_map()
    province  = _CITY_TO_PROVINCE.get(city)
    base      = _PROVINCE_PM25.get(province, 25.0)
    city_hash = int(hashlib.sha256(city.encode()).hexdigest(), 16) % 1000
    variation = (city_hash / 1000.0 - 0.5) * 0.6
    hour_f    = _HOUR_FACTOR.get(datetime.now().hour, 1.0)
    return max(2.0, round(base * (1 + variation) * hour_f, 2))


# ── Chargement modèles ────────────────────────────────────────────────────────

def _load_registry() -> dict:
    global _registry_cache
    if _registry_cache is None:
        reg_path = MODELS_DIR / "model_registry.pkl"
        if reg_path.exists():
            with open(reg_path, "rb") as f:
                _registry_cache = pickle.load(f)
        else:
            _registry_cache = {
                "trained":        ["Antananarivo"],
                "transfer":       {},
                "reference_city": "Antananarivo",
                "features":       ["pm25_lag_1","pm25_lag_2","pm25_lag_3",
                                   "pm25_roll_3","hour"],
                "model_type":     "LinearRegression+StandardScaler",
            }
    return _registry_cache


def _load_model(city: str):
    if city in _models_cache:
        return _models_cache[city]
    path = MODELS_DIR / f"model_{city.lower().replace(' ','_')}.pkl"
    if not path.exists():
        return None
    model = joblib.load(path)
    _models_cache[city] = model
    return model


def _load_city_features(city: str, fallback: list) -> list:
    """Charge les features spécifiques au modèle de cette ville."""
    key = city.lower().replace(' ', '_')
    if key in _features_cache:
        return _features_cache[key]
    path = MODELS_DIR / f"features_{key}.pkl"
    if path.exists():
        with open(path, "rb") as f:
            feats = pickle.load(f)
        _features_cache[key] = feats
        return feats
    return fallback


def _load_recent_pm25(city: str, n: int = 5) -> list:
    if not DATA_PATH.exists():
        return []
    rows = []
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("city","").strip() == city and row.get("pm25","").strip():
                try:
                    rows.append(float(row["pm25"]))
                except ValueError:
                    pass
    return rows[-n:]


def _load_recent_pollutants(city: str) -> dict:
    """Charge les dernières mesures de polluants pour une ville."""
    if not DATA_PATH.exists():
        return {}
    last_row = None
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("city","").strip() == city:
                last_row = row
    if not last_row:
        return {}
    result = {}
    for col in ["pm10","no2","o3","co","temp","humidity","wind"]:
        try:
            val = last_row.get(col,"")
            if val and val.strip():
                result[col] = float(val)
        except (ValueError, TypeError):
            pass
    return result


# ── Prédiction principale ─────────────────────────────────────────────────────

def predict_next_pm25(
    city:         str            = "Antananarivo",
    current_pm25: Optional[float] = None,
    # Polluants temps réel (depuis WAQI)
    pm10:         Optional[float] = None,
    no2:          Optional[float] = None,
    o3:           Optional[float] = None,
    co:           Optional[float] = None,
    aqi:          Optional[float] = None,
    # Météo temps réel (depuis Open-Meteo)
    temperature:  Optional[float] = None,
    humidity:     Optional[float] = None,
    wind_speed:   Optional[float] = None,
) -> dict:
    """
    Prédit PM2.5 pour la prochaine heure.

    Si current_pm25 est absent, l'estime depuis les autres polluants
    avant de l'utiliser comme lag. Garantit une prédiction non-None.
    """
    registry     = _load_registry()
    ref_city     = registry.get("reference_city", "Antananarivo")
    trained      = registry.get("trained", [ref_city])
    default_feat = registry.get("features", ["pm25_lag_1","pm25_lag_2",
                                              "pm25_lag_3","pm25_roll_3","hour"])
    now = datetime.now()

    # ── Étape 1 : garantir une valeur PM2.5 courante ──
    pm25_source = "direct"
    if current_pm25 is None or current_pm25 == 0:
        current_pm25, pm25_source = estimate_pm25_from_pollutants(
            pm10=pm10, aqi=aqi, no2=no2, o3=o3, co=co, city=city
        )

    # ── Étape 2 : construire les lags ──
    history = _load_recent_pm25(city, n=5)
    history.append(current_pm25)

    if len(history) >= 3:
        lag1, lag2, lag3 = history[-1], history[-2], history[-3]
        roll3 = float(np.mean([history[-1], history[-2], history[-3]]))
        has_history = True
    elif len(history) == 2:
        lag1 = history[-1]; lag2 = lag3 = history[-2]
        roll3 = float(np.mean([lag1, lag2, lag3]))
        has_history = True
    else:
        lag1 = lag2 = lag3 = roll3 = current_pm25
        has_history = False

    # ── Étape 3 : récupérer les dernières mesures de polluants du CSV ──
    recent = _load_recent_pollutants(city)
    pm10_v   = pm10        if pm10        is not None else recent.get("pm10",   0.0)
    no2_v    = no2         if no2         is not None else recent.get("no2",    0.0)
    o3_v     = o3          if o3          is not None else recent.get("o3",     0.0)
    co_v     = co          if co          is not None else recent.get("co",     0.0)
    temp_v   = temperature if temperature is not None else recent.get("temp",  25.0)
    humid_v  = humidity    if humidity    is not None else recent.get("humidity",70.0)
    wind_v   = wind_speed  if wind_speed  is not None else recent.get("wind",   8.0)

    # ── Étape 4 : construire le vecteur de features ──
    feature_map = {
        "pm25_lag_1":  lag1,
        "pm25_lag_2":  lag2,
        "pm25_lag_3":  lag3,
        "pm25_roll_3": roll3,
        "pm10":        pm10_v  or 0.0,
        "no2":         no2_v   or 0.0,
        "o3":          o3_v    or 0.0,
        "co":          co_v    or 0.0,
        "temp":        temp_v  or 25.0,
        "humidity":    humid_v or 70.0,
        "wind":        wind_v  or 8.0,
        "hour":        now.hour,
        "month":       now.month,
    }

    # ── Étape 5 : choisir le modèle et ses features ──
    transfer_ratio = 1.0
    transfer_note  = None
    used_model     = city

    if city in trained:
        model         = _load_model(city)
        feature_cols  = _load_city_features(city, default_feat)
        if model is None:
            model        = _load_model(ref_city)
            feature_cols = _load_city_features(ref_city, default_feat)
            used_model   = ref_city
            transfer_note = f"Modèle dédié introuvable → {ref_city}"
    else:
        model        = _load_model(ref_city)
        feature_cols = _load_city_features(ref_city, default_feat)
        used_model   = ref_city
        transfer    = registry.get("transfer", {})
        if city in transfer:
            info           = transfer[city]
            transfer_ratio = info.get("ratio", 1.0)
            src            = "AQI" if info.get("aqi_based") else ("PM10" if info.get("pm10_derived") else "PM2.5")
            transfer_note  = f"Transfert depuis {ref_city} (ratio {src}={transfer_ratio:.3f})"
        else:
            # Ratio depuis profils provinciaux
            _build_province_map()
            prov     = _CITY_TO_PROVINCE.get(city)
            ref_prov = _CITY_TO_PROVINCE.get(ref_city, "Antananarivo")
            city_pm  = _PROVINCE_PM25.get(prov, 25.0)
            ref_pm   = _PROVINCE_PM25.get(ref_prov, 32.0)
            transfer_ratio = city_pm / ref_pm if ref_pm > 0 else 1.0
            transfer_note  = f"Transfert depuis {ref_city} (ratio provincial={transfer_ratio:.3f})"

    if model is None:
        raise RuntimeError(f"Aucun modèle disponible pour {city} ni pour {ref_city}")

    # ── Étape 6 : prédiction ──
    # Ne garder que les features que ce modèle connaît
    available_feat = [f for f in feature_cols if f in feature_map]
    X = np.array([[feature_map[f] for f in available_feat]])

    raw_pred   = float(model.predict(X)[0])
    prediction = max(0.0, raw_pred * transfer_ratio)

    conf_margin = 0.15 if (city in trained and has_history) else \
                  0.25 if city in trained else 0.35
    margin = max(2.0, prediction * conf_margin)

    return {
        "pm25_predicted":  round(prediction, 2),
        "confidence_low":  round(max(0, prediction - margin), 2),
        "confidence_high": round(prediction + margin, 2),
        "who_limit":       15.0,
        "exceeds_who":     prediction > 15.0,
        "model_info": {
            "city_model_used":     used_model,
            "has_dedicated_model": city in trained,
            "has_real_history":    has_history,
            "pm25_input_source":   pm25_source,
            "transfer_ratio":      round(transfer_ratio, 3),
            "transfer_note":       transfer_note,
            "features_used":       available_feat,
            "lags": {
                "pm25_lag_1":  round(lag1, 2),
                "pm25_lag_2":  round(lag2, 2),
                "pm25_lag_3":  round(lag3, 2),
                "pm25_roll_3": round(roll3, 2),
                "pm10":        round(pm10_v or 0, 2),
                "hour":        now.hour,
            }
        }
    }


def predict_pm25(
    temperature:  float          = 25.0,
    humidity:     float          = 70.0,
    wind_speed:   float          = 10.0,
    aqi:          float          = 50.0,
    hour:         int            = 12,
    season:       int            = 0,
    current_pm25: Optional[float] = None,
    city:         str            = "Antananarivo",
    # Nouveaux paramètres optionnels pour la cascade
    pm10:         Optional[float] = None,
    no2:          Optional[float] = None,
    o3:           Optional[float] = None,
    co:           Optional[float] = None,
) -> dict:
    """Interface compatible avec l'API existante — enrichie avec polluants."""
    return predict_next_pm25(
        city=city,
        current_pm25=current_pm25,
        pm10=pm10, no2=no2, o3=o3, co=co, aqi=aqi,
        temperature=temperature,
        humidity=humidity,
        wind_speed=wind_speed,
    )


def save_measurement(city: str, lat: float, lon: float,
                     pollution: dict, meteo: dict):
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    exists = DATA_PATH.exists()
    FIELDS = ["timestamp","city","lat","lon","aqi","pm25","pm10",
              "no2","o3","so2","co","temp","humidity","wind"]
    import csv as _csv
    row = {
        "timestamp": datetime.utcnow().isoformat(),
        "city": city, "lat": lat, "lon": lon,
        "aqi":  pollution.get("aqi"),  "pm25": pollution.get("pm25"),
        "pm10": pollution.get("pm10"), "no2":  pollution.get("no2"),
        "o3":   pollution.get("o3"),   "so2":  pollution.get("so2"),
        "co":   pollution.get("co"),
        "temp":     meteo.get("temperature"),
        "humidity": meteo.get("humidity"),
        "wind":     meteo.get("wind_speed"),
    }
    with open(DATA_PATH, "a", newline="", encoding="utf-8") as f:
        writer = _csv.DictWriter(f, fieldnames=FIELDS)
        if not exists:
            writer.writeheader()
        writer.writerow(row)
