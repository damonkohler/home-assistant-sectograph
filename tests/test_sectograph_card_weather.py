"""The weather stripes of the sectograph card (``custom:sectograph-card``).

With a ``weather_entity`` whose hourly forecast holds hours of the dial day
that have not ended, the sky band's inner 12 px, the weather band, hold two
width graphs: from the band's middle, each forecast hour fills its arc outward
by its temperature and inward by its chance of rain, coloured by temperature
hue and by precipitation contrast against the gutter; every arc with no such
hour, and every missing value, shows the gutter's dark colour;
without a usable forecast the sky band is the day/night stripe alone. The card
holds one ``weather/subscribe_forecast`` subscription through
``hass.connection`` while it is on the page and follows it within a minute.

What is checked where:

* here, offline, through the card's own module
  (``tests/sectograph_card_runtime.py``, whose fake ``hass.connection``
  answers the subscription): which colours the sky band paints over each
  hour's arc, their hue and contrast, how wide each hour's two fills are, the
  dark arcs, the card that shows no weather, and the subscription's life
  (``Frame.held()``);
* by the browser fixture render (``tests/sectograph_fixture_render.mjs``,
  the ``weather`` verdicts) on ``sectograph_card_fixtures.WEATHER_FIXTURES``:
  the day/night stripe, at least 5 px wide, inside the gutter, and the fills
  inward of it as painted: their widths, their colours and the ticks' 3:1
  contrast over each.

How the sky band's colours are read here (no class name is required of a
stripe): every painter inside the dial (``.outer-clock``) other than the named
ones (event wedges, "+N" marks, continuation markers, sun markers, travel
icons, the alarm icon, tick marks, the hour hand, the center display, all-day
badges, and any 24-unit icon ``<svg>``), read the way the rim tests read a
``.rim``: a ``conic-gradient()`` background layer (or of
``::before``/``::after``), turned by CSS ``rotate()``, or an SVG ``<path>``'s
fill over the arc it covers about its ``<svg>``'s ``viewBox`` center. At a dial
angle the *sky colours* are every colour those painters paint there; the
*weather colours* are the sky colours less the gutter's dark colour and less
the sky colours of the same card without ``weather_entity`` (its day/night
stripe). With one value held constant across the day, that value's stripe shows
one colour over every hour, so the other stripe's colour per hour is what
remains.

Angles are degrees clockwise from 00:00 at the top; 5 minutes is 1.25
degrees, so an hour's arc is read inside its edges by that much.
"""

from __future__ import annotations

import colorsys
import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_runtime as rt
from tests import test_sectograph_card_alarm as alarm_tests
from tests import test_sectograph_card_rim as rim
from tests import test_sectograph_card_sun as sun

STEP_DEG = 0.25
EDGE_DEG = 1.25
HOUR_DEG = 15.0

COLD_HUE = 240.0
HOT_HUE = 0.0
COLD_C = -10.0
HOT_C = 30.0
HUE_TOLERANCE = 1.0
HUE_SLACK = 0.5
FULL_CHANCE_CONTRAST = 2.0
CONTRAST_SLACK = 0.01
MIN_SATURATION = 0.05
# The card's other named painters, none of which is a stripe.
KNOWN_CLASSES = frozenset(
    [
        "event",
        rt.OVERFLOW_MARK_CLASS,
        rt.MARKER_CLASS,
        rt.SUN_MARKER_CLASS,
        "travel-icon",
        "marking",
        "hand",
        "wrapper",
        "full-day-event",
        # The weather marks, in the gutter.
        "weather-mark",
    ]
)
_ICON_VIEWBOX = re.compile(r"^\s*0[\s,]+0[\s,]+24[\s,]+24\s*$")
CONSTANT_CHANCE = 60
CONSTANT_TEMPERATURE = 10
DAY_ISO = "2031-02-12"


# ---------------------------------------------------------------------------
# Reading the sky band
# ---------------------------------------------------------------------------


def _icon_svg(node: rt.Element) -> bool:
    raw = node.attrs.get("viewbox") or node.attrs.get("viewBox") or ""
    return node.tag == "svg" and bool(_ICON_VIEWBOX.match(raw))


def _named_painter(el: rt.Element) -> bool:
    """*el* belongs to one of the named painters (or is an icon)."""
    for node in el.chain():
        if node.is_host:
            continue
        if KNOWN_CLASSES & node.classes:
            return True
        if alarm_tests._carries_alarm(node) or _icon_svg(node):
            return True
    return False


def sky_elements(frame: rt.Frame) -> list[rt.Element]:
    """What may paint the sky band: every visible element in the dial but
    the named painters, bottom first."""
    (dial,) = frame.dials
    return [
        el
        for el in dial.iter()
        if not el.is_host and not _named_painter(el) and frame.visible(el)
    ]


def sky_painters(frame: rt.Frame) -> list[rim.Painter]:
    """The colours *sky_elements* paint, by dial angle, bottom first."""
    out: list[rim.Painter] = []
    for el in sky_elements(frame):
        if geo.owning_svg(el) is None:
            out += rim._css_painters(frame, el)
        elif el.tag == "path":
            try:
                out += rim._svg_painters(frame, el)
            except rt.HarnessError as e:
                if "paints no path" not in str(e):
                    raise
    return out


def distinct(colors: Sequence[rt.Color]) -> list[rt.Color]:
    out: list[rt.Color] = []
    for c in colors:
        if not any(rim.same(c, k) for k in out):
            out.append(c)
    return out


def sky_colors(frame: rt.Frame) -> list[list[rt.Color]]:
    """The sky colours every ``STEP_DEG`` round the dial, at the middle of
    each step."""
    painters = sky_painters(frame)
    out = []
    for k in range(round(360 / STEP_DEG)):
        angle = (k + 0.5) * STEP_DEG
        colors = [c for p in painters if (c := p(angle)) is not None]
        out.append(distinct(colors))
    return out


def gutter_dark(frame: rt.Frame) -> rt.Color:
    """The gutter's dark colour: the dial's own background."""
    (dial,) = frame.dials
    _, color = rt.background_of(frame.cascade.computed(dial))
    parsed = rt.parse_color(color) if color else None
    if parsed is not None and parsed.a > 0:
        return parsed
    return frame.backdrop(dial)


def weather_colors(frame: rt.Frame, control: rt.Frame) -> list[list[rt.Color]]:
    """The weather colours every ``STEP_DEG``: *frame*'s sky colours less
    the gutter's dark colour and less *control*'s sky colours there."""
    dark = gutter_dark(frame)
    out = []
    for colors, plain in zip(
        sky_colors(frame), sky_colors(control), strict=True
    ):
        out.append(
            [
                c
                for c in colors
                if not rim.same(c, dark)
                and not any(rim.same(c, k) for k in plain)
            ]
        )
    return out


def hour_samples(
    profile: Sequence[list[rt.Color]], hour: int
) -> list[tuple[float, list[rt.Color]]]:
    """The samples of *profile* inside the arc of wall-clock *hour* by
    ``EDGE_DEG``."""
    lo, hi = hour * HOUR_DEG + EDGE_DEG, (hour + 1) * HOUR_DEG - EDGE_DEG
    return [
        ((k + 0.5) * STEP_DEG, colors)
        for k, colors in enumerate(profile)
        if lo <= (k + 0.5) * STEP_DEG <= hi
    ]


def same_set(a: Sequence[rt.Color], b: Sequence[rt.Color]) -> bool:
    return len(a) == len(b) and all(any(rim.same(x, y) for y in b) for x in a)


def _describe(colors: Sequence[rt.Color]) -> str:
    return "{" + ", ".join(c.hex() for c in colors) + "}"


def steady(
    profile: Sequence[list[rt.Color]], hour: int
) -> tuple[list[rt.Color], list[str]]:
    """The one set of weather colours over *hour*'s arc, or why there is
    none."""
    samples = hour_samples(profile, hour)
    first = samples[0][1]
    off = [(a, c) for a, c in samples if not same_set(c, first)]
    if off:
        a, c = off[0]
        return first, [
            f"hour {hour:02d}: weather colours {_describe(first)} at "
            f"{samples[0][0]:.2f} deg but {_describe(c)} at {a:.2f} deg"
        ]
    return first, []


def hour_sets(frame: rt.Frame, control: rt.Frame) -> list[list[rt.Color]]:
    """Each wall-clock hour's steady weather colours (asserting each is
    steady over its arc)."""
    profile = weather_colors(frame, control)
    out, failures = [], []
    for hour in range(24):
        colors, why = steady(profile, hour)
        out.append(colors)
        failures += why
    assert failures == [], failures[:6]
    return out


def shows_weather(frame: rt.Frame, control: rt.Frame) -> bool:
    return any(colors for colors in weather_colors(frame, control))


# ---------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------


def render_frames(scenario: rt.Scenario) -> rt.Rendered:
    rendered = rt.render(scenario)
    assert rendered.errors() == [], rendered.errors()
    errors = [c["text"] for c in rendered.console if c["level"] == "error"]
    assert errors == [], errors
    for frame in rendered.frames:
        assert len(frame.dials) == 1, f"no dial at {frame.now}"
    return rendered


def render_ok(scenario: rt.Scenario) -> rt.Frame:
    (frame,) = render_frames(scenario).frames
    return frame


