"""How an open sectograph card follows the day and its calendars.

At midnight an open card moves to the new day:

* a request still in flight is not a failure until 1 minute after
  midnight;
* a carried event (a last-known event of a calendar that has not yet
  answered for the new dial day) keeps its whole interval for ordering,
  rings, colours and the all-day rule; only its drawing is clipped to the
  new day;
* an event ending exactly at 00:00 does not touch the new day.

Every scenario keeps the card open: after setup, each frame re-sets ``hass``
(``sectograph_card_runtime.FrameStep``), as Home Assistant does on every state
change, so a card may refresh from ``set hass`` or from its own timers. Frames
come every few minutes (and every few seconds around midnight), so a timer
firing at any of them is seen. Calendars change their answers over time or by
request count (``Calendar.later``).

The dial day here is 2031-02-12 (``sectograph_card_fixtures.DAY``); the sun
scenario crosses into 2031-03-30, when daylight saving starts, since on an
ordinary day the sun's times move by only about two minutes, inside the sun
markers' 5-minute tolerance.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_travel as travel
from tests import test_sectograph_card_sun as sun

ev = fx.ev
TOLERANCE = travel.SPAN_TOLERANCE_DEG

HOUSEHOLD = "calendar.fixture_household"
SCHOOL = "calendar.fixture_school"
STEADY = "calendar.fixture_steady"
LEAVE = "sensor.fixture_leave_time"


def at_s(hour: int, minute: int, second: int, day: int = 0) -> str:
    """An instant to the second on the dial day (or *day* days after)."""
    return (
        fx.DAY + timedelta(days=day, hours=hour, minutes=minute, seconds=second)
    ).isoformat()


# Around midnight: the last frames of the old day, then the first minute of
# the new one.
MIDNIGHT_FRAMES = (
    fx.at(23, 50),
    at_s(23, 59, 50),
    at_s(0, 0, 5, day=1),
    at_s(0, 0, 30, day=1),
    at_s(0, 0, 45, day=1),
    fx.at(0, 1, day=1),
)
BEFORE_MIDNIGHT = MIDNIGHT_FRAMES[1]
IN_FLIGHT = MIDNIGHT_FRAMES[3]
NEW_DAY = MIDNIGHT_FRAMES[-1]


def open_card(
    calendars: Sequence[rt.Calendar],
    frames: Sequence[str],
    states: Sequence[rt.State] = (),
    config_json: str = "{}",
    steps: dict[str, tuple[str, ...]] | None = None,
) -> rt.Rendered:
    """A card set up at the first frame and kept open: every later frame
    re-sets ``hass`` unless *steps* names other steps for it."""
    steps = steps or {}
    rendered = rt.render(
        rt.Scenario(
            tuple(calendars),
            tuple(frames),
            states=tuple(states),
            config_json=config_json,
            frame_steps=tuple(
                rt.FrameStep(at, steps.get(at, ("hass",))) for at in frames[1:]
            ),
        )
    )
    assert rendered.errors() == [], rendered.errors()
    return rendered


def summaries(frame: rt.Frame) -> list[str]:
    return sorted(w.summary for w in frame.event_wedges)


def badges(frame: rt.Frame) -> list[str]:
    return sorted(" ".join(b.text().split()) for b in frame.all_day_badges)


def notice(frame: rt.Frame) -> str:
    """The failure notice's text (``.calendar-error``), or ``''``."""
    return " ".join(
        " ".join(e.text().split())
        for e in frame.root.iter()
        if "calendar-error" in e.classes
    )


def assert_arc(frame: rt.Frame, summary: str, expected: travel.Arc) -> None:
    found = travel.wedge_arc(frame.wedge(summary))
    assert travel.arcs_match([found], [expected]), (
        f"at {frame.now}: {summary!r} covers "
        f"{travel.describe_arcs([found])}, expected "
        f"{travel.describe_arcs([expected])}"
    )


