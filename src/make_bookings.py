"""Create synthetic prices and bookings. No number here comes from a real cruise line."""

from pathlib import Path

import numpy as np
import pandas as pd


WEEKS = 52
OPENING_PRICE = {
    "Terrace Suite": 1000,
    "Grand Terrace Suite": 1300,
    "Penthouse": 1800,
    "Residence": 4000,
}
SEASON = {
    1: 0.85,
    2: 0.90,
    3: 0.95,
    4: 1.00,
    5: 1.10,
    6: 1.15,
    7: 1.25,
    8: 1.25,
    9: 1.15,
    10: 1.00,
    11: 0.85,
    12: 1.10,
}

TODAY = pd.Timestamp("2026-12-21")
MARKETS = {
    "United States": 0.35,
    "United Kingdom": 0.20,
    "Germany": 0.15,
    "Switzerland": 0.10,
    "Italy": 0.10,
    "France": 0.10,
}
CHANNELS = {
    "Travel agent": 0.65,
    "Direct": 0.25,
    "Online": 0.10,
}
GUESTS = {
    1: 0.10,
    2: 0.82,
    3: 0.08,
}
SENSITIVITY = -1.2


def opening_price(suite_name, month):
    """Return the opening price adjusted for the season."""
    return OPENING_PRICE[suite_name] * SEASON[month]


def weekly_share():
    """Return normalized booking shares for 52 weeks before departure."""
    weeks = np.arange(WEEKS, 0, -1)
    days = weeks * 7
    values = np.exp(-((days - 170) / 110) ** 2) + 0.25
    return values / values.sum()


def next_price(price, start_price, booked, expected):
    """Adjust a price based on booking pace, within opening-price bounds."""
    if booked - expected > 0.05:
        price *= 1.04
    elif booked - expected < -0.05:
        price *= 0.97

    return float(np.clip(price, 0.85 * start_price, 1.30 * start_price))


def simulate(voyage, suite, demand, market_share, rng):
    """Create price and booking rows for one voyage and suite."""
    departure_date = pd.Timestamp(voyage.departure_date)
    suite_name = suite.suite_name
    suites_available = int(suite.suites_available)
    start_price = opening_price(suite_name, departure_date.month)
    price = start_price
    sold = 0
    shares = weekly_share()
    cancellations = [0] * WEEKS
    price_rows = []
    booking_rows = []

    for week in range(WEEKS):
        day = departure_date - pd.Timedelta(days=7 * (52 - week))
        if day > TODAY:
            break

        sold -= cancellations[week]

        if week > 0 and week % 4 == 0:
            booked = sold / suites_available
            expected = 0.92 * float(shares[:week].sum())
            price = next_price(price, start_price, booked, expected)

        price_rows.append(
            {
                "voyage_id": voyage.voyage_id,
                "suite_type_id": suite.suite_type_id,
                "price_date": day,
                "price_per_night": round(price, 2),
            }
        )

        wanted = (
            suites_available
            * 1.08
            * shares[week]
            * demand
            * (price / start_price) ** SENSITIVITY
        )
        new_bookings = min(rng.poisson(wanted), suites_available - sold)
        sold += new_bookings

        for _ in range(new_bookings):
            booking_date = day + pd.Timedelta(days=int(rng.integers(0, 7)))
            if booking_date > TODAY:
                continue

            guests = int(rng.choice(list(GUESTS), p=list(GUESTS.values())))
            market = str(rng.choice(list(MARKETS), p=market_share))
            channel = str(rng.choice(list(CHANNELS), p=list(CHANNELS.values())))

            cancel_date = None
            cancel_chance = 0.14 if week < 38 else 0.05
            if week < 51 and rng.random() < cancel_chance:
                cancel_week = int(rng.integers(week + 1, 52))
                cancel_date = departure_date - pd.Timedelta(
                    days=7 * (52 - cancel_week)
                )
                cancellations[cancel_week] += 1
                if cancel_date > TODAY:
                    cancel_date = None

            booking_rows.append(
                {
                    "voyage_id": voyage.voyage_id,
                    "suite_type_id": suite.suite_type_id,
                    "booking_date": booking_date,
                    "guests": guests,
                    "price_per_night": round(price, 2),
                    "market": market,
                    "channel": channel,
                    "cancel_date": cancel_date,
                }
            )

    return price_rows, booking_rows


def main():
    """Generate the prices and bookings CSV files."""
    data_folder = Path(__file__).resolve().parent.parent / "data"
    voyages = pd.read_csv(data_folder / "voyages.csv", parse_dates=["departure_date"])
    suite_types = pd.read_csv(data_folder / "suite_types.csv")

    rng = np.random.default_rng(42)
    price_rows = []
    booking_rows = []

    market_names = list(MARKETS)
    market_base = np.array(list(MARKETS.values()))

    for voyage in voyages.itertuples():
        pull = market_base * rng.lognormal(0, 0.30, len(market_names))
        market_share = pull / pull.sum()
        voyage_demand = pull.sum() * rng.lognormal(0, 0.10)

        ship_suites = suite_types[suite_types["ship_id"] == voyage.ship_id]
        for suite in ship_suites.itertuples():
            demand = voyage_demand * rng.lognormal(0, 0.08)
            prices, bookings = simulate(
                voyage, suite, demand, market_share, rng
            )
            price_rows.extend(prices)
            booking_rows.extend(bookings)

    prices = pd.DataFrame(
        price_rows,
        columns=["voyage_id", "suite_type_id", "price_date", "price_per_night"],
    )
    bookings = pd.DataFrame(
        booking_rows,
        columns=[
            "voyage_id",
            "suite_type_id",
            "booking_date",
            "guests",
            "price_per_night",
            "market",
            "channel",
            "cancel_date",
        ],
    )

    bookings = bookings.sort_values(
        ["booking_date", "voyage_id"], kind="mergesort"
    ).reset_index(drop=True)
    bookings.insert(0, "booking_id", np.arange(1, len(bookings) + 1))

    prices.to_csv(data_folder / "prices.csv", index=False)
    bookings.to_csv(data_folder / "bookings.csv", index=False)

    cancelled_share = (
        bookings["cancel_date"].notna().mean() if len(bookings) else 0.0
    )

    past_voyages = voyages[voyages["departure_date"] <= TODAY]
    past_voyage_ids = set(past_voyages["voyage_id"])
    past_bookings = bookings[
        bookings["voyage_id"].isin(past_voyage_ids)
        & bookings["cancel_date"].isna()
    ]
    occupancy_denominator = len(past_voyages) * 461
    past_occupancy = (
        len(past_bookings) / occupancy_denominator
        if occupancy_denominator
        else 0.0
    )

    print(f"Number of prices: {len(prices)}")
    print(f"Number of bookings: {len(bookings)}")
    print(f"Share of bookings cancelled: {cancelled_share:.4f}")
    print(f"Past occupancy: {past_occupancy:.4f}")


if __name__ == "__main__":
    main()
