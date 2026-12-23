"""Compare revenue with and without the price advice. This is a simulation: all data and demand are synthetic."""

import numpy as np
import pandas as pd

from forecast import add_pickup, connect, pickup_range, read_curve
from make_bookings import SENSITIVITY, WEEKS, next_price, opening_price, weekly_share
from price_rules import advise


TEST_START = pd.Timestamp("2026-01-01")
REPEATS = 20
SHARES = weekly_share()


def choose_price(method, price, start_price, booked, week, ranges):
    """Choose the next price for a selling method."""
    if method == "fixed price":
        return price
    if method == "simple rule":
        return next_price(
            price,
            start_price,
            booked,
            0.92 * float(SHARES[:week].sum()),
        )

    low_pickup, high_pickup = ranges[7 * (WEEKS - week)]
    low = np.clip(booked + low_pickup, 0, 1)
    high = np.clip(booked + high_pickup, 0, 1)
    return advise(low, high, price, start_price)[1]


def sell_voyage(method, suites, start_price, demand, sensitivity, ranges, rng):
    """Sell one voyage and return revenue and final occupancy."""
    price = start_price
    sold = 0
    revenue = 0.0
    cancelled = np.zeros(52, dtype=int)

    for week in range(52):
        sold -= cancelled[week]

        if week > 0 and week % 4 == 0:
            booked = sold / suites
            price = choose_price(
                method,
                price,
                start_price,
                booked,
                week,
                ranges,
            )

        wanted = (
            suites
            * 1.08
            * SHARES[week]
            * demand
            * (price / start_price) ** sensitivity
        )
        new = min(rng.poisson(wanted), suites - sold)
        sold += new

        lost = 0
        if week < 51:
            cancel_chance = 0.14 if week < 38 else 0.05
            lost = rng.binomial(new, cancel_chance)
            for cancel_week in rng.integers(week + 1, WEEKS, lost):
                cancelled[cancel_week] += 1

        revenue += (new - lost) * price

    return revenue, sold


def run_test(voyages, ranges, sensitivity):
    """Run all price methods across the supplied voyages."""
    rng = np.random.default_rng(42)
    rows = []
    methods = ["fixed price", "simple rule", "our advice"]

    for _ in range(REPEATS):
        for voyage in voyages.itertuples():
            demand = rng.lognormal(0, 0.20)
            seed = int(rng.integers(1_000_000_000))
            start = opening_price(
                voyage.suite_name,
                pd.Timestamp(voyage.departure_date).month,
            )

            for method in methods:
                revenue, sold = sell_voyage(
                    method,
                    int(voyage.suites_available),
                    start,
                    demand,
                    sensitivity,
                    ranges[(voyage.region, voyage.suite_name)],
                    np.random.default_rng(seed),
                )
                rows.append(
                    {
                        "method": method,
                        "revenue": revenue * voyage.nights,
                        "sold": sold,
                        "suites": int(voyage.suites_available),
                    }
                )

    return pd.DataFrame(rows)


def read_voyages(connection):
    """Read voyage and suite combinations up to the latest booking date."""
    query = """
        WITH latest_booking AS (
            SELECT max(booking_date) AS latest FROM bookings
        )
        SELECT
            v.region,
            v.departure_date,
            v.nights,
            s.suite_name,
            s.suites_available
        FROM voyages AS v
        JOIN suite_types AS s ON s.ship_id = v.ship_id
        CROSS JOIN latest_booking AS b
        WHERE v.departure_date >= %s
          AND v.departure_date <= b.latest
        ORDER BY v.voyage_id, s.suite_type_id
    """
    with connection.cursor() as cursor:
        cursor.execute(query, (TEST_START,))
        columns = [column.name for column in cursor.description]
        rows = cursor.fetchall()

    return pd.DataFrame(
        rows,
        columns=["region", "departure_date", "nights", "suite_name", "suites_available"],
    )


def main():
    """Run the price value test and print the summary tables."""
    with connect() as connection:
        curve = read_curve(connection)
        voyages = read_voyages(connection)

    curve["departure_date"] = pd.to_datetime(curve["departure_date"])
    past = curve.loc[curve["departure_date"] < TEST_START].copy()
    past = add_pickup(past)
    range_table = pickup_range(past)

    ranges = {}
    for row in range_table.itertuples():
        key = (row.region, row.suite_name)
        ranges.setdefault(key, {})[int(row.days_before)] = (
            row.low_pickup,
            row.high_pickup,
        )

    print(f"Voyage rows: {len(voyages)}")

    for sensitivity in [-0.6, SENSITIVITY, -1.8]:
        results = run_test(voyages, ranges, sensitivity)
        totals = (
            results.groupby("method", as_index=False)[["revenue", "sold", "suites"]]
            .sum()
        )
        fixed_revenue = float(
            totals.loc[totals["method"] == "fixed price", "revenue"].iloc[0]
        )
        table = pd.DataFrame(
            {
                "method": totals["method"],
                "revenue_million": totals["revenue"] / REPEATS / 1_000_000,
                "occupancy": totals["sold"] / totals["suites"],
                "vs_fixed_percent": (
                    totals["revenue"] - fixed_revenue
                ) / fixed_revenue * 100,
            }
        )
        table["revenue_million"] = table["revenue_million"].round(1)
        table["occupancy"] = table["occupancy"].round(3)
        table["vs_fixed_percent"] = table["vs_fixed_percent"].round(1)

        print(f"Sensitivity: {sensitivity}")
        print(table.to_string(index=False))


if __name__ == "__main__":
    main()
