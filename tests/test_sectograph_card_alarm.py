"""The wake-up alarm icon of the sectograph card (``custom:sectograph-card``).

With the card's ``alarm_switch_entity`` ``on`` and its
``alarm_time_entity`` holding a valid time, the gutter shows an
``mdi:alarm`` icon at that time of day on the dial day (whatever day the
alarm is meant for; a time in a spring-forward gap at the first instant
after it), whose tooltip names the wake-up alarm and its time; without
both, no icon; an entity change shows within a minute; an alarm icon on a
sun icon moves off it, and travel icons treat sun and alarm icons close
together as one obstacle.

What is checked where:

* here, offline, through the card's own module
  (``tests/sectograph_card_runtime.py``): which alarm icons render, their
  angle (their place's rotation, ``sun.placed_angle``), their tooltips,
  the absent cases, the updates, and the moves whose outcome holds for
  any alarm icon from 12 to 16 px on a 380 px dial;
* by the browser fixture render (``tests/sectograph_fixture_render.mjs``,
  the ``alarm`` verdicts) on ``sectograph_card_fixtures.ALARM_FIXTURES``:
  the 12 px minimum, the gutter, the 3:1 contrast, the painted position,
  the exact moves and merges with the boxes as the page lays them out,
  hover and press.

The interface the card must expose: inside the dial (``.outer-clock``) an
element carries ``mdi:alarm`` as the value of an attribute (its name is free,
as for the sun and travel icons) and draws the ``@mdi/js`` ``mdiAlarm`` path
(``tests/sectograph_card_mdi.py``); the icon's tooltip (``title`` or an SVG
``<title>``, on it or an ancestor inside the dial) names the alarm. Angles are
degrees clockwise from 00:00 at the top; 5 minutes is 1.25 degrees.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_mdi as mdi
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_trips as trips
from tests import test_sectograph_card_sun as sun
from tests import test_sectograph_card_travel_icons as travel_icons

TOLERANCE_DEG = 1.25
# An alarm icon moved off a sun icon sits this far from it, center to
# center, for any alarm icon from 12 to 16 px beside the 14 px sun icon in
# the 20 px gutter of a 380 px dial: at least half of each across (6 + 7
# px) at the dial's 190 px edge, and at most half of a 16 px icon each plus
# the 1 px gap (8 + 8 + 1 px) at the gutter's 170 px inner edge. The same
# bounds hold for a 14 px travel icon beside a sun or alarm icon. (On this
# dial the boxes of a 12, 14 and 16 px icon meet the sun icon's at 4.28,
# 4.63 and 4.97 degrees.)
CLEAR_DEG = 3.9
FAR_DEG = 5.75
WAKE_UP = "wake-up alarm"
DST_DAY = "2031-03-30"
FALL_DAY = "2031-10-26"


# ---------------------------------------------------------------------------
# Reading the card
# ---------------------------------------------------------------------------


def _carries_alarm(el: rt.Element) -> bool:
    return any(v.strip() == mdi.ALARM for v in el.attrs.values())


def _draws_alarm(el: rt.Element) -> bool:
    return any(
        p.tag == "path" and mdi.same_path(p.attrs.get("d", ""), mdi.ALARM_PATH)
        for p in el.iter()
    )


def alarm_carriers(frame: rt.Frame, within: rt.Element) -> list[rt.Element]:
    """The visible elements in *within* (itself included) that carry
    ``mdi:alarm`` and draw its path, outermost only."""
    found = [
        el
        for el in within.iter()
        if not el.is_host
        and _carries_alarm(el)
        and _draws_alarm(el)
        and frame.visible(el)
    ]
    ids = {id(el) for el in found}
    return [el for el in found if not any(id(a) in ids for a in el.chain()[1:])]


@dataclass(frozen=True)
class AlarmIcon:
    element: rt.Element
    angle: float
    tooltip: str


def read_alarm_icons(frame: rt.Frame) -> list[AlarmIcon]:
    """The alarm icons in the dial, each checked to be no event wedge, sun
    marker or travel icon."""
    (dial,) = frame.dials
    out = []
    for el in alarm_carriers(frame, dial):
        for node in el.chain():
            assert "event" not in node.classes, "the alarm icon is an .event"
            assert rt.SUN_MARKER_CLASS not in node.classes, (
                "the alarm icon is inside a .sun-marker"
            )
            assert trips.TRAVEL_ICON_CLASS not in node.classes, (
                "the alarm icon is inside a .travel-icon"
            )
        out.append(
            AlarmIcon(
                el,
                sun.placed_angle(frame, el),
                trips.tooltip_within(el, dial),
            )
        )
    return out


def the_alarm_icon(frame: rt.Frame) -> AlarmIcon:
    icons = read_alarm_icons(frame)
    assert len(icons) == 1, (
        f"at {frame.now}: {len(icons)} alarm icons (an element carrying "
        f"{mdi.ALARM} and drawing its path) in the dial, want 1"
    )
    return icons[0]


def alarm_anywhere(frame: rt.Frame) -> list[str]:
    """Why *frame* shows something of an alarm: an ``mdi:alarm`` carrier or a
    tooltip or text naming the wake-up alarm, anywhere in the card."""
    out = []
    for el in frame.root.iter():
        if el.is_host or not frame.visible(el):
            continue
        if _carries_alarm(el):
            out.append(f"<{el.tag}> carries {mdi.ALARM}")
        tip = rt.tooltip_of(el)
        if tip is not None and WAKE_UP in tip.casefold():
            out.append(f"<{el.tag}> tooltip {tip!r}")
    text = frame.root.text(lambda e: not frame.visible(e))
    if WAKE_UP in text.casefold():
        out.append(f"the card's text names the alarm: {text!r}")
    return out


def render_frames(scenario: rt.Scenario) -> rt.Rendered:
    rendered = rt.render(scenario)
    assert rendered.errors() == [], rendered.errors()
    errors = [c["text"] for c in rendered.console if c["level"] == "error"]
    assert errors == []
    for frame in rendered.frames:
        assert len(frame.dials) == 1, f"no dial at {frame.now}"
    return rendered


def render_ok(scenario: rt.Scenario) -> rt.Frame:
    (frame,) = render_frames(scenario).frames
    return frame


# ---------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------


def alarm_scenario(
    now: str,
    time: str | None,
    switch: str | None = "on",
    *,
    config: dict[str, object] | None = None,
    frames: Sequence[str] | None = None,
    frame_steps: Sequence[rt.FrameStep] = (),
) -> rt.Scenario:
    """A card at *now* on that day's errands, with no ``sun.sun`` (so no sun
    icon moves the alarm icon), naming the fixture alarm entities (unless
    *config* says otherwise), whose time holds *time* and whose switch is
    in *switch* (``None``: no such state)."""
    return rt.Scenario(
        sun.errand_day(now[:10]),
        tuple(frames) if frames is not None else (now,),
        None,
        _alarm_states(time, switch),
        json.dumps(fx.ALARM_CONFIG if config is None else config),
        frame_steps=tuple(frame_steps),
    )


def _alarm_states(time: str | None, switch: str | None) -> tuple[rt.State, ...]:
    out = []
    if time is not None:
        out.append(fx.alarm_time_state(time))
    if switch is not None:
        out.append(fx.alarm_switch_state(switch))
    return tuple(out)


def _clock(text: str) -> str:
    t = sun.local(text)
    return f"{t.hour:02d}:{t.minute:02d}"


@dataclass(frozen=True)
class Shown:
    """An alarm that is on: the card at *now*, the alarm time entity's
    state, the instant on the dial day the icon belongs at, and the clock
    times its tooltip may name."""

    id: str
    now: str
    time: str
    want: str
    clocks: tuple[str, ...]


SHOWN = [
    Shown("morning", fx.at(5), "06:30:00", fx.at(6, 30), ("06:30",)),
    # Set in the evening for tomorrow morning: still its time of day.
    Shown("evening_setting_for_tomorrow", fx.at(21), "06:30:00",
          fx.at(6, 30), ("06:30",)),
    # A date-bearing value: only its time of day counts.
    Shown("dated_tomorrow", fx.at(21), "2031-02-13 06:30:00", fx.at(6, 30),
          ("06:30",)),
    Shown("dated_days_ago", fx.at(5), "2031-02-09 18:45:00", fx.at(18, 45),
          ("18:45",)),
    Shown("midnight", fx.at(12), "00:00:00", fx.at(0), ("00:00",)),
    Shown("last_minute", fx.at(12), "23:59:00", fx.at(23, 59), ("23:59",)),
    Shown("afternoon", fx.at(12), "14:20:00", fx.at(14, 20), ("14:20",)),
    # 02:30 does not exist on the spring-forward day: the first instant
    # after the gap is 03:00 CEST.
    Shown("spring_forward_gap", f"{DST_DAY}T12:00:00+02:00", "02:30:00",
          f"{DST_DAY}T03:00:00+02:00", ("02:30", "03:00")),
    Shown("spring_forward_day", f"{DST_DAY}T12:00:00+02:00", "06:30:00",
          f"{DST_DAY}T06:30:00+02:00", ("06:30",)),
    Shown("fall_back_day", f"{FALL_DAY}T12:00:00+01:00", "05:30:00",
          f"{FALL_DAY}T05:30:00+01:00", ("05:30",)),
]  # fmt: skip


# ---------------------------------------------------------------------------
# The icon, when the alarm is on
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("row", SHOWN, ids=[r.id for r in SHOWN])
def test_an_alarm_that_is_on_shows_the_alarm_icon_at_its_time(
    row: Shown,
) -> None:
    """With the switch ``on`` and a valid time, the dial shows one
    ``mdi:alarm`` icon (the name carried and the ``@mdi/js`` path drawn) within
    5 minutes of that time of day on the dial day, whatever day it is meant
    for: set in the evening for tomorrow, dated tomorrow or days ago, at 00:00
    and 23:59, and on both DST change days; a time in the spring-forward gap
    sits at 03:00, the first instant after it."""
    icon = the_alarm_icon(render_ok(alarm_scenario(row.now, row.time)))
    want = sun.clock_angle(row.want)
    assert geo.angle_gap(icon.angle, want) <= TOLERANCE_DEG, (
        f"alarm icon at {icon.angle:.2f} deg ({icon.angle / 15:.3f} h), "
        f"want {want:.2f} deg ({_clock(row.want)}) within {TOLERANCE_DEG}"
    )


@pytest.mark.parametrize("row", SHOWN, ids=[r.id for r in SHOWN])
def test_the_alarm_icon_tooltip_names_the_wake_up_alarm_and_its_time(
    row: Shown,
) -> None:
    """The icon's tooltip shows "Wake-up alarm" and the alarm's time as
    ``H:MM`` or ``HH:MM``, e.g. "Wake-up alarm 6:30" (in the spring-forward
    gap, its own 2:30 or the 3:00 it shows at)."""
    icon = the_alarm_icon(render_ok(alarm_scenario(row.now, row.time)))
    assert WAKE_UP in icon.tooltip.casefold(), icon.tooltip
    shown = trips.clocks_in(icon.tooltip)
    assert shown & set(row.clocks), (
        f"tooltip {icon.tooltip!r} names {sorted(shown)}, want one of "
        f"{list(row.clocks)}"
    )


# ---------------------------------------------------------------------------
# No icon
# ---------------------------------------------------------------------------

BASE_NOW = fx.at(5)
BASE_TIME = "06:30:00"


@dataclass(frozen=True)
class Absent:
    """A card that must show no alarm icon: the base card (``on``, 06:30) with
    one thing changed."""

    id: str
    time: str | None = BASE_TIME
    switch: str | None = "on"
    config: dict[str, object] | None = None


ABSENT = [
    Absent("switch_off", switch="off"),
    Absent("switch_unavailable", switch="unavailable"),
    Absent("switch_unknown", switch="unknown"),
    Absent("switch_capitalised_on", switch="On"),
    Absent("switch_missing", switch=None),
    Absent("time_unknown", time="unknown"),
    Absent("time_unavailable", time="unavailable"),
    Absent("time_empty", time=""),
    Absent("time_not_a_time", time="soon"),
    Absent("time_hour_25", time="25:00:00"),
    Absent("time_minute_60", time="06:60:00"),
    Absent("time_date_only", time="2031-02-13"),
    Absent("time_missing", time=None),
    Absent("no_time_entity_named",
           config={"alarm_switch_entity": fx.ALARM_SWITCH_ENTITY}),
    Absent("no_switch_entity_named",
           config={"alarm_time_entity": fx.ALARM_TIME_ENTITY}),
    Absent("neither_named", config={}),
]  # fmt: skip


def test_the_base_card_of_the_absent_cases_shows_its_alarm_icon() -> None:
    """The control: the card each absent case changes one thing of shows its
    alarm icon at 06:30, so an absent icon below is the change's doing."""
    icon = the_alarm_icon(render_ok(alarm_scenario(BASE_NOW, BASE_TIME)))
    want = sun.clock_angle(fx.at(6, 30))
    assert geo.angle_gap(icon.angle, want) <= TOLERANCE_DEG