def assert_listed(
    frame: rt.Frame, failed: Sequence[str], fine: Sequence[str]
) -> None:
    text = notice(frame)
    for entity in failed:
        assert entity in text, (
            f"at {frame.now}: {entity} is not in the failure notice ({text!r})"
        )
    for entity in fine:
        assert entity not in text, (
            f"at {frame.now}: {entity} is in the failure notice ({text!r})"
        )


# ---------------------------------------------------------------------------
# Midnight passes while the card stays open
# ---------------------------------------------------------------------------

HOUSEHOLD_EVENTS = (
    ev("Fixture Today", fx.at(9), fx.at(10)),
    ev("Fixture Night", fx.at(23), fx.at(1, day=1)),
    ev("Fixture Tomorrow", fx.at(9, day=1), fx.at(10, day=1)),
)
# A leave-time window on the new day only.
NEXT_DAY_WINDOW = (fx.at(8, 15, day=1), fx.at(8, 45, day=1))
TRANSIT_CONFIG = '{"transit_entities": ["' + LEAVE + '"]}'


def _across_midnight() -> rt.Rendered:
    return open_card(
        (rt.Calendar(HOUSEHOLD, HOUSEHOLD_EVENTS),),
        MIDNIGHT_FRAMES,
        (travel.leave_sensor(LEAVE, *NEXT_DAY_WINDOW),),
        TRANSIT_CONFIG,
    )


def test_the_new_days_events_show_within_a_minute_of_midnight() -> None:
    """With the card left open, the dial shows the new day's events by 00:01
    without a reload; the event crossing midnight shows its part of the new
    day."""
    rendered = _across_midnight()
    before = rendered.frame(BEFORE_MIDNIGHT)
    assert summaries(before) == ["Fixture Night", "Fixture Today"]
    after = rendered.frame(NEW_DAY)
    assert summaries(after) == ["Fixture Night", "Fixture Tomorrow"]
    assert_arc(after, "Fixture Night", (0.0, 15.0))
    assert_arc(after, "Fixture Tomorrow", (135.0, 150.0))


def test_the_new_days_travel_wedges_show_within_a_minute_of_midnight() -> None:
    """A leave-time window on the new day, which misses the old dial day, shows
    as a transit wedge by 00:01."""
    rendered = _across_midnight()
    assert travel.transit_arcs(rendered.frame(BEFORE_MIDNIGHT)) == []
    expected = travel.window_arc(*NEXT_DAY_WINDOW, fx.DAY.replace(day=13))
    assert expected == (123.75, 131.25)
    found = travel.transit_arcs(rendered.frame(NEW_DAY))
    assert travel.arcs_match(found, [expected]), travel.describe_arcs(found)


def test_a_card_shown_again_after_midnight_shows_the_new_day() -> None:
    """A card taken off the page in the evening (a view switch) and shown again
    the next morning shows the new day's events and travel wedges within a
    minute, without a reload."""
    evening, gone = fx.at(21), fx.at(21, 1)
    back, settled = fx.at(7, day=1), fx.at(7, 1, day=1)
    rendered = open_card(
        (rt.Calendar(HOUSEHOLD, HOUSEHOLD_EVENTS),),
        (evening, gone, back, settled),
        (travel.leave_sensor(LEAVE, *NEXT_DAY_WINDOW),),
        TRANSIT_CONFIG,
        steps={
            gone: ("disconnectedCallback",),
            back: ("connectedCallback", "hass"),
        },
    )
    assert summaries(rendered.frame(evening)) == [
        "Fixture Night",
        "Fixture Today",
    ]
    frame = rendered.frame(settled)
    assert summaries(frame) == ["Fixture Night", "Fixture Tomorrow"]
    found = travel.transit_arcs(frame)
    assert travel.arcs_match(found, [(123.75, 131.25)]), travel.describe_arcs(
        found
    )


