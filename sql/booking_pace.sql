-- Compare future booking pace with historical booking curves.
CREATE OR REPLACE VIEW booking_pace AS
WITH today AS (
    SELECT max(booking_date) AS booking_date
    FROM bookings
),
usual AS (
    SELECT
        bc.region,
        bc.suite_name,
        bc.days_before,
        round(
            percentile_cont(0.5) WITHIN GROUP (ORDER BY bc.booked_share)::numeric,
            4
        ) AS usual_share
    FROM booking_curve AS bc
    CROSS JOIN today AS t
    WHERE bc.departure_date <= t.booking_date
    GROUP BY bc.region, bc.suite_name, bc.days_before
),
latest AS (
    SELECT
        bc.voyage_id,
        bc.suite_type_id,
        min(bc.days_before) AS days_before
    FROM booking_curve AS bc
    CROSS JOIN today AS t
    WHERE bc.departure_date > t.booking_date
    GROUP BY bc.voyage_id, bc.suite_type_id
),
paced AS (
    SELECT
        bc.voyage_id,
        bc.region,
        bc.departure_date,
        bc.suite_type_id,
        bc.suite_name,
        bc.days_before,
        bc.booked_share,
        u.usual_share,
        round(bc.booked_share - u.usual_share, 4) AS gap
    FROM latest AS l
    JOIN booking_curve AS bc
      ON bc.voyage_id = l.voyage_id
     AND bc.suite_type_id = l.suite_type_id
     AND bc.days_before = l.days_before
    JOIN usual AS u
      ON u.region = bc.region
     AND u.suite_name = bc.suite_name
     AND u.days_before = bc.days_before
)
SELECT
    voyage_id,
    region,
    departure_date,
    suite_type_id,
    suite_name,
    days_before,
    booked_share,
    usual_share,
    gap,
    CASE
        WHEN gap > 0.05 THEN 'ahead'
        WHEN gap < -0.05 THEN 'behind'
        ELSE 'on pace'
    END AS status
FROM paced;