@pytest.mark.parametrize("row", ABSENT, ids=[r.id for r in ABSENT])
def test_no_alarm_icon_without_an_on_switch_and_a_valid_time(
    row: Absent,
) -> None:
    """A switch in any state but ``on`` (``off``, ``unavailable``, ``unknown``,
    a capitalised ``On``) or missing, a time that is invalid (``unknown``,
    ``unavailable``, empty, not a time, hour 25, minute 60, a date with no
    time) or missing, or a card that does not name both entities shows no alarm
    icon and no alarm text anywhere, and renders no error. The base card,
    rendered first, shows its icon."""
    control = render_ok(alarm_scenario(BASE_NOW, BASE_TIME))
    assert len(read_alarm_icons(control)) == 1, "the base card shows none"
    frame = render_ok(
        alarm_scenario(BASE_NOW, row.time, row.switch, config=row.config)
    )
    assert alarm_anywhere(frame) == []


def _later(text: str, seconds: int) -> str:
    moved = datetime.fromisoformat(text) + timedelta(seconds=seconds)
    return moved.isoformat()


@dataclass(frozen=True)
class Change:
    """The alarm entities change at a frame: before and after, each a
    (time, switch) pair, and the clock the icon shows before and after
    (``None``: no icon)."""

    id: str
    before: tuple[str | None, str | None]
    after: tuple[str | None, str | None]
    shown_before: str | None
    shown_after: str | None


