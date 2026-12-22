"""Test the forecast on voyages that already departed. All booking data is synthetic."""

import pandas as pd

from forecast import (
    add_pickup,
    connect,
    make_forecast,
    pickup_range,
    read_curve,
)


HORIZONS = [28, 91, 182, 273]
TEST_START = pd.Timestamp("2026-01-01")


def forecast_one_voyage(past, voyage, days):
    # Forecast a single voyage as of a historical date before departure.
    forecast_date = voyage["departure_date"].iloc[0] - pd.Timedelta(days=days)
    history = past.loc[past["departure_date"] <= forecast_date].copy()

    history_at_days = history.loc[history["days_before"] == days].copy()
    ranges = pickup_range(history_at_days)

    current = voyage.loc[voyage["days_before"] == days].copy()
    current = current.drop(columns=["pickup"], errors="ignore")
    forecast = make_forecast(current, ranges)

    median_finals = (
        history.loc[history["days_before"] == 0]
        .groupby(["region", "suite_name"])["final_share"]
        .median()
        .rename("simple")
        .reset_index()
    )
    forecast = forecast.merge(median_finals, on=["region", "suite_name"], how="left")
    return forecast


def main():
    with connect() as connection:
        curve = read_curve(connection)

    curve["departure_date"] = pd.to_datetime(curve["departure_date"])
    past = add_pickup(curve.loc[curve["is_future"] == False].copy())
    test = past.loc[past["departure_date"] >= TEST_START].copy()

    results = []
    for days in HORIZONS:
        for voyage_id in test["voyage_id"].drop_duplicates():
            voyage = test.loc[test["voyage_id"] == voyage_id].copy()
            forecast = forecast_one_voyage(past, voyage, days)
            forecast["days_before"] = days
            results.append(forecast)

    backtest = pd.concat(results, ignore_index=True)
    backtest["our_error"] = (backtest["middle"] - backtest["final_share"]).abs()
    backtest["simple_error"] = (backtest["simple"] - backtest["final_share"]).abs()
    backtest["in_range"] = (
        backtest["final_share"].between(backtest["low"], backtest["high"])
    )

    summary = (
        backtest.groupby("days_before")
        .agg(
            tests=("voyage_id", "size"),
            our_error=("our_error", "mean"),
            simple_error=("simple_error", "mean"),
            in_range=("in_range", "mean"),
        )
        .reindex(HORIZONS)
        .reset_index()
        .round(4)
    )
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
