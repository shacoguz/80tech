from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd


def generate_mock_series(
    periods: int = 14,
    start_value: float = 120.0,
    daily_drift: float = -1.5,
    noise_std: float = 4.0,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Generate mock daily records for standalone testing ONLY (predict_series(use_mock=True))."""
    rng = np.random.default_rng(seed)
    base_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(
        days=periods
    )
    noise = rng.normal(loc=0.0, scale=noise_std, size=periods)

    records: list[dict[str, Any]] = []
    for idx in range(periods):
        val = max(0.0, start_value + (idx * daily_drift) + float(noise[idx]))
        records.append(
            {
                "timestamp": (base_date + timedelta(days=idx)).isoformat(),
                "value": round(val, 2),
                "source": "mock",
            }
        )
    return records


def _extract_series(
    records: list[dict[str, Any]] | pd.DataFrame | None,
    value_key: str = "value",
    timestamp_key: str = "timestamp",
) -> pd.DataFrame:
    """Normalize input records or DataFrame into a clean time-ordered DataFrame."""
    if records is None:
        raw = generate_mock_series()
        df = pd.DataFrame(raw)
    elif isinstance(records, pd.DataFrame):
        df = df_copy = records.copy()
        _ = df_copy
    else:
        if len(records) == 0:
            raise ValueError("Input records cannot be empty.")
        df = pd.DataFrame(records)

    if value_key not in df.columns:
        raise KeyError(f"Missing required value column: '{value_key}'")

    df[value_key] = pd.to_numeric(df[value_key], errors="coerce")
    df = df.dropna(subset=[value_key]).reset_index(drop=True)
    if df.empty:
        raise ValueError("No valid numeric values found after cleaning.")

    if timestamp_key in df.columns:
        df[timestamp_key] = pd.to_datetime(df[timestamp_key], errors="coerce")
        df = df.sort_values(timestamp_key, na_position="last").reset_index(drop=True)

    return df


MIN_POINTS_DEFAULT = 12


def insufficient_data(reason: str, history_count: int = 0) -> dict[str, Any]:
    return {"status": "insufficient_data", "is_mock": False, "reason": reason, "history_count": history_count,
            "forecasts": [], "trend": None}


def predict_series(
    records: list[dict[str, Any]] | pd.DataFrame | None = None,
    horizon_days: int = 7,  # number of forecast STEPS (step length is inferred from the timestamps)
    value_key: str = "value",
    timestamp_key: str = "timestamp",
    use_mock: bool = False,
    min_points: int = MIN_POINTS_DEFAULT,
) -> dict[str, Any]:
    """
    Forecast future values using damped linear trend + recent rolling baseline.

    If `records` is None, uses mock data automatically so the module can be tested
    before real data or `analyzer.py` output is wired up.
    """
    if horizon_days < 1:
        raise ValueError("horizon_days must be at least 1.")

    if records is None and not use_mock:
        return insufficient_data("no series provided (mock series only in explicit test mode)")
    used_mock = records is None
    try:
        df = _extract_series(records=records, value_key=value_key, timestamp_key=timestamp_key)
    except (ValueError, KeyError) as exc:
        return insufficient_data(str(exc))
    values = df[value_key].to_numpy(dtype=float)
    n = len(values)
    if n < min_points and not used_mock:
        return insufficient_data(f"only {n} valid points (minimum {min_points})", n)

    # Adım aralığı veriden çıkarılır (saatlik seri -> saatlik tahmin); yoksa 1 gün.
    step_delta = timedelta(days=1)
    if timestamp_key in df.columns and df[timestamp_key].notna().sum() >= 2:
        diffs = df[timestamp_key].dropna().diff().dropna()
        if not diffs.empty and diffs.median() > pd.Timedelta(0):
            step_delta = pd.Timedelta(diffs.median()).to_pytimedelta()

    # Estimate slope over available history (clamped for short hackathon series)
    if n >= 2:
        x = np.arange(n, dtype=float)
        slope, intercept = np.polyfit(x, values, deg=1)
        # Damp slope slightly to prevent runaway projections on noisy short data
        damped_slope = float(np.clip(slope * 0.65, -0.25 * max(np.mean(values), 1.0), 0.25 * max(np.mean(values), 1.0)))
        last_fitted = float(intercept + slope * (n - 1))
        anchor_value = float(0.6 * values[-1] + 0.4 * last_fitted)
    else:
        damped_slope = 0.0
        anchor_value = float(values[-1])

    residual_std = float(np.std(values, ddof=1)) if n >= 2 else float(abs(anchor_value) * 0.05)

    last_ts: datetime
    if timestamp_key in df.columns and pd.notna(df[timestamp_key].iloc[-1]):
        last_ts = pd.Timestamp(df[timestamp_key].iloc[-1]).to_pydatetime()
    else:
        last_ts = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    forecasts: list[dict[str, Any]] = []
    for step in range(1, horizon_days + 1):
        # Geometric damping on trend per step
        decay = 0.85 ** (step - 1)
        projected = max(0.0, anchor_value + damped_slope * step * decay)
        margin = 1.28 * residual_std * np.sqrt(step)  # ~80% interval
        forecasts.append(
            {
                "step": step,
                "timestamp": (last_ts + step_delta * step).isoformat(),
                "predicted_value": round(float(projected), 2),
                "lower_bound": round(max(0.0, float(projected - margin)), 2),
                "upper_bound": round(float(projected + margin), 2),
            }
        )

    historical_total = round(float(np.sum(values)), 2)
    projected_total = round(float(sum(item["predicted_value"] for item in forecasts)), 2)

    if damped_slope < -0.25:
        trend = "decreasing"
    elif damped_slope > 0.25:
        trend = "increasing"
    else:
        trend = "stable"

    return {
        "status": "ok",
        "is_mock": used_mock,
        "history_count": n,
        # horizon_days = gerçek süre (gün); parametre adı uyumluluk için korunur ve ADIM sayısıdır.
        "horizon_days": round(horizon_days * step_delta.total_seconds() / 86400, 3),
        "horizon_hours": round(horizon_days * step_delta.total_seconds() / 3600, 2),
        "horizon_steps": horizon_days,
        "step_hours": round(step_delta.total_seconds() / 3600, 3),
        "method": "experimental damped linear trend (short-term, not a validated model)",
        "is_experimental": True,
        "interval_note": ("lower/upper bounds are a heuristic ±1.28·std band, not a calibrated "
                          "statistical confidence interval"),
        "trend": trend,
        "slope_per_step": round(damped_slope, 4),
        "historical_total": historical_total,
        "projected_total": projected_total,
        "forecasts": forecasts,
    }


def predict_from_analyzer_output(
    analysis_result: dict[str, Any],
    series_key: str = "records",
    horizon_days: int = 7,
) -> dict[str, Any]:
    """Bridge helper when `analyzer.py` returns a dict containing time-series records."""
    if not isinstance(analysis_result, dict):
        raise TypeError("analysis_result must be a dictionary.")

    records = analysis_result.get(series_key)
    if records is None:
        return insufficient_data(f"analysis result has no '{series_key}' series")

    return predict_series(records=records, horizon_days=horizon_days)


if __name__ == "__main__":
    sample_forecast = predict_series(records=None, horizon_days=5, use_mock=True)
    print("Mock prediction status:", sample_forecast["status"], "| trend:", sample_forecast["trend"])
    for row in sample_forecast["forecasts"]:
        print(row)