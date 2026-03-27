from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import air_quality, weather, prediction

app = FastAPI(
    title="AirWatch-MG API",
    description="Air quality monitoring and PM2.5 prediction for Madagascar",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Remplacer par l'URL Vercel en production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(air_quality.router, prefix="/api/air", tags=["Air Quality"])
app.include_router(weather.router, prefix="/api/weather", tags=["Weather"])
app.include_router(prediction.router, prefix="/api/predict", tags=["Prediction"])

@app.get("/")
def root():
    return {"message": "AirWatch-MG API is running 🌍"}

@app.get("/health")
def health():
    return {"status": "ok"}
