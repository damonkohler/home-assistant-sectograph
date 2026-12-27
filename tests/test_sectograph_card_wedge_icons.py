"""Travel icons in their wedges (``custom:sectograph-card``).

The plan Sectograph Icons and Weather Graphs, criteria 3 to 5: a trip's icon
sits in its own wedge, a 12 px box centered on the middle angle of the wedge's
part of the dial day with its outer side 1 px inside the ring band, when the
box is at least 1 px from both sides of the wedge. Trips are placed by leave
time, then by place in ``transit_entities``; one whose box would overlap a
placed icon stays in the gutter, and only gutter icons are laid out and merged.

What is checked where:

* here, offline: each icon's angle, mode and read-out, the past trips'
  opacity, and that the icon is its path alone, with no background. Its
  contrast on every event color is in ``test_sectograph_card_colors.py``, its
  turn in ``test_sectograph_card_upright_icons.py`` and the marks beside it in
  ``test_sectograph_card_weather_marks.py``;
* by the browser fixture render (``tests/sectograph_fixture_render.mjs``, its
  ``in_wedge`` verdict): the box's size and distance from the center, what
  covers what, the contrast and the missing background as painted, and where
  the pointer is on the icon.
"""

from __future__ import annotations

import json

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_mdi as mdi
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_trips as trips
from tests import test_sectograph_card_sun as sun
from tests import test_sectograph_card_travel_icons as travel_icons


def _instant(text: str) -> str:
    """``HH:MM`` on the dial day; ``-1`` or ``+1`` after it is the day before
    or after."""
    return fx.at(int(text[:2]), int(text[3:5]), day=int(text[5:] or 0))


# The ring band ends 126 px from the center of a 380 px dial, so a box's inner
# corners lie 6 px either side of its middle and 126 - 1 - 12 = 113 px out. At
# half the wedge's width, h, they are 113 sin h - 6 cos h px from its sides:
# 1.16 px for 29 minutes (h = 3.625) and 0.91 px for 28. On a 280 px dial, 63
# sin h - 6 cos h: 1.03 px for 51 minutes and 0.89 px for 50. Two boxes overlap
# when their middles are less than twice atan(6 / 113), 24.3 minutes, apart; on
# a 280 px dial twice atan(6 / 63), 43.5 minutes.
@pytest.mark.parametrize(
    ("width", "row", "want"),
    [
        (380, "Al 08:00 08:29", {"Al": 494.5}),
        (380, "Al 08:00 08:28", {"Al": 480}),
        (280, "Al 08:00 08:51", {"Al": 505.5}),
        (280, "Al 08:00 08:50", {"Al": 480}),
        # Only the part on the dial day counts, 28 of 60 and of 868 minutes ...
        (380, "Al 23:32 00:32+1", {"Al": 1412}),
        (380, "Al 14:00-1 00:28", {"Al": 0}),
        # ... and its middle, not the window's.
        (380, "Al 23:20 01:00+1", {"Al": 1420}),
        (380, "Al 23:30-1 00:40", {"Al": 20}),
        # Leaving at 00:00 sharp.
        (380, "Al 00:00 00:40", {"Al": 20}),
        # The earlier leave time first, then the earlier place in the list.
        (380, "Bo 08:05 09:05, Al 08:00 09:00", {"Al": 510, "Bo": 485}),
        (380, "Al 08:00 09:10, Bo 08:00 09:00", {"Al": 515, "Bo": 480}),
        # Bo, whose box overlaps Al's, keeps no place from Cy, and merges
        # in the gutter with Di, who is too short for his wedge.
        (
            380,
            "Al 08:00 09:00, Bo 08:20 09:20, Cy 08:40 09:40, Di 08:22 08:42",
            {"Al": 510, "Bo Di": 500, "Cy": 550},
        ),
        # Nor does one that is too short.
        (380, "Al 08:00 08:28, Bo 08:02 08:40", {"Al": 480, "Bo": 501}),
        # 30 minutes apart.
        (380, "Al 08:00 09:00, Bo 08:30 09:30", {"Al": 510, "Bo": 540}),
        (280, "Al 08:00 09:00, Bo 08:30 09:30", {"Al": 510, "Bo": 510}),
        # 45 minutes apart.
        (280, "Al 08:00 09:00, Bo 08:45 09:45", {"Al": 510, "Bo": 555}),
        # A wedge of nearly six hours.
        (380, "Al 15:02 20:58", {"Al": 1080}),
    ],
)
def test_each_icon_sits_in_its_wedge_or_in_the_gutter(
    width: int, row: str, want: dict[str, float]
) -> None:
    """Criteria 3 to 5: where a card *width* px across shows the icons of the
    trips *row* (name, leave time, start), in minutes after midnight, by the
    people each names. A trip in its wedge has its icon at the middle of its
    part of the dial day, any other at its leave time, or at 00:00."""
    names, leaves, starts = zip(
        *(trip.split() for trip in row.split(", ")), strict=True
    )
    sensors = [
        fx.trip(n.lower(), _instant(leave), start=_instant(start), name=n)
        for n, leave, start in zip(names, leaves, starts, strict=True)
    ]
    now = fx.at(5)
    frame = sun.render_ok(
        rt.Scenario(
            sun.errand_day(now[:10]),
            (now,),
            states=tuple(sensors),
            config_json=json.dumps(
                {"transit_entities": trips.entries(sensors)}
            ),
            width=width,
        )
    )
    got = {
        " ".join(n for n in names if n in icon.tooltip): icon.angle * 4
        for icon in travel_icons.read_icons(frame)
    }
    assert got == pytest.approx(want, abs=0.1)


