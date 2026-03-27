"""
features.py — Version multi-villes.
Accepte un paramètre city optionnel pour filtrer les données.
"""
import pandas as pd
import numpy as np


def build_features(
    csv_path: str,
    target: str = "pm25",
    freq: str   = "1h",
    city: str   = "Antananarivo",   # ← paramètre ajouté
) -> pd.DataFrame:

    df = pd.read_csv(csv_path)
    if df.empty:
        raise RuntimeError("CSV vide")
    if "timestamp" not in df.columns:
        raise RuntimeError("Colonne timestamp introuvable")

    # ── Filtrer par ville (au lieu de forcer Antananarivo) ──
    if city:
        df = df[df["city"] == city]
        if df.empty:
            raise RuntimeError(f"Aucune donnée pour la ville '{city}'")

    # Correction timestamp
    df["timestamp"] = df["timestamp"].astype(str)
    df["timestamp"] = df["timestamp"].str.replace(r"^026", "2026", regex=True)
    df["timestamp"] = pd.to_datetime(
        df["timestamp"],
        format="%Y-%m-%dT%H:%M:%S.%f",
        errors="coerce"
    )
    df["timestamp"] = df["timestamp"].fillna(
        pd.to_datetime(df["timestamp"].astype(str).str[:19], errors="coerce")
    )

    # Nettoyage
    df = df.replace([np.inf, -np.inf], np.nan)
    df = df.dropna(subset=[target, "timestamp"])

    numeric_cols = df.select_dtypes(include="number").columns.tolist()
    if target not in numeric_cols:
        raise RuntimeError(f"{target} doit être numérique")

    df_numeric = df[["timestamp"] + numeric_cols]

    # Resample horaire
    df_r = df_numeric.set_index("timestamp").resample(freq).mean()
    df_r = df_r.interpolate(method="time").reset_index()

    # Features temporelles
    df_r["hour"]    = df_r["timestamp"].dt.hour
    df_r["day"]     = df_r["timestamp"].dt.day
    df_r["weekday"] = df_r["timestamp"].dt.weekday
    df_r["month"]   = df_r["timestamp"].dt.month

    # Lags PM2.5 (sans data leakage)
    df_r["pm25_lag_1"]  = df_r[target].shift(1)
    df_r["pm25_lag_2"]  = df_r[target].shift(2)
    df_r["pm25_lag_3"]  = df_r[target].shift(3)
    df_r["pm25_roll_3"] = df_r[target].shift(1).rolling(3).mean()

    # Target future (+1h)
    df_r["pm25_target"] = df_r[target].shift(-1)

    df_final = df_r.dropna().reset_index(drop=True)
    print(f"[{city}] Dataset final : {df_final.shape}")
    return df_final