CHANGES = [
    Change("switch_turned_off", (BASE_TIME, "on"), (BASE_TIME, "off"),
           "06:30", None),
    Change("switch_turned_on", (BASE_TIME, "off"), (BASE_TIME, "on"),
           None, "06:30"),
    Change("time_moved", (BASE_TIME, "on"), ("07:45:00", "on"),
           "06:30", "07:45"),
    Change("time_became_unavailable", (BASE_TIME, "on"),
           ("unavailable", "on"), "06:30", None),
    Change("time_became_valid", ("unknown", "on"), ("05:40:00", "on"),
           None, "05:40"),
    Change("switch_removed", (BASE_TIME, "on"), (BASE_TIME, None),
           "06:30", None),
]  # fmt: skip


def _shown_clock(frame: rt.Frame) -> str | None:
    """The clock the alarm icon's angle reads, or ``None`` when no alarm
    shows."""
    icons = read_alarm_icons(frame)
    assert len(icons) <= 1, f"{len(icons)} alarm icons at {frame.now}"
    if not icons:
        assert alarm_anywhere(frame) == []
        return None
    minutes = round(icons[0].angle * 4) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _near(got: str | None, want: str | None) -> bool:
    if got is None or want is None:
        return got == want
    gh, gm = (int(x) for x in got.split(":"))
    wh, wm = (int(x) for x in want.split(":"))
    return abs((gh * 60 + gm) - (wh * 60 + wm)) <= 5


