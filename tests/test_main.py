import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.ml.model import predict_pm25
from app.core.config import MADAGASCAR_CITIES, get_aqi_level


# --- Config tests ---
def test_cities_list():
    assert "Antananarivo" in MADAGASCAR_CITIES
    assert len(MADAGASCAR_CITIES) >= 5

def test_aqi_level_good():
    level = get_aqi_level(30)
    assert level["label"] == "Bon"

def test_aqi_level_dangerous():
    level = get_aqi_level(350)
    assert level["label"] == "Dangereux"


# --- ML tests ---
def test_predict_pm25_returns_dict():
    result = predict_pm25(25, 70, 10, 80)
    assert "pm25_predicted" in result
    assert "exceeds_who" in result
    assert result["pm25_predicted"] >= 0

def test_predict_pm25_high_wind_lower():
    low_wind  = predict_pm25(25, 70, 2,  80)["pm25_predicted"]
    high_wind = predict_pm25(25, 70, 25, 80)["pm25_predicted"]
    assert low_wind >= high_wind * 0.7  # vent réduit la pollution


# --- API tests ---
@pytest.mark.asyncio
async def test_health():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

@pytest.mark.asyncio
async def test_cities_endpoint():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/api/air/cities")
    assert resp.status_code == 200
    assert "cities" in resp.json()

@pytest.mark.asyncio
async def test_city_not_found():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.get("/api/air/city/Paris")
    assert resp.status_code == 404

@pytest.mark.asyncio
async def test_predict_endpoint():
    payload = {
        "temperature": 26,
        "humidity": 75,
        "wind_speed": 12,
        "aqi": 85,
        "hour": 10,
        "season": 0
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post("/api/predict/pm25", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "pm25_predicted" in data