# Saturday 2031-03-29 into Sunday 2031-03-30, when daylight saving starts at
# 02:00. After the old day's sunset, sun.sun names the new day's sunrise and
# sunset (06:58 and 19:38 CEST); the old dial day places them 24 hours earlier
# (05:58 and 18:38 CET).
DST_FRAMES = (
    "2031-03-29T23:50:00+01:00",
    "2031-03-29T23:59:50+01:00",
    "2031-03-30T00:00:05+01:00",
    "2031-03-30T00:00:30+01:00",
    "2031-03-30T00:00:45+01:00",
    "2031-03-30T00:01:00+01:00",
)
DST_SUN = fx.sun_state("2031-03-30T04:58:00+00:00", "2031-03-30T17:38:00+00:00")
DST_EVENTS = (
    rt.Calendar(
        HOUSEHOLD,
        (
            ev(
                "Fixture Saturday",
                "2031-03-29T10:00:00+01:00",
                "2031-03-29T11:00:00+01:00",
            ),
            ev(
                "Fixture Sunday",
                "2031-03-30T10:00:00+02:00",
                "2031-03-30T11:00:00+02:00",
            ),
        ),
    ),
)


def _clock(hours: int, minutes: int) -> float:
    return (hours + minutes / 60) * 15


@pytest.mark.parametrize(
    ("at", "rise", "set_"),
    [
        (DST_FRAMES[1], _clock(5, 58), _clock(18, 38)),
        (DST_FRAMES[-1], _clock(6, 58), _clock(19, 38)),
    ],
    ids=["old_day", "new_day"],
)
def test_sun_markers_follow_the_new_day(
    at: str, rise: float, set_: float
) -> None:
    """By 00:01 the sun markers sit at the new dial day's sunrise and sunset
    (an hour later on the wall clock across the daylight-saving change), and
    before midnight at the old day's (the control)."""
    rendered = open_card(DST_EVENTS, DST_FRAMES, (DST_SUN,))
    frame = rendered.frame(at)
    markers = sun.the_markers(frame)
    for kind, expected in (("rise", rise), ("set", set_)):
        angle = sun.marker_angle(frame, markers[kind])
        gap = abs((angle - expected + 180) % 360 - 180)
        assert gap <= TOLERANCE, (
            f"at {at}: the {kind} marker sits at {angle:.2f} deg, expected "
            f"{expected:.2f} deg"
        )


# ---------------------------------------------------------------------------
# Calendars that change, fail and recover during the day
# ---------------------------------------------------------------------------

# Set up at 10:00; a change just after the setup fetch must show within 15
# minutes, by 10:15:01.
SETUP = fx.at(10)
CHANGED = at_s(10, 0, 1)
DAY_FRAMES = (
    SETUP,
    fx.at(10, 5),
    fx.at(10, 10),
    fx.at(10, 15),
    at_s(10, 15, 1),
)
WITHIN_15 = DAY_FRAMES[-1]
STEADY_CALENDAR = rt.Calendar(
    STEADY, (ev("Fixture Steady", fx.at(12), fx.at(13)),)
)


def test_a_changed_calendar_shows_the_change_within_15_minutes() -> None:
    """When a calendar's events change, the open card shows the change within
    15 minutes, without a reload."""
    changing = rt.Calendar(
        SCHOOL,
        (ev("Fixture Before", fx.at(14), fx.at(15)),),
        later=(
            rt.Answer(
                since=CHANGED,
                events=(ev("Fixture After", fx.at(16), fx.at(17)),),
            ),
        ),
    )
    rendered = open_card((changing, STEADY_CALENDAR), DAY_FRAMES)
    assert summaries(rendered.frame(SETUP)) == [
        "Fixture Before",
        "Fixture Steady",
    ]
    assert summaries(rendered.frame(WITHIN_15)) == [
        "Fixture After",
        "Fixture Steady",
    ]


