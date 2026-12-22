-- All booking and price data is synthetic.

CREATE TABLE IF NOT EXISTS ships (
    ship_id integer PRIMARY KEY,
    ship_name text NOT NULL,
    total_suites integer NOT NULL,
    source_url text NOT NULL,
    CHECK (total_suites > 0)
);

CREATE TABLE IF NOT EXISTS suite_types (
    suite_type_id integer PRIMARY KEY,
    ship_id integer NOT NULL REFERENCES ships(ship_id),
    suite_name text NOT NULL,
    suites_available integer NOT NULL,
    CHECK (suites_available > 0)
);

CREATE TABLE IF NOT EXISTS voyages (
    voyage_id integer PRIMARY KEY,
    ship_id integer NOT NULL REFERENCES ships(ship_id),
    region text NOT NULL,
    departure_port text NOT NULL,
    arrival_port text NOT NULL,
    departure_date date NOT NULL,
    nights integer NOT NULL,
    CHECK (nights > 0)
);

CREATE TABLE IF NOT EXISTS prices (
    voyage_id integer NOT NULL REFERENCES voyages(voyage_id),
    suite_type_id integer NOT NULL REFERENCES suite_types(suite_type_id),
    price_date date NOT NULL,
    price_per_night numeric(10,2) NOT NULL,
    PRIMARY KEY (voyage_id, suite_type_id, price_date),
    CHECK (price_per_night > 0)
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id integer PRIMARY KEY,
    voyage_id integer NOT NULL REFERENCES voyages(voyage_id),
    suite_type_id integer NOT NULL REFERENCES suite_types(suite_type_id),
    booking_date date NOT NULL,
    guests integer NOT NULL,
    price_per_night numeric(10,2) NOT NULL,
    market text NOT NULL,
    channel text NOT NULL,
    cancel_date date,
    CHECK (guests > 0),
    CHECK (price_per_night > 0),
    CHECK (cancel_date IS NULL OR cancel_date >= booking_date)
);


-- Find the bookings of one voyage and suite type quickly.
CREATE INDEX IF NOT EXISTS bookings_voyage ON bookings (voyage_id, suite_type_id);