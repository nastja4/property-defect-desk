"""Masking before the model call."""

import pytest

from app.privacy import mask


@pytest.mark.parametrize("text, expected", [
    ("Write to jo.lind@example.org please", "Write to [email] please"),
    ("Call 030 23125 014", "Call [phone]"),
    ("Call +49 (0)30 23125-014 today", "Call [phone] today"),
    ("Mrs. Lind lives here", "Mrs. [name] lives here"),
    ("Ask for Jo Lind", "Ask for [name]"),
    ("my name is Müller-Öz", "my name is [name]"),
])
def test_personal_data_is_masked(text, expected):
    assert mask(text) == expected


@pytest.mark.parametrize("text", [
    "Broken since 2026-11-28 in unit A02", "Broken since 28.11.2026", "Property 300, unit C02, 3rd floor",
    "The rent is 1,250.00", "This is Urgent", "Please contact the office",
])
def test_ordinary_text_stays(text):
    assert mask(text) == text


def test_known_limit_a_name_without_introduction_is_not_found():
    """Documents the limit, so that nobody relies on complete anonymisation."""
    assert "Petra" in mask("Petra from next door saw it too.")