def test_a_calendar_failing_on_a_refresh_keeps_its_events_and_is_listed() -> (
    None
):
    """A calendar that answered earlier on the dial day and fails on a later
    refresh keeps showing its last-known events, and is listed in the failure
    notice until it answers again."""
    flaky = rt.Calendar(
        SCHOOL,
        (ev("Fixture Kept", fx.at(14), fx.at(15)),),
        later=(rt.Answer(since_call=2, fails=True),),
    )
    rendered = open_card((flaky, STEADY_CALENDAR), DAY_FRAMES)
    first = rendered.frame(SETUP)
    assert summaries(first) == ["Fixture Kept", "Fixture Steady"]
    assert_listed(first, [], [SCHOOL, STEADY])
    frame = rendered.frame(WITHIN_15)
    assert_listed(frame, [SCHOOL], [STEADY])
    assert summaries(frame) == ["Fixture Kept", "Fixture Steady"]


def test_a_recovered_calendar_shows_its_events_and_leaves_the_notice() -> None:
    """A calendar that failed and starts answering again shows its events
    within 15 minutes and leaves the failure notice."""
    down = rt.Calendar(
        SCHOOL,
        fails=True,
        later=(
            rt.Answer(
                since=CHANGED,
                events=(ev("Fixture Back", fx.at(14), fx.at(15)),),
            ),
        ),
    )
    rendered = open_card((down, STEADY_CALENDAR), DAY_FRAMES)
    first = rendered.frame(SETUP)
    assert_listed(first, [SCHOOL], [STEADY])
    assert summaries(first) == ["Fixture Steady"]
    frame = rendered.frame(WITHIN_15)
    assert summaries(frame) == ["Fixture Back", "Fixture Steady"]
    assert_listed(frame, [], [SCHOOL, STEADY])


# ---------------------------------------------------------------------------
# A calendar that has not answered for the new dial day
# ---------------------------------------------------------------------------

# The household calendar answers every request; the school calendar
# answered for the old day and then fails, hangs or answers late for the
# new one.
HOUSEHOLD_NEW_DAY = rt.Calendar(
    HOUSEHOLD,
    (
        ev("Fixture Today", fx.at(9), fx.at(10)),
        ev("Fixture Early", fx.at(0, day=1), fx.at(1, day=1)),
        ev("Fixture Tomorrow", fx.at(9, day=1), fx.at(10, day=1)),
    ),
)
LATE = ev("Fixture Late", fx.at(22), fx.at(2, day=1))
BRUNCH = ev("Fixture Brunch", fx.at(11, day=1), fx.at(12, day=1))
SCHOOL_EVENTS = (
    LATE,
    ev("Fixture Morning", fx.at(7), fx.at(8)),
    # Ends exactly at the new day's 00:00: it does not touch the new day.
    ev("Fixture Midnight End", fx.at(23), fx.at(0, day=1)),
    # 25 hours: all-day by the card's rule, whole interval counted.
    ev("Fixture Trip", fx.at(12), fx.at(13, day=1)),
    # An all-day event of the old day, as Home Assistant gives it.
    ev("Fixture Holiday", "2031-02-12", "2031-02-13"),
    # Only on the new day, so never answered before midnight.
    BRUNCH,
)
NEW_DAY_START = fx.at(0, day=1)


def _school_after_midnight(answer: rt.Answer) -> rt.Rendered:
    school = rt.Calendar(SCHOOL, SCHOOL_EVENTS, later=(answer,))
    return open_card((HOUSEHOLD_NEW_DAY, school), MIDNIGHT_FRAMES)


def _failing_at_midnight() -> rt.Rendered:
    return _school_after_midnight(rt.Answer(since=NEW_DAY_START, fails=True))


def test_before_midnight_both_calendars_show_the_old_day() -> None:
    """The control for the carried-event tests: before midnight the card
    shows the old day's events of both calendars and no notice."""
    frame = _failing_at_midnight().frame(BEFORE_MIDNIGHT)
    assert summaries(frame) == [
        "Fixture Late",
        "Fixture Midnight End",
        "Fixture Morning",
        "Fixture Today",
    ]
    assert badges(frame) == ["Fixture Holiday", "Fixture Trip"]
    assert_listed(frame, [], [HOUSEHOLD, SCHOOL])


