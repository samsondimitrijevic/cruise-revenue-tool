"""Give simple price advice for each future voyage. All booking data is synthetic."""

import pandas as pd

from forecast import connect


TARGET = 0.90
STEP = 0.05
LOWEST = 0.85
HIGHEST = 1.30


def advise(low, high, price, start_price):
    # Choose raise, lower, or keep from the forecast range.
    if low > TARGET:
        advice = "raise"
        reason = "Even the low forecast is above the target"
        new_price = round(
            min(max(price * (1 + STEP), LOWEST * start_price), HIGHEST * start_price),
            2,
        )
        if new_price <= price:
            return "keep", price, "The price is already at its limit"
        return advice, new_price, reason

    if high < TARGET:
        advice = "lower"
        reason = "Even the high forecast is below the target"
        new_price = round(
            min(max(price * (1 - STEP), LOWEST * start_price), HIGHEST * start_price),
            2,
        )
        if new_price >= price:
            return "keep", price, "The price is already at its limit"
        return advice, new_price, reason

    return "keep", price, "The target is inside the forecast range"


def read_input(connection):
    # Read forecast shares with the latest and starting prices.
    query = """
        WITH ranked_prices AS (
            SELECT
                voyage_id,
                suite_type_id,
                price_per_night,
                price_date,
                row_number() OVER (
                    PARTITION BY voyage_id, suite_type_id
                    ORDER BY price_date DESC
                ) AS latest_rank,
                row_number() OVER (
                    PARTITION BY voyage_id, suite_type_id
                    ORDER BY price_date ASC
                ) AS first_rank
            FROM prices
        ),
        selected_prices AS (
            SELECT
                voyage_id,
                suite_type_id,
                max(price_per_night) FILTER (WHERE latest_rank = 1)::float AS price,
                max(price_per_night) FILTER (WHERE first_rank = 1)::float AS start_price
            FROM ranked_prices
            GROUP BY voyage_id, suite_type_id
        )
        SELECT
            f.voyage_id,
            f.suite_type_id,
            f.low::float AS low,
            f.middle::float AS middle,
            f.high::float AS high,
            p.price,
            p.start_price
        FROM forecasts AS f
        JOIN selected_prices AS p
          ON p.voyage_id = f.voyage_id
         AND p.suite_type_id = f.suite_type_id
        ORDER BY f.voyage_id, f.suite_type_id
    """
    with connection.cursor() as cursor:
        cursor.execute(query)
        columns = [column.name for column in cursor.description]
        rows = cursor.fetchall()

    table = pd.DataFrame(rows, columns=columns)
    number_columns = ["low", "middle", "high", "price", "start_price"]
    table[number_columns] = table[number_columns].astype(float)
    return table


def save_advice(connection, table):
    # Replace the stored price advice with the current results.
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS price_advice (
                voyage_id integer,
                suite_type_id integer,
                price numeric(10,2),
                new_price numeric(10,2),
                advice text,
                reason text,
                PRIMARY KEY (voyage_id, suite_type_id)
            )
            """
        )
        cursor.execute("TRUNCATE TABLE price_advice")
        rows = [
            (
                int(row["voyage_id"]),
                int(row["suite_type_id"]),
                float(row["price"]),
                float(row["new_price"]),
                str(row["advice"]),
                str(row["reason"]),
            )
            for _, row in table.iterrows()
        ]
        cursor.executemany(
            """
            INSERT INTO price_advice
                (voyage_id, suite_type_id, price, new_price, advice, reason)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            rows,
        )
    connection.commit()


def main():
    with connect() as connection:
        table = read_input(connection)
        advice_rows = [
            advise(row["low"], row["high"], row["price"], row["start_price"])
            for _, row in table.iterrows()
        ]
        table["advice"] = [row[0] for row in advice_rows]
        table["new_price"] = [row[1] for row in advice_rows]
        table["reason"] = [row[2] for row in advice_rows]
        save_advice(connection, table)

    print(f"Rows: {len(table)}")
    print(table["advice"].value_counts().to_string())


if __name__ == "__main__":
    main()
