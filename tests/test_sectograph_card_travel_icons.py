"""Travel icons of the sectograph card (``custom:sectograph-card``).

Each travel wedge gets a travel icon on the rim at its *anchor* (its leave
time, or 00:00 when the leave time is before the dial day) showing the sensor's
``travel_mode``; icons that overlap merge into one, and an icon that would
overlap a sun icon moves away from it along the rim; hovering over an icon or
an uncovered part of a travel wedge shows each trip's real leave time,
``travel_duration``, mode and person; and a sensor that adds no wedge adds no
icon.

What is checked where:

* here, offline, through the card's own module
  (``tests/sectograph_card_runtime.py``): which icons render, the icon
  each shows, each icon's angle (the DOM's rotation, as for the sun
  markers), the merges and moves whose outcome holds for any icon from 12
  to 16 px across on a 380 px dial, the tooltips, and the sensors that add
  nothing;
* by the browser fixture render (``tests/sectograph_fixture_render.mjs``)
  on ``sectograph_card_fixtures.TRAVEL_FIXTURES``: the 12 px minimum, the
  painted position, the rim band, the exact merge groups and moves
  (simulated with the icon boxes as the page lays them out), the 1 px
  gap, no cover, the 3:1 rim contrast, hover and press.

The interface the card must expose is in ``tests/sectograph_card_trips.py``
(a ``.travel-icon`` per icon, the icon name as an attribute value beside
the ``@mdi/js`` path it draws, the details in a tooltip). Angles are
degrees clockwise from 00:00 at the top; 5 minutes is 1.25 degrees.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_mdi as mdi
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_travel as travel
from tests import sectograph_card_trips as trips
from tests import test_sectograph_card_sun as sun
from tests import test_sectograph_card_travel as transit_tests

TOLERANCE_DEG = trips.ANCHOR_TOLERANCE_DEG
# How far a moved icon must at least have gone from where it started, past
# the reading noise of its angle (a 12 px icon beside a 14 px sun icon on a
# 380 px dial moves about 1.3 degrees, from the anchor ten minutes off).
MOVED_DEG = 0.5
# A move off a sun icon from a tie, or from within a minute of it, clears both
# boxes: at least half of each icon across (6 + 7 px) at the rim's 181 px
# radius.
CLEAR_DEG = 4.0


# ---------------------------------------------------------------------------
# Reading the card
# ---------------------------------------------------------------------------


def render_ok(fixture: fx.Fixture) -> rt.Frame:
    return sun.render_ok(fixture.scenario())


def drawn_icon_names(el: rt.Element) -> list[str]:
    """The travel icon names *el* carries as an attribute value on an
    element (itself included) that also draws that icon's ``@mdi/js``
    path."""
    out = []
    for name, path in mdi.TRAVEL_ICON_PATHS.items():
        carriers = [
            node
            for node in el.iter()
            if any(v.strip() == name for v in node.attrs.values())
        ]
        drawn = any(
            p.tag == "path" and mdi.same_path(p.attrs.get("d", ""), path)
            for node in carriers
            for p in node.iter()
        )
        if drawn:
            out.append(name)
    return out


def signed_gap(a: float, b: float) -> float:
    """*a* minus *b* on the dial, in (-180, 180]."""
    d = (a - b) % 360
    return d - 360 if d > 180 else d


@dataclass(frozen=True)
class Icon:
    element: rt.Element
    names: tuple[str, ...]
    angle: float
    tooltip: str

    def trips_shown(self, all_trips: Sequence[trips.Trip]) -> list[str]:
        named = trips.trips_named(self.tooltip, all_trips)
        return [t.leave_clock for t in named]


def read_icons(frame: rt.Frame) -> list[Icon]:
    """The travel icons, each checked to be no ``.event`` and no
    ``.sun-marker``."""
    out = []
    for el in trips.travel_icons(frame):
        assert "event" not in el.classes, "a .travel-icon is an .event"
        assert rt.SUN_MARKER_CLASS not in el.classes, (
            "a .travel-icon is a .sun-marker"
        )
        out.append(
            Icon(
                el,
                tuple(drawn_icon_names(el)),
                sun.marker_angle(frame, el),
                "\n".join(trips.tooltip_texts(el)),
            )
        )
    return out


def icon_for(icons: Sequence[Icon], trip: trips.Trip) -> Icon | None:
    """The icon whose tooltip names *trip*'s leave time (one at most)."""
    hits = [i for i in icons if trip.leave_clock in trips.clocks_in(i.tooltip)]
    return hits[0] if len(hits) == 1 else None


