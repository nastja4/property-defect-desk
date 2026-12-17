"""Generate the fictional property portfolio in data/portfolio/.

Everything is invented: owners, towns, unit numbers and rents. The random seed is fixed,
so every run writes exactly the same files.

    python -m scripts.generate_data

On top of the random base data, `add_edge_cases` plants the situations the business rules
in app/sql/views.sql have to handle.
"""

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path

from app.config import PROJECT_DIR

SEED = 20261130
REFERENCE_DATE = date(2026, 11, 30)
DEFAULT_OUTPUT = PROJECT_DIR / "data" / "portfolio"

# owner, number, name, city, managed since, apartments, commercial units, parking spaces
PROPERTIES = [
    ("ALDER", 100, "Millrace Yard", "Eastmere", date(2014, 4, 1), 14, 2, 6),
    ("ALDER", 200, "Cooper Lane Houses", "Eastmere", date(2017, 9, 1), 10, 0, 4),
    ("ALDER", 300, "The Ropeworks", "Port Wren", date(2019, 2, 1), 18, 3, 8),
    ("ALDER", 400, "Orchard Steps", "Fennick", date(2021, 6, 1), 9, 0, 3),
    # Same property number as The Ropeworks, but a different owner.
    ("BIRCH", 300, "Lantern Court", "Fennick", date(2012, 1, 1), 12, 1, 5),
    ("BIRCH", 350, "Tannery Row", "Port Wren", date(2016, 11, 1), 16, 2, 0),
    ("BIRCH", 420, "Signal House", "Hollin Bay", date(2020, 3, 1), 0, 8, 10),
    ("BIRCH", 500, "Kestrel Place", "Hollin Bay", date(2023, 8, 1), 11, 0, 5),
]

COLUMNS = {
    "property": ["owner_code", "property_no", "name", "city", "managed_since"],
    "unit": ["unit_id", "owner_code", "property_no", "unit_no", "unit_type",
             "floor_area_m2", "available_from"],
    "lease": ["lease_id", "unit_id", "starts_on", "ends_on", "state"],
    "rent_item": ["rent_item_id", "lease_id", "kind", "amount_eur", "valid_from", "valid_to", "state"],
}

OCCUPANCY = {"apartment": 0.92, "commercial": 0.8, "parking": 0.7}


