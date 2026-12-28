"""The day and night line of the sectograph card (``custom:sectograph-card``).

One line in the outer 6 px of the rim is gold from sunrise to sunset and indigo
from dusk to dawn, all the dial day's times from ``sun.sun``; each twilight is
a gap with a dim gold dot in it. ``sectograph_card_ink`` reads it.

``sun.sun`` carries ``next_dawn``, ``next_rising``, ``next_setting`` and
``next_dusk`` (UTC ISO), each already tomorrow's once today's has passed. Every
row states the dial day's true times (civil dawn and dusk from the NOAA solar
equations for central Berlin), which move by about two minutes a day; across a
daylight-saving change tomorrow's wall-clock time is an hour away from today's,
so only the card's absolute 24-hour back-stepping places them within 5 minutes.

Angles are degrees clockwise from 00:00 at the top; 5 minutes is 1.25
degrees.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_runtime as rt
from tests import test_sectograph_card_refresh as refresh
from tests import test_sectograph_card_sun as sun
from tests.sectograph_card_ink import Ink, across, along, same, sizes, stretches

TOLERANCE_DEG = 1.25
# The line's circle, px in from the dial's edge.
LINE_PX = 23
DOT_MAX_DEG = 3


@dataclass(frozen=True)
class Sky:
    """The dial day's true dawn, sunrise, sunset and dusk (ISO); dawn and
    dusk are ``None`` when the two lines must meet at sunrise and sunset."""

    rise: str
    set: str
    dawn: str | None = None
    dusk: str | None = None

    def edges(self) -> list[float]:
        """The angles, from noon round to noon, where a line ends or
        starts."""
        rise, set_ = sun.clock_angle(self.rise), sun.clock_angle(self.set)
        dusk = sun.clock_angle(self.dusk) if self.dusk else set_
        dawn = sun.clock_angle(self.dawn) if self.dawn else rise
        return [set_, dusk, dawn + 360, rise + 360]


def line_failures(frame: rt.Frame, sky: Sky) -> list[str]:
    """Gold by day and indigo by night, 3:1 apart, the indigo 2:1 from the
    dial, each end within 5 minutes, and a dot in the middle of each
    twilight."""
    ink = Ink(frame)
    radius = ink.half - LINE_PX
    found = stretches(lambda a: not ink.bare(a, radius), 180, 540, 0.25)
    lines = [f for f in found if f[1] - f[0] > DOT_MAX_DEG]
    dots = [(a + b) / 2 for a, b in found if b - a <= DOT_MAX_DEG]
    if len(lines) != 3:
        return [f"{len(lines)} lines from noon to noon, want 3: {found}"]
    set_, dusk, dawn, rise = sky.edges()
    out = [
        f"a line ends at {got % 360:.2f} deg, not {want % 360:.2f}"
        for got, want in zip(
            (lines[0][1], *lines[1], lines[2][0]), sky.edges(), strict=True
        )
        if abs(got - want) > TOLERANCE_DEG
    ]
    middles = [(set_ + dusk) / 2, (dawn + rise) / 2] if sky.dawn else []
    if dots != pytest.approx(middles, abs=TOLERANCE_DEG):
        out.append(f"dots at {dots}, want {middles}")
    gold, indigo = ink.at(180, radius), ink.at((dusk + dawn) / 2, radius)
    for name, color, (low, high) in (
        ("day", gold, (30, 60)), ("night", indigo, (225, 265)),
    ):  # fmt: skip
        hue, saturation, _ = rt.hsl(color)
        if not (low <= hue <= high and saturation >= 0.35):
            out.append(f"the {name} is {rt.describe_color(color)}")
    if rt.contrast(gold, indigo) < 3:
        out.append(f"day and night are {rt.contrast(gold, indigo):.2f}:1")
    if rt.contrast(indigo, ink.surface(radius)) < 2:
        out.append("the night is under 2:1 against the dial")
    return out


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------


def errand_scenario(
    now: str, sky: rt.State | None, config: dict[str, object] | None = None
) -> rt.Scenario:
    return sun.scenario(
        sun.errand_day(now[:10]),
        now,
        [] if sky is None else [sky],
        config,
    )


@dataclass(frozen=True)
class SkyDay:
    """A card set up at *now* with ``sun.sun`` as it reads then (*state*)
    and the dial day's true times (*sky*)."""

    id: str
    now: str
    state: rt.State
    sky: Sky