def describe(icons: Sequence[Icon]) -> str:
    if not icons:
        return "no travel icons"
    return "; ".join(
        f"{list(i.names)} at {i.angle:.2f} deg, tooltip {i.tooltip!r}"
        for i in icons
    )


def placement_failures(fixture: fx.Fixture) -> list[str]:
    """On a card whose trips are far apart and clear of the sun icons: one icon per trip, naming that trip, at its anchor."""
    frame = render_ok(fixture)
    icons = read_icons(frame)
    shown = fixture.shown_trips
    out = []
    if len(icons) != len(shown):
        out.append(
            f"{len(icons)} travel icons for {len(shown)} trips "
            f"({describe(icons)})"
        )
    for t in shown:
        icon = icon_for(icons, t)
        if icon is None:
            out.append(f"no one icon names the trip leaving {t.leave_clock}")
            continue
        if geo.angle_gap(icon.angle, t.anchor) > TOLERANCE_DEG:
            out.append(
                f"the {t.leave_clock} icon is at {icon.angle:.2f} deg, want "
                f"{t.anchor:.2f} within {TOLERANCE_DEG}"
            )
    return out


# Trips far apart (90 minutes or more) and at least 45 minutes from either
# sun icon, so no icon merges or moves.
SEPARATE = [
    fx.TRAVEL_MODES,
    fx.TRAVEL_DETAILS,
    fx.TRAVEL_EXCLUDED,
    fx.TRAVEL_MIDNIGHT,
    fx.TRAVEL_FROM_PREVIOUS_DAY,
    fx.RIM_DAY,
    fx.TRANSIT_OVERLAP,
]


# ---------------------------------------------------------------------------
# One icon per trip, at its anchor, showing its mode
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fixture", SEPARATE, ids=lambda f: f.id)
def test_each_trip_shows_one_travel_icon_at_its_anchor(
    fixture: fx.Fixture,
) -> None:
    """Every travel wedge that renders gets one travel icon, naming its trip,
    within 5 minutes of its leave time, or at 00:00 when the leave time is
    before the dial day; past and upcoming trips alike, a window crossing
    midnight included."""
    assert fixture.shown_trips, "the fixture shows no trip"
    assert placement_failures(fixture) == []


def test_a_leave_time_before_the_dial_day_puts_the_icon_at_midnight() -> None:
    """A window from 23:30 the day before puts its icon at 00:00, not at
    23:30."""
    frame = render_ok(fx.TRAVEL_FROM_PREVIOUS_DAY)
    icons = read_icons(frame)
    assert len(icons) == 1, describe(icons)
    assert geo.angle_gap(icons[0].angle, 0.0) <= TOLERANCE_DEG, describe(icons)


def _mode_id(trip: trips.Trip) -> str:
    if not isinstance(trip.mode, str):
        return "missing"
    return trip.mode or "empty"


_MODE_TRIPS = fx.TRAVEL_MODES.shown_trips