@pytest.mark.parametrize("row", CHANGES, ids=[c.id for c in CHANGES])
def test_the_alarm_icon_follows_an_entity_change_within_a_minute(
    row: Change,
) -> None:
    """When either entity changes (Home Assistant then sets a new ``hass``),
    the icon follows within 1 minute: it goes when the switch turns off, the
    time becomes unavailable or the switch entity goes; it comes when the
    switch turns on or the time becomes valid; and it moves with a new time."""
    change = _later(BASE_NOW, 20)
    after = _later(change, 60)
    scenario = alarm_scenario(
        BASE_NOW,
        *row.before,
        frames=(BASE_NOW, change, after),
        frame_steps=(
            rt.FrameStep(change, ("hass",), _alarm_states(*row.after)),
        ),
    )
    rendered = render_frames(scenario)
    got_before = _shown_clock(rendered.frame(BASE_NOW))
    assert _near(got_before, row.shown_before), (
        f"before the change: alarm icon at {got_before}, want "
        f"{row.shown_before}"
    )
    got_after = _shown_clock(rendered.frame(after))
    assert _near(got_after, row.shown_after), (
        f"a minute after the change: alarm icon at {got_after}, want "
        f"{row.shown_after}"
    )


# ---------------------------------------------------------------------------
# Icons that would overlap
# ---------------------------------------------------------------------------