def _forecasts(*timeline: tuple[str | None, str]) -> tuple[rt.Forecast, ...]:
    return tuple(rt.Forecast(since, text) for since, text in timeline)


def weather_scenario(
    forecast: str | None = None,
    *,
    now: str = fx.at(0, 30),
    frames: Sequence[str] | None = None,
    config: dict[str, object] | None = None,
    states: Sequence[rt.State] | None = None,
    timeline: Sequence[tuple[str | None, str]] | None = None,
    subscribe: Sequence[rt.Subscribe] = (),
    strays: Sequence[rt.Stray] = (),
    frame_steps: Sequence[rt.FrameStep] = (),
    calendars: tuple[rt.Calendar, ...] | None = None,
    also: Sequence[str] = (),
    events: bool = True,
    width: int | None = None,
) -> rt.Scenario:
    """A card at *now* on that day's errands with the dial day's true sun
    times (unless *states* says otherwise), naming the fixture weather
    entity (unless *config* says otherwise), whose subscription sends
    *forecast* (or the *timeline* of forecasts); the fake connection also
    serves the *also* entities and, with *events*, fires ``ready``."""
    if states is None:
        states = (fx.weather_state(), fx._WEATHER_SKY)
    if timeline is None:
        timeline = [(None, forecast if forecast is not None else "null")]
    return rt.Scenario(
        calendars if calendars is not None else sun.errand_day(now[:10]),
        tuple(frames) if frames is not None else (now,),
        None,
        tuple(states),
        json.dumps(fx.WEATHER_CONFIG if config is None else config),
        frame_steps=tuple(frame_steps),
        weather=rt.Weather(
            fx.WEATHER_ENTITY,
            _forecasts(*timeline),
            tuple(subscribe),
            tuple(strays),
            tuple(also),
            events,
        ),
        width=width,
    )


def without_weather(scenario: rt.Scenario) -> rt.Scenario:
    """The same card at its first instant with no ``weather_entity``: its
    sky band is the day/night stripe alone."""
    config = json.loads(scenario.config_json)
    config.pop("weather_entity", None)
    return rt.Scenario(
        scenario.calendars,
        scenario.frames[:1],
        None,
        scenario.states,
        json.dumps(config),
    )


def control_of(scenario: rt.Scenario, now: str | None = None) -> rt.Frame:
    plain = without_weather(scenario)
    if now is not None:
        plain = rt.Scenario(
            plain.calendars, (now,), None, plain.states, plain.config_json
        )
    return render_ok(plain)


def day_forecast(
    temperatures: Sequence[object], chances: Sequence[object]
) -> str:
    return json.dumps(hourly_from(fx.DAY_START_UTC, temperatures, chances))


def hourly_from(
    first: str, temperatures: Sequence[object], chances: Sequence[object]
) -> list[dict[str, object]]:
    return fx.hourly(first, temperatures, chances)


def assert_shows_weather(frame: rt.Frame, control: rt.Frame, what: str) -> None:
    assert shows_weather(frame, control), (
        f"{what}: the sky band shows no weather colour at {frame.now} (no "
        "painter but the day/night stripe's colours it)"
    )


def _later(text: str, seconds: int) -> str:
    return (
        datetime.fromisoformat(text) + timedelta(seconds=seconds)
    ).isoformat()


# ---------------------------------------------------------------------------
# The two stripes
# ---------------------------------------------------------------------------

DAY_SCENARIO = weather_scenario(fx.day_forecast())


def test_each_forecast_hour_colours_its_arc_of_both_weather_stripes() -> None:
    """With a forecast hour for every hour of the day, none ended, each hour's
    arc (read 5 minutes inside its edges) shows one temperature colour and,
    unless its chance is 0 %, one precipitation colour, the same all along it;
    neighbouring hours, which differ in both values, differ in both colours, so
    each arc's edges lie within 5 minutes of the hour's."""
    frame = render_ok(DAY_SCENARIO)
    control = control_of(DAY_SCENARIO)
    assert_shows_weather(frame, control, "a full day of forecast hours")
    sets = hour_sets(frame, control)
    failures = []
    for hour, colors in enumerate(sets):
        p = fx.chance(fx.DAY_CHANCES[hour])
        want = 1 + (p is not None and p > 0)
        if len(colors) != want:
            failures.append(
                f"hour {hour:02d} ({fx.DAY_TEMPERATURES[hour]} °C, {p} %): "
                f"{len(colors)} weather colours {_describe(colors)}, want {want}"
            )
    for hour in range(23):
        shared = [
            c for c in sets[hour] if any(rim.same(c, k) for k in sets[hour + 1])
        ]
        if shared:
            failures.append(
                f"hours {hour:02d} and {hour + 1:02d} share {_describe(shared)}"
            )
    assert failures == [], failures[:6]


def test_the_day_night_stripe_keeps_its_colours_beside_the_weather() -> None:
    """With the weather stripes shown, every colour the same card paints in its
    sky band without a weather entity (day, night, twilight) is still painted
    at that angle."""
    frame = render_ok(DAY_SCENARIO)
    control = control_of(DAY_SCENARIO)
    assert_shows_weather(frame, control, "a full day of forecast hours")
    missing = []
    for k, (colors, plain) in enumerate(
        zip(sky_colors(frame), sky_colors(control), strict=True)
    ):
        for c in plain:
            if not any(rim.same(c, x) for x in colors):
                missing.append(f"{c.hex()} at {(k + 0.5) * STEP_DEG:.2f} deg")
    assert missing == [], missing[:6]


def _fall_back(forecast: list[dict[str, object]], now: str) -> rt.Scenario:
    return weather_scenario(
        json.dumps(forecast),
        now=now,
        states=(fx.weather_state(),),
        calendars=fx.WEATHER_FALL_BACK.calendars,
    )


def test_the_fall_back_days_repeated_hour_shows_the_later_forecast_hour() -> (
    None
):
    """On the fall-back day the 02:00 arc shows the later of its two forecast
    hours (02:00 CET, 30 °C at 90 %), not the earlier (02:00 CEST, -10 °C at 20
    %): its colours are those another card shows for a lone 30 °C, 90 % hour,
    and not those of a lone -10 °C, 20 % hour."""
    now = fx.WEATHER_FALL_BACK.now
    scenario = fx.WEATHER_FALL_BACK.scenario()
    frame = render_ok(scenario)
    control = control_of(scenario)
    assert_shows_weather(frame, control, "the fall-back day")
    profile = weather_colors(frame, control)
    got, why = steady(profile, 2)
    assert why == []
    # 03:00 CET is 02:00Z: a lone hour there, at each pair of values.
    lone = "2031-10-26T02:00:00+00:00"
    refs = {}
    for name, values in (("later", (30, 90)), ("earlier", (-10, 20))):
        ref = _fall_back(fx.hourly(lone, [values[0]], [values[1]]), now)
        ref_frame = render_ok(ref)
        ref_colors, _ = steady(weather_colors(ref_frame, control_of(ref)), 3)
        assert ref_colors, f"a lone {values} hour shows no weather colour"
        refs[name] = ref_colors
    assert same_set(got, refs["later"]), (
        f"02:00 shows {_describe(got)}, the later hour shows "
        f"{_describe(refs['later'])}, the earlier {_describe(refs['earlier'])}"
    )


def test_show_sun_false_keeps_the_weather_stripes_and_darkens_day_night() -> (
    None
):
    """False``: the weather stripes keep their colours (each hour's as on the
    same card with the sun shown), and no day/night colour shows anywhere (the
    day/night stripe shows the dial's dark colour)."""
    shown = render_ok(DAY_SCENARIO)
    control = control_of(DAY_SCENARIO)
    assert_shows_weather(shown, control, "the card with the sun shown")
    hidden_sc = weather_scenario(
        fx.day_forecast(), config={**fx.WEATHER_CONFIG, "show_sun": False}
    )
    hidden = render_ok(hidden_sc)
    dark = gutter_dark(hidden)
    want = hour_sets(shown, control)
    got_profile = sky_colors(hidden)
    failures = []
    for hour in range(24):
        for angle, colors in hour_samples(got_profile, hour):
            painted = [c for c in colors if not rim.same(c, dark)]
            if not same_set(painted, want[hour]):
                failures.append(
                    f"at {angle:.2f} deg: {_describe(painted)}, want the "
                    f"weather colours {_describe(want[hour])} alone"
                )
                break
    assert failures == [], failures[:6]


# ---------------------------------------------------------------------------
# Which colour a value gets
# ---------------------------------------------------------------------------


def _split(
    sets: Sequence[list[rt.Color]],
) -> tuple[rt.Color | None, list[rt.Color | None]]:
    """With one stripe's value constant, that stripe's colour (common to
    every hour) and, per hour, the other stripe's (``None`` where only the
    common one shows)."""
    common = [
        c for c in sets[0] if all(any(rim.same(c, k) for k in s) for s in sets)
    ]
    assert len(common) <= 1, (
        f"several colours on every hour: {_describe(common)}"
    )
    held = common[0] if common else None
    out: list[rt.Color | None] = []
    for s in sets:
        rest = [c for c in s if held is None or not rim.same(c, held)]
        assert len(rest) <= 1, f"more than one varying colour {_describe(rest)}"
        out.append(rest[0] if rest else None)
    return held, out