@pytest.mark.parametrize(
    "trip", _MODE_TRIPS, ids=[_mode_id(t) for t in _MODE_TRIPS]
)
def test_a_single_trip_icon_shows_its_travel_mode(trip: trips.Trip) -> None:
    """A single-trip icon shows drive as a car (``mdi:car``), transit as public
    transport (``mdi:bus``), walk as a walker (``mdi:walk``) and bicycle as a
    bike (``mdi:bicycle``); ``unknown``, any other mode (``scooter``,
    ``driving``), an empty mode and a missing one show the generic travel icon
    (``mdi:map-marker-path``). The icon carries the name and draws the
    ``@mdi/js`` path."""
    icons = read_icons(render_ok(fx.TRAVEL_MODES))
    icon = icon_for(icons, trip)
    assert icon is not None, (
        f"no one icon names the trip leaving {trip.leave_clock} "
        f"({describe(icons)})"
    )
    assert list(icon.names) == [trip.icon]


# ---------------------------------------------------------------------------
# Merging, and moving off a sun icon
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fixture", "icon"),
    [
        (fx.TRAVEL_FOUR, mdi.GENERIC_TRAVEL),
        (fx.TRAVEL_SHARED_MODE, mdi.BUS),
        (fx.TRAVEL_DAY_BEFORE_GROUP, mdi.WALK),
    ],
    ids=["four_mixed_modes", "shared_transit", "earliest_day_before"],
)
def test_near_equal_leave_times_show_one_merged_icon(
    fixture: fx.Fixture, icon: str
) -> None:
    """Trips leaving within four minutes of each other (their icons' boxes must
    overlap) show as one icon at the anchor of the earliest trip, standing for
    all of them: the generic icon when the modes differ, the shared mode's icon
    when they share one. A group whose earliest trip leaves the day before sits
    at 00:00."""
    shown = fixture.shown_trips
    earliest = min(shown, key=lambda t: t.leave)
    icons = read_icons(render_ok(fixture))
    assert len(icons) == 1, f"{len(icons)} icons: {describe(icons)}"
    (merged,) = icons
    assert sorted(merged.trips_shown(shown)) == sorted(
        t.leave_clock for t in shown
    ), describe(icons)
    assert list(merged.names) == [icon]
    assert geo.angle_gap(merged.angle, earliest.anchor) <= TOLERANCE_DEG, (
        f"merged icon at {merged.angle:.2f} deg, want the earliest anchor "
        f"{earliest.anchor:.2f}"
    )


def test_a_chain_of_three_icons_merges_into_one() -> None:
    """Three trips twelve minutes apart overlap their neighbours but not each
    other end to end; through the chain they form one merge group, shown as one
    generic icon (drive, walk, drive) at the first trip's anchor."""
    shown = fx.TRAVEL_CHAIN.shown_trips
    icons = read_icons(render_ok(fx.TRAVEL_CHAIN))
    assert len(icons) == 1, f"{len(icons)} icons: {describe(icons)}"
    (merged,) = icons
    assert sorted(merged.trips_shown(shown)) == ["10:00", "10:12", "10:24"]
    assert list(merged.names) == [mdi.GENERIC_TRAVEL]
    assert geo.angle_gap(merged.angle, shown[0].anchor) <= TOLERANCE_DEG


def _sun_angle(fixture: fx.Fixture, kind: str) -> float:
    assert fixture.sun is not None
    return sun.clock_angle(fixture.sun[0 if kind == "rise" else 1])