# What paints an HTML box, or adds to the fill of an SVG shape.
PAINTS_BESIDE = (
    "background",
    "border",
    "outline",
    "stroke",
    "box-shadow",
    "filter",
    "backdrop-filter",
)


def _beside_the_path(frame: rt.Frame, icon: rt.Element) -> list[str]:
    """What *icon* draws or declares beside the fill of its one ``<path>``,
    whatever the color."""
    drawn = [e.tag for e in icon.iter() if e.tag not in ("div", "svg", "title")]
    out = [] if drawn == ["path"] else [f"draws {drawn}"]
    for e in icon.iter():
        for pseudo in (None, "before", "after"):
            style = frame.cascade.computed(e, pseudo).resolved()
            out += [
                f"<{e.tag}> {prop}: {value}"
                for prop, value in style.items()
                if prop.startswith(PAINTS_BESIDE)
            ]
    return out


@pytest.mark.parametrize(
    ("clock", "minutes", "past"),
    [
        ("06:11", 401.5, True),
        ("09:41", 616, False),
        ("14:01", 872, False),
        ("23:21", 1420.5, False),
    ],
    ids=["past_walk", "in_transit_by_bus", "unknown_mode", "to_midnight_drive"],
)
def test_an_icon_in_its_wedge_shows_its_own_trip(
    clock: str, minutes: float, past: bool
) -> None:
    """Criterion 3: an icon in its wedge shows its trip's mode, its tooltip is
    its own trip's line alone (the 14:01 trip shares its window with the 14:06
    one), and it is at 35 % opacity once the trip's event has started, not
    while the trip is still in transit. Nothing but the icon itself paints: it
    has no background. The browser render expects the same place and time."""
    fixture = fx.TRAVEL_IN_WEDGE_OVER_EVENTS
    shown = fixture.shown_trips
    (trip,) = [t for t in shown if t.leave_clock == clock]
    frame = travel_icons.render_ok(fixture)
    icons = travel_icons.read_icons(frame)
    icon = travel_icons.icon_for(icons, trip)
    assert icon is not None, travel_icons.describe(icons)
    assert icon.angle * 4 == pytest.approx(minutes)
    payload = fixture.travel_payload()
    assert payload is not None
    expected = payload["trips"][shown.index(trip)]
    assert (expected["wedge"] * 4, expected["past"]) == (minutes, past)
    assert list(icon.names) == [trip.icon]
    assert icon.trips_shown(shown) == [clock]
    failures = trips.detail_failures(icon.tooltip, trip)
    assert failures + trips.blank_failures(icon.tooltip) == [], icon.tooltip
    painted = [
        frame.paint_group(e).opacity
        for e in icon.element.iter()
        if e.tag == "path"
        and mdi.same_path(e.attrs["d"], mdi.TRAVEL_ICON_PATHS[trip.icon])
    ]
    assert painted == [pytest.approx(0.35 if past else 1)]
    assert _beside_the_path(frame, icon.element) == []
