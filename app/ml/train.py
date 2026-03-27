"""
Entraînement multi-villes :
- Un modèle dédié par ville si données suffisantes (≥ 50 mesures PM2.5)
- Sinon : modèle de transfert depuis Antananarivo avec ratio AQI
"""
from pathlib import Path
import joblib, pickle, numpy as np, csv
from collections import defaultdict
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
from sklearn.linear_model import LinearRegression
from ml.features import build_features

DATA          = "ml/data/raw_measurements.csv"
MODELS_DIR    = Path("ml/models")
MIN_PM25_ROWS = 50   # seuil minimum pour entraîner un modèle dédié

FEATURES = ["pm25_lag_1","pm25_lag_2","pm25_lag_3","pm25_roll_3","hour"]


def get_cities_stats(csv_path: str) -> dict:
    """Retourne les stats PM2.5 par ville."""
    by_city = defaultdict(list)
    with open(csv_path, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            city = (row.get("city") or "").strip()
            pm25 = (row.get("pm25") or "").strip()
            aqi  = (row.get("aqi") or "").strip()
            if city:
                entry = {"pm25": None, "aqi": None}
                try: entry["pm25"] = float(pm25)
                except: pass
                try: entry["aqi"] = float(aqi)
                except: pass
                by_city[city].append(entry)

    stats = {}
    for city, rows in by_city.items():
        pm25_vals = [r["pm25"] for r in rows if r["pm25"] is not None]
        aqi_vals  = [r["aqi"]  for r in rows if r["aqi"]  is not None]
        stats[city] = {
            "total":       len(rows),
            "pm25_count":  len(pm25_vals),
            "mean_pm25":   float(np.mean(pm25_vals)) if pm25_vals else None,
            "mean_aqi":    float(np.mean(aqi_vals))  if aqi_vals  else None,
        }
    return stats


def train_city_model(city: str, csv_path: str) -> dict:
    """Entraîne un modèle pour une ville spécifique."""
    df = build_features(csv_path, target="pm25", freq="1h", city=city)

    if len(df) < MIN_PM25_ROWS:
        raise ValueError(f"{city} : seulement {len(df)} lignes, insuffisant.")

    X = df[FEATURES]
    y = df["pm25_target"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, shuffle=False   # split temporel
    )

    model = LinearRegression()
    model.fit(X_train, y_train)
    y_pred = model.predict(X_test)

    rmse     = float(np.sqrt(mean_squared_error(y_test, y_pred)))
    mae      = float(mean_absolute_error(y_test, y_pred))
    r2       = float(r2_score(y_test, y_pred))
    baseline = float(r2_score(y_test, df["pm25_lag_1"].iloc[-len(y_test):]))

    return {
        "model":    model,
        "metrics":  {"rmse": rmse, "mae": mae, "r2": r2, "baseline_r2": baseline},
        "n_train":  len(X_train),
        "n_test":   len(X_test),
    }


def main():
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    stats = get_cities_stats(DATA)

    print(f"{'Ville':<25} {'Mesures':>8} {'PM2.5':>7} {'Action'}")
    print("─" * 60)

    trained_cities  = {}
    transfer_cities = {}

    # ── Référence Antananarivo (toujours entraîné en premier) ──
    ref_city    = "Antananarivo"
    ref_result  = train_city_model(ref_city, DATA)
    ref_mean    = stats[ref_city]["mean_pm25"]
    trained_cities[ref_city] = ref_result

    model_path = MODELS_DIR / f"model_{ref_city.lower().replace(' ','_')}.pkl"
    joblib.dump(ref_result["model"], model_path)
    m = ref_result["metrics"]
    print(f"{ref_city:<25} {stats[ref_city]['total']:>8} {stats[ref_city]['pm25_count']:>7}  "
          f"✓ Modèle dédié  RMSE={m['rmse']:.2f} R²={m['r2']:.3f}")

    # ── Autres villes ──
    for city, s in sorted(stats.items()):
        if city == ref_city:
            continue

        # Filtrer villes hors Madagascar
        mg_keywords = ["Antananarivo","Antsiranana","Toamasina","Mahajanga",
                       "Fianarantsoa","Toliara","Antsirabe","Nosy","Moramanga",
                       "Bongolava","Tuléar","Ambositra","Antananarivokely"]
        is_mg = any(k.lower() in city.lower() for k in mg_keywords)
        if not is_mg:
            print(f"{city:<25} {s['total']:>8} {s['pm25_count']:>7}  ✗ Ignoré (hors Madagascar)")
            continue

        if s["pm25_count"] >= MIN_PM25_ROWS:
            try:
                result = train_city_model(city, DATA)
                trained_cities[city] = result
                mp = MODELS_DIR / f"model_{city.lower().replace(' ','_')}.pkl"
                joblib.dump(result["model"], mp)
                m = result["metrics"]
                print(f"{city:<25} {s['total']:>8} {s['pm25_count']:>7}  "
                      f"✓ Modèle dédié  RMSE={m['rmse']:.2f} R²={m['r2']:.3f}")
            except Exception as e:
                print(f"{city:<25} {s['total']:>8} {s['pm25_count']:>7}  ⚠ Échec : {e}")
                # Fallback vers transfert
                if s["mean_pm25"] and ref_mean:
                    ratio = s["mean_pm25"] / ref_mean
                    transfer_cities[city] = {"ratio": ratio, "mean_pm25": s["mean_pm25"]}
                    print(f"  → Transfert depuis Antananarivo (ratio={ratio:.3f})")
        else:
            # Pas assez de PM2.5 → modèle de transfert
            if s["mean_pm25"] and ref_mean:
                ratio = s["mean_pm25"] / ref_mean
                transfer_cities[city] = {"ratio": ratio, "mean_pm25": s["mean_pm25"]}
                print(f"{city:<25} {s['total']:>8} {s['pm25_count']:>7}  "
                      f"↗ Transfert (ratio={ratio:.3f})")
            else:
                # Pas de PM2.5 du tout → utiliser AQI pour estimer le ratio
                if s["mean_aqi"] and stats[ref_city]["mean_aqi"]:
                    ratio = s["mean_aqi"] / stats[ref_city]["mean_aqi"]
                    transfer_cities[city] = {"ratio": ratio, "mean_pm25": None, "aqi_based": True}
                    print(f"{city:<25} {s['total']:>8} {s['pm25_count']:>7}  "
                          f"↗ Transfert AQI (ratio={ratio:.3f})")
                else:
                    transfer_cities[city] = {"ratio": 1.0, "mean_pm25": None}
                    print(f"{city:<25} {s['total']:>8} {s['pm25_count']:>7}  "
                          f"↗ Transfert neutre (ratio=1.0)")

    # ── Sauvegarder la carte des modèles ──
    model_registry = {
        "trained":  list(trained_cities.keys()),
        "transfer": transfer_cities,
        "reference_city": ref_city,
        "features": FEATURES,
    }
    with open(MODELS_DIR / "model_registry.pkl", "wb") as f:
        pickle.dump(model_registry, f)

    # Sauvegarder aussi les features
    with open(MODELS_DIR / "features_list.pkl", "wb") as f:
        pickle.dump(FEATURES, f)

    print(f"\n{'─'*60}")
    print(f"✓ Modèles dédiés    : {len(trained_cities)} villes")
    print(f"✓ Modèles transfert : {len(transfer_cities)} villes")
    print(f"✓ Sauvegardé dans   : {MODELS_DIR}/")


if __name__ == "__main__":
    main()