@pytest.mark.parametrize(
    ("fixture", "kind", "side"),
    [
        (fx.TRAVEL_BESIDE_SUNRISE, "rise", "later"),
        (fx.TRAVEL_LATE_SUNSET, "set", "later"),
        (fx.TRAVEL_TEN_FROM_SUNRISE, "rise", "earlier"),
    ],
    ids=["a_minute_after_sunrise", "tie_at_sunset_2114", "ten_before_sunrise"],
)
def test_a_travel_icon_moves_off_a_sun_icon_away_from_it(
    fixture: fx.Fixture, kind: str, side: str
) -> None:
    """A travel icon that would overlap a sun icon moves along the rim away
    from it, to the later side on a tie (a leave time exactly at the 21:14
    sunset), and the sun icons keep their places. A minute after sunrise, or at
    a tie, the icon clears the sun icon's box; ten minutes before sunrise it
    moves on from its anchor, earlier."""
    frame = render_ok(fixture)
    assert fixture.sun is not None
    assert sun.angle_failures(frame, *fixture.sun) == []
    icons = read_icons(frame)
    assert len(icons) == 1, describe(icons)
    (icon,) = icons
    (t,) = fixture.shown_trips
    from_sun = signed_gap(icon.angle, _sun_angle(fixture, kind))
    from_anchor = signed_gap(icon.angle, t.anchor)
    if side == "later":
        assert from_sun >= CLEAR_DEG, (
            f"icon {from_sun:.2f} deg from the sun icon, want at least "
            f"{CLEAR_DEG} later"
        )
    else:
        assert from_anchor <= -MOVED_DEG, (
            f"icon {from_anchor:.2f} deg from its anchor, want earlier by "
            f"at least {MOVED_DEG}"
        )


def test_two_trips_either_side_of_a_sun_icon_move_apart() -> None:
    """Trips twelve minutes before and after sunrise each overlap the sun icon
    and not each other, so each moves away on its own side and they stay two
    icons."""
    frame = render_ok(fx.TRAVEL_EITHER_SIDE)
    icons = read_icons(frame)
    nia, otto = fx.TRAVEL_EITHER_SIDE.shown_trips
    assert len(icons) == 2, describe(icons)
    before, after = icon_for(icons, nia), icon_for(icons, otto)
    assert before is not None and after is not None, describe(icons)
    assert signed_gap(before.angle, nia.anchor) <= -MOVED_DEG, describe(icons)
    assert signed_gap(after.angle, otto.anchor) >= MOVED_DEG, describe(icons)


def test_trips_either_side_that_overlap_merge_before_moving() -> None:
    """Merge groups form at the anchors before any move: trips three minutes
    before and after sunrise overlap each other there, so they merge at the
    earlier anchor (07:28, before sunrise) and the one merged icon moves
    earlier, off the sun icon."""
    fixture = fx.TRAVEL_EITHER_SIDE_CLOSE
    frame = render_ok(fixture)
    icons = read_icons(frame)
    assert len(icons) == 1, describe(icons)
    (icon,) = icons
    assert sorted(icon.trips_shown(fixture.shown_trips)) == ["07:28", "07:34"]
    assert signed_gap(icon.angle, _sun_angle(fixture, "rise")) <= -CLEAR_DEG


def test_a_moved_icon_merges_with_the_icon_it_lands_on() -> None:
    """Moving and merging repeat: the 07:32 icon moves later off the sunrise
    icon onto the 07:58 icon, the two merge (both walk, so a walker), and the
    merged icon, anchored at 07:32, moves later again and clears the sun
    icon."""
    fixture = fx.TRAVEL_MOVED_ONTO_ANOTHER
    frame = render_ok(fixture)
    icons = read_icons(frame)
    assert len(icons) == 1, describe(icons)
    (icon,) = icons
    assert sorted(icon.trips_shown(fixture.shown_trips)) == ["07:32", "07:58"]
    assert list(icon.names) == [mdi.WALK]
    assert signed_gap(icon.angle, _sun_angle(fixture, "rise")) >= CLEAR_DEG


# ---------------------------------------------------------------------------
# What hovering shows
# ---------------------------------------------------------------------------

_DETAIL_TRIPS = [
    *((fx.TRAVEL_MODES, t) for t in fx.TRAVEL_MODES.shown_trips),
    *((fx.TRAVEL_DETAILS, t) for t in fx.TRAVEL_DETAILS.shown_trips),
]