FEB = Sky(fx.SUNRISE, fx.SUNSET, fx.DAWN, fx.DUSK)
# 2026-10-24 (CEST), the eve of the autumn change; 2026-10-25, the 25-hour
# change day (CET from 03:00); its next day.
OCT_24 = Sky(
    "2026-10-24T07:47:48+02:00",
    "2026-10-24T17:52:27+02:00",
    "2026-10-24T07:12:35+02:00",
    "2026-10-24T18:27:37+02:00",
)
OCT_24_UTC = (
    "2026-10-24T05:12:35+00:00",
    "2026-10-24T05:47:48+00:00",
    "2026-10-24T15:52:27+00:00",
    "2026-10-24T16:27:37+00:00",
)
OCT_25 = Sky(
    "2026-10-25T06:49:37+01:00",
    "2026-10-25T16:50:23+01:00",
    "2026-10-25T06:14:18+01:00",
    "2026-10-25T17:25:40+01:00",
)
OCT_25_UTC = (
    "2026-10-25T05:14:18+00:00",
    "2026-10-25T05:49:37+00:00",
    "2026-10-25T15:50:23+00:00",
    "2026-10-25T16:25:40+00:00",
)
OCT_26_UTC = (
    "2026-10-26T05:16:01+00:00",
    "2026-10-26T05:51:26+00:00",
    "2026-10-26T15:48:21+00:00",
    "2026-10-26T16:23:44+00:00",
)
# 2027-03-27 (CET), the eve of the spring change; 2027-03-28, the 23-hour
# change day (CEST from 02:00); its next day.
MAR_27 = Sky(
    "2027-03-27T05:53:18+01:00",
    "2027-03-27T18:31:21+01:00",
    "2027-03-27T05:18:59+01:00",
    "2027-03-27T19:05:48+01:00",
)
MAR_27_UTC = (
    "2027-03-27T04:18:59+00:00",
    "2027-03-27T04:53:18+00:00",
    "2027-03-27T17:31:21+00:00",
    "2027-03-27T18:05:48+00:00",
)
MAR_28 = Sky(
    "2027-03-28T06:50:57+02:00",
    "2027-03-28T19:33:06+02:00",
    "2027-03-28T06:16:34+02:00",
    "2027-03-28T20:07:37+02:00",
)
MAR_28_UTC = (
    "2027-03-28T04:16:34+00:00",
    "2027-03-28T04:50:57+00:00",
    "2027-03-28T17:33:06+00:00",
    "2027-03-28T18:07:37+00:00",
)
MAR_29_UTC = (
    "2027-03-29T04:14:09+00:00",
    "2027-03-29T04:48:36+00:00",
    "2027-03-29T17:34:52+00:00",
    "2027-03-29T18:09:27+00:00",
)


def _sky_state(
    today: tuple[str, str, str, str],
    tomorrow: tuple[str, str, str, str],
    passed: int,
    state: str = "below_horizon",
) -> rt.State:
    """``sun.sun`` once the first *passed* of dawn, rising, setting and
    dusk have passed: those name tomorrow's time."""
    dawn, rising, setting, dusk = (
        tomorrow[i] if i < passed else today[i] for i in range(4)
    )
    return fx.sky_state(dawn, rising, setting, dusk, state)


FEB_TODAY = (fx.DAWN_UTC, fx.SUNRISE_UTC, fx.SUNSET_UTC, fx.DUSK_UTC)
FEB_TOMORROW = (
    fx.NEXT_DAWN_UTC,
    fx.NEXT_SUNRISE_UTC,
    fx.NEXT_SUNSET_UTC,
    fx.NEXT_DUSK_UTC,
)

FEB_STATE = _sky_state(FEB_TODAY, FEB_TOMORROW, 0)