def signed_gap(a: float, b: float) -> float:
    return travel_icons.signed_gap(a, b)


def _sun_angle(fixture: fx.Fixture, kind: str) -> float:
    assert fixture.sun is not None
    return sun.clock_angle(fixture.sun[0 if kind == "rise" else 1])


def _with_alarm(
    fixture: fx.Fixture, time: str, sensors: Sequence[rt.State] | None = None
) -> fx.Fixture:
    """*fixture* with its alarm time (and, given *sensors*, its trips)
    replaced; its expectation is left to the test."""
    keep = [
        s
        for s in fixture.states
        if s.entity_id != fx.ALARM_TIME_ENTITY
        and (sensors is None or not s.entity_id.startswith("sensor."))
    ]
    states = (*keep, fx.alarm_time_state(time), *(sensors or ()))
    config = json.loads(fixture.config_json)
    if sensors is not None:
        config["transit_entities"] = trips.entries(sensors)
    return fx.Fixture(
        f"{fixture.id}_{time}",
        fixture.calendars,
        fixture.now,
        fixture.about,
        states=states,
        config_json=json.dumps(config),
        sun=fixture.sun,
        rim=fixture.rim,
    )


_NO_TRIPS: tuple[rt.State, ...] = ()
MOVES = [
    ("two_minutes_after_sunrise",
     _with_alarm(fx.ALARM_BESIDE_SUNRISE, "07:33:00", _NO_TRIPS), "rise", 1),
    ("two_minutes_before_sunrise",
     _with_alarm(fx.ALARM_BESIDE_SUNRISE, "07:29:00", _NO_TRIPS), "rise", -1),
    ("tie_at_sunrise", fx.ALARM_TIE_AT_SUNRISE, "rise", 1),
    ("three_minutes_before_sunset",
     _with_alarm(fx.ALARM_BESIDE_SUNRISE, "17:10:00", _NO_TRIPS), "set", -1),
]  # fmt: skip


@pytest.mark.parametrize(
    ("fixture", "kind", "away"),
    [m[1:] for m in MOVES],
    ids=[m[0] for m in MOVES],
)
def test_an_alarm_icon_on_a_sun_icon_moves_off_it_away_from_it(
    fixture: fx.Fixture, kind: str, away: int
) -> None:
    """An alarm icon that would overlap a sun icon moves along the gutter away
    from it (later on a tie: an alarm exactly at a synthetic 07:30 sunrise),
    just far enough that the boxes part by at most 1 px, and the sun icons keep
    their places."""
    frame = render_ok(fixture.scenario())
    assert fixture.sun is not None
    assert sun.angle_failures(frame, *fixture.sun) == []
    icon = the_alarm_icon(frame)
    off = signed_gap(icon.angle, _sun_angle(fixture, kind)) * away
    assert CLEAR_DEG <= off <= FAR_DEG, (
        f"alarm icon {off:.2f} deg from the {kind} icon on the "
        f"{'later' if away > 0 else 'earlier'} side, want {CLEAR_DEG} to "
        f"{FAR_DEG}"
    )


STAYS = [
    ("half_an_hour_after_sunrise",
     _with_alarm(fx.ALARM_BESIDE_SUNRISE, "08:01:00", _NO_TRIPS), fx.at(8, 1)),
    ("sun_gap", fx.ALARM_SUN_GAP, fx.at(8, 9)),
    ("morning", fx.ALARM_MORNING, fx.at(6, 15)),
]  # fmt: skip


