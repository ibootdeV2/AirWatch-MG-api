from fastapi import APIRouter, HTTPException
from app.services.data_fetcher import fetch_air_quality, fetch_all_cities
from app.core.config import MADAGASCAR_CITIES, get_aqi_level

router = APIRouter()

@router.get("/cities")
async def list_cities():
    """Liste toutes les villes disponibles avec coordonnées."""
    return {
        "cities": [
            {"name": name, **data}
            for name, data in MADAGASCAR_CITIES.items()
        ]
    }

@router.get("/city/{city_name}")
async def get_city_air_quality(city_name: str):
    """Données AQI et polluants pour une ville de Madagascar."""
    if city_name not in MADAGASCAR_CITIES:
        raise HTTPException(
            status_code=404,
            detail=f"Ville '{city_name}' non trouvée. Villes disponibles : {list(MADAGASCAR_CITIES.keys())}"
        )

    data = await fetch_air_quality(city_name)
    if not data:
        raise HTTPException(status_code=503, detail="Données WAQI indisponibles pour cette ville.")

    if data.get("aqi"):
        data["aqi_level"] = get_aqi_level(data["aqi"])

    return data

@router.get("/all")
async def get_all_cities_air_quality():
    """Données AQI pour toutes les villes Madagascar (carte)."""
    results = await fetch_all_cities()
    for r in results:
        if r.get("aqi"):
            r["aqi_level"] = get_aqi_level(r["aqi"])
    return {"data": results, "count": len(results)}
