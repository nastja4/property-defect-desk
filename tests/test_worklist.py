"""Filter, decisions, closing with a note."""

import pytest

from app import reports, worklist
from app.worklist import Filter, InvalidValue
from tests.conftest import suggestion


@pytest.fixture
def reports_in_list(small, add):
    """Five reports that cover every urgency level, saved in mixed order."""
    small()
    return {
        "routine": add("Loose handle", suggestion("windows and doors", "routine"), at="2026-11-01T08:00:00"),
        "unsorted": add("Hm", None, at="2026-11-02T08:00:00"),
        "urgent_2": add("No heating", suggestion("heating", "urgent"), at="2026-11-04T08:00:00"),
        "urgent_1": add("Cold", suggestion("heating", "urgent"), ("BIRCH", 300), 5, "2026-11-03T08:00:00"),
        "emergency": add("Smell of gas", None, at="2026-11-05T08:00:00"),
    }


def ids(conn, f=Filter()):
    return [r["id"] for r in worklist.list_reports(conn, f)]


def test_order(conn, reports_in_list):
    r = reports_in_list
    assert ids(conn) == [r["emergency"], r["unsorted"], r["urgent_1"], r["urgent_2"], r["routine"]]


def test_filters(conn, reports_in_list):
    r = reports_in_list
    assert ids(conn, Filter(property=("BIRCH", 300))) == [r["urgent_1"]]
    assert ids(conn, Filter(urgency="unsorted")) == [r["unsorted"]]
    assert ids(conn, Filter(("ALDER", 300), "urgent", "heating")) == [r["urgent_2"]]


def test_counts_ignore_only_the_urgency_filter(conn, reports_in_list):
    counts = worklist.count_by_urgency(conn, Filter(trade="heating", urgency="routine"))
    assert counts == {"all": 2, "emergency": 0, "urgent": 2, "routine": 0, "unsorted": 0}


def test_parse_filter():
    assert worklist.parse_filter("BIRCH/300", "", None, "all") == Filter(("BIRCH", 300), None, None, "all")


@pytest.mark.parametrize("values", [{"property": "BIRCH"}, {"property": "BIRCH/x"}, {"urgency": "high"},
                                    {"trade": "magic"}, {"status": "gone"}])
def test_parse_filter_rejects_unknown_values(values):
    with pytest.raises(InvalidValue):
        worklist.parse_filter(**values)


def test_filter_url():
    f = Filter(("BIRCH", 300), "urgent", None, "open")
    assert worklist.filter_url(f) == "/worklist?property=BIRCH%2F300&urgency=urgent"
    assert worklist.filter_url(f, urgency=None, property=None, status="all") == "/worklist?status=all"
    assert worklist.filter_url(Filter()) == "/worklist"


def test_accept_and_correct(conn, small, add):
    small()
    number = add("Drips", suggestion("plumbing", "routine"))
    assert reports.get(conn, number)["decision"] == "pending"
    worklist.accept(conn, number)
    assert reports.get(conn, number)["decision"] == "accepted"
    worklist.classify(conn, number, "heating", "urgent")
    row = reports.get(conn, number)
    assert (row["decision"], row["trade"], row["urgency"]) == ("corrected", "heating", "urgent")
    assert (row["ai_trade"], row["ai_urgency"]) == ("plumbing", "routine"), "the suggestion stays"
    assert row["trade_changed"] and row["urgency_changed"]


def test_accept_keeps_the_emergency_of_the_safety_rule(conn, small, add):
    small()
    number = add("Smell of gas", suggestion("other", "routine"))
    worklist.accept(conn, number)
    row = reports.get(conn, number)
    assert (row["urgency"], row["ai_urgency"], row["decision"]) == ("emergency", "routine", "accepted")


def test_report_without_suggestion_is_set_manually(conn, small, add):
    small()
    number = add("Hm", None)
    with pytest.raises(InvalidValue):
        worklist.accept(conn, number)
    worklist.classify(conn, number, "other", "routine")
    row = reports.get(conn, number)
    assert row["decision"] == "set manually" and not row["trade_changed"]


@pytest.mark.parametrize("trade, urgency", [("magic", "routine"), ("heating", ""), ("", "urgent")])
def test_classify_rejects_unknown_values(conn, small, add, trade, urgency):
    small()
    number = add()
    with pytest.raises(InvalidValue):
        worklist.classify(conn, number, trade, urgency)
    assert reports.get(conn, number)["decided_at"] is None


def test_close_with_note_and_reopen(conn, small, add):
    small()
    number = add("Drips", suggestion())
    before = dict(reports.get(conn, number))
    worklist.close(conn, number, "  Washer replaced. ")
    row = reports.get(conn, number)
    assert (row["status"], row["closing_note"]) == ("closed", "Washer replaced.") and row["closed_at"]
    assert ids(conn) == [] and ids(conn, Filter(status="closed")) == [number]
    worklist.reopen(conn, number)
    assert dict(reports.get(conn, number)) == before | {"closing_note": "Washer replaced."}


def test_note_is_optional_and_limited(conn, small, add):
    small()
    number = add()
    with pytest.raises(InvalidValue):
        worklist.close(conn, number, "x" * (worklist.MAX_NOTE + 1))
    assert reports.get(conn, number)["status"] == "open"
    worklist.close(conn, number, "   ")
    assert reports.get(conn, number)["closing_note"] is None


@pytest.mark.parametrize("action", [worklist.accept, worklist.close, worklist.reopen,
                                    lambda c, n: worklist.classify(c, n, "other", "routine")])
def test_unknown_report(conn, small, action):
    small()
    with pytest.raises(reports.NotFound):
        action(conn, 99)


def test_report_stays_visible_without_its_property(conn, small, add):
    small()
    number = add()
    conn.execute("DELETE FROM property")
    assert ids(conn) == [number]
