from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, validator
from app.ml.model import predict_pm25, predict_next_pm25
from app.services.data_fetcher import fetch_air_quality, fetch_weather
from app.core.config import MADAGASCAR_CITIES
from datetime import datetime, timedelta
from typing import Optional

router = APIRouter()


class PredictRequest(BaseModel):
    temperature: float = Field(..., ge=-10, le=50)
    humidity:    float = Field(..., ge=0,   le=100)
    wind_speed:  float = Field(..., ge=0,   le=100)
    aqi:         float = Field(..., ge=0,   le=500)
    hour:        int   = Field(default=12,  ge=0, le=23)
    season:      int   = Field(default=0,   ge=0, le=3)


class PredictFutureRequest(BaseModel):
    city:        str
    target_date: str  # format ISO : "2026-04-15T14:00:00"

    @validator("target_date")
    def must_be_future(cls, v):
        try:
            dt = datetime.fromisoformat(v)
        except ValueError:
            raise ValueError("Format invalide. Utilisez YYYY-MM-DDTHH:MM:SS")
        if dt <= datetime.now():
            raise ValueError("La date doit être dans le futur.")
        max_horizon = datetime.now() + timedelta(days=30)
        if dt > max_horizon:
            raise ValueError("Horizon maximum : 30 jours dans le futur.")
        return v


def _season_from_month(month: int) -> int:
    """Saison à Madagascar : été nov-avr (0), hiver mai-oct (2)."""
    return 0 if month in [11, 12, 1, 2, 3, 4] else 2


def _hours_ahead_confidence(hours: int) -> dict:
    """
    Calcule un score de confiance décroissant selon l'horizon de prédiction.
    Basé sur la dégradation typique des modèles de séries temporelles.
    """
    if hours <= 3:
        level, pct = "Très élevée", 92
    elif hours <= 6:
        level, pct = "Élevée", 82
    elif hours <= 12:
        level, pct = "Bonne", 70
    elif hours <= 24:
        level, pct = "Modérée", 58
    elif hours <= 72:
        level, pct = "Faible", 40
    else:
        level, pct = "Très faible", 22
    return {"level": level, "percent": pct, "hours_ahead": hours}


def _pm25_to_aqi(pm25: float) -> int:
    breakpoints = [
        (0.0,  12.0,   0,  50),
        (12.1, 35.4,  51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 150.4,151, 200),
        (150.5,250.4,201, 300),
        (250.5,350.4,301, 400),
        (350.5,500.4,401, 500),
    ]
    for c_lo, c_hi, i_lo, i_hi in breakpoints:
        if c_lo <= pm25 <= c_hi:
            return round((i_hi - i_lo) / (c_hi - c_lo) * (pm25 - c_lo) + i_lo)
    return 500


@router.post("/pm25")
async def predict_pm25_endpoint(request: PredictRequest):
    result = predict_pm25(
        temperature=request.temperature,
        humidity=request.humidity,
        wind_speed=request.wind_speed,
        aqi=request.aqi,
        hour=request.hour,
        season=request.season,
    )
    return result


