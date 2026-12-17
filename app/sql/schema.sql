-- Portfolio tables, one per CSV file in DATA_DIR. The import replaces their content on every start.
-- They hold the data as delivered. Business rules are in views.sql.

CREATE TABLE IF NOT EXISTS property (
    owner_code    TEXT    NOT NULL,
    property_no   INTEGER NOT NULL,          -- unique only within one owner
    name          TEXT    NOT NULL,
    city          TEXT    NOT NULL,
    managed_since TEXT    NOT NULL,
    PRIMARY KEY (owner_code, property_no)
);

CREATE TABLE IF NOT EXISTS unit (
    unit_id        INTEGER PRIMARY KEY,
    owner_code     TEXT    NOT NULL,
    property_no    INTEGER NOT NULL,
    unit_no        TEXT    NOT NULL,         -- unique only within one property
    unit_type      TEXT    NOT NULL,         -- apartment, commercial, parking
    floor_area_m2  REAL,                     -- empty for parking spaces
    available_from TEXT    NOT NULL,
    UNIQUE (owner_code, property_no, unit_no)
);

CREATE TABLE IF NOT EXISTS lease (
    lease_id  INTEGER PRIMARY KEY,
    unit_id   INTEGER NOT NULL,
    starts_on TEXT    NOT NULL,
    ends_on   TEXT,                          -- empty = open-ended
    state     TEXT    NOT NULL               -- active, draft, cancelled
);

CREATE TABLE IF NOT EXISTS rent_item (
    rent_item_id INTEGER PRIMARY KEY,
    lease_id     INTEGER NOT NULL,
    kind         TEXT    NOT NULL,           -- base_rent, service_charge, heating
    amount_eur   REAL    NOT NULL,           -- per month
    valid_from   TEXT    NOT NULL,
    valid_to     TEXT,                       -- empty = open-ended
    state        TEXT    NOT NULL            -- approved, draft
);

-- SQLite views cannot take parameters, so the reference date lives in a one-row table.
CREATE TABLE IF NOT EXISTS setting (
    reference_date TEXT NOT NULL
);

-- The table `report` is not created here but by MIGRATIONS in db.py,
-- so that existing reports survive schema changes.
