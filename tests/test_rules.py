"""Business rules in views.sql. These tests protect the figures and the rent amounts."""

import csv

import pytest

from app import db
from app.config import PROJECT_DIR
from tests.conftest import REFERENCE_DATE

DATA = PROJECT_DIR / "data" / "portfolio"


def summary(conn, owner="ALDER", number=300):
    row = conn.execute("SELECT units, let_units, vacant_units, base_rent_total FROM property_summary "
                       "WHERE owner_code = ? AND property_no = ?", (owner, number)).fetchone()
    return tuple(row)


def test_small_portfolio(small):
    """ALDER/300: A01 let for 500, A02 and P01 vacant, A03 does not exist yet."""
    assert summary(small()) == (3, 1, 2, 500.0)


def test_same_property_number_of_two_owners_is_not_mixed(small):
    assert summary(small(), "BIRCH") == (1, 1, 0, 800.5)


def test_property_without_units_is_listed_with_zeros(small):
    assert summary(small(), "BIRCH", 999) == (0, 0, 0, 0)


def test_unit_exists_from_its_first_day(small):
    conn = small(unit=[(6, "ALDER", 300, "A04", "apartment", "40.0", "2026-11-30")])
    existing = {r["unit_no"] for r in conn.execute("SELECT * FROM current_unit WHERE owner_code = 'ALDER'")}
    assert existing == {"A01", "A02", "P01", "A04"}


@pytest.mark.parametrize("starts_on, ends_on, state, is_let", [
    ("2022-01-01", "", "active", 1),
    ("2026-11-30", "", "active", 1),             # first day
    ("2022-01-01", "2026-11-30", "active", 1),   # last day
    ("2022-01-01", "2026-11-29", "active", 0),   # ended
    ("2026-12-01", "", "active", 0),             # not started
    ("2022-01-01", "", "draft", 0),
    ("2022-01-01", "", "cancelled", 0),
    ("2022-01-01", "", "something new", 0),      # unknown states never count
])
def test_when_a_unit_is_let(small, starts_on, ends_on, state, is_let):
    conn = small(lease=[(9, 2, starts_on, ends_on, state)])
    assert conn.execute("SELECT is_let FROM unit_overview WHERE unit_id = 2").fetchone()[0] == is_let


@pytest.mark.parametrize("kind, valid_from, valid_to, state, expected", [
    ("base_rent", "2026-11-30", "", "approved", 525.0),
    ("base_rent", "2026-10-01", "", "draft", 500.0),
    ("base_rent", "2026-12-01", "", "approved", 500.0),
    ("base_rent", "2022-01-01", "2026-11-29", "approved", 500.0),
    ("heating", "2022-01-01", "", "approved", 500.0),
])
def test_what_counts_as_base_rent(small, kind, valid_from, valid_to, state, expected):
    conn = small(rent_item=[(9, 1, kind, "25.00", valid_from, valid_to, state)])
    assert conn.execute("SELECT base_rent FROM current_base_rent WHERE unit_id = 1").fetchone()[0] == expected


def test_total_is_the_sum_of_all_properties(small):
    assert tuple(small().execute("SELECT * FROM portfolio_total").fetchone()) == (3, 4, 2, 2, 1300.5)


def test_figures_match_a_second_calculation(conn):
    """The whole portfolio, calculated again in plain Python from the CSV files."""
    db.import_portfolio(conn, DATA, REFERENCE_DATE)
    day = REFERENCE_DATE.isoformat()

    def rows(table):
        with open(DATA / f"{table}.csv", encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))

    def runs(start, end):
        return start <= day and (end == "" or end >= day)

    units = {u["unit_id"]: (u["owner_code"], int(u["property_no"]))
             for u in rows("unit") if u["available_from"] <= day}
    leases = {l["lease_id"]: l["unit_id"] for l in rows("lease")
              if l["state"] == "active" and runs(l["starts_on"], l["ends_on"])}
    assert len(set(leases.values())) == len(leases), "at most one current lease per unit"
    rent = {}
    for item in rows("rent_item"):
        if (item["lease_id"] in leases and item["kind"] == "base_rent" and item["state"] == "approved"
                and runs(item["valid_from"], item["valid_to"])):
            key = units[leases[item["lease_id"]]]
            rent[key] = rent.get(key, 0) + round(float(item["amount_eur"]) * 100)

    for p in rows("property"):
        key = (p["owner_code"], int(p["property_no"]))
        count = sum(k == key for k in units.values())
        let = sum(units[u] == key for u in leases.values())
        assert summary(conn, *key) == (count, let, count - let, rent.get(key, 0) / 100)
