"""Small app where a manager approves or rejects the price advice. All booking data is synthetic."""

import pandas as pd
import streamlit as st

from forecast import connect


def create_decisions(connection):
    # Store manager decisions for later review.
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS decisions (
                decision_id serial PRIMARY KEY,
                voyage_id integer,
                suite_type_id integer,
                price numeric(10,2),
                new_price numeric(10,2),
                advice text,
                decision text,
                comment text,
                decided_at timestamp DEFAULT now()
            )
            """
        )
    connection.commit()


def read_table(connection, query):
    # Run a query and return it with the cursor column names.
    with connection.cursor() as cursor:
        cursor.execute(query)
        columns = [column.name for column in cursor.description]
        rows = cursor.fetchall()
    return pd.DataFrame(rows, columns=columns)


def read_waiting(connection):
    # Read active advice that has not already been decided.
    query = """
        SELECT
            pa.voyage_id,
            pa.suite_type_id,
            v.region,
            v.departure_date,
            st.suite_name,
            (f.booked_share * 100)::integer AS booked_share,
            (f.low * 100)::integer AS low,
            (f.middle * 100)::integer AS middle,
            (f.high * 100)::integer AS high,
            pa.price::float AS price,
            pa.new_price::float AS new_price,
            pa.advice,
            pa.reason
        FROM price_advice AS pa
        JOIN forecasts AS f
          ON f.voyage_id = pa.voyage_id
         AND f.suite_type_id = pa.suite_type_id
        JOIN voyages AS v
          ON v.voyage_id = pa.voyage_id
        JOIN suite_types AS st
          ON st.suite_type_id = pa.suite_type_id
        WHERE pa.advice <> 'keep'
          AND NOT EXISTS (
              SELECT 1
              FROM decisions AS d
              WHERE d.voyage_id = pa.voyage_id
                AND d.suite_type_id = pa.suite_type_id
                AND d.price = pa.price
                AND d.new_price = pa.new_price
          )
        ORDER BY v.departure_date, pa.voyage_id, pa.suite_type_id
    """
    return read_table(connection, query)


def save_decision(connection, row, decision, comment):
    # Save one manager decision.
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO decisions
                (voyage_id, suite_type_id, price, new_price, advice, decision, comment)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                int(row["voyage_id"]),
                int(row["suite_type_id"]),
                float(row["price"]),
                float(row["new_price"]),
                str(row["advice"]),
                str(decision),
                str(comment),
            ),
        )
    connection.commit()


def read_markets(connection, voyage_id, suite_type_id):
    # Compare market bookings with matching past voyages at the same point.
    query = """
        WITH selected AS (
            SELECT
                f.voyage_id,
                f.suite_type_id,
                f.days_before,
                v.region,
                v.departure_date,
                st.suite_name
            FROM forecasts AS f
            JOIN voyages AS v ON v.voyage_id = f.voyage_id
            JOIN suite_types AS st ON st.suite_type_id = f.suite_type_id
            WHERE f.voyage_id = %s
              AND f.suite_type_id = %s
        ),
        today AS (
            SELECT max(booking_date) AS booking_date
            FROM bookings
        ),
        past_voyages AS (
            SELECT DISTINCT
                pv.voyage_id,
                pst.suite_type_id
            FROM selected AS s
            JOIN today AS t ON true
            JOIN voyages AS pv
              ON pv.region = s.region
             AND pv.departure_date <= t.booking_date
            JOIN suite_types AS pst
              ON pst.ship_id = pv.ship_id
             AND pst.suite_name = s.suite_name
        ),
        markets AS (
            SELECT DISTINCT market
            FROM bookings
        ),
        now_counts AS (
            SELECT
                m.market,
                count(b.booking_id) AS booked_now
            FROM markets AS m
            CROSS JOIN selected AS s
            LEFT JOIN bookings AS b
              ON b.voyage_id = s.voyage_id
             AND b.suite_type_id = s.suite_type_id
             AND b.market = m.market
             AND b.booking_date <= s.departure_date - s.days_before
             AND (b.cancel_date IS NULL OR b.cancel_date > s.departure_date - s.days_before)
            GROUP BY m.market
        ),
        usual_counts AS (
            SELECT
                m.market,
                coalesce(sum(b.count_for_voyage), 0)::numeric
                    / nullif(count(DISTINCT pv.voyage_id), 0) AS usual_raw
            FROM markets AS m
            CROSS JOIN past_voyages AS pv
            JOIN selected AS s ON true
            JOIN today AS t ON true
            LEFT JOIN LATERAL (
                SELECT count(*) AS count_for_voyage
                FROM bookings AS b
                JOIN voyages AS pv2 ON pv2.voyage_id = pv.voyage_id
                JOIN suite_types AS pst
                  ON pst.suite_type_id = pv.suite_type_id
                WHERE b.voyage_id = pv.voyage_id
                  AND b.suite_type_id = pv.suite_type_id
                  AND b.market = m.market
                  AND b.booking_date <= pv2.departure_date - s.days_before
                  AND (b.cancel_date IS NULL OR b.cancel_date > pv2.departure_date - s.days_before)
            ) AS b ON true
            GROUP BY m.market
        )
        SELECT
            nc.market,
            nc.booked_now::integer AS booked_now,
            round(coalesce(uc.usual_raw, 0))::integer AS usual,
            nc.booked_now::integer - round(coalesce(uc.usual_raw, 0))::integer AS difference
        FROM now_counts AS nc
        LEFT JOIN usual_counts AS uc ON uc.market = nc.market
        ORDER BY difference ASC, nc.market ASC
    """
    with connection.cursor() as cursor:
        cursor.execute(query, (voyage_id, suite_type_id))
        columns = [column.name for column in cursor.description]
        rows = cursor.fetchall()
    return pd.DataFrame(rows, columns=columns)


def main():
    st.set_page_config(page_title="Cruise Revenue Copilot", layout="wide")
    st.title("Cruise Revenue Copilot")
    st.caption("All booking data is synthetic. The tool gives advice. A manager decides.")

    with connect() as connection:
        create_decisions(connection)
        waiting = read_waiting(connection)

        st.subheader(f"Advice waiting for a decision: {len(waiting)}")
        if waiting.empty:
            st.success("Nothing is waiting.")
        else:
            display_waiting = waiting.drop(columns=["suite_type_id"])
            st.dataframe(display_waiting, hide_index=True, height=300)

            labels = [
                f"Voyage {int(row['voyage_id'])}, {row['suite_name']}: {row['advice']}"
                for _, row in waiting.iterrows()
            ]
            choice = st.selectbox("Choose advice", labels)
            selected = waiting.iloc[labels.index(choice)]

            sold_today = int(selected["booked_share"])
            low = int(selected["low"])
            middle = int(selected["middle"])
            high = int(selected["high"])
            price = float(selected["price"])
            new_price = float(selected["new_price"])
            change = new_price - price

            metric1, metric2, metric3 = st.columns(3)
            metric1.metric("Sold today", f"{sold_today}%")
            metric2.metric("Forecast", f"{middle}% ({low}% to {high}%)")
            metric3.metric(
                "New price per night",
                f"EUR {new_price:.2f}",
                f"{change:+.2f} EUR",
            )
            st.write(selected["reason"])
            st.write("Bookings by country, compared with similar past voyages")
            markets = read_markets(
                connection,
                int(selected["voyage_id"]),
                int(selected["suite_type_id"]),
            )
            st.dataframe(markets, hide_index=True)

            with st.form("decision_form", clear_on_submit=True):
                comment = st.text_input("Comment")
                approve = st.form_submit_button("Approve")
                reject = st.form_submit_button("Reject")
                if approve or reject:
                    decision = "approved" if approve else "rejected"
                    save_decision(connection, selected, decision, comment)
                    st.rerun()

        st.subheader("Decisions")
        decisions = read_table(
            connection,
            """
            SELECT
                decision_id,
                voyage_id,
                suite_type_id,
                price,
                new_price,
                advice,
                decision,
                comment,
                decided_at
            FROM decisions
            ORDER BY decided_at DESC, decision_id DESC
            """,
        )
        st.table(decisions)


if __name__ == "__main__":
    main()