@pytest.mark.parametrize(
    ("fixture", "want"), [s[1:] for s in STAYS], ids=[s[0] for s in STAYS]
)
def test_an_alarm_icon_clear_of_the_sun_icons_stays_at_its_time(
    fixture: fx.Fixture, want: str
) -> None:
    """An alarm icon whose box overlaps no sun icon's (half an hour after
    sunrise, or 08:09, about 15 px clear of it) stays within 5 minutes of its
    time, beside both sun icons in their places."""
    frame = render_ok(fixture.scenario())
    assert fixture.sun is not None
    assert sun.angle_failures(frame, *fixture.sun) == []
    icon = the_alarm_icon(frame)
    assert geo.angle_gap(icon.angle, sun.clock_angle(want)) <= TOLERANCE_DEG


def _one_travel_icon(frame: rt.Frame) -> travel_icons.Icon:
    icons = travel_icons.read_icons(frame)
    assert len(icons) == 1, travel_icons.describe(icons)
    return icons[0]


def test_a_travel_icon_between_sun_and_alarm_icons_crosses_the_sun_icon() -> (
    None
):
    """With the alarm 2 minutes after sunrise, the sun and alarm icons are one
    obstacle; the 07:32 trip, anchored between them and nearer the obstacle's
    earlier end, moves to that end, before the sun icon and clear of it, where
    the Sun Icons rule alone would move it later, away from the sun icon. The
    alarm icon keeps its moved place."""
    fixture = fx.ALARM_BESIDE_SUNRISE
    frame = render_ok(fixture.scenario())
    assert fixture.sun is not None
    assert sun.angle_failures(frame, *fixture.sun) == []
    sunrise = _sun_angle(fixture, "rise")
    alarm = the_alarm_icon(frame)
    assert CLEAR_DEG <= signed_gap(alarm.angle, sunrise) <= FAR_DEG
    icon = _one_travel_icon(frame)
    assert icon.trips_shown(fixture.shown_trips) == ["07:32"]
    off = signed_gap(icon.angle, sunrise)
    assert -FAR_DEG <= off <= -CLEAR_DEG, (
        f"travel icon {off:.2f} deg from the sunrise icon, want {CLEAR_DEG} "
        f"to {FAR_DEG} before it"
    )


def test_a_travel_icon_beside_a_close_sun_and_alarm_pair_leaves_the_gap() -> (
    None
):
    """The sunrise icon and an 08:09 alarm icon about 15 px apart (less than a
    travel icon's width plus 2 px) are one obstacle; the 07:39 trip overlaps
    the sun icon from the gap's side, nearer the obstacle's earlier end, so it
    moves before the sun icon rather than into the gap, where the rule for a
    lone sun icon would leave it."""
    fixture = fx.ALARM_SUN_GAP
    frame = render_ok(fixture.scenario())
    assert fixture.sun is not None
    assert sun.angle_failures(frame, *fixture.sun) == []
    alarm = the_alarm_icon(frame)
    want = sun.clock_angle(fx.at(8, 9))
    assert geo.angle_gap(alarm.angle, want) <= TOLERANCE_DEG
    icon = _one_travel_icon(frame)
    assert icon.trips_shown(fixture.shown_trips) == ["07:39"]
    off = signed_gap(icon.angle, _sun_angle(fixture, "rise"))
    assert -FAR_DEG <= off <= -CLEAR_DEG, (
        f"travel icon {off:.2f} deg from the sunrise icon, want {CLEAR_DEG} "
        f"to {FAR_DEG} before it"
    )


def test_a_travel_icon_in_the_gap_inside_one_obstacle_leaves_the_gap() -> None:
    """The obstacle's span: the sunrise icon and the 08:09 alarm icon are one
    obstacle, and the 07:50:15 trip sits in the gap between them, its box clear
    of both. It still lies between the obstacle's ends, so it moves to an end,
    clear of the obstacle: before the sun icon or after the alarm icon, not in
    the gap. Which end is nearer turns on the alarm icon's size (the later one
    for 14 px), so the browser render judges the end."""
    fixture = fx.ALARM_SUN_GAP_MIDDLE
    frame = render_ok(fixture.scenario())
    assert fixture.sun is not None
    assert sun.angle_failures(frame, *fixture.sun) == []
    alarm = the_alarm_icon(frame)
    assert geo.angle_gap(alarm.angle, sun.clock_angle(fx.at(8, 9))) <= (
        TOLERANCE_DEG
    )
    icon = _one_travel_icon(frame)
    assert icon.trips_shown(fixture.shown_trips) == ["07:50"]
    before = -signed_gap(icon.angle, _sun_angle(fixture, "rise"))
    after = signed_gap(icon.angle, alarm.angle)
    assert CLEAR_DEG <= before <= FAR_DEG or CLEAR_DEG <= after <= FAR_DEG, (
        f"travel icon {before:.2f} deg before the sunrise icon and "
        f"{after:.2f} deg after the alarm icon, want {CLEAR_DEG} to "
        f"{FAR_DEG} past one of them"
    )


