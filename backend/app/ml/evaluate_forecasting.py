"""
Evaluation script for PREVENTIQ AI Module 08 (Failure Forecasting & Uncertainty Engine).

Performs walk-forward / holdout backtesting on historical sensor time-series
to report empirical MAE, RMSE, and 95% prediction-interval coverage without
fabricating accuracy or failure probabilities.
"""

from typing import Any
import numpy as np


def backtest_trend_forecast(values: np.ndarray, horizon: int = 4) -> dict[str, Any]:
    """Evaluate damped linear trend + empirical residual interval on the tail holdout."""
    n = len(values)
    if n < horizon + 6:
        return {
            "evaluated": False,
            "reason": f"Insufficient history ({n} points) for holdout backtest of horizon={horizon}.",
        }

    train = values[: n - horizon]
    test = values[n - horizon :]

    x_train = np.arange(len(train), dtype=float)
    slope, intercept = np.polyfit(x_train, train, 1)
    fitted_train = slope * x_train + intercept
    residuals = train - fitted_train
    resid_std = float(np.std(residuals, ddof=1)) if len(residuals) > 2 else float(np.std(train))

    preds = []
    lowers = []
    uppers = []
    for h in range(1, horizon + 1):
        # Damped extrapolation prevents runaway linear overshoot
        damping = 0.85 ** (h - 1)
        x_future = (len(train) - 1) + h * damping
        pred = float(slope * x_future + intercept)
        half_width = 1.96 * max(resid_std, 1e-6) * np.sqrt(1.0 + h / max(len(train), 1))
        preds.append(pred)
        lowers.append(pred - half_width)
        uppers.append(pred + half_width)

    preds_arr = np.array(preds)
    mae = float(np.mean(np.abs(test - preds_arr)))
    rmse = float(np.sqrt(np.mean((test - preds_arr) ** 2)))
    in_interval = [bool(lowers[i] <= test[i] <= uppers[i]) for i in range(horizon)]
    coverage = float(np.mean(in_interval))

    return {
        "evaluated": True,
        "holdout_points": horizon,
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "interval_coverage_95": round(coverage, 4),
    }