@router.get("/city/{city_name}")
async def predict_city_now(city_name: str):
    """Prédiction PM2.5 pour la prochaine heure (heure actuelle)."""
    if city_name not in MADAGASCAR_CITIES:
        raise HTTPException(status_code=404, detail=f"Ville '{city_name}' non trouvée.")

    air_data     = await fetch_air_quality(city_name)
    weather_data = await fetch_weather(city_name)

    if not air_data or not weather_data:
        raise HTTPException(status_code=503, detail="Données insuffisantes.")

    current_pm25 = air_data.get("pollutants", {}).get("pm25")

    result = predict_pm25(
        temperature  = weather_data.get("temperature", 25),
        humidity     = weather_data.get("humidity",    70),
        wind_speed   = weather_data.get("wind_speed",  10),
        aqi          = air_data.get("aqi", 50),
        hour         = datetime.now().hour,
        season       = _season_from_month(datetime.now().month),
        current_pm25 = current_pm25,
        city         = city_name,
    )

    return {
        "city":       city_name,
        "prediction": result,
        "target_time": (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
        "inputs_used": {
            "aqi":         air_data.get("aqi"),
            "temperature": weather_data.get("temperature"),
            "humidity":    weather_data.get("humidity"),
            "wind_speed":  weather_data.get("wind_speed"),
            "current_pm25": current_pm25,
        }
    }


@router.post("/future")
async def predict_future(request: PredictFutureRequest):
    """
    Prédit la qualité de l'air à une date/heure future donnée.

    Stratégie :
    1. Récupère les conditions actuelles réelles (AQI + météo)
    2. Calcule l'horizon en heures
    3. Applique le modèle ML avec l'heure cible
    4. Ajuste PM2.5 selon des patterns journaliers et saisonniers connus
    5. Retourne la prédiction avec score de confiance décroissant
    """
    city_name = request.city
    if city_name not in MADAGASCAR_CITIES:
        raise HTTPException(status_code=404, detail=f"Ville '{city_name}' non trouvée.")

    target_dt    = datetime.fromisoformat(request.target_date)
    now          = datetime.now()
    hours_ahead  = max(1, int((target_dt - now).total_seconds() / 3600))
    target_hour  = target_dt.hour
    target_month = target_dt.month
    season       = _season_from_month(target_month)

    # Récupérer conditions actuelles
    air_data     = await fetch_air_quality(city_name)
    weather_data = await fetch_weather(city_name)

    current_aqi  = air_data.get("aqi",  50) if air_data  else 50
    current_pm25 = (air_data or {}).get("pollutants", {}).get("pm25")
    temperature  = (weather_data or {}).get("temperature", 25)
    humidity     = (weather_data or {}).get("humidity",    70)
    wind_speed   = (weather_data or {}).get("wind_speed",  10)

    # Prédiction ML de base (heure cible)
    base_result = predict_pm25(
        temperature  = temperature,
        humidity     = humidity,
        wind_speed   = wind_speed,
        aqi          = current_aqi,
        hour         = target_hour,
        season       = season,
        current_pm25 = current_pm25,
        city         = city_name,
    )

    pm25_base = base_result["pm25_predicted"]

    # ── Ajustements temporels ──────────────────────────────────────────
    # Pattern journalier PM2.5 à Madagascar (normalisé autour de 1.0)
    # Pic matin (7h-9h) et soir (18h-20h), minimum la nuit
    HOUR_FACTOR = {
        0:0.75, 1:0.70, 2:0.68, 3:0.65, 4:0.67, 5:0.72,
        6:0.85, 7:1.20, 8:1.35, 9:1.25,10:1.10,11:1.05,
       12:1.00,13:0.98,14:0.95,15:0.97,16:1.05,17:1.20,
       18:1.30,19:1.25,20:1.15,21:1.05,22:0.92,23:0.82,
    }
    # Facteur saisonnier (saison sèche = + de poussière)
    MONTH_FACTOR = {
        1:1.05, 2:1.00, 3:0.95, 4:0.90,  # été → pluies
        5:1.00, 6:1.15, 7:1.20, 8:1.18,  # hiver → sec
        9:1.15,10:1.10,11:1.05,12:1.02,
    }

    hour_adj  = HOUR_FACTOR.get(target_hour, 1.0)
    month_adj = MONTH_FACTOR.get(target_month, 1.0)

    # Dégradation progressive selon l'horizon (incertitude croissante)
    # On régresse vers la moyenne nationale (~25 µg/m³) plus l'horizon est loin
    MEAN_PM25  = 25.0
    decay      = min(hours_ahead / 168, 0.6)  # max 60% de régression à 7 jours
    pm25_adjusted = (pm25_base * hour_adj * month_adj) * (1 - decay) + MEAN_PM25 * decay
    pm25_adjusted = max(1.0, round(pm25_adjusted, 2))

    # Intervalle de confiance élargi selon l'horizon
    margin_pct    = 0.15 + (hours_ahead / 168) * 0.4  # 15% à 1h → 55% à 7j
    margin        = pm25_adjusted * margin_pct
    conf_low      = round(max(0, pm25_adjusted - margin), 2)
    conf_high     = round(pm25_adjusted + margin, 2)
    predicted_aqi = _pm25_to_aqi(pm25_adjusted)
    confidence    = _hours_ahead_confidence(hours_ahead)

    return {
        "city":          city_name,
        "target_time":   target_dt.strftime("%Y-%m-%dT%H:%M"),
        "hours_ahead":   hours_ahead,
        "prediction": {
            "pm25_predicted":  pm25_adjusted,
            "confidence_low":  conf_low,
            "confidence_high": conf_high,
            "aqi_estimated":   predicted_aqi,
            "who_limit":       15.0,
            "exceeds_who":     pm25_adjusted > 15.0,
        },
        "confidence":    confidence,
        "adjustments": {
            "hour_factor":    round(hour_adj,  3),
            "season_factor":  round(month_adj, 3),
            "horizon_decay":  round(decay,     3),
        },
        "current_conditions": {
            "aqi":         current_aqi,
            "pm25":        current_pm25,
            "temperature": temperature,
            "humidity":    humidity,
            "wind_speed":  wind_speed,
        }
    }