def test_a_travel_icon_in_the_gap_between_two_obstacles_stays() -> None:
    """The other side of "less than a travel icon's width plus 2 px": the 08:13
    alarm icon's box is about 18 px from the sunrise icon's, so the two are
    separate obstacles, and the 07:52 trip in the gap between them, its box
    clear of both, stays at its time."""
    fixture = fx.ALARM_TWO_OBSTACLES
    frame = render_ok(fixture.scenario())
    assert fixture.sun is not None
    assert sun.angle_failures(frame, *fixture.sun) == []
    alarm = the_alarm_icon(frame)
    assert geo.angle_gap(alarm.angle, sun.clock_angle(fx.at(8, 13))) <= (
        TOLERANCE_DEG
    )
    icon = _one_travel_icon(frame)
    assert icon.trips_shown(fixture.shown_trips) == ["07:52"]
    want = sun.clock_angle(fx.at(7, 52))
    assert geo.angle_gap(icon.angle, want) <= TOLERANCE_DEG, (
        f"travel icon at {icon.angle:.2f} deg, want {want:.2f} (07:52)"
    )


# 07:12 is 4.74 degrees before the 07:30:58 sunrise: its icon clears the sun
# icon (they meet at 4.63 degrees) but not the 07:32 icon once that one moves
# to the obstacle's earlier end.
_LANDING = fx.trip("al3", fx.at(7, 12), mode="walk", duration="5 min",
                   name="Rhea")  # fmt: skip


def test_a_travel_icon_moved_to_the_obstacle_end_merges_with_one_there() -> (
    None
):
    """Moving and merging repeat: the 07:32 icon moves to the sun and alarm
    obstacle's earlier end, lands on the 07:12 icon, and the two merge into one
    (both walk, so a walker) at the earlier anchor, 07:12, which is clear of
    every sun and alarm icon."""
    base = fx.ALARM_BESIDE_SUNRISE
    sensors = (
        *(s for s in base.states if s.entity_id.startswith("sensor.")),
        _LANDING,
    )
    fixture = _with_alarm(base, "07:33:00", sensors)
    frame = render_ok(fixture.scenario())
    icon = _one_travel_icon(frame)
    assert sorted(icon.trips_shown(fixture.shown_trips)) == ["07:12", "07:32"]
    assert list(icon.names) == [mdi.WALK]
    want = sun.clock_angle(fx.at(7, 12))
    assert geo.angle_gap(icon.angle, want) <= TOLERANCE_DEG
    alarm = the_alarm_icon(frame)
    assert signed_gap(alarm.angle, _sun_angle(base, "rise")) >= CLEAR_DEG


# ---------------------------------------------------------------------------
# The numerals on the alarm fixtures, and the instrument
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fixture", fx.ALARM_FIXTURES, ids=lambda f: f.id)
def test_an_alarm_fixture_keeps_its_sun_markers_and_wedges(
    fixture: fx.Fixture,
) -> None:
    """On every alarm fixture the sun markers sit at sunrise and sunset (or
    none show with ``show_sun: false``) and the events render as the same card
    without the alarm entities renders them."""
    frame = render_ok(fixture.scenario())
    if fixture.sun is not None:
        assert sun.angle_failures(frame, *fixture.sun) == []
    else:
        assert frame.sun_markers == []
    config = {
        k: v
        for k, v in json.loads(fixture.config_json).items()
        if k not in fx.ALARM_CONFIG
    }
    plain = fx.Fixture(
        fixture.id,
        fixture.calendars,
        fixture.now,
        states=fixture.states,
        config_json=json.dumps(config),
    )
    bare = render_ok(plain.scenario())
    assert sun.events_rendering(frame) == sun.events_rendering(bare)