def hue_of(color: rt.Color) -> float:
    """The HSL hue in degrees, read -60..300 so red sits at 0."""
    h, _, s = colorsys.rgb_to_hls(color.r / 255, color.g / 255, color.b / 255)
    assert s >= MIN_SATURATION, f"{color.hex()} has no hue (saturation {s:.3f})"
    deg = h * 360
    return deg - 360 if deg > 300 else deg


TEMPERATURE_SCENARIO = weather_scenario(
    day_forecast(fx.DAY_TEMPERATURES, [CONSTANT_CHANCE] * 24)
)


def temperature_colors(scenario: rt.Scenario) -> list[rt.Color | None]:
    frame = render_ok(scenario)
    control = control_of(scenario)
    assert_shows_weather(frame, control, "a day of temperatures")
    _, per_hour = _split(hour_sets(frame, control))
    return per_hour


def test_a_warmer_hour_has_a_hue_no_higher_than_a_colder_one() -> None:
    """For any two forecast hours at t1 < t2 (from -25 to 45 °C, at a constant
    60 % chance), t1's colour has an HSL hue at least as high as t2's."""
    colors = temperature_colors(TEMPERATURE_SCENARIO)
    assert all(c is not None for c in colors), (
        "an hour has no temperature colour"
    )
    hues = [
        (t, hue_of(c))
        for t, c in zip(fx.DAY_TEMPERATURES, colors, strict=True)
        if c
    ]
    failures = [
        f"{t1} °C hue {h1:.1f} < {t2} °C hue {h2:.1f}"
        for t1, h1 in hues
        for t2, h2 in hues
        if t1 < t2 and h1 < h2 - HUE_SLACK
    ]
    assert failures == [], failures[:6]


@pytest.mark.parametrize(
    ("temperature", "hue"),
    [(-25, COLD_HUE), (-15, COLD_HUE), (-10, COLD_HUE),
     (30, HOT_HUE), (35, HOT_HUE), (45, HOT_HUE)],
    ids=lambda v: str(v),
)  # fmt: skip
def test_the_hue_is_blue_at_or_below_minus_10_and_red_at_or_above_30(
    temperature: float, hue: float
) -> None:
    """The hue is 240 degrees (blue) at -10 °C and below and 0 (red) at 30 °C
    and above, clamped at both ends."""
    colors = temperature_colors(TEMPERATURE_SCENARIO)
    color = colors[fx.DAY_TEMPERATURES.index(temperature)]
    assert color is not None, f"no temperature colour at {temperature} °C"
    got = hue_of(color)
    assert abs(got - hue) <= HUE_TOLERANCE, (
        f"{temperature} °C is {color.hex()}, hue {got:.1f}, want {hue}"
    )


def test_fahrenheit_temperatures_are_converted_before_the_hue() -> None:
    """An entity reading in °F colours each hour as an entity reading the same
    temperatures in °C does."""
    fahrenheit = weather_scenario(
        day_forecast(
            [fx.fahrenheit(t) for t in fx.DAY_TEMPERATURES],
            [CONSTANT_CHANCE] * 24,
        ),
        states=(fx.weather_state(unit="°F"), fx._WEATHER_SKY),
    )
    want = temperature_colors(TEMPERATURE_SCENARIO)
    got = temperature_colors(fahrenheit)
    failures = [
        f"{t} °C: {g.hex() if g else None} in °F, {w.hex() if w else None} in °C"
        for t, g, w in zip(fx.DAY_TEMPERATURES, got, want, strict=True)
        if g is None or w is None or not rim.same(g, w)
    ]
    assert failures == [], failures[:6]


CHANCE_SCENARIO = weather_scenario(
    day_forecast([CONSTANT_TEMPERATURE] * 24, fx.DAY_CHANCES)
)


def chance_colors() -> tuple[rt.Color, list[rt.Color | None]]:
    frame = render_ok(CHANCE_SCENARIO)
    control = control_of(CHANCE_SCENARIO)
    assert_shows_weather(frame, control, "a day of precipitation chances")
    return gutter_dark(frame), _split(hour_sets(frame, control))[1]


def test_a_higher_chance_has_at_least_the_contrast_of_a_lower_one() -> None:
    """For any two forecast hours at chances p1 < p2 (each clamped to 0-100 %,
    so -20 % reads as 0 and 130 % as 100), p2's colour has at least the
    contrast against the gutter that p1's has."""
    dark, colors = chance_colors()
    shown = [
        (fx.chance(p), rt.contrast(c, dark) if c is not None else 1.0)
        for p, c in zip(fx.DAY_CHANCES, colors, strict=True)
    ]
    failures = [
        f"{p1} % at {c1:.2f}:1 above {p2} % at {c2:.2f}:1"
        for p1, c1 in shown
        for p2, c2 in shown
        if p1 is not None
        and p2 is not None
        and p1 < p2
        and c2 < c1 - CONTRAST_SLACK
    ]
    assert any(c is not None for c in colors), "no hour shows a chance colour"
    assert failures == [], failures[:6]


@pytest.mark.parametrize("raw", [0, -20], ids=["zero", "below_zero"])
def test_a_zero_chance_shows_the_gutters_dark_colour(raw: int) -> None:
    """An hour at 0 % (or below, clamped) shows the gutter's dark colour on the
    precipitation stripe: no colour but the temperature's paints its arc, while
    a 5 % hour shows one."""
    _, colors = chance_colors()
    assert colors[fx.DAY_CHANCES.index(5)] is not None, "5 % shows no colour"
    hour = fx.DAY_CHANCES.index(raw)
    got = colors[hour]
    assert got is None, (
        f"{raw} % at {hour:02d}:00 paints {got.hex() if got else ''}"
    )


@pytest.mark.parametrize("raw", [100, 130], ids=["full", "above_full"])
def test_a_full_chance_has_at_least_2_to_1_against_the_gutter(raw: int) -> None:
    """A 100 % hour (or above, clamped) is at least 2:1 against the gutter's
    dark colour."""
    dark, colors = chance_colors()
    color = colors[fx.DAY_CHANCES.index(raw)]
    assert color is not None, f"{raw} % shows no colour"
    ratio = rt.contrast(color, dark)
    assert ratio >= FULL_CHANCE_CONTRAST, (
        f"{raw} % is {color.hex()}, {ratio:.2f}:1 against {dark.hex()}"
    )


# ---------------------------------------------------------------------------
# How wide a value fills
# ---------------------------------------------------------------------------

# The sky band lies 20 to 38 px in from the dial's edge and the weather band is
# its inner 12 px, so the two fills meet 32 px in.
MIDDLE_PX = 32
FILL_PX = 6
# The middle of the px that stays dark, the outermost of the weather band, and
# of the innermost and the outermost px of the day/night stripe.
DARK_LINE_PX = 26.5
STRIPE_EDGES_PX = (25.5, 20.5)
DEPTH_STEP_PX = 0.1
WIDTH_TOLERANCE_PX = 0.5
# Read this many px past a full rain fill, so one that runs over shows.
OVERRUN_PX = 2
# What shows at a dial angle and a depth, px in from the dial's edge.
Layer = Callable[[float, float], rt.Color | None]


def _layer(frame: rt.Frame, el: rt.Element, width: int) -> Layer:
    """What *el* paints on a dial *width* px across: an HTML element the size
    of the dial, whole or masked to a ring, or a filled ``<path>`` in an
    ``<svg>`` the size of the dial."""
    paint = frame.paint(el)
    if paint is None:
        return lambda angle, depth: None
    fill, svg = paint.rendered, geo.owning_svg(el)
    if svg is None:
        mask = frame.cascade.computed(el).value("mask") or ""
        edges = [float(v) for v in re.findall(r"100% - ([\d.]+)px", mask)]
        low, high = min(edges, default=0), max(edges, default=width)
        painters = rim._css_painters(frame, el) or [lambda angle: fill]
        assert len(painters) == 1, (
            f"cannot read the {len(painters)} gradients of one <{el.tag}>"
        )
        (painter,) = painters
        return lambda angle, depth: (
            painter(angle) if low <= depth <= high else None
        )
    assert el.tag == "path", f"cannot read what a <{el.tag}> paints"
    shape, (cx, cy) = geo.outline([el]), geo.view_center(svg)

    def path(angle: float, depth: float) -> rt.Color | None:
        r = (width / 2 - depth) * 2 * cx / width
        x = cx + r * math.sin(math.radians(angle))
        y = cy - r * math.cos(math.radians(angle))
        return fill if shape.contains(x, y) else None

    return path


def shown_at(frame: rt.Frame, width: int) -> Callable[[float, float], rt.Color]:
    """The colour that shows at a dial angle and a depth of the sky band."""
    layers = [_layer(frame, el, width) for el in sky_elements(frame)][::-1]

    def shown(angle: float, depth: float) -> rt.Color:
        colors = (layer(angle, depth) for layer in layers)
        return next(c for c in colors if c is not None)

    return shown