@pytest.mark.parametrize(
    ("fixture", "trip"),
    _DETAIL_TRIPS,
    ids=[f"{f.id}:{t.leave_clock}" for f, t in _DETAIL_TRIPS],
)
def test_a_travel_icon_tooltip_shows_its_trip(
    fixture: fx.Fixture, trip: trips.Trip
) -> None:
    """Hovering over a travel icon shows its trip's real leave time, its
    ``travel_duration``, its mode and its person (the ``name`` its entry in
    ``transit_entities`` gives). A missing or empty duration, an ``unknown``,
    empty or missing mode, and a missing or blank name are left out, never
    shown as a blank or a placeholder."""
    icons = read_icons(render_ok(fixture))
    icon = icon_for(icons, trip)
    assert icon is not None, (
        f"no one icon names the trip leaving {trip.leave_clock} "
        f"({describe(icons)})"
    )
    failures = trips.detail_failures(icon.tooltip, trip)
    failures += trips.blank_failures(icon.tooltip)
    assert failures == [], icon.tooltip


@pytest.mark.parametrize(
    "fixture",
    [
        fx.TRAVEL_FOUR,
        fx.TRAVEL_SHARED_MODE,
        fx.TRAVEL_DAY_BEFORE_GROUP,
        fx.TRAVEL_CHAIN,
    ],
    ids=lambda f: f.id,
)
def test_a_merged_icon_tooltip_shows_every_trip(fixture: fx.Fixture) -> None:
    """A merged icon's tooltip shows the details of every trip it stands for,
    each trip's real leave time included (23:50 for the trip from the day
    before, though the icon sits at 00:00)."""
    icons = read_icons(render_ok(fixture))
    assert len(icons) == 1, describe(icons)
    tooltip = icons[0].tooltip
    failures = [
        f"{t.leave_clock}: {f}"
        for t in fixture.shown_trips
        for f in trips.detail_failures(tooltip, t)
    ]
    failures += trips.blank_failures(tooltip)
    assert failures == [], tooltip


def _inside(angle: float, arc: tuple[float, float], margin: float) -> bool:
    a0, a1 = arc
    return any(a0 + margin <= a <= a1 - margin for a in (angle, angle + 360))


def transit_tooltip_failures(fixture: fx.Fixture) -> list[str]:
    """On travel wedges: at every angle a trip's window covers (clear of its
    ends by the 5-minute tolerance), the topmost travel wedge there (the last
    in document order) has a tooltip, on it or an element around it, showing
    every trip whose window covers that angle."""
    frame = render_ok(fixture)
    wedges = [
        (w.element, geo.dial_arcs(w.element)) for w in frame.transit_wedges
    ]
    windows: list[tuple[trips.Trip, tuple[float, float]]] = []
    for t in fixture.shown_trips:
        arc = travel.window_arc(
            t.leave.isoformat(), t.start.isoformat(), fx.DAY
        )
        assert arc is not None
        windows.append((t, arc))
    if len(wedges) != len(windows):
        return [f"{len(wedges)} travel wedges for {len(windows)} trips"]
    out: list[str] = []
    for t, arc in windows:
        steps = int((arc[1] - arc[0]) / 0.25)
        for k in range(steps + 1):
            angle = (arc[0] + 0.25 * k) % 360
            if not _inside(angle, arc, TOLERANCE_DEG):
                continue
            under = [u for u, a in windows if _inside(angle, a, TOLERANCE_DEG)]
            tops = [
                el
                for el, arcs in wedges
                if any(_inside(angle, a, 0.0) for a in arcs)
            ]
            if not tops:
                out.append(f"{t.leave_clock}: no travel wedge at {angle:.2f}")
                continue
            tip = trips.tooltip_within(tops[-1], geo.owning_svg(tops[-1]))
            for u in under:
                out += [
                    f"{u.leave_clock}: {f} in {tip!r}"
                    for f in trips.detail_failures(tip, u)
                ]
            out += [f"{f} in {tip!r}" for f in trips.blank_failures(tip)]
    return sorted(set(out))[:20]