SKY_DAYS = [
    SkyDay(
        "before_dawn", fx.at(5), _sky_state(FEB_TODAY, FEB_TOMORROW, 0), FEB
    ),
    SkyDay(
        "within_dawn_twilight",
        fx.at(7, 10),
        _sky_state(FEB_TODAY, FEB_TOMORROW, 1),
        FEB,
    ),
    SkyDay(
        "day",
        fx.at(12),
        _sky_state(FEB_TODAY, FEB_TOMORROW, 2, "above_horizon"),
        FEB,
    ),
    SkyDay(
        "within_dusk_twilight",
        fx.at(17, 30),
        _sky_state(FEB_TODAY, FEB_TOMORROW, 3),
        FEB,
    ),
    SkyDay("night", fx.at(21), _sky_state(FEB_TODAY, FEB_TOMORROW, 4), FEB),
    SkyDay(
        "autumn_change_eve_day",
        "2026-10-24T12:00:00+02:00",
        _sky_state(OCT_24_UTC, OCT_25_UTC, 2, "above_horizon"),
        OCT_24,
    ),
    SkyDay(
        "autumn_change_eve_night",
        "2026-10-24T21:00:00+02:00",
        _sky_state(OCT_24_UTC, OCT_25_UTC, 4),
        OCT_24,
    ),
    SkyDay(
        "autumn_change_day_before_dawn",
        "2026-10-25T05:00:00+01:00",
        _sky_state(OCT_25_UTC, OCT_26_UTC, 0),
        OCT_25,
    ),
    SkyDay(
        "autumn_change_day_night",
        "2026-10-25T20:00:00+01:00",
        _sky_state(OCT_25_UTC, OCT_26_UTC, 4),
        OCT_25,
    ),
    SkyDay(
        "spring_change_eve_day",
        "2027-03-27T12:00:00+01:00",
        _sky_state(MAR_27_UTC, MAR_28_UTC, 2, "above_horizon"),
        MAR_27,
    ),
    SkyDay(
        "spring_change_eve_night",
        "2027-03-27T21:00:00+01:00",
        _sky_state(MAR_27_UTC, MAR_28_UTC, 4),
        MAR_27,
    ),
    SkyDay(
        "spring_change_day_before_jump",
        "2027-03-28T01:30:00+01:00",
        _sky_state(MAR_28_UTC, MAR_29_UTC, 0),
        MAR_28,
    ),
    SkyDay(
        "spring_change_day_night",
        "2027-03-28T21:00:00+02:00",
        _sky_state(MAR_28_UTC, MAR_29_UTC, 4),
        MAR_28,
    ),
]


# ---------------------------------------------------------------------------
# Day, night and twilight
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("row", SKY_DAYS, ids=[r.id for r in SKY_DAYS])
def test_the_line_shows_day_and_night(row: SkyDay) -> None:
    """Criterion 6, before dawn, in each twilight, by day and at night, on the
    eves of both daylight-saving changes and on both change days."""
    frame = sun.render_ok(errand_scenario(row.now, row.state))
    assert line_failures(frame, row.sky) == []


def _day_card(width: int, forecast: bool) -> Ink:
    """A card with the dial day's exact sun times."""
    fixture = fx.WEATHER_DAY
    scenario = replace(
        fixture.scenario(), width=width, states=(FEB_STATE, fx.weather_state())
    )
    if not forecast:
        scenario = replace(scenario, weather=None, config_json="{}")
    return Ink(sun.render_ok(scenario))


@pytest.mark.parametrize("width", [380, 280])
def test_the_line_is_5_px_wide_with_round_ends(width: int) -> None:
    """Criterion 6: inside the rim's outer 6 px, its ends at the times, and
    the same with and without a forecast."""
    ink, plain = (_day_card(width, forecast) for forecast in (True, False))
    half = ink.half
    ((low, high),) = along(plain, 180, _gold, half - 30, half - 15)
    assert high - low == pytest.approx(5, abs=0.5)
    assert half - 26.1 <= low and high <= half - 19.9, "outside its 6 px"
    middle = (low + high) / 2
    px = math.degrees(1 / middle)
    for edge, side in zip(FEB.edges(), (-1, 1, -1, 1), strict=True):
        # How many px after its time the line begins, at three radii.
        inner, own, outer = (
            next(k / 20 for k in range(-60, 120)
                 if not plain.bare(edge + side * k / 20 * px, radius))
            for radius in (middle - 2, middle, middle + 2)
        )  # fmt: skip
        assert own == pytest.approx(0, abs=0.5), "not at its time"
        assert min(inner, outer) >= own + 0.6, "a square end"
    for k in range(144):
        for at in (half - 20.5, middle, half - 25.5):
            assert same(ink.at(2.5 * k, at), plain.at(2.5 * k, at))