def fills(
    shown: Callable[[float, float], rt.Color], dark: rt.Color
) -> tuple[dict[int, float], dict[int, float]]:
    """How many px the weather band is coloured outward and inward from its
    middle, half-way through each hour that shows a colour there; NaN where
    dark lies between a colour and the middle."""
    out: tuple[dict[int, float], dict[int, float]] = ({}, {})
    for hour in range(24):
        angle = (hour + 0.5) * HOUR_DEG
        for side, reach in enumerate((-FILL_PX, FILL_PX + OVERRUN_PX)):
            steps = round(abs(reach) / DEPTH_STEP_PX)
            lit = []
            for k in range(steps):
                depth = MIDDLE_PX + (k + 0.5) * reach / steps
                lit.append(not rim.same(shown(angle, depth), dark))
            if any(lit):
                solid = all(lit[: sum(lit)])
                out[side][hour] = (
                    sum(lit) * DEPTH_STEP_PX if solid else math.nan
                )
    return out


@dataclass(frozen=True)
class Graph:
    """The forecast hours from ``first`` on, and the px each hour fills
    outward and inward at each instant the card is shown."""

    id: str
    first: str
    temperatures: Sequence[object]
    chances: Sequence[object]
    shown: Mapping[str, tuple[Mapping[int, float], Mapping[int, float]]]
    width: int = 380


GRAPHS = [
    # 50 °C apart, so 0 °C is 1 + 4 * 15 / 50 px and 5 °C is 1 + 4 * 20 / 50.
    # The next day's 45 and -25 °C are not on the dial.
    Graph("mixed_on_a_280_px_dial", fx.at(20),
          [-15, 0, 5, 35, 45, -25], [0, 50, 100, 130, 50, 50],
          {fx.at(19, 30): (
              {20: 1, 21: 2.2, 22: 2.6, 23: 5}, {21: 3, 22: 6, 23: 6},
          )}, width=280),
    # The hour without a temperature is not a 0 °C one: 15 °C stays coldest.
    # 15.4 °C, not rounded, is 1 + 4 * 0.4 px. By day these olive yellows look
    # much like the stripe beside them.
    Graph("missing_values", fx.at(10),
          [15, None, 15.4, 16], [fx.OMIT, -20, 75, 0],
          {fx.at(9, 30): ({10: 1, 12: 2.6, 13: 5}, {12: 4.5})}),
    Graph("all_equal", fx.at(10), [7, 7], [25, 10],
          {fx.at(9, 30): ({10: 5, 11: 5}, {10: 1.5, 11: 0.6})}),
    # Each hour that ends leaves the range, with no new forecast, down to one
    # hour left. The colours' clamp at 30 °C is no part of the widths.
    Graph("hours_end", fx.at(21), [45, 35, 25], [50, 50, 50], {
        fx.at(21, 30): ({21: 5, 22: 3, 23: 1}, {21: 3, 22: 3, 23: 3}),
        fx.at(22, 1): ({22: 5, 23: 1}, {22: 3, 23: 3}),
        fx.at(23, 1): ({23: 5}, {23: 3}),
    }),
    # 02:00 comes twice; the first, at -20 °C and 100 %, is not shown, not in
    # the range of 0 to 20 °C (10 °C is 1 + 4 * 10 / 20 px, 15 is 4), and does
    # not lend its chance to the second, which has none.
    Graph("fall_back", f"{fx.FALL_DAY_ISO}T00:00:00+02:00",
          [0, 10, -20, 20, 15], [50, 25, 100, fx.OMIT, 100],
          {f"{fx.FALL_DAY_ISO}T00:30:00+02:00": (
              {0: 1, 1: 3, 2: 5, 3: 4}, {0: 3, 1: 1.5, 3: 6},
          )}),
    # Nor does it lend its temperature to a second without one: 0 to 15 °C, so
    # 10 °C is 1 + 4 * 10 / 15 px.
    Graph("fall_back_missing_temperature", f"{fx.FALL_DAY_ISO}T00:00:00+02:00",
          [0, 10, -20, fx.OMIT, 15], [50, 25, 100, fx.OMIT, 100],
          {f"{fx.FALL_DAY_ISO}T00:30:00+02:00": (
              {0: 1, 1: 1 + 40 / 15, 3: 5}, {0: 3, 1: 1.5, 3: 6},
          )}),
]  # fmt: skip


@pytest.mark.parametrize("row", GRAPHS, ids=[g.id for g in GRAPHS])
def test_each_hour_fills_by_its_temperature_and_its_chance(row: Graph) -> None:
    """Sectograph Icons and Weather Graphs, criteria 6 and 7: from the middle
    of the weather band, an hour's temperature fills 1 to 5 px outward by its
    place in the shown hours' range (5 px when all are equal) and its chance,
    clamped, 6 px per 100 % inward; a missing value fills nothing, and the rest
    of the band is dark. At every hour the px beside the day/night stripe is
    dark at its middle, and the stripe is one colour from edge to edge."""
    scenario = weather_scenario(
        json.dumps(hourly_from(row.first, row.temperatures, row.chances)),
        now=next(iter(row.shown)),
        frames=list(row.shown),
        width=row.width,
    )
    for frame in render_frames(scenario).frames:
        dark, shown = gutter_dark(frame), shown_at(frame, row.width)
        got = fills(shown, dark)
        for side, want in enumerate(row.shown[frame.now]):
            assert got[side] == pytest.approx(want, abs=WIDTH_TOLERANCE_PX), (
                f"{('outward', 'inward')[side]} at {frame.now}"
            )
        for hour in range(24):
            angle = (hour + 0.5) * HOUR_DEG
            line = shown(angle, DARK_LINE_PX)
            assert rim.same(line, dark), (
                f"no dark line at {hour}:30: {line.hex()}, seen at {frame.now}"
            )
            inner, outer = (shown(angle, px) for px in STRIPE_EDGES_PX)
            assert rim.same(inner, outer), (
                f"the day/night stripe at {hour}:30 is {outer.hex()} but "
                f"{inner.hex()} at its inner edge, seen at {frame.now}"
            )


def test_the_weather_band_has_no_read_out_and_no_legend() -> None:
    """Criterion 6: nothing painting the sky band has a tooltip, and the card
    shows no text the same card without the weather does not (10:00 and 11:00
    have no weather mark)."""
    scenario = weather_scenario(
        json.dumps(hourly_from(fx.at(10), [5, 9], [40, 80])), now=fx.at(9, 30)
    )
    frame, control = render_ok(scenario), control_of(scenario)
    assert_shows_weather(frame, control, "two forecast hours")
    tips = [t for el in sky_elements(frame) if (t := rt.tooltip_of(el))]
    assert tips == []
    assert visible_text(frame) == visible_text(control)


# ---------------------------------------------------------------------------
# Dark arcs
# ---------------------------------------------------------------------------


def test_ended_hours_and_hours_beyond_the_forecast_show_dark() -> None:
    """At 10:30, with forecast hours from 08:00 to 18:00 (and the day before's
    last hour), the arcs before 10:00 (no forecast hour, or one that ended at
    09:00 and 10:00) and from 18:00 show no weather colour; 10:00, which has
    not ended, shows its colours."""
    scenario = fx.WEATHER_ENDED_AND_MISSING.scenario()
    frame = render_ok(scenario)
    control = control_of(scenario)
    profile = weather_colors(frame, control)
    lit, _ = steady(profile, 10)
    assert len(lit) == 2, f"10:00 shows {_describe(lit)}, want two colours"
    failures = []
    for hour in [*range(10), *range(18, 24)]:
        for angle, colors in hour_samples(profile, hour):
            if colors:
                failures.append(
                    f"{angle:.2f} deg ({hour:02d}:00): {_describe(colors)}"
                )
                break
    assert failures == [], failures[:6]


@dataclass(frozen=True)
class Missing:
    """An hour of a day whose other stripe's value is held constant, with
    its own stripe's value missing or non-numeric."""

    id: str
    stripe: str
    value: object


MISSING = [
    Missing("temperature_left_out", "temperature", fx.OMIT),
    Missing("temperature_null", "temperature", None),
    Missing("temperature_a_word", "temperature", "warm"),
    Missing("temperature_an_object", "temperature", {"value": 12}),
    Missing("chance_left_out", "chance", fx.OMIT),
    Missing("chance_null", "chance", None),
    Missing("chance_a_word", "chance", "lots"),
]
MISSING_HOUR = 13


@pytest.mark.parametrize("row", MISSING, ids=[r.id for r in MISSING])
def test_a_missing_value_darkens_only_its_own_stripe(row: Missing) -> None:
    """An hour whose temperature (or chance) is missing or not a number shows
    only the other stripe's colour there: the constant one's, which every other
    hour shows too."""
    temps: list[object] = list(fx.DAY_TEMPERATURES)
    chances: list[object] = list(fx.DAY_CHANCES)
    if row.stripe == "temperature":
        chances = [CONSTANT_CHANCE] * 24
        temps[MISSING_HOUR] = row.value
    else:
        temps = [CONSTANT_TEMPERATURE] * 24
        chances = [max(5, c) for c in fx.DAY_CHANCES]
        chances[MISSING_HOUR] = row.value
    scenario = weather_scenario(day_forecast(temps, chances))
    frame = render_ok(scenario)
    control = control_of(scenario)
    assert_shows_weather(frame, control, row.id)
    sets = hour_sets(frame, control)
    held, varying = _split(sets)
    assert held is not None, "no colour is common to every hour"
    others = [v for h, v in enumerate(varying) if h != MISSING_HOUR]
    assert all(v is not None for v in others), "another hour lacks its colour"
    assert varying[MISSING_HOUR] is None, (
        f"{MISSING_HOUR}:00 shows {_describe(sets[MISSING_HOUR])} with its "
        f"{row.stripe} {row.value!r}"
    )