def test_a_calendar_failing_at_midnight_shows_events_touching_the_new_day() -> (
    None
):
    """After midnight a calendar whose new-day request fails shows only the
    parts of its last-known events within the new dial day (an event ending
    exactly at 00:00 does not touch it), and is listed in the failure notice;
    the other calendar shows its new-day events."""
    frame = _failing_at_midnight().frame(NEW_DAY)
    assert summaries(frame) == [
        "Fixture Early",
        "Fixture Late",
        "Fixture Tomorrow",
    ]
    assert_arc(frame, "Fixture Late", (0.0, 30.0))
    assert_listed(frame, [SCHOOL], [HOUSEHOLD])


def test_a_carried_event_keeps_its_whole_interval_for_order_and_rings() -> None:
    """Carried events: the carried 22:00-02:00 event comes before the new day's
    00:00-01:00 event in chronological order (it started the evening before),
    so it takes the outermost ring and the 00:00 event the next one. Clipped to
    the new day it would start at 00:00 too and end later, so the order and the
    rings would swap."""
    frame = _failing_at_midnight().frame(NEW_DAY)
    assert frame.wedge("Fixture Late").ring == 0
    assert frame.wedge("Fixture Early").ring == 1


def test_a_carried_event_keeps_its_whole_interval_for_the_all_day_rule() -> (
    None
):
    """Carried events: a carried event lasting 25 hours stays an all-day badge
    on the new day (13 hours of it fall there), and the old day's all-day
    event, which ends at the new day's 00:00, does not show."""
    frame = _failing_at_midnight().frame(NEW_DAY)
    assert badges(frame) == ["Fixture Trip"]
    assert "Fixture Trip" not in summaries(frame)


def test_a_date_only_event_on_a_23_hour_day_stays_all_day() -> None:
    """Read that way, the day daylight saving starts lasts 23 hours, and its
    all-day event still shows as a badge, not a wedge."""
    holiday = ev("Fixture Spring Holiday", "2031-03-30", "2031-03-31")
    rendered = open_card(
        (rt.Calendar(HOUSEHOLD, (holiday,)),), ("2031-03-30T12:00:00+02:00",)
    )
    frame = rendered.frames[0]
    assert badges(frame) == ["Fixture Spring Holiday"]
    assert summaries(frame) == []


def test_a_calendar_hanging_at_midnight_is_listed_after_a_minute() -> None:
    """A new-day request still in flight is not a failure until 1 minute after
    midnight; from then the calendar is listed in the notice and shows the
    parts of its last-known events within the new dial day."""
    rendered = _school_after_midnight(
        rt.Answer(since=NEW_DAY_START, hangs=True)
    )
    assert_listed(rendered.frame(IN_FLIGHT), [], [HOUSEHOLD, SCHOOL])
    frame = rendered.frame(NEW_DAY)
    assert_listed(frame, [SCHOOL], [HOUSEHOLD])
    assert summaries(frame) == [
        "Fixture Early",
        "Fixture Late",
        "Fixture Tomorrow",
    ]
    assert_arc(frame, "Fixture Late", (0.0, 30.0))


def test_a_slow_calendar_answering_within_the_minute_is_never_listed() -> None:
    """A new-day request answered 40 seconds after midnight is never a failure,
    and the card then shows that calendar's new-day answer."""
    rendered = _school_after_midnight(
        rt.Answer(
            since=NEW_DAY_START,
            held_until=at_s(0, 0, 40, day=1),
            events=SCHOOL_EVENTS,
        )
    )
    assert_listed(rendered.frame(IN_FLIGHT), [], [HOUSEHOLD, SCHOOL])
    frame = rendered.frame(NEW_DAY)
    assert_listed(frame, [], [HOUSEHOLD, SCHOOL])
    assert summaries(frame) == [
        "Fixture Brunch",
        "Fixture Early",
        "Fixture Late",
        "Fixture Tomorrow",
    ]