@pytest.mark.parametrize(
    "fixture",
    [fx.TRAVEL_DETAILS, fx.TRAVEL_FOUR, fx.TRAVEL_MIDNIGHT, fx.RIM_DAY],
    ids=lambda f: f.id,
)
def test_a_travel_wedge_tooltip_shows_every_trip_under_it(
    fixture: fx.Fixture,
) -> None:
    """Hovering over a travel wedge (where no event wedge covers it) shows the
    details of every trip whose wedge is under the pointer: its own trip alone,
    and all four where four windows overlap; a window crossing midnight
    and a bare sensor with no mode, duration or person (the rim fixtures'
    ``transit_state``) included."""
    assert transit_tooltip_failures(fixture) == []


# ---------------------------------------------------------------------------
# Whose trip it is: only the ``name`` an entry gives
# ---------------------------------------------------------------------------

COMMUTE = "sensor.fixture_commute"


def _commute_tooltips(
    entry: trips.Entry, friendly_name: object = trips.OMIT
) -> list[str]:
    """What the one icon and the one wedge of a card show on hovering when
    *entry* is its whole ``transit_entities``."""
    state = trips.trip_state(
        COMMUTE, fx.at(7, 45), fx.at(8, 10), friendly_name=friendly_name
    )
    frame = sun.render_ok(
        rt.Scenario(
            transit_tests.EVENTS,
            (fx.at(5),),
            states=(state,),
            config_json=json.dumps({"transit_entities": [entry]}),
        )
    )
    icons = read_icons(frame)
    wedges = [w.element for w in frame.transit_wedges]
    assert len(icons) == len(wedges) == 1, (
        f"{len(icons)} travel icons and {len(wedges)} travel wedges for the "
        f"entry {entry!r}"
    )
    return [
        icons[0].tooltip,
        trips.tooltip_within(wedges[0], geo.owning_svg(wedges[0])),
    ]


@pytest.mark.parametrize(
    ("entry", "ending"),
    [
        (COMMUTE, ""),
        ({"entity": COMMUTE}, ""),
        ({"entity": COMMUTE, "name": "  "}, ""),
        ({"entity": COMMUTE, "name": None}, ""),
        ({"entity": COMMUTE, "name": "Anna Lena"}, " · Anna Lena"),
        # YAML reads a name of digits as a number.
        ({"entity": COMMUTE, "name": 7}, " · 7"),
    ],
    ids=[
        "entity_id",
        "no_name",
        "blank_name",
        "null_name",
        "name",
        "name_of_digits",
    ],
)
def test_a_trips_details_end_with_the_name_its_entry_gives(
    entry: trips.Entry, ending: str
) -> None:
    """A trip's details end with the ``name`` of its entry. An entry that is
    only an entity ID, or whose name is missing or blank, names nobody: nothing
    is taken from the sensor's friendly name."""
    nameless = _commute_tooltips(COMMUTE)
    friendly_name = f"Trip of {trips.NOT_A_PERSON} to work"
    shown = _commute_tooltips(entry, friendly_name)
    assert shown == [
        text.replace("drive", f"drive{ending}") for text in nameless
    ]
    assert all(text.endswith(f"drive{ending}") for text in shown), shown


# ---------------------------------------------------------------------------
# Excluded sensors add no icon
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "row", transit_tests.EXCLUDED, ids=[r.id for r in transit_tests.EXCLUDED]
)
def test_an_excluded_sensor_adds_no_travel_icon(
    row: transit_tests.Excluded,
) -> None:
    """Beside a valid companion sensor, whose icon shows the card does draw
    travel icons, a sensor that adds no wedge (missing, unavailable, unknown,
    no valid ``event_start_time``, leaving at or after it, or a window missing
    the dial day) adds no travel icon."""
    companion = transit_tests._companion()
    without = transit_tests.render_ok(
        transit_tests.card_scenario({transit_tests.COMPANION: companion})
    )
    with_it = transit_tests.render_ok(
        transit_tests.card_scenario(
            {
                transit_tests.COMPANION: companion,
                transit_tests.SUBJECT: row.state,
            }
        )
    )
    assert len(trips.travel_icons(without)) == 1, "the companion shows no icon"
    assert len(trips.travel_icons(with_it)) == 1


