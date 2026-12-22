-- Booking curve for every voyage, ship suite type, and weekly point.
CREATE OR REPLACE VIEW booking_curve AS
WITH today AS (
    SELECT max(booking_date) AS booking_date
    FROM bookings
)
SELECT
    v.voyage_id,
    v.region,
    v.departure_date,
    st.suite_type_id,
    st.suite_name,
    st.suites_available,
    points.days_before,
    count(b.booking_id) AS suites_booked,
    round(
        count(b.booking_id)::numeric / st.suites_available,
        4
    ) AS booked_share
FROM voyages AS v
JOIN suite_types AS st
  ON st.ship_id = v.ship_id
CROSS JOIN LATERAL generate_series(0, 357, 7) AS points(days_before)
-- Use the departure date and booking history cutoff for this point.
CROSS JOIN today AS t
LEFT JOIN bookings AS b
  ON b.voyage_id = v.voyage_id
 AND b.suite_type_id = st.suite_type_id
 AND b.booking_date <= v.departure_date - points.days_before
 AND (b.cancel_date IS NULL OR b.cancel_date > v.departure_date - points.days_before)
WHERE v.departure_date - points.days_before <= t.booking_date
GROUP BY
    v.voyage_id,
    v.region,
    v.departure_date,
    st.suite_type_id,
    st.suite_name,
    st.suites_available,
    points.days_before;