def test_the_spring_forward_hour_shows_dark() -> None:
    """On the spring-forward day no forecast hour starts at 02:00, so its arc
    shows no weather colour, while 01:00 and 03:00 show theirs."""
    scenario = fx.WEATHER_SPRING_FORWARD.scenario()
    frame = render_ok(scenario)
    control = control_of(scenario)
    profile = weather_colors(frame, control)
    for hour in (1, 3):
        lit, why = steady(profile, hour)
        assert why == [] and len(lit) == 2, (
            f"{hour:02d}:00 shows {_describe(lit)}, want two colours"
        )
    dark = [
        f"{a:.2f} deg: {_describe(c)}" for a, c in hour_samples(profile, 2) if c
    ]
    assert dark == [], dark[:4]


@dataclass(frozen=True)
class NoWeather:
    """A card whose sky band must look as without the weather stripes."""

    id: str
    forecast: str | None = None
    config: dict[str, object] | None = None
    states: tuple[rt.State, ...] | None = None
    subscribe: tuple[rt.Subscribe, ...] = ()
    now: str = fx.at(0, 30)


_GOOD = fx.day_forecast()
_OTHER_DAYS = json.dumps(
    fx.hourly("2031-02-10T23:00:00+00:00", list(range(24)), [50] * 24)
    + fx.hourly("2031-02-12T23:00:00+00:00", list(range(24)), [50] * 24)
)
# The dial day's hours up to 22:00, every one ended by 23:30.
_ENDED = json.dumps(fx.hourly(fx.DAY_START_UTC, list(range(23)), [50] * 23))
_NO_DATETIME = json.dumps(
    [{"condition": "rainy", "temperature": 4, "precipitation_probability": 80}]
)

NO_WEATHER = [
    NoWeather("no_weather_entity_named", _GOOD,
              config={}),
    NoWeather("entity_missing", _GOOD, states=(fx._WEATHER_SKY,)),
    NoWeather("entity_unavailable", _GOOD,
              states=(fx.weather_state("unavailable"), fx._WEATHER_SKY)),
    NoWeather("entity_unavailable_and_subscribe_fails", _GOOD,
              states=(fx.weather_state("unavailable"), fx._WEATHER_SKY),
              subscribe=(rt.Subscribe(fails=True),)),
    NoWeather("subscribe_fails", _GOOD, subscribe=(rt.Subscribe(fails=True),)),
    NoWeather("forecast_null", "null"),
    NoWeather("forecast_empty", "[]"),
    NoWeather("hours_on_other_days_only", _OTHER_DAYS),
    NoWeather("entries_without_a_datetime", _NO_DATETIME),
    NoWeather("every_hour_ended", _ENDED, now=fx.at(23, 30)),
]  # fmt: skip


def _no_weather_scenario(row: NoWeather) -> rt.Scenario:
    return weather_scenario(
        row.forecast,
        now=row.now,
        config=row.config,
        states=row.states,
        subscribe=row.subscribe,
    )


def visible_text(frame: rt.Frame) -> str:
    return " ".join(frame.root.text(lambda e: not frame.visible(e)).split())


@pytest.mark.parametrize("row", NO_WEATHER, ids=[r.id for r in NO_WEATHER])
def test_without_a_usable_forecast_the_sky_band_is_day_night_only(
    row: NoWeather,
) -> None:
    """With no weather entity named, the entity missing or unavailable (even
    when its subscription still sends hours), the subscription failing, or no
    forecast hour (``null``, empty, hours of other days only, entries without a
    time, every hour ended), the sky band paints exactly what the same card
    paints without a weather entity, and the card renders no error and no other
    text for it. The control (a usable forecast on the same day) shows weather
    colours, so the plain sky band is the card's decision."""
    control_sc = weather_scenario(_GOOD)
    assert_shows_weather(
        render_ok(control_sc), control_of(control_sc), "the control"
    )
    scenario = _no_weather_scenario(row)
    frame = render_ok(scenario)
    plain = control_of(scenario)
    failures = []
    for k, (got, want) in enumerate(
        zip(sky_colors(frame), sky_colors(plain), strict=True)
    ):
        if not same_set(got, want):
            failures.append(
                f"{(k + 0.5) * STEP_DEG:.2f} deg: {_describe(got)}, without "
                f"the weather entity {_describe(want)}"
            )
    assert failures == [], failures[:6]
    assert visible_text(frame) == visible_text(plain)


# ---------------------------------------------------------------------------
# Following the forecast and holding one subscription
# ---------------------------------------------------------------------------

COLD_DAY = day_forecast([-10] * 48, [100] * 48)
HOT_DAY = day_forecast([30] * 48, [10] * 48)
POISON_DAY = day_forecast([45] * 48, [0] * 48)
SUBSCRIBE_MESSAGE = {
    "type": "weather/subscribe_forecast",
    "forecast_type": "hourly",
    "entity_id": fx.WEATHER_ENTITY,
}


def reference_sets(forecast: str, now: str) -> list[list[rt.Color]]:
    """Each hour's weather colours on a card set up at *now* showing
    *forecast* from the start (asserting it shows some)."""
    scenario = weather_scenario(forecast, now=now)
    frame = render_ok(scenario)
    control = control_of(scenario)
    assert_shows_weather(frame, control, f"the reference card at {now}")
    profile = weather_colors(frame, control)
    return [steady(profile, h)[0] for h in range(24)]


def shown_sets(
    rendered: rt.Rendered, scenario: rt.Scenario, now: str
) -> list[list[rt.Color]]:
    profile = weather_colors(rendered.frame(now), control_of(scenario, now))
    return [steady(profile, h)[0] for h in range(24)]


def assert_shows(
    got: Sequence[list[rt.Color]], want: Sequence[list[rt.Color]], what: str
) -> None:
    off = [
        f"{h:02d}:00 shows {_describe(g)}, want {_describe(w)}"
        for h, (g, w) in enumerate(zip(got, want, strict=True))
        if not same_set(g, w)
    ]
    assert off == [], f"{what}: {off[:4]}"


def assert_holds_one(frame: rt.Frame) -> rt.Subscription:
    held = frame.held()
    assert len(held) == 1, (
        f"at {frame.now} the card holds {len(held)} forecast subscriptions, "
        f"want 1: {[(s.connection, s.state, s.msg) for s in frame.subscriptions]}"
    )
    (sub,) = held
    assert sub.msg == SUBSCRIBE_MESSAGE, sub.msg
    assert sub.state == "open" and sub.current, sub
    return sub


START = fx.at(9, 0)


def test_a_new_forecast_shows_within_a_minute() -> None:
    """Home Assistant pushes a new forecast (every hour hot after every hour
    cold); a minute later the stripes show it, as a card set up with it shows
    it."""
    push = _later(START, 120)
    after = _later(push, 60)
    scenario = weather_scenario(
        now=START,
        frames=(START, push, after),
        timeline=[(None, COLD_DAY), (push, HOT_DAY)],
    )
    rendered = render_frames(scenario)
    assert_shows(
        shown_sets(rendered, scenario, START),
        reference_sets(COLD_DAY, START),
        "before the push",
    )
    assert_shows(
        shown_sets(rendered, scenario, after),
        reference_sets(HOT_DAY, after),
        "a minute after the push",
    )


def test_an_hour_that_ends_turns_dark_within_a_minute() -> None:
    """10:00's arc shows its colours at 10:59:30; by 11:01 the hour has ended
    and its arc shows no weather colour, with no new message."""
    before = _later(fx.at(10, 59), 30)
    after = fx.at(11, 1)
    scenario = weather_scenario(
        fx.day_forecast(), now=before, frames=(before, after)
    )
    rendered = render_frames(scenario)
    lit = shown_sets(rendered, scenario, before)[10]
    assert lit, "10:00 shows no weather colour before it ends"
    profile = weather_colors(rendered.frame(after), control_of(scenario, after))
    dark = [
        f"{a:.2f} deg: {_describe(c)}"
        for a, c in hour_samples(profile, 10)
        if c
    ]
    assert dark == [], dark[:4]


def test_the_next_dial_day_shows_its_forecast_hours_within_a_minute() -> None:
    """The forecast runs into the next day; a minute after midnight the dial
    shows the new day's forecast hours from the same message, as a card set up
    then shows them."""
    before = _later(fx.at(23, 59), 30)
    after = fx.at(0, 1, day=1)
    scenario = weather_scenario(
        fx.day_forecast(), now=before, frames=(before, after)
    )
    rendered = render_frames(scenario)
    assert_shows(
        shown_sets(rendered, scenario, after),
        reference_sets(fx.day_forecast(), after),
        "a minute after midnight",
    )


