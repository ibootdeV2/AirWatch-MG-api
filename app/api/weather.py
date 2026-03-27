from fastapi import APIRouter, HTTPException
from app.services.data_fetcher import fetch_weather
from app.core.config import MADAGASCAR_CITIES

router = APIRouter()

@router.get("/{city_name}")
async def get_weather(city_name: str):
    """Données météo pour une ville de Madagascar (Open-Meteo)."""
    if city_name not in MADAGASCAR_CITIES:
        raise HTTPException(status_code=404, detail=f"Ville '{city_name}' non trouvée.")

    data = await fetch_weather(city_name)
    if not data:
        raise HTTPException(status_code=503, detail="Données météo indisponibles.")
    return data
