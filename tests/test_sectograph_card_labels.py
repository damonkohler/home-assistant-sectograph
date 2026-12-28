"""The names in the sectograph card's wedges, upright, slanted or curved.

The rules are criterion 16 of the plan "Sectograph Bold Look".
``sectograph_card_names`` judges what a wedge shows by geometry: the style, the
words, the room the lines keep, their direction and order, and whether a
larger, more upright or longer name surely fits. Offline the text widths are
estimates; the browser fixture render (``tests/sectograph_fixture_render.mjs``,
its ``labels`` verdict) runs the same judge on every fixture with the text as
laid out, and again with a font that loads late, first drawn in a scaled box, and
with text measured as Safari does.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_names as names
from tests import sectograph_card_runtime as rt
from tests import test_sectograph_card_look as look

at = fx.at


def _at(text: str) -> str:
    """``HH:MM`` on the dial day, or with ``+1`` on the next."""
    return at(int(text[:2]), int(text[3:5]), day=int(text[5:] or 0))


SHIFTS = [(f"Shift {k}", at(6), at(18, k)) for k in range(3)]

# How the whole name shows, its size and its lines, or "cut"; the name and its
# event; and what lies around it. Each row holds with half a px less room and
# with a little more. "Volleyball" is 10 characters, 66 px wide at 12 px.
NAMES = [
    ("upright 12/1", "Choir", "09:00 12:00", ""),
    ("upright 12/2", "Parent evening", "09:00 12:00", ""),
    ("upright 12/3", "Fixture Swimming Lesson", "09:00 12:00", ""),
    ("upright 11/1", "Volleyball", "09:45 12:15", ""),
    ("upright 10/1", "Volleyball", "09:50 12:10", ""),
    ("upright 9/1", "Volleyball", "10:00 12:00", ""),
    ("upright 8/1", "Volleyball", "10:07 11:53", ""),
    # Its wedge is too narrow for it upright.
    ("along 9/1", "Kammerkonzert", "08:00 09:30", ""),
    ("along 9/1", "Kammerkonzert", "14:30 16:00", ""),
    ("curve 9/2", "Garden party at the lake", "08:00 12:00", "two rings"),
    # A ring 17.5 px wide holds lines of 10.5 px, but not of 12.
    ("curve 9/1", "Lunch with Ada", "08:00 14:00", "four rings"),
    ("cut 8/1", "Kindergeburtstagsfeier", "09:00 11:00", ""),
    ("none", "Dentist", "09:00 09:20", ""),
    # More than half the dial, and past midnight, where an arrow is in the way.
    ("upright 12/1", "Conference with a long name", "05:00 21:00", ""),
    ("upright 10/2", "Night train", "22:15 06:00+1", ""),
    # Two bars, an icon or a mark take room from it.
    ("upright 9/1", "Tennis club", "05:00 06:20", "bars"),
    ("upright 9/2", "Garden work", "08:00 11:00", "trip"),
    ("curve 9/1", "Lunch date", "07:00 17:00", "+N"),
    # The outline and the bold text of an event in progress take room.
    ("upright 10/1", "Workshop", "09:00 11:00", "in progress"),
    ("upright 9/1", "Workshop", "09:00 13:00", "280 px"),
]


def _card(name: str, times: str, around: str) -> rt.Frame:
    start, end = map(_at, times.split())
    more = {
        "two rings": SHIFTS[:1],
        "trip": SHIFTS[:1],
        "four rings": SHIFTS,
        "+N": [*SHIFTS, ("Extra", at(11, 50), at(12, 10))],
        "bars": [("Call", start, start), ("Ring", end, end)],
    }
    return look.card(
        [(name, start, end), *more.get(around, [])],
        at(10) if around == "in progress" else at(4),
        [(start, end)] if around == "trip" else [],
        280 if around == "280 px" else 380,
    )


@pytest.mark.parametrize(
    ("want", "name", "times", "around"),
    NAMES,
    ids=[f"{n}-{a or t}-{w}" for w, n, t, a in NAMES],
)
def test_a_name_shows_as_its_wedge_has_room(
    want: str, name: str, times: str, around: str
) -> None:
    """Criterion 16: upright before slanted before curved, each as large and
    on as few lines as fit, then cut, then no name; the tooltip has all of
    it."""
    wedges = names.read(_card(name, times, around))
    (wedge,) = (w for w in wedges if w["title"] == name)
    (found,) = names.judge([wedge])
    assert found == {"shown": want, "failures": []}


# One fixture for each day of events and width. The browser judges them all.
DAYS = {(f.calendars, f.width): f for f in fx.ALL_FIXTURES}.values()


@pytest.mark.parametrize("fixture", DAYS, ids=lambda f: f.id)
def test_every_name_keeps_to_the_rules(fixture: fx.Fixture) -> None:
    """Criteria 14 and 16: on every day, no name breaks a rule and none could
    be larger, more upright or longer. A blank title has no name."""
    scenario = replace(fixture.scenario(), width=fixture.width)
    rendered = rt.render(scenario)
    assert rendered.errors() == [], rendered.errors()
    wedges = names.read(rendered.frames[0])
    found = names.judge(wedges)
    assert {
        wedge["title"]: verdict["failures"]
        for wedge, verdict in zip(wedges, found, strict=True)
        if verdict["failures"]
    } == {}


def test_a_name_keeps_its_place_while_nothing_around_it_changes() -> None:
    """Criterion 16: not as the time passes, nor for an event elsewhere on the
    dial."""
    events = [
        ("Garden party at the lake", at(8), at(12)),
        ("Volleyball", at(13), at(14, 10)),
        SHIFTS[0],
    ]
    later = ("Night train", at(21), at(23))
    first, *others = (
        {w["title"]: w["lines"] for w in names.read(frame)}
        for frame in (
            look.card(events, at(4)),
            look.card(events, at(5, 41)),
            look.card([*events, later], at(4)),
        )
    )
    assert all(first.values())
    for other in others:
        assert {title: other[title] for title in first} == first


def test_a_title_without_end_shows_like_a_long_one() -> None:
    """Criterion 16: a name is cut the same way however long the title is, in
    the time the runner gives a card."""
    long, endless = (
        names.read(_card("Fixture word " * count, "09:00 12:00", ""))[0]
        for count in (20, 20_000)
    )
    assert long["lines"] == endless["lines"] != []
