"""Forecast the final share of suites booked with the pickup method. All booking data is synthetic."""

import pandas as pd
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv


GROUP = ["region", "suite_name", "days_before"]


def add_pickup(curve):
    # Get the final booked share at zero days before departure.
    final_shares = (
        curve.loc[curve["days_before"] == 0, ["voyage_id", "suite_type_id", "booked_share"]]
        .rename(columns={"booked_share": "final_share"})
    )
    result = curve.merge(final_shares, on=["voyage_id", "suite_type_id"], how="left")
    result["pickup"] = result["final_share"] - result["booked_share"]
    return result


def pickup_range(past):
    # Summarize historical pickup by region, suite name, and days before.
    result = (
        past.groupby(GROUP)["pickup"]
        .quantile([0.10, 0.50, 0.90])
        .unstack()
        .reset_index()
    )
    result.columns = GROUP + ["low_pickup", "middle_pickup", "high_pickup"]
    return result


def make_forecast(current, ranges):
    # Merge forecast points with historical pickup ranges.
    result = current.merge(ranges, on=GROUP, how="left")
    result["low"] = (result["booked_share"] + result["low_pickup"]).clip(0, 1).round(4)
    result["middle"] = (result["booked_share"] + result["middle_pickup"]).clip(0, 1).round(4)
    result["high"] = (result["booked_share"] + result["high_pickup"]).clip(0, 1).round(4)
    return result


def connect():
    # Load database settings from the project-level .env file.
    project_folder = Path(__file__).resolve().parent.parent
    load_dotenv(project_folder / ".env")
    return psycopg.connect(
        host="localhost",
        port=5433,
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )


def read_curve(connection):
    # Read the curve and mark voyages relative to the latest booking date.
    query = """
        SELECT
            bc.voyage_id,
            bc.suite_type_id,
            bc.region,
            bc.suite_name,
            bc.departure_date,
            bc.days_before,
            bc.booked_share::float AS booked_share
        FROM booking_curve AS bc
    """
    with connection.cursor() as cursor:
        cursor.execute(query)
        columns = [column.name for column in cursor.description]
        rows = cursor.fetchall()

    curve = pd.DataFrame(rows, columns=columns)
    with connection.cursor() as cursor:
        cursor.execute("SELECT max(booking_date) FROM bookings")
        today = cursor.fetchone()[0]
    curve["is_future"] = curve["departure_date"] > today
    return curve


def save_forecast(connection, forecast):
    # Replace the forecast table contents with the latest forecast.
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS forecasts (
                voyage_id integer,
                suite_type_id integer,
                days_before integer,
                booked_share numeric(5,4),
                low numeric(5,4),
                middle numeric(5,4),
                high numeric(5,4),
                PRIMARY KEY (voyage_id, suite_type_id)
            )
            """
        )
        cursor.execute("TRUNCATE TABLE forecasts")
        rows = [
            (
                int(row["voyage_id"]),
                int(row["suite_type_id"]),
                int(row["days_before"]),
                float(row["booked_share"]),
                float(row["low"]),
                float(row["middle"]),
                float(row["high"]),
            )
            for _, row in forecast.iterrows()
        ]
        cursor.executemany(
            """
            INSERT INTO forecasts
                (voyage_id, suite_type_id, days_before, booked_share, low, middle, high)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            rows,
        )
    connection.commit()


def main():
    with connect() as connection:
        curve = read_curve(connection)
        past = curve.loc[curve["is_future"] == False].copy()
        future = curve.loc[curve["is_future"] == True].copy()

        past = add_pickup(past)
        ranges = pickup_range(past)
        latest = (
            future.sort_values("days_before")
            .groupby(["voyage_id", "suite_type_id"], as_index=False)
            .first()
        )
        forecast = make_forecast(latest, ranges)
        save_forecast(connection, forecast)

    means = forecast[["low", "middle", "high"]].mean().round(4)
    print(f"Forecasts: {len(forecast)}")
    print(f"Mean low: {means['low']:.4f}")
    print(f"Mean middle: {means['middle']:.4f}")
    print(f"Mean high: {means['high']:.4f}")


if __name__ == "__main__":
    main()