def test_a_card_back_on_the_page_holds_one_subscription_with_the_latest() -> (
    None
):
    """The card leaves the page (holding no subscription), Home Assistant
    pushes a new forecast meanwhile, and the card comes back; within a minute
    it holds exactly one subscription and shows the new forecast."""
    gone = _later(START, 30)
    push = _later(START, 60)
    back = _later(START, 90)
    after = _later(back, 60)
    scenario = weather_scenario(
        now=START,
        frames=(START, gone, push, back, after),
        timeline=[(None, COLD_DAY), (push, HOT_DAY)],
        frame_steps=(
            rt.FrameStep(gone, ("disconnectedCallback",)),
            rt.FrameStep(back, ("connectedCallback",)),
        ),
    )
    rendered = render_frames(scenario)
    assert_holds_one(rendered.frame(START))
    assert rendered.frame(gone).held() == []
    assert_holds_one(rendered.frame(after))
    assert_shows(
        shown_sets(rendered, scenario, after),
        reference_sets(HOT_DAY, after),
        "a minute after coming back",
    )


def test_a_reconnect_leaves_one_subscription_on_the_new_connection() -> None:
    """Home Assistant reconnects (``hass.connection`` becomes a new object,
    with a new forecast); within a minute the card has closed the old
    subscription, holds exactly one on the new connection and shows the new
    forecast."""
    reconnect = _later(START, 60)
    after = _later(reconnect, 60)
    scenario = weather_scenario(
        now=START,
        frames=(START, reconnect, after),
        timeline=[(None, COLD_DAY), (reconnect, HOT_DAY)],
        frame_steps=(rt.FrameStep(reconnect, ("reconnect", "hass")),),
    )
    rendered = render_frames(scenario)
    first = assert_holds_one(rendered.frame(START))
    now = assert_holds_one(rendered.frame(after))
    assert now.connection != first.connection
    old = [s for s in rendered.frame(after).subscriptions if s.id == first.id]
    assert [s.state for s in old] == ["closed"]
    assert_shows(
        shown_sets(rendered, scenario, after),
        reference_sets(HOT_DAY, after),
        "a minute after the reconnect",
    )


@pytest.mark.parametrize(
    "before",
    [
        pytest.param((fx._WEATHER_SKY,), id="missing"),
        pytest.param(
            (fx.weather_state("unavailable"), fx._WEATHER_SKY), id="unavailable"
        ),
    ],
)
def test_a_returning_weather_entity_brings_one_subscription(
    before: tuple[rt.State, ...],
) -> None:
    """The weather entity comes back after being missing or unavailable (Home
    Assistant sets a new ``hass``); within a minute the card holds exactly one
    subscription and shows the forecast."""
    back = _later(START, 60)
    after = _later(back, 60)
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=(START, back, after),
        states=before,
        frame_steps=(
            rt.FrameStep(
                back, ("hass",), (fx.weather_state(), fx._WEATHER_SKY)
            ),
        ),
    )
    rendered = render_frames(scenario)
    assert_holds_one(rendered.frame(after))
    assert_shows(
        shown_sets(rendered, scenario, after),
        reference_sets(HOT_DAY, after),
        "a minute after the entity came back",
    )


def test_a_card_off_the_page_holds_no_subscription() -> None:
    """On the page the card holds one subscription; a minute after it leaves
    the page it holds none, and none after the harness's final disconnect
    either."""
    gone = _later(START, 30)
    after = _later(gone, 60)
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=(START, gone, after),
        frame_steps=(rt.FrameStep(gone, ("disconnectedCallback",)),),
    )
    rendered = render_frames(scenario)
    assert_holds_one(rendered.frame(START))
    assert rendered.frame(after).held() == []
    assert rendered.subscriptions_after_disconnect == 0


def test_a_subscription_that_resolves_after_the_card_left_is_closed() -> None:
    """The card leaves the page while its subscribe is still pending; when it
    resolves later, the card closes it (within a minute), so it holds no
    subscription."""
    gone = _later(START, 30)
    resolves = _later(START, 120)
    after = _later(resolves, 60)
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=(START, gone, resolves, after),
        subscribe=(rt.Subscribe(held_until=resolves),),
        frame_steps=(rt.FrameStep(gone, ("disconnectedCallback",)),),
    )
    rendered = render_frames(scenario)
    pending = rendered.frame(START).held()
    assert [s.state for s in pending] == ["pending"], (
        f"no subscribe in flight at {START}: {pending}"
    )
    assert rendered.frame(after).held() == []


def test_hass_set_many_times_still_holds_one_subscription() -> None:
    """Home Assistant sets a new ``hass`` on every state change; after six of
    them the card still holds exactly one subscription."""
    frames = tuple(_later(START, 10 * k) for k in range(7))
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=frames,
        frame_steps=tuple(rt.FrameStep(at) for at in frames[1:]),
    )
    rendered = render_frames(scenario)
    for at in frames:
        assert_holds_one(rendered.frame(at))


@pytest.mark.parametrize("how", ["reconnect", "back_on_the_page"])
def test_a_message_from_a_closed_or_replaced_subscription_changes_nothing(
    how: str,
) -> None:
    """After a reconnect, or after the card left the page and came back, a late
    message reaches the old subscription's callback (a day at 45 °C and 0 %); a
    minute later the stripes still show the current subscription's forecast."""
    change = _later(START, 60)
    stray = _later(change, 60)
    after = _later(stray, 60)
    if how == "reconnect":
        steps: tuple[rt.FrameStep, ...] = (
            rt.FrameStep(change, ("reconnect", "hass")),
        )
        frames: tuple[str, ...] = (START, change, stray, after)
    else:
        gone = _later(START, 30)
        steps = (
            rt.FrameStep(gone, ("disconnectedCallback",)),
            rt.FrameStep(change, ("connectedCallback",)),
        )
        frames = (START, gone, change, stray, after)
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=frames,
        strays=(rt.Stray(stray, POISON_DAY),),
        frame_steps=steps,
    )
    rendered = render_frames(scenario)
    assert_holds_one(rendered.frame(stray))
    assert_shows(
        shown_sets(rendered, scenario, after),
        reference_sets(HOT_DAY, after),
        "a minute after the stray message",
    )


def _instant(text: str) -> float:
    return datetime.fromisoformat(text).timestamp()


def _minutes(start: str, *minutes: int) -> tuple[str, ...]:
    return tuple(_later(start, 60 * m) for m in minutes)


def _last_updated_steps(
    frames: Sequence[str], offset_s: int = 0
) -> tuple[rt.FrameStep, ...]:
    """A ``hass`` step at each frame after the first whose weather entity
    was last written then (*offset_s* later by Home Assistant's clock), as
    an integration that writes its state about every minute does."""
    return tuple(
        rt.FrameStep(
            at,
            ("hass",),
            (
                fx.weather_state(last_updated=_later(at, offset_s)),
                fx._WEATHER_SKY,
            ),
        )
        for at in frames[1:]
    )


@pytest.mark.parametrize(
    "seen",
    ["connected_and_ready", "connected_only", "ready_only"],
)
def test_a_reconnect_of_the_same_connection_leaves_one_subscription(
    seen: str,
) -> None:
    """``hass.connection`` stays the same object, its socket closes and a new
    one opens (command ids restart), seen as ``hass.connected`` turning false
    then true, as the ``ready`` event, or both. Within a minute the card holds
    exactly one subscription, its own (the library re-subscribed none), shows
    the forecast Home Assistant now sends, and never called an unsubscribe of
    the dropped socket, which would cancel whichever subscription the new
    socket gave that id."""
    drop = _later(START, 30)
    restore = _later(START, 60)
    after = _later(restore, 60)
    if seen == "ready_only":
        frames: tuple[str, ...] = (START, restore, after)
        steps: tuple[rt.FrameStep, ...] = (
            rt.FrameStep(restore, ("drop", "restore", "hass")),
        )
    else:
        frames = (START, drop, restore, after)
        steps = (
            rt.FrameStep(drop, ("drop", "hass")),
            rt.FrameStep(restore, ("restore", "hass")),
        )
    scenario = weather_scenario(
        now=START,
        frames=frames,
        timeline=[(None, COLD_DAY), (restore, HOT_DAY)],
        frame_steps=steps,
        events=seen != "connected_only",
    )
    rendered = render_frames(scenario)
    first = assert_holds_one(rendered.frame(START))
    now = assert_holds_one(rendered.frame(after))
    assert not now.resubscribed, rendered.frame(after).subscriptions
    assert now.connection == first.connection
    assert now.socket != first.socket
    old = [s for s in rendered.frame(after).subscriptions if s.id == first.id]
    assert [s.state for s in old] == ["dropped"]
    assert rendered.unsubscribe_stale == 0, (
        "the card called an unsubscribe of the dropped socket"
    )
    assert_shows(
        shown_sets(rendered, scenario, after),
        reference_sets(HOT_DAY, after),
        "a minute after the reconnect",
    )


