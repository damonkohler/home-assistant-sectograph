"""The way the edge icons' tops point (``custom:sectograph-card``).

A sun, alarm or travel icon whose *anchor* is after 06:00 and before 18:00 is
turned a half turn in place, so its top points toward the dial's center;
elsewhere its top points toward the edge. The anchor is the time a sun or alarm
icon marks, or the leave time of the earliest trip a travel icon stands for
(00:00 when that is before the dial day); it decides, not the place a sun icon
moves an icon to. A travel icon in its wedge is turned by the wedge's middle
angle instead (Icons and Weather Graphs, criterion 3).

What is checked where:

* here, offline: the turn between each drawn icon and its place, at both ends
  of the turned half, and that a turned icon keeps its place and its tooltip.
  The tests of each kind of icon check the merges, the moves and the read-outs
  on both halves of the dial;
* by the browser fixture render (``tests/sectograph_fixture_render.mjs``, the
  gutter's ``upright`` verdict, on every fixture): the same from the painted
  pixels, and that a turn leaves the icon's box where it was.

The interface the card must expose: the icon's place is the rotation of its
outermost rotated element in the dial (``sun.placed_angle``), and a turn is a
rotation further in, as the weather marks have it.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_trips as trips
from tests import test_sectograph_card_alarm as alarm_tests
from tests import test_sectograph_card_sun as sun
from tests import test_sectograph_card_weather_marks as mark_tests

# The turn of an icon whose top points toward the edge, and toward the center.
EDGE = 0
CENTER = 180
TOLERANCE_DEG = 1.25


def turn_of(frame: rt.Frame, path: rt.Element) -> float:
    """How far the icon *path* draws is turned in its place, in degrees."""
    rotation = sun.css_rotation(frame, path)
    assert rotation is not None, "the icon is placed by no rotation"
    return (rotation - sun.placed_angle(frame, path)) % 360


def the_icon(frame: rt.Frame, clock: str) -> rt.Element:
    """The path of the one sun, alarm or travel icon whose tooltip names
    *clock*."""
    (dial,) = frame.dials
    icons = [
        *frame.sun_markers,
        *alarm_tests.alarm_carriers(frame, dial),
        *trips.travel_icons(frame),
    ]
    (path,) = [
        p
        for icon in icons
        for p in mark_tests.drawn_paths(frame, icon)
        if clock in trips.clocks_in(trips.tooltip_within(p, dial))
    ]
    return path


def _trips_card(sensors: Sequence[rt.State]) -> rt.Scenario:
    return sun.scenario(
        sun.errand_day(fx.at(0)[:10]),
        fx.at(0),
        sensors,
        {"transit_entities": trips.entries(sensors)},
    )


def _sky(rise: str, sets: str) -> rt.State:
    """``sun.sun`` with its next sunrise at *rise* and sunset at *sets*."""
    return fx.sun_state(
        *(
            datetime.fromisoformat(t).astimezone(UTC).isoformat()
            for t in (rise, sets)
        )
    )


def _moved_before_the_turns() -> rt.Scenario:
    """A card where the sunrise at 06:03 moves the alarm at 06:02 before
    06:00, and the sunset at 18:01 the trip at 18:00 before 18:00."""
    sensors = [fx.trip("t", fx.at(18))]
    return sun.scenario(
        sun.errand_day(fx.at(0)[:10]),
        fx.at(0),
        [
            *sensors,
            _sky(fx.at(6, 3), fx.at(18, 1)),
            fx.alarm_time_state("06:02:00"),
            fx.alarm_switch_state("on"),
        ],
        {**fx.ALARM_CONFIG, "transit_entities": trips.entries(sensors)},
    )


def _card(kind: str, time: str) -> rt.Scenario:
    """A card whose one icon of *kind* is anchored at *time*, clear of every
    other icon. In its wedge, a trip from an hour before *time* to an hour
    after it has its icon there."""
    if kind == "alarm":
        return alarm_tests.alarm_scenario(fx.at(0), f"{time[11:16]}:00")
    if kind == "travel":
        return _trips_card([fx.trip("t", time, mode="walk")])
    if kind == "in_wedge":
        middle, hour = datetime.fromisoformat(time), timedelta(hours=1)
        leave, start = (middle - hour).isoformat(), (middle + hour).isoformat()
        return _trips_card([fx.trip("t", leave, start=start)])
    both = (time, fx.at(20)) if kind == "sunrise" else (fx.at(3), time)
    return sun.scenario(sun.errand_day(time[:10]), fx.at(0), [_sky(*both)])


@pytest.mark.parametrize(
    ("clock", "want"),
    [("06:00", EDGE), ("06:01", CENTER), ("17:59", CENTER), ("18:00", EDGE)],
)
@pytest.mark.parametrize("kind", ["sun", "alarm", "travel", "in_wedge"])
def test_an_icon_is_turned_in_place_after_06_and_before_18(
    kind: str, clock: str, want: int
) -> None:
    """A sun (the sunrise at 06:00, the sunset at 18:00), alarm or travel icon
    anchored after 06:00 and before 18:00 has its top toward the center,
    otherwise toward the edge. Either way it sits within 5 minutes of its
    anchor and its tooltip names its time (in its wedge, the leave time an hour
    before)."""
    if kind == "sun":
        kind = "sunrise" if clock < "12:00" else "sunset"
    time = fx.at(int(clock[:2]), int(clock[3:]))
    frame = sun.render_ok(_card(kind, time))
    named = clock
    if kind == "in_wedge":
        named = f"{int(clock[:2]) - 1:02d}{clock[2:]}"
    icon = the_icon(frame, named)
    placed = sun.placed_angle(frame, icon)
    assert geo.angle_gap(placed, sun.clock_angle(time)) <= TOLERANCE_DEG
    assert turn_of(frame, icon) == want


@pytest.mark.parametrize(
    ("card", "icons"),
    [
        (
            fx.ALARM_MOVED_OVER_THE_TURNS.scenario(),
            {"05:59": EDGE, "17:58": CENTER},
        ),
        (_moved_before_the_turns(), {"06:02": CENTER, "18:00": EDGE}),
    ],
    ids=["past_the_turns", "before_the_turns"],
)
def test_the_anchor_of_a_moved_icon_decides_its_turn(
    card: rt.Scenario, icons: dict[str, int]
) -> None:
    """An alarm that a sun icon moves over 06:00, and a trip that one moves
    over 18:00, either way, is turned as its anchor says, not as its place
    would."""
    frame = sun.render_ok(card)
    for clock, want in icons.items():
        icon = the_icon(frame, clock)
        on_lower_half = 90 < sun.placed_angle(frame, icon) < 270
        assert on_lower_half is (want == EDGE), f"{clock} did not cross"
        assert turn_of(frame, icon) == want, clock


@pytest.mark.parametrize(
    ("leaves", "start", "want"),
    [
        # Until 25 minutes at most after the later anchor, so that no wedge
        # holds an icon.
        ((fx.at(6, 3), fx.at(5, 59)), fx.at(6, 24), EDGE),
        ((fx.at(18, 2), fx.at(17, 58)), fx.at(18, 23), CENTER),
        # Anchored at 00:00, wherever the leave time lies on its own day.
        ((fx.at(0, 4), fx.at(14, day=-1)), fx.at(0, 25), EDGE),
    ],
    ids=["from_0559_past_06", "from_1758_past_18", "from_the_afternoon_before"],
)
def test_the_earliest_trip_of_a_merged_icon_decides_its_turn(
    leaves: tuple[str, str], start: str, want: int
) -> None:
    """A merged travel icon is turned as the anchor of its earliest trip says,
    the second the card lists: its leave time, or 00:00 when it leaves before
    the dial day."""
    sensors = [
        fx.trip(f"m{mode}", leave, start=start, mode=mode)
        for leave, mode in zip(leaves, ("walk", "drive"), strict=True)
    ]
    frame = sun.render_ok(_trips_card(sensors))
    later, earliest = (the_icon(frame, leave[11:16]) for leave in leaves)
    assert later is earliest, "the trips did not merge"
    assert turn_of(frame, earliest) == want


def test_the_weather_marks_turn_by_the_same_rule() -> None:
    """A weather mark's icon has its top toward the center at 09:00, 12:00 and
    15:00, else, 06:00 and 18:00 included, toward the edge."""
    frame = sun.render_ok(fx.MARKS_CONDITIONS_A.scenario())
    turns = {
        hour: [
            turn_of(frame, p)
            for p in mark_tests.drawn_paths(frame, mark.element)
        ]
        for hour, mark in mark_tests.marks_by_hour(frame).items()
    }
    assert turns == {
        hour: [CENTER if 6 < hour < 18 else EDGE] for hour in range(0, 24, 3)
    }