def test_the_excluded_fixture_shows_only_its_valid_trip() -> None:
    """On the browser render's fixture: of four sensors, three excluded (an
    empty ``event_start_time``, a leave time after the start, ``unavailable``),
    only the valid one adds an icon, and no icon names an excluded sensor's
    leave time."""
    icons = read_icons(render_ok(fx.TRAVEL_EXCLUDED))
    assert len(icons) == 1, describe(icons)
    shown = trips.clocks_in(icons[0].tooltip)
    assert "10:30" in shown, describe(icons)
    assert not shown & {"11:11", "13:13"}, describe(icons)


# ---------------------------------------------------------------------------
# The fixtures and instruments
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fixture", fx.TRAVEL_FIXTURES, ids=lambda f: f.id)
def test_each_travel_fixture_names_its_trips_unambiguously(
    fixture: fx.Fixture,
) -> None:
    """Within a travel fixture every trip leaves at its own minute, no window
    start or event time repeats a leave time (so a tooltip's times name its
    trips), and no entity id holds a person's name."""
    shown = fixture.shown_trips
    assert shown
    leaves = [t.leave_clock for t in shown]
    assert len(leaves) == len(set(leaves))
    others = {trips.clock(t.start) for t in shown}
    for cal in fixture.calendars:
        for e in cal.events:
            others |= {e.start[11:16], e.end[11:16]}
    assert not others & set(leaves)
    for t in shown:
        if t.person is not None:
            assert t.person.lower().split()[0] not in t.entity_id


def test_the_travel_fixtures_cover_every_travel_case() -> None:
    """The browser render's travel cases are all there, each by its
    wording, with every ``travel_mode`` and an unknown one."""
    abouts = {f.about for f in fx.TRAVEL_FIXTURES}
    assert {
        "each `travel_mode`",
        "a missing duration",
        "a leave time beside sunrise",
        "a leave time 10 minutes from sunrise",
        "a sunset near 21:14 with a leave time at sunset",
        "two trips on either side of one sun icon",
        "a moved icon that lands on another travel icon",
        "a chain of three icons",
        "a merge group whose earliest trip starts the day before",
        "four sensors with near-equal leave times",
        "a sensor that adds no wedge",
        "a window crossing midnight",
        "a 280 px dial",
    } <= abouts
    modes = {t.mode for t in fx.TRAVEL_MODES.shown_trips}
    assert {"drive", "transit", "walk", "bicycle", "unknown"} <= modes
    assert any(f.width == 280 for f in fx.TRAVEL_FIXTURES)


@pytest.mark.parametrize(
    ("text", "ok"),
    [
        ("Leave 07:45 · 20 min · drive · Ada", True),
        ("Leave 07:45 · drive", True),
        ("Ada: leave 7:45, 20 min by car", True),
        ("Leave 07:45 ·  · drive", False),
        ("Leave 07:45 · 20 min · ", False),
        ("Leave 07:45, , drive", False),
        ("Leave 07:45 · undefined · drive", False),
        ("Leave 07:45 · 20 min · unknown", False),
        ("Leave 07:45 (20 min) · Person:", False),
        ("Leave 07:45 () drive", False),
        ("Leave 07:45 · null", False),
    ],
)
def test_instrument_finds_blanks_left_for_missing_values(
    text: str, ok: bool
) -> None:
    assert (trips.blank_failures(text) == []) is ok


def _trip(
    mode: object = "drive",
    duration: object = "20 min",
    person: str | None = None,
) -> trips.Trip:
    state = trips.trip_state(
        "sensor.fixture_trip_t_leave_time",
        fx.at(7, 45),
        fx.at(8, 10),
        mode=mode,
        duration=duration,
    )
    t = trips.trip_of(state, fx.DAY, person)
    assert t is not None
    return t