@pytest.mark.parametrize(
    "fixture",
    [f for f in fx.ALARM_FIXTURES if f.transit_entities],
    ids=lambda f: f.id,
)
def test_each_alarm_fixture_names_its_trips_unambiguously(
    fixture: fx.Fixture,
) -> None:
    """The instrument: in each alarm fixture with trips, each leave time is
    its own minute, unlike any event time or the alarm's, so a tooltip's
    times name its trips."""
    leaves = [t.leave_clock for t in fixture.shown_trips]
    assert leaves
    assert len(leaves) == len(set(leaves))
    others = {
        _clock(t)
        for cal in fixture.calendars
        for e in cal.events
        for t in (e.start, e.end)
    }
    if fixture.alarm is not None and fixture.alarm.clock is not None:
        others.add(fixture.alarm.clock)
    assert not set(leaves) & others


def test_the_alarm_fixtures_cover_the_plan_list() -> None:
    """The instrument: the alarm fixtures hold every case the browser render
    judges (on and off, an alarm 2 minutes from sunrise with a travel icon
    between them, a sun-alarm gap of about 15 px with a travel icon on the sun
    icon and one in the gap, a gap of about 18 px with a travel icon in it, an
    alarm at 00:00, a tie, a 280 px dial), each card's alarm entities
    synthetic. The switch states, the invalid and missing times, an unset
    entity and the spring-forward gap are offline rows above."""
    ids = {f.id for f in fx.ALARM_FIXTURES}
    assert {
        "alarm_morning",
        "alarm_off",
        "alarm_beside_sunrise",
        "alarm_sun_gap",
        "alarm_sun_gap_middle",
        "alarm_two_obstacles",
        "alarm_midnight",
        "alarm_tie_at_sunrise",
    } <= ids
    assert any(f.width == 280 for f in fx.ALARM_FIXTURES)
    for f in fx.ALARM_FIXTURES:
        config = json.loads(f.config_json)
        assert config["alarm_time_entity"] == fx.ALARM_TIME_ENTITY
        assert config["alarm_switch_entity"] == fx.ALARM_SWITCH_ENTITY
        assert not re.search(r"wake_up", f.config_json)


def test_the_alarm_path_is_the_mdi_package_string() -> None:
    """The instrument: the ``mdiAlarm`` copy parses to the path commands of
    an alarm clock (two rings, the hands, two bells), and a reader matching
    it tells it from a respelled copy of itself (equal) and from another
    icon (not equal)."""
    tokens = mdi.path_tokens(mdi.ALARM_PATH)
    commands = [t for t in tokens if isinstance(t, str)]
    assert commands.count("M") == 5
    assert commands[-1] == "Z"
    assert mdi.same_path(mdi.ALARM_PATH, mdi.ALARM_PATH.replace(",", " "))
    assert not mdi.same_path(mdi.ALARM_PATH, mdi.SUNSET_UP_PATH)


def test_instrument_finds_only_a_drawn_alarm_icon() -> None:
    """The instrument: an element carrying ``mdi:alarm`` that draws the path is
    an alarm icon (whatever the attribute's name, the outermost of nested
    carriers once); one carrying the name alone, one drawing another icon, or
    one hidden, is not."""
    d = mdi.ALARM_PATH
    markup = (
        '<div class="outer-clock">'
        '<div class="a" data-icon="mdi:alarm"><svg icon="mdi:alarm">'
        f'<title>Wake-up alarm 6:30</title><path d="{d}"></path></svg></div>'
        '<div class="b" data-icon="mdi:alarm"></div>'
        f'<div class="c" data-icon="mdi:alarm"><svg><path d="{mdi.CAR_PATH}">'
        "</path></svg></div>"
        '<div class="d" style="display: none" data-icon="mdi:alarm"><svg>'
        f'<path d="{d}"></path></svg></div>'
        "</div>"
    )
    root = rt.parse_html(markup)
    frame = rt.Frame("2031-02-12T05:00:00+01:00", None, root, ())
    (dial,) = [e for e in root.iter() if "outer-clock" in e.classes]
    found = alarm_carriers(frame, dial)
    assert [e.attrs.get("class") for e in found] == ["a"]
    assert "Wake-up alarm 6:30" in trips.tooltip_within(found[0], dial)
