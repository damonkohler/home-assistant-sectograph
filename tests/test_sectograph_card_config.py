"""The card's configuration: what it refuses, with a message that helps, and the
first configuration it offers when a person chooses it in the card picker."""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from tests import sectograph_card_page as page

CALENDAR = "calendar.fixture"
SENSOR = "sensor.fixture_commute"
MISSING = "missing"

NOT_CALENDARS = [
    MISSING,
    # What YAML gives for ``entities:`` with nothing behind it.
    None,
    [],
    CALENDAR,
    {"entity": CALENDAR},
    [CALENDAR, None],
    [CALENDAR, 5],
    [CALENDAR, ""],
    [CALENDAR, SENSOR],
    [{"entity": CALENDAR}],
]
NOT_TRIPS = [
    None,
    SENSOR,
    {"entity": SENSOR},
    [SENSOR, None],
    [SENSOR, 5],
    [SENSOR, "", SENSOR],
    [SENSOR, {}],
    [SENSOR, "Ada"],
    [SENSOR, {"name": "Ada"}],
    [SENSOR, {"entity": "", "name": "Ada"}],
    [SENSOR, {"entity": 5}],
    [SENSOR, {"entity": None}],
]


@pytest.mark.parametrize(
    ("option", "value"),
    [
        *(("entities", value) for value in NOT_CALENDARS),
        *(("transit_entities", value) for value in NOT_TRIPS),
    ],
    ids=lambda value: value if isinstance(value, str) else json.dumps(value),
)
def test_a_wrong_option_is_named_with_what_it_expects(
    option: str, value: Any
) -> None:
    """``entities`` must be a list of calendars with at least one, and
    ``transit_entities``, when it is given, a list whose entries are entity IDs
    or mappings with ``entity``. The error names the option, "list" and what
    the list holds. For an entry of ``transit_entities`` it says which one is
    wrong, counted from 1."""
    config = {"entities": [CALENDAR], option: value}
    if value == MISSING:
        del config[option]
    message = page.error_of(config)
    assert message is not None, "the card takes it"
    entry = "calendars?" if option == "entities" else "entity"
    words = [option, "list", entry, "entity ID"]
    if option == "transit_entities" and isinstance(value, list):
        wrong = next(n for n, e in enumerate(value, start=1) if e != SENSOR)
        words.append(f"entry {wrong}")
    for word in words:
        assert re.search(rf"(?<!\w){word}(?!\w)", message, re.I), message


LIGHT = "light.fixture"
CALENDARS = ["calendar.fixture_home", "calendar.fixture_work"]


@pytest.mark.parametrize(
    ("unused", "used", "calendars"),
    [
        ([LIGHT, CALENDARS[1]], [LIGHT, *CALENDARS], CALENDARS),
        ([LIGHT], [LIGHT, *CALENDARS], CALENDARS),
        ([LIGHT], [LIGHT], CALENDARS),
        ([LIGHT], [LIGHT], []),
    ],
    ids=["one_unused", "all_in_use", "in_neither_list", "no_calendar"],
)
def test_choosing_the_card_shows_calendars_of_the_installation(
    unused: list[str], used: list[str], calendars: list[str]
) -> None:
    """The card picker's first configuration holds each calendar once and
    works as it is. Without a calendar the list is empty, and the card then
    says what it needs."""
    _, picked = page.visit(
        page.load(), page.pick([LIGHT, *calendars], unused, used)
    )
    offered = picked["config"]
    assert offered == {"type": f"custom:{page.CARD_TAG}", "entities": calendars}
    assert (page.error_of(offered) is None) == bool(calendars)