def test_a_twilight_has_a_small_dim_dot_if_it_fits() -> None:
    """Criterion 6: gold, dimmer than the line; none in a twilight of 3
    minutes."""
    ink = _day_card(380, False)
    middle, radius = sum(FEB.edges()[:2]) / 2, ink.half - LINE_PX
    dot, line = ink.at(middle, radius), ink.at(180, radius)
    dim = rt.relative_luminance(dot)
    low, high = (rt.relative_luminance(c) for c in (ink.surface(radius), line))
    assert 2 * low < dim < high / 2, f"{dot.hex()} is not dim"
    assert 25 <= rt.hsl(dot)[0] <= 60, rt.describe_color(dot)
    (width,) = sizes(across(ink, middle, radius, lambda c: same(c, dot)))
    assert 1 <= width <= 3.5
    short = noon_sky(dawn="2031-02-13T06:26:03+00:00")
    ink = Ink(sun.render_ok(errand_scenario(NOON, short)))
    rise = sun.clock_angle(fx.SUNRISE)
    found = stretches(lambda a: not ink.bare(a, radius), rise - 4, rise + 4)
    assert len(found) == 2, f"a dot in a gap of 2 px: {found}"


def _gold(color: rt.Color) -> bool:
    hue, saturation, light = rt.hsl(color)
    return 30 <= hue <= 60 and saturation >= 0.5 and light >= 0.35


# ---------------------------------------------------------------------------
# No twilight, or no line at all
# ---------------------------------------------------------------------------

NOON = fx.at(12)
NOON_TODAY = (fx.NEXT_DAWN_UTC, fx.NEXT_SUNRISE_UTC, fx.SUNSET_UTC, fx.DUSK_UTC)


def noon_sky(
    dawn: object = NOON_TODAY[0],
    dusk: object = NOON_TODAY[3],
    *,
    rising: object = NOON_TODAY[1],
    setting: object = NOON_TODAY[2],
    omit: Sequence[str] = (),
) -> rt.State:
    """``sun.sun`` at noon on the dial day, with some value replaced."""
    return fx.sky_state(dawn, rising, setting, dusk, "above_horizon", omit=omit)


@dataclass(frozen=True)
class Fallback:
    id: str
    state: rt.State


SWITCHES = [
    Fallback("dawn_missing", noon_sky(omit=["next_dawn"])),
    Fallback("dusk_missing", noon_sky(omit=["next_dusk"])),
    Fallback("both_missing", noon_sky(omit=["next_dawn", "next_dusk"])),
    Fallback("dawn_not_a_timestamp", noon_sky(dawn="first light")),
    Fallback("dusk_empty", noon_sky(dusk="")),
    # new Date(null) is the 1970 epoch, a valid Date.
    Fallback("dawn_null", noon_sky(dawn=None)),
    Fallback("dusk_month_13", noon_sky(dusk="2031-13-12T16:48:42+00:00")),
    # Dawn at 08:00, after the 07:31 sunrise.
    Fallback("dawn_after_sunrise", noon_sky(dawn="2031-02-13T07:00:00+00:00")),
    # Dusk at 16:50, before the 17:13 sunset.
    Fallback("dusk_before_sunset", noon_sky(dusk="2031-02-12T15:50:00+00:00")),
    # Dusk at 00:30 on the dial day, before dawn.
    Fallback("dusk_before_dawn", noon_sky(dusk="2031-02-13T23:30:00+00:00")),
    # Not a timestamp, though the browser's Date parser reads it as
    # 2001-05-01 06:00 local (CEST), which steps back to 05:00 on the dial
    # day, before sunrise.
    Fallback("dawn_lenient_date", noon_sky(dawn="Sunday 5 06:00")),
]


def _control() -> rt.Frame:
    return sun.render_ok(errand_scenario(NOON, noon_sky()))


@pytest.mark.parametrize("row", SWITCHES, ids=[r.id for r in SWITCHES])
def test_without_usable_twilight_the_lines_meet(row: Fallback) -> None:
    """Criterion 6: when dawn or dusk is missing, invalid or out of order but
    rising and setting are valid, the two lines meet at sunrise and sunset with
    a gap of about 2 px."""
    frame = sun.render_ok(errand_scenario(NOON, row.state))
    sky = Sky(fx.SUNRISE, fx.SUNSET)
    assert line_failures(frame, sky) == []
    ink = Ink(frame)
    radius = ink.half - LINE_PX
    for at in sky.edges()[::2]:
        (_, end), (start, _) = stretches(
            lambda a: not ink.bare(a, radius), at - 3, at + 3
        )
        gap = math.radians(start - end) * radius
        assert gap == pytest.approx(2, abs=0.75), f"{gap:.2f} px at {at:.2f}"


@dataclass(frozen=True)
class Bare:
    id: str
    state: rt.State | None
    config: dict[str, object] | None = None


