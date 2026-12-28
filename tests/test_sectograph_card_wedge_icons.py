"""Travel icons in their wedges (``custom:sectograph-card``).

Criterion 11 of the plan "Sectograph Bold Look": a trip's icon sits in its own
wedge, 10 px across and level, on the middle angle of the wedge's part of the
dial day, its middle 10 px inside the ring band, when a 10 px circle there keeps
2 px from both sides of the wedge. Trips are placed by leave time, then by place
in ``transit_entities``; one whose box would overlap a placed icon stays in the
gutter, and only gutter icons are laid out and merged.

What is checked where:

* here, offline: each icon's angle, turn, mode and read-out, the past trips'
  opacity, and that the icon is its path alone, with no background. Its
  contrast on every event color is in ``test_sectograph_card_colors.py`` and
  the marks beside it in ``test_sectograph_card_weather_marks.py``;
* by the browser fixture render (``tests/sectograph_fixture_render.mjs``, its
  ``in_wedge`` verdict): the box's size and distance from the center, what
  covers what, the contrast and the missing background as painted, and where
  the pointer is on the icon.
"""

from __future__ import annotations

import json

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_mdi as mdi
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_trips as trips
from tests import test_sectograph_card_sun as sun
from tests import test_sectograph_card_travel_icons as travel_icons


def _instant(text: str) -> str:
    """``HH:MM`` on the dial day; ``-1`` or ``+1`` after it is the day before
    or after."""
    return fx.at(int(text[:2]), int(text[3:5]), day=int(text[5:] or 0))


# The ring band ends 126 px from the center of a 380 px dial, so an icon's
# middle is 116 px out, and 116 sin h px from the wedge's sides at half its
# width, h: 7.07 px for 28 minutes and 6.82 px for 27. On a 280 px dial, 66 px
# out, 7.04 px for 49 minutes and 6.90 px for 48. Level boxes side by side at
# 12:00 are clear of each other from 20 minutes on, or 35 on a 280 px dial; at
# 03:00, where they lie corner to corner, from 28.
@pytest.mark.parametrize(
    ("width", "row", "want"),
    [
        (380, "Al 08:00 08:28", {"Al": 494}),
        (380, "Al 08:00 08:27", {"Al": 480}),
        (380, "Al 02:46 03:14", {"Al": 180}),
        (380, "Al 02:46 03:13", {"Al": 166}),
        (380, "Al 17:46 18:14", {"Al": 1080}),
        (380, "Al 17:46 18:13", {"Al": 1066}),
        (280, "Al 11:35 12:24", {"Al": 719.5}),
        (280, "Al 11:35 12:23", {"Al": 695}),
        # Only the part on the dial day counts, 27 of 60 and of 867 minutes ...
        (380, "Al 23:33 00:33+1", {"Al": 1413}),
        (380, "Al 14:00-1 00:27", {"Al": 0}),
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
        (380, "Al 08:00 08:27, Bo 08:02 08:40", {"Al": 480, "Bo": 501}),
        # Overlapping trips, 22 and 18 minutes apart, then 30 and 26.
        (380, "Al 11:19 12:19, Bo 11:41 12:41", {"Al": 709, "Bo": 731}),
        (380, "Al 11:21 12:21, Bo 11:39 12:39", {"Al": 711, "Bo": 699}),
        (380, "Al 02:15 03:15, Bo 02:45 03:45", {"Al": 165, "Bo": 195}),
        (380, "Al 02:17 03:17, Bo 02:43 03:43", {"Al": 167, "Bo": 163}),
        # 38 and 32 minutes apart.
        (280, "Al 11:11 12:11, Bo 11:49 12:49", {"Al": 701, "Bo": 739}),
        (280, "Al 11:14 12:14, Bo 11:46 12:46", {"Al": 704, "Bo": 706}),
        # A wedge of nearly six hours.
        (380, "Al 15:02 20:58", {"Al": 1080}),
    ],
)
def test_each_icon_sits_in_its_wedge_or_in_the_gutter(
    width: int, row: str, want: dict[str, float]
) -> None:
    """Criterion 11: where a card *width* px across shows the icons of the
    trips *row* (name, leave time, start), in minutes after midnight, by the
    people each names. A trip in its wedge has its icon, level, at the middle
    of its part of the dial day, any other at its leave time, or at 00:00."""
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
    icons = travel_icons.read_icons(frame)
    got = {
        " ".join(n for n in names if n in icon.tooltip): icon.angle * 4
        for icon in icons
    }
    assert got == pytest.approx(want, abs=0.1)
    turns = [
        geo.angle_gap(sun.css_rotation(frame, path) or 0, 0)
        for icon in icons
        if "in-wedge" in icon.element.classes
        for path in icon.element.iter()
        if path.tag == "path"
    ]
    assert turns == pytest.approx([0] * len(turns), abs=0.1), (
        "an icon is not level"
    )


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
    """An icon in its wedge shows its trip's mode, its tooltip is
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
