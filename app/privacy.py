"""Mask personal data in a report before it goes to the language model.

The original text stays in the database, because the property managers need it.
Pattern matching cannot find everything: emails and phone numbers are recognised well,
names only after a title or a typical introduction ("my name is ...").
"""

import re

EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")

# A run of digits with the usual separators. `_mask_phone` then checks the number of digits.
PHONE = re.compile(r"(?<![\w.])(?:\+|\(?0)?\d[\d\s()/.-]{5,}\d\b")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}[./-]\d{1,2}[./-]\d{2,4}")
MIN_PHONE_DIGITS = 7

_NAME = r"[A-ZÀ-Þ][\w'’-]+(?:\s+[A-ZÀ-Þ][\w'’-]+)?"
NAME_AFTER_TITLE = re.compile(rf"\b((?:Mr|Mrs|Ms|Miss|Dr)\b\.?)\s+{_NAME}")
# Only the introduction ignores case. The name itself must start with a capital letter.
NAME_AFTER_INTRODUCTION = re.compile(
    rf"\b((?i:my name is|ask for|contact|regards,?|speak to))\s+(?!The\b|My\b|Our\b){_NAME}"
)


def _mask_phone(match: re.Match) -> str:
    found = match.group()
    if DATE.fullmatch(found.strip()) or sum(c.isdigit() for c in found) < MIN_PHONE_DIGITS:
        return found
    return "[phone]"


def mask(text: str) -> str:
    """Replace emails, phone numbers and recognisable names with placeholders."""
    text = EMAIL.sub("[email]", text)
    text = PHONE.sub(_mask_phone, text)
    text = NAME_AFTER_TITLE.sub(r"\1 [name]", text)
    return NAME_AFTER_INTRODUCTION.sub(r"\1 [name]", text)