UNCOLORED = [
    Bare("no_sun_entity", None),
    Bare(
        "sun_unavailable",
        rt.State(fx.SUN_ENTITY, "unavailable", '{"friendly_name": "Sun"}'),
    ),
    Bare("rising_missing", noon_sky(omit=["next_rising"])),
    Bare("setting_missing", noon_sky(omit=["next_setting"])),
    Bare("rising_not_a_timestamp", noon_sky(rising="soon after dawn")),
    Bare("setting_empty", noon_sky(setting="")),
    Bare("rising_null", noon_sky(rising=None)),
    Bare("setting_month_13", noon_sky(setting="2031-13-12T16:12:46+00:00")),
    Bare("show_sun_false", noon_sky(), {"show_sun": False}),
]


@pytest.mark.parametrize("row", UNCOLORED, ids=[r.id for r in UNCOLORED])
def test_without_rising_or_setting_there_is_no_line(row: Bare) -> None:
    """When rising or setting is missing or invalid, or the card sets
    ``show_sun: false``, no line shows, even with valid dawn and dusk. The
    control (all four valid) shows one, so the absence is the card's
    decision."""
    assert line_failures(_control(), FEB) == [], "control: no line"
    ink = Ink(sun.render_ok(errand_scenario(NOON, row.state, row.config)))
    places = [(a, ink.half - px) for a in range(360) for px in (21, 23, 25)]
    assert [place for place in places if not ink.bare(*place)] == []


# ---------------------------------------------------------------------------
# The new day's line and sun icons within a minute
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Rollover:
    """The last frames of an old dial day and the first minute of the next,
    across a daylight-saving change, with ``sun.sun`` naming the new day's
    times throughout (all four passed on the old day, none yet on the new). The
    old day shows them 24 hours earlier, an hour off on the wall clock."""

    id: str
    frames: tuple[str, ...]
    state: rt.State
    old: Sky
    new: Sky


ROLLOVERS = [
    Rollover(
        "autumn",
        (
            "2026-10-24T23:50:00+02:00",
            "2026-10-24T23:59:50+02:00",
            "2026-10-25T00:00:05+02:00",
            "2026-10-25T00:00:30+02:00",
            "2026-10-25T00:00:45+02:00",
            "2026-10-25T00:01:00+02:00",
        ),
        fx.sky_state(*OCT_25_UTC),
        OCT_24,
        OCT_25,
    ),
    Rollover(
        "spring",
        (
            "2027-03-27T23:50:00+01:00",
            "2027-03-27T23:59:50+01:00",
            "2027-03-28T00:00:05+01:00",
            "2027-03-28T00:00:30+01:00",
            "2027-03-28T00:00:45+01:00",
            "2027-03-28T00:01:00+01:00",
        ),
        fx.sky_state(*MAR_28_UTC),
        MAR_27,
        MAR_28,
    ),
]


def _rolled(row: Rollover) -> rt.Rendered:
    events = (
        rt.Calendar(
            refresh.HOUSEHOLD,
            (
                fx.ev(
                    "Fixture Old Day",
                    row.frames[0][:11] + "10:00:00" + row.frames[0][19:],
                    row.frames[0][:11] + "11:00:00" + row.frames[0][19:],
                ),
            ),
        ),
    )
    return refresh.open_card(events, row.frames, (row.state,))


@pytest.mark.parametrize("row", ROLLOVERS, ids=[r.id for r in ROLLOVERS])
def test_the_new_days_line_and_sun_icons_show_within_a_minute(
    row: Rollover,
) -> None:
    """With the card left open across midnight, by 00:01 the line and the sun
    icons show the new dial day's times (an hour later on the wall clock across
    the daylight-saving change), and just before midnight the old day's (the
    control)."""
    rendered = _rolled(row)
    assert rendered.errors() == []
    failures = []
    for at, sky in ((row.frames[1], row.old), (row.frames[-1], row.new)):
        frame = rendered.frame(at)
        failures += [f"{at}: {f}" for f in line_failures(frame, sky)]
        failures += [
            f"{at}: {f}" for f in sun.angle_failures(frame, sky.rise, sky.set)
        ]
    assert failures == []


def test_the_rollover_rows_are_an_hour_apart_on_the_wall_clock() -> None:
    """The rollover rows discriminate: each old and new time differ by
    about an hour of wall-clock angle, far outside the 5-minute
    tolerance."""
    for row in ROLLOVERS:
        for name in ("dawn", "rise", "set", "dusk"):
            old = sun.clock_angle(getattr(row.old, name))
            new = sun.clock_angle(getattr(row.new, name))
            assert abs(abs(new - old) - 15) <= 1, (row.id, name)