@pytest.mark.parametrize(
    "lost", [True, False], ids=["connection_lost", "error"]
)
def test_a_failed_reopen_after_a_forecast_showed(lost: bool) -> None:
    """The card shows a forecast, then Home Assistant reconnects with a new
    connection object and the new subscribe is rejected. Rejected because the
    connection dropped, the stripes keep the forecast and the card subscribes
    again at its next tick (within a minute of the reconnect); rejected with an
    error, the stripes look as they would without ``weather_entity`` and the
    card waits a minute before it subscribes again."""
    reconnect = _later(START, 60)
    soon = _later(reconnect, 30)
    later = _later(reconnect, 70)
    scenario = weather_scenario(
        now=START,
        frames=(START, reconnect, soon, later),
        timeline=[(None, COLD_DAY), (reconnect, HOT_DAY)],
        subscribe=(
            rt.Subscribe(since_call=2, lost=lost, fails=not lost),
            rt.Subscribe(since_call=3),
        ),
        frame_steps=(rt.FrameStep(reconnect, ("reconnect", "hass")),),
    )
    rendered = render_frames(scenario)
    failed = rendered.frame(reconnect)
    assert [s.state for s in failed.subscriptions] == ["closed", "failed"]
    if lost:
        assert_shows(
            shown_sets(rendered, scenario, reconnect),
            reference_sets(COLD_DAY, reconnect),
            "right after the connection-lost rejection",
        )
        assert_holds_one(rendered.frame(soon))
        assert_shows(
            shown_sets(rendered, scenario, soon),
            reference_sets(HOT_DAY, soon),
            "30 s after the connection-lost rejection",
        )
        return
    control = control_of(scenario, reconnect)
    assert not shows_weather(failed, control), (
        "the stripes still show a forecast after the subscription error"
    )
    assert rendered.frame(soon).held() == [], "subscribed again within 30 s"
    assert_holds_one(rendered.frame(later))
    assert_shows(
        shown_sets(rendered, scenario, later),
        reference_sets(HOT_DAY, later),
        "70 s after the subscription error",
    )


@pytest.mark.parametrize(
    ("code", "want"),
    [("home_assistant_error", 3), ("forecast_not_supported", 1)],
    ids=["error", "not_supported"],
)
def test_a_failing_subscription_is_retried_at_most_once_a_minute(
    code: str, want: int
) -> None:
    """Every subscribe fails; over two and a half minutes of 10 s ticks the
    card subscribes at most once a minute (at 0, 60 and 120 s), and never again
    after ``forecast_not_supported``. It shows no weather throughout."""
    frames = tuple(_later(START, 10 * k) for k in range(16))
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=frames,
        subscribe=(rt.Subscribe(fails=True, code=code),),
    )
    rendered = render_frames(scenario)
    calls = [c["at"] for c in rendered.subscribe_calls]
    assert len(calls) == want, calls
    control = control_of(scenario)
    assert not shows_weather(rendered.frame(frames[-1]), control)


def test_a_failed_close_still_leaves_one_subscription() -> None:
    """Home Assistant reconnects with a new connection object and the old
    subscription's close is rejected (it no longer holds it); the card reports
    no error and within a minute holds exactly one subscription, on the new
    connection."""
    reconnect = _later(START, 60)
    after = _later(reconnect, 60)
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=(START, reconnect, after),
        subscribe=(
            rt.Subscribe(since_call=1, close_fails=True),
            rt.Subscribe(since_call=2),
        ),
        frame_steps=(rt.FrameStep(reconnect, ("reconnect", "hass")),),
    )
    rendered = render_frames(scenario)
    first = assert_holds_one(rendered.frame(START))
    now = assert_holds_one(rendered.frame(after))
    assert now.connection != first.connection
    old = [s for s in rendered.frame(after).subscriptions if s.id == first.id]
    assert [s.state for s in old] == ["closed"]


OTHER_WEATHER = "weather.fixture_elsewhere"


@pytest.mark.parametrize("old", ["open", "pending"])
def test_a_new_weather_entity_replaces_the_subscription(old: str) -> None:
    """``setConfig`` names another weather entity while the old entity's
    subscription is open, or still pending (it resolves later); within a minute
    the old one is closed and the card holds exactly one subscription, for the
    new entity."""
    change = _later(START, 60)
    resolves = _later(START, 90)
    after = _later(change, 60)
    subscribe = (
        (
            rt.Subscribe(since_call=1, held_until=resolves),
            rt.Subscribe(since_call=2),
        )
        if old == "pending"
        else ()
    )
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=(START, change, resolves, after),
        states=(
            fx.weather_state(),
            fx.weather_state(entity_id=OTHER_WEATHER),
            fx._WEATHER_SKY,
        ),
        subscribe=subscribe,
        also=(OTHER_WEATHER,),
        frame_steps=(
            rt.FrameStep(
                change,
                ("setConfig",),
                config_json=json.dumps({"weather_entity": OTHER_WEATHER}),
            ),
        ),
    )
    rendered = render_frames(scenario)
    (first,) = rendered.frame(START).held()
    assert first.state == old, first
    frame = rendered.frame(after)
    held = frame.held()
    assert [(s.state, s.msg.get("entity_id")) for s in held] == [
        ("open", OTHER_WEATHER)
    ], frame.subscriptions
    gone = [s for s in frame.subscriptions if s.id == first.id]
    assert [s.state for s in gone] == ["closed"]


def test_an_entity_that_goes_unavailable_holds_no_subscription_until_back() -> (
    None
):
    """The weather entity goes ``unavailable`` while the card holds its
    subscription; the card closes it and shows no weather; when the entity
    returns, within a minute the card holds exactly one subscription and shows
    the forecast."""
    gone = _later(START, 60)
    back = _later(START, 120)
    after = _later(back, 60)
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=(START, gone, back, after),
        frame_steps=(
            rt.FrameStep(
                gone,
                ("hass",),
                (fx.weather_state("unavailable"), fx._WEATHER_SKY),
            ),
            rt.FrameStep(
                back, ("hass",), (fx.weather_state(), fx._WEATHER_SKY)
            ),
        ),
    )
    rendered = render_frames(scenario)
    first = assert_holds_one(rendered.frame(START))
    unavailable = rendered.frame(gone)
    assert unavailable.held() == [], unavailable.subscriptions
    assert [s.state for s in unavailable.subscriptions if s.id == first.id] == [
        "closed"
    ]
    assert not shows_weather(unavailable, control_of(scenario, gone))
    assert_holds_one(rendered.frame(after))
    assert_shows(
        shown_sets(rendered, scenario, after),
        reference_sets(HOT_DAY, after),
        "a minute after the entity came back",
    )


@pytest.mark.parametrize(
    "offset_s",
    [0, 600, -600],
    ids=["same_clock", "browser_10_min_behind", "browser_10_min_ahead"],
)
def test_a_live_subscription_is_not_reopened(offset_s: int) -> None:
    """The weather entity's ``last_updated`` moves every minute and Home
    Assistant pushes a forecast every 10 minutes, with the browser's clock on
    time or 10 minutes off Home Assistant's; over 40 minutes the card keeps its
    one subscription (never reopens it) and shows the latest push."""
    frames = _minutes(START, *range(41))
    pushes = [
        (frames[m], HOT_DAY if (m // 10) % 2 else COLD_DAY)
        for m in range(10, 41, 10)
    ]
    scenario = weather_scenario(
        now=START,
        frames=frames,
        states=(
            fx.weather_state(last_updated=_later(START, offset_s)),
            fx._WEATHER_SKY,
        ),
        timeline=[(None, COLD_DAY), *pushes],
        frame_steps=_last_updated_steps(frames, offset_s),
    )
    rendered = render_frames(scenario)
    calls = [c["at"] for c in rendered.subscribe_calls]
    assert len(calls) == 1, f"reopened: {calls}"
    assert_holds_one(rendered.frame(frames[-1]))
    assert_shows(
        shown_sets(rendered, scenario, frames[-1]),
        reference_sets(pushes[-1][1], frames[-1]),
        "after 40 minutes of pushes",
    )


def test_a_subscription_whose_pushes_stop_is_reopened() -> None:
    """The subscription gets its first message, then no push reaches it while
    the entity's ``last_updated`` keeps moving and Home Assistant's forecast
    changes; once ``last_updated`` is more than 30 minutes past its value at
    that message, the card opens a new subscription, holds only it and shows
    the current forecast."""
    frames = _minutes(START, *range(0, 41, 5))
    change = frames[4]
    scenario = weather_scenario(
        now=START,
        frames=frames,
        states=(fx.weather_state(last_updated=START), fx._WEATHER_SKY),
        timeline=[(None, COLD_DAY), (change, HOT_DAY)],
        subscribe=(
            rt.Subscribe(since_call=1, messages=1),
            rt.Subscribe(since_call=2),
        ),
        frame_steps=_last_updated_steps(frames),
    )
    rendered = render_frames(scenario)
    calls = [c["at"] for c in rendered.subscribe_calls]
    assert len(calls) == 2, calls
    assert_shows(
        shown_sets(rendered, scenario, frames[5]),
        reference_sets(COLD_DAY, frames[5]),
        "25 minutes in, before the subscription counts as dead",
    )
    end = frames[-1]
    now = assert_holds_one(rendered.frame(end))
    assert now.id == 2, rendered.frame(end).subscriptions
    assert_shows(
        shown_sets(rendered, scenario, end),
        reference_sets(HOT_DAY, end),
        "after the reopen",
    )


def test_a_subscription_with_no_first_message_is_reopened() -> None:
    """The subscribe resolves but no message comes; a minute after opening the
    card opens a new subscription, holds only it and shows the forecast it
    sends."""
    half = _later(START, 30)
    minute = _later(START, 60)
    after = _later(START, 90)
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=(START, half, minute, after),
        subscribe=(
            rt.Subscribe(since_call=1, messages=0),
            rt.Subscribe(since_call=2),
        ),
    )
    rendered = render_frames(scenario)
    assert not shows_weather(rendered.frame(half), control_of(scenario, half))
    now = assert_holds_one(rendered.frame(after))
    assert now.id == 2, rendered.frame(after).subscriptions
    assert_shows(
        shown_sets(rendered, scenario, after),
        reference_sets(HOT_DAY, after),
        "after the reopen",
    )


def test_a_subscription_that_never_answers_is_reopened_once_per_30_minutes() -> (
    None
):
    """No subscription ever sends a message; the card reopens the first one
    after a minute, then at most once every 30 minutes (the next at 31
    minutes), holding one subscription throughout."""
    frames = _minutes(START, *range(11), 30, 31, 32)
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=frames,
        subscribe=(rt.Subscribe(messages=0),),
    )
    rendered = render_frames(scenario)
    calls = [c["at"] for c in rendered.subscribe_calls]
    assert [_instant(at) for at in calls] == [
        _instant(at) for at in (frames[0], frames[1], frames[12])
    ], calls
    for at in frames:
        assert len(rendered.frame(at).held()) == 1, at