@pytest.mark.parametrize(
    ("text", "trip", "ok"),
    [
        ("Leave 07:45 · 20 min · drive · Ada", _trip(), True),
        ("Leave 07:45 · 20 min · drive · Ada", _trip(person="Ada"), True),
        ("Leave 7:45 · 20 min by car · Ada", _trip(person="Ada"), True),
        ("Leave 06:45 · 20 min · drive · Ada", _trip(person="Ada"), False),
        ("Leave 07:45 · drive · Ada", _trip(person="Ada"), False),
        ("Leave 07:45 · 20 min · drive", _trip(person="Ada"), False),
        ("Leave 07:45 · 20 min · drive · Quokka", _trip(), False),
        ("Leave 07:45 · 20 min", _trip(mode="unknown"), True),
        ("Leave 07:45 · 20 min · scooter", _trip(mode="scooter"), True),
        ("Leave 07:45 · 20 min · drive", _trip(mode="scooter"), False),
        ("Leave 07:45 · bus", _trip(mode="transit", duration=""), True),
        ("Leave 07:45 · carpool", _trip(duration=""), False),
    ],
)  # fmt: skip
def test_instrument_reads_a_trips_details(
    text: str, trip: trips.Trip, ok: bool
) -> None:
    """The details reader: the local leave time (the state is UTC, 06:45), the
    duration, a word for the mode (whole words only) and the person, each only
    where the sensor has one, and nothing of its friendly name."""
    assert (trips.detail_failures(text, trip) == []) is ok


def _icon_markup(inner: str) -> rt.Element:
    root = rt.parse_html(f'<div class="travel-icon">{inner}</div>')
    (icon,) = [e for e in root.iter() if "travel-icon" in e.classes]
    return icon


def _svg(name: str, d: str) -> str:
    return (
        f'<svg viewBox="0 0 24 24" data-icon="{name}">'
        f'<path d="{d}"></path></svg>'
    )


@pytest.mark.parametrize(
    ("inner", "names"),
    [
        (_svg(mdi.CAR, mdi.CAR_PATH), [mdi.CAR]),
        (_svg(mdi.WALK, mdi.WALK_PATH.replace(",", " ")), [mdi.WALK]),
        (f'<span icon="{mdi.BUS}"></span>', []),
        (_svg(mdi.BUS, mdi.CAR_PATH), []),
        (_svg(mdi.SUNSET_UP, mdi.SUNSET_UP_PATH), []),
        (
            _svg(mdi.GENERIC_TRAVEL, mdi.MAP_MARKER_PATH_PATH),
            [mdi.GENERIC_TRAVEL],
        ),
    ],
    ids=[
        "car",
        "respelled_walk",
        "name_only",
        "wrong_path",
        "sun_icon",
        "generic",
    ],
)
def test_instrument_recognises_only_a_drawn_travel_icon(
    inner: str, names: list[str]
) -> None:
    assert drawn_icon_names(_icon_markup(inner)) == names


@pytest.mark.parametrize(
    ("text", "clocks"),
    [
        ("Leave 7:05", {"07:05"}),
        ("Leave 07:05 and 23:50", {"07:05", "23:50"}),
        ("12:00:30", set()),
        ("20 min", set()),
    ],
)
def test_instrument_reads_clock_times(text: str, clocks: set[str]) -> None:
    assert trips.clocks_in(text) == clocks


def test_instrument_has_one_icon_per_mode_and_a_generic_one() -> None:
    """The five travel icons are five distinct ``@mdi/js`` paths."""
    assert set(mdi.TRAVEL_MODE_ICONS) == {"drive", "transit", "walk", "bicycle"}
    paths = [tuple(mdi.path_tokens(p)) for p in mdi.TRAVEL_ICON_PATHS.values()]
    assert len(set(paths)) == len(paths) == 5
    assert mdi.travel_icon("unknown") == mdi.GENERIC_TRAVEL
    assert mdi.travel_icon(None) == mdi.GENERIC_TRAVEL
    assert re.fullmatch(r"mdi:[a-z-]+", mdi.GENERIC_TRAVEL)