class Portfolio:
    """Collects the rows of the four tables and hands out IDs."""

    def __init__(self, seed: int = SEED):
        self.random = random.Random(seed)
        self.property: list[dict] = []
        self.unit: list[dict] = []
        self.lease: list[dict] = []
        self.rent_item: list[dict] = []

    def add_unit(self, owner: str, number: int, unit_no: str, unit_type: str,
                 area: float | None, available_from: date) -> dict:
        row = {"unit_id": 1001 + len(self.unit), "owner_code": owner, "property_no": number,
               "unit_no": unit_no, "unit_type": unit_type, "floor_area_m2": area,
               "available_from": available_from}
        self.unit.append(row)
        return row

    def add_lease(self, unit: dict, starts_on: date, ends_on: date | None = None,
                  state: str = "active") -> dict:
        row = {"lease_id": 70001 + len(self.lease), "unit_id": unit["unit_id"],
               "starts_on": starts_on, "ends_on": ends_on, "state": state}
        self.lease.append(row)
        return row

    def add_rent(self, lease: dict, kind: str, amount: float, valid_from: date,
                 valid_to: date | None = None, state: str = "approved") -> dict:
        row = {"rent_item_id": 1 + len(self.rent_item), "lease_id": lease["lease_id"], "kind": kind,
               "amount_eur": amount, "valid_from": valid_from, "valid_to": valid_to, "state": state}
        self.rent_item.append(row)
        return row

    def random_month(self, first: date, last: date) -> date:
        """First day of a random month between two dates (both months included)."""
        months = (last.year - first.year) * 12 + last.month - first.month
        index = first.month - 1 + self.random.randint(0, max(months, 0))
        return date(first.year + index // 12, index % 12 + 1, 1)

    def let(self, unit: dict, starts_on: date) -> dict:
        """Open-ended lease with all rent items that belong to the unit type."""
        lease = self.add_lease(unit, starts_on)
        area = unit["floor_area_m2"]
        if unit["unit_type"] == "parking":
            self.add_rent(lease, "base_rent", float(self.random.randrange(45, 95, 5)), starts_on)
            return lease
        low, high = (9.2, 14.8) if unit["unit_type"] == "apartment" else (13.5, 21.0)
        self.add_rent(lease, "base_rent", round(area * self.random.uniform(low, high), 2), starts_on)
        self.add_rent(lease, "service_charge", round(area * self.random.uniform(1.9, 2.8), 2), starts_on)
        self.add_rent(lease, "heating", round(area * self.random.uniform(1.0, 1.7), 2), starts_on)
        return lease


def add_base_data(p: Portfolio) -> None:
    """Properties, units and ordinary leases."""
    for owner, number, name, city, since, apartments, commercial, parking in PROPERTIES:
        p.property.append({"owner_code": owner, "property_no": number, "name": name,
                           "city": city, "managed_since": since})
        for unit_type, prefix, count in (("apartment", "A", apartments),
                                         ("commercial", "C", commercial),
                                         ("parking", "P", parking)):
            for i in range(1, count + 1):
                area = None
                if unit_type == "apartment":
                    area = round(p.random.uniform(34, 112), 1)
                elif unit_type == "commercial":
                    area = round(p.random.uniform(48, 240), 1)
                unit = p.add_unit(owner, number, f"{prefix}{i:02d}", unit_type, area, since)
                if p.random.random() < OCCUPANCY[unit_type]:
                    p.let(unit, p.random_month(since, date(2026, 6, 1)))


def unit_of(p: Portfolio, owner: str, number: int, unit_no: str) -> dict:
    return next(u for u in p.unit if (u["owner_code"], u["property_no"], u["unit_no"])
                == (owner, number, unit_no))


def clear_leases(p: Portfolio, unit: dict) -> None:
    """Remove the random leases of a unit, so that an edge case can replace them."""
    ids = {l["lease_id"] for l in p.lease if l["unit_id"] == unit["unit_id"]}
    p.lease = [l for l in p.lease if l["lease_id"] not in ids]
    p.rent_item = [r for r in p.rent_item if r["lease_id"] not in ids]


def add_edge_cases(p: Portfolio) -> None:
    """Situations that look right at first glance but must not be counted naively."""
    # 1. Cancelled by mistake and entered again: only the second lease counts.
    unit = unit_of(p, "ALDER", 100, "A03")
    clear_leases(p, unit)
    wrong, right = (new_lease(p, unit, date(2025, 5, 1)) for _ in range(2))
    wrong["state"] = "cancelled"
    add_standard_rent(p, wrong, 910.00)
    add_standard_rent(p, right, 874.50)

    # 2. Lease signed, but it starts after the reference date: still vacant.
    unit = unit_of(p, "ALDER", 200, "A07")
    clear_leases(p, unit)
    add_standard_rent(p, new_lease(p, unit, date(2027, 1, 1)), 705.00)

    # 3. Lease has ended: vacant.
    unit = unit_of(p, "BIRCH", 350, "A11")
    clear_leases(p, unit)
    add_standard_rent(p, new_lease(p, unit, date(2021, 3, 1), date(2026, 10, 31)), 798.20)

    # 4. Lease ends exactly on the reference date: still let on that day.
    unit = unit_of(p, "BIRCH", 300, "A05")
    clear_leases(p, unit)
    add_standard_rent(p, new_lease(p, unit, date(2022, 8, 1), REFERENCE_DATE), 842.75)

    # 5. Draft lease: typed in, not confirmed, so the unit is vacant.
    unit = unit_of(p, "BIRCH", 420, "C06")
    clear_leases(p, unit)
    add_standard_rent(p, new_lease(p, unit, date(2026, 11, 1), state="draft"), 1990.00)

    # 6. Rent increases. Approved: the new amount replaces the old one.
    #    Draft: both rows are open on the reference date, only the approved one counts.
    for owner, number, unit_no, old, new, state in (
        ("ALDER", 300, "A02", 731.40, 768.00, "approved"),
        ("BIRCH", 500, "A04", 695.00, 729.50, "approved"),
        ("ALDER", 300, "A09", 812.00, 852.60, "draft"),
        ("BIRCH", 300, "A08", 654.30, 687.00, "draft"),
        ("BIRCH", 350, "C02", 2310.00, 2425.50, "draft"),
    ):
        unit = unit_of(p, owner, number, unit_no)
        clear_leases(p, unit)
        lease = new_lease(p, unit, date(2024, 2, 1))
        change = date(2026, 10, 1)
        end_of_old = change - timedelta(days=1) if state == "approved" else None
        p.add_rent(lease, "base_rent", old, date(2024, 2, 1), end_of_old)
        p.add_rent(lease, "base_rent", new, change, None, state)
        p.add_rent(lease, "service_charge", 160.00, date(2024, 2, 1))

    # 7. Units that are still being built: they do not exist on the reference date yet.
    for unit_no, area in (("A12", 58.4), ("A13", 71.9)):
        p.add_unit("BIRCH", 500, unit_no, "apartment", area, date(2027, 4, 1))


def new_lease(p: Portfolio, unit: dict, starts_on: date, ends_on: date | None = None,
              state: str = "active") -> dict:
    """Lease with an ID above every existing one (clear_leases leaves gaps)."""
    lease = p.add_lease(unit, starts_on, ends_on, state)
    lease["lease_id"] = max((l["lease_id"] for l in p.lease[:-1]), default=70000) + 1
    return lease


def add_standard_rent(p: Portfolio, lease: dict, base_rent: float) -> None:
    """Base rent plus a fixed service charge for the whole lease."""
    p.add_rent(lease, "base_rent", base_rent, lease["starts_on"], lease["ends_on"])
    p.add_rent(lease, "service_charge", 145.00, lease["starts_on"], lease["ends_on"])


def cell(value) -> str:
    """CSV cell: ISO date, two decimals for amounts, empty for no value."""
    if value is None:
        return ""
    return f"{value:.2f}" if isinstance(value, float) else str(value)


def build(seed: int = SEED) -> Portfolio:
    p = Portfolio(seed)
    add_base_data(p)
    add_edge_cases(p)
    for number, row in enumerate(p.rent_item, start=1):  # continuous IDs after the replacements
        row["rent_item_id"] = number
    return p


def write(p: Portfolio, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    for table, columns in COLUMNS.items():
        with open(output / f"{table}.csv", "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(columns)
            writer.writerows([cell(row[c]) for c in columns] for row in getattr(p, table))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate the fictional property portfolio.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    portfolio = build()
    write(portfolio, args.output)
    for table in COLUMNS:
        print(f"{table}.csv: {len(getattr(portfolio, table))} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