def test_the_fake_models_a_same_object_reconnect(tmp_path: object) -> None:
    """The instrument: a stand-in card that subscribes without options and
    keeps its unsubscribe. After its connection's socket drops and comes
    back, the library re-subscribes it on the new socket (the old one is
    dropped), and the stand-in's old unsubscribe closes the re-subscribed
    one. Subscribing with ``resubscribe: false`` instead, nothing is
    re-subscribed, and the old unsubscribe, called on the new socket,
    counts as stale."""
    from pathlib import Path

    restore = _later(START, 60)
    scenario = weather_scenario(
        HOT_DAY,
        now=START,
        frames=(START, restore),
        frame_steps=(rt.FrameStep(restore, ("drop", "restore", "hass")),),
        calendars=(),
    )
    card = Path(str(_stand_in(tmp_path)))
    rendered = rt.render(scenario, card)
    assert rendered.errors() == []
    frame = rendered.frame(restore)
    assert [(s.state, s.resubscribed) for s in frame.subscriptions] == [
        ("dropped", False),
        ("open", True),
    ]
    assert rendered.subscriptions_after_disconnect == 0
    assert rendered.unsubscribe_stale == 0
    plain = Path(str(tmp_path)) / "plain"
    plain.mkdir()
    card = Path(str(_stand_in(plain, resubscribe=False)))
    rendered = rt.render(scenario, card)
    assert rendered.errors() == []
    frame = rendered.frame(restore)
    assert [(s.state, s.resubscribed) for s in frame.subscriptions] == [
        ("dropped", False)
    ]
    assert rendered.unsubscribe_stale == 1


# ---------------------------------------------------------------------------
# The numerals
# ---------------------------------------------------------------------------


def test_the_weather_stripes_leave_the_rest_of_the_dial_as_it_was() -> None:
    """With the weather stripes shown, the event wedges, sun markers and tick
    marks render exactly as on the same card without a weather entity."""
    frame = render_ok(DAY_SCENARIO)
    control = control_of(DAY_SCENARIO)
    assert_shows_weather(frame, control, "a full day of forecast hours")
    assert sun.events_rendering(frame) == sun.events_rendering(control)
    for cls in (rt.SUN_MARKER_CLASS, "marking"):
        got = [sun._serialise(e) for e in frame.root.iter() if cls in e.classes]
        want = [
            sun._serialise(e) for e in control.root.iter() if cls in e.classes
        ]
        assert got == want, cls


# ---------------------------------------------------------------------------
# The instrument
# ---------------------------------------------------------------------------

_STAND_IN = """
import { LitElement, html, svg, css } from "./lit-core-3.3.3.min.js";
class StandIn extends LitElement {
  static get properties() { return { _hass: { state: true }, now: { state: true } }; }
  static get styles() { return css`:host { --dark: #252526; } .outer-clock { background: var(--dark); }`; }
  setConfig(config) { this._config = config; this.data = {}; }
  set hass(hass) {
    this._hass = hass;
    if (this._config.weather_entity && !this._unsub && !this._asking) {
      this._asking = true;
      hass.connection.subscribeMessage((m) => { this._hours = m.forecast || []; },
        { type: "weather/subscribe_forecast", forecast_type: "hourly",
          entity_id: this._config.weather_entity })
        .then((u) => { this._unsub = u; this._asking = false; })
        .catch(() => { this._asking = false; });
    }
  }
  disconnectedCallback() { if (this._unsub) { this._unsub(); this._unsub = null; } }
  render() {
    const c = 50, r = 40;
    const arc = (a0, a1, color) => {
      const p = (a) => [c + r * Math.sin(a * Math.PI / 180), c - r * Math.cos(a * Math.PI / 180)];
      const [x0, y0] = p(a0), [x1, y1] = p(a1);
      return svg`<path fill=${color} d=${`M ${c} ${c} L ${x0} ${y0} A ${r} ${r} 0 0 1 ${x1} ${y1} Z`}></path>`;
    };
    const hours = (this._hours || []).map((h, k) =>
      arc(k * 15, (k + 1) * 15, h.temperature > 0 ? "#cc2200" : "#0022cc"));
    return html`<ha-card><div class="outer-clock"><svg viewBox="0 0 100 100">${hours}</svg></div></ha-card>`;
  }
}
customElements.define("sectograph-card", StandIn);
"""


def _stand_in(tmp_path: object, resubscribe: bool = True) -> object:
    """The stand-in card in *tmp_path*; without *resubscribe* it subscribes
    with ``resubscribe: false``."""
    from pathlib import Path

    root = Path(str(tmp_path))
    (root / "lit-core-3.3.3.min.js").write_text("", encoding="utf-8")
    card = root / "sectograph-card.js"
    source = _STAND_IN
    if not resubscribe:
        call = "entity_id: this._config.weather_entity })"
        assert source.count(call) == 1
        source = source.replace(
            call,
            "entity_id: this._config.weather_entity }, { resubscribe: false })",
        )
    card.write_text(source, encoding="utf-8")
    return card


def test_the_instrument_reads_a_stand_in_cards_stripe_and_subscription(
    tmp_path: object,
) -> None:
    """The instrument: a stand-in card that subscribes and paints one SVG arc
    per forecast hour (red above 0 °C, blue at or below) reads as showing
    weather, one colour per hour, holding one open subscription on the current
    connection; the same card with no ``weather_entity`` shows no weather
    colour; the fake rejects a subscribe for an entity ``hass`` holds no state
    for."""
    from pathlib import Path

    card = Path(str(_stand_in(tmp_path)))
    scenario = weather_scenario(
        day_forecast([5, -5] * 12, [50] * 24), calendars=()
    )
    raw = rt.render(scenario, card)
    (frame,) = raw.frames
    control = rt.render(without_weather(scenario), card).frames[0]
    profile = weather_colors(frame, control)
    first, why = steady(profile, 0)
    assert why == [] and [c.hex() for c in first] == ["#cc2200"]
    second, _ = steady(profile, 1)
    assert [c.hex() for c in second] == ["#0022cc"]
    (sub,) = frame.held()
    assert sub.state == "open" and sub.current and sub.messages == 1
    assert sub.msg == SUBSCRIBE_MESSAGE
    assert not shows_weather(control, control)
    missing = weather_scenario(_GOOD, calendars=(), states=())
    gone = rt.render(missing, card).frames[0]
    assert [s.state for s in gone.subscriptions] == ["failed"]
    assert not shows_weather(gone, control)


def test_the_instrument_follows_pushes_reconnects_and_strays(
    tmp_path: object,
) -> None:
    """The instrument: on the stand-in card, a pushed forecast reaches the open
    subscription; after a reconnect the old subscription (never closed by the
    stand-in) is still held and is the one a stray message reaches, and the new
    connection's subscribe gets the current forecast; disconnecting closes the
    subscription the stand-in holds."""
    from pathlib import Path

    card = Path(str(_stand_in(tmp_path)))
    push = _later(START, 60)
    reconnect = _later(START, 120)
    stray = _later(START, 180)
    scenario = weather_scenario(
        now=START,
        frames=(START, push, reconnect, stray),
        timeline=[(None, day_forecast([5] * 24, [50] * 24)),
                  (push, day_forecast([-5] * 24, [50] * 24))],
        strays=(rt.Stray(stray, day_forecast([5] * 24, [50] * 24)),),
        frame_steps=(rt.FrameStep(reconnect, ("reconnect", "hass")),),
        calendars=(),
    )  # fmt: skip
    rendered = rt.render(scenario, card)
    assert rendered.errors() == []
    control = rt.render(without_weather(scenario), card).frames[0]

    def hour0(at: str) -> list[str]:
        return [
            c.hex()
            for c in steady(weather_colors(rendered.frame(at), control), 0)[0]
        ]

    assert hour0(START) == ["#cc2200"]
    assert hour0(push) == ["#0022cc"]
    held = rendered.frame(reconnect).held()
    # The stand-in keeps its first subscription and never asks again.
    assert [(s.connection, s.current) for s in held] == [(1, False)]
    assert hour0(stray) == ["#cc2200"], "the stray reached the old callback"
    assert rendered.subscriptions_after_disconnect == 0
    assert rendered.subscriptions[0].state == "closed"
