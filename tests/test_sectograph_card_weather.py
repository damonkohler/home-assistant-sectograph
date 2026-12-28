"""The weather graphs of the sectograph card (``custom:sectograph-card``).

With a ``weather_entity`` whose hourly forecast holds hours of the dial day
that have not ended, the sky band's inner 12 px, the weather band, hold two
width graphs: from the band's middle, the temperature's reaches outward and the
chance of rain's inward, each a smooth line through its values at the hours'
middles. A missing value and an hour without a forecast leave a hole; without a
usable forecast there are no graphs. The card holds one
``weather/subscribe_forecast`` subscription through ``hass.connection`` while
it is on the page and follows it within a minute.

``sectograph_card_ink`` reads the graphs here, from the card's own module
(``tests/sectograph_card_runtime.py``, whose fake ``hass.connection`` answers
the subscription); the browser fixture render
(``tests/sectograph_fixture_render.mjs``, ``look.ink``) checks that reading.

Angles are degrees clockwise from 00:00 at the top, 15 to an hour.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import NamedTuple

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_runtime as rt
from tests import test_sectograph_card_sun as sun
from tests.sectograph_card_ink import Ink, same

HOUR_DEG = 15.0
# The weather band is the sky band's inner 12 px, so the two graphs meet 32 px
# in from the dial's edge. Its outermost px stays dark.
MIDDLE_PX = 32
FILL_PX = 6
DARK_LINE_PX = 26.5
STEP_PX = 0.1
WIDTH_TOLERANCE_PX = 0.5
# Read this many px past a full rain fill, so one that runs over shows.
OVERRUN_PX = 2
CONSTANT_CHANCE = 60
CONSTANT_TEMPERATURE = 10


# ---------------------------------------------------------------------------
# Reading the graphs
# ---------------------------------------------------------------------------


class Fill(NamedTuple):
    """How many px a graph reaches from the band's middle (NaN with a hole in
    it), and its color there."""

    px: float
    color: rt.Color | None


Fills = tuple[Fill, Fill]


def fills_at(ink: Ink, angle: float) -> Fills:
    """The temperature's graph (outward) and the rain's (inward) at
    *angle*."""

    def fill(reach: int) -> Fill:
        steps = round(abs(reach) / STEP_PX)
        middle = ink.half - MIDDLE_PX
        radii = [middle + (k + 0.5) * reach / steps for k in range(steps)]
        lit = [not ink.bare(angle, r) for r in radii]
        if not any(lit):
            return Fill(0, None)
        px = sum(lit) * STEP_PX if all(lit[: sum(lit)]) else math.nan
        return Fill(px, ink.at(angle, radii[lit.index(True)]))

    return fill(FILL_PX), fill(-FILL_PX - OVERRUN_PX)


def graphs(frame: rt.Frame) -> list[Fills]:
    """Both graphs at each hour's middle."""
    ink = Ink(frame)
    return [fills_at(ink, (hour + 0.5) * HOUR_DEG) for hour in range(24)]


def shows_weather(frame: rt.Frame) -> bool:
    return any(fill.px for fills in graphs(frame) for fill in fills)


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
    sky band is the day and night line alone."""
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


def assert_shows_weather(frame: rt.Frame, what: str) -> None:
    assert shows_weather(frame), f"{what}: no graph at {frame.now}"


def _later(text: str, seconds: int) -> str:
    return (
        datetime.fromisoformat(text) + timedelta(seconds=seconds)
    ).isoformat()


DAY_SCENARIO = weather_scenario(fx.day_forecast())


def test_the_fall_back_days_repeated_hour_shows_the_later_forecast_hour() -> (
    None
):
    """On the fall-back day the 02:00 arc shows the later of its two forecast
    hours (02:00 CET, 30 °C at 90 %), not the earlier (02:00 CEST, -10 °C at 20
    %)."""
    frame = render_ok(fx.WEATHER_FALL_BACK.scenario())
    warmth, rain = graphs(frame)[2]
    assert rain.px == pytest.approx(5.4, abs=WIDTH_TOLERANCE_PX)
    assert warmth.color is not None
    assert hue_of(warmth.color) == pytest.approx(0, abs=HUE_TOLERANCE)


def test_show_sun_false_keeps_the_graphs() -> None:
    hidden = render_ok(
        weather_scenario(
            fx.day_forecast(), config={**fx.WEATHER_CONFIG, "show_sun": False}
        )
    )
    want = graphs(render_ok(DAY_SCENARIO))
    assert_shows(graphs(hidden), want, "show_sun false")


# ---------------------------------------------------------------------------
# Which color a value gets
# ---------------------------------------------------------------------------

HUE_TOLERANCE = 2.0
STRONG_SATURATION = 0.5
GRAPHIC_CONTRAST = 3.0
RAIN_CONTRAST = 1.5
CHILLY_C = 3


def hue_of(color: rt.Color) -> float:
    """The HSL hue in degrees, read -60..300 so red sits at 0."""
    hue, _, _ = rt.hsl(color)
    return hue - 360 if hue > 300 else hue


def scale_hue(celsius: float) -> float:
    """240 degrees (blue) at -10 °C and below, 0 (red) at 30 °C and above."""
    return 240 * (30 - min(30, max(-10, celsius))) / 40


def test_temperatures_and_rain_have_their_colors() -> None:
    """Criterion 8: from -25 to 45 °C each temperature's hue is today's, in a
    strong color; the rain is one blue whatever its chance; both are 3:1
    against the dial, and the blue 1.5:1 against each temperature under 3
    °C."""
    ink = Ink(render_ok(DAY_SCENARIO))
    surface = ink.surface(ink.half - MIDDLE_PX)
    shown = graphs(render_ok(DAY_SCENARIO))
    # A high chance of rain, and a low one apart from it.
    two = hourly_from(fx.at(10), [5] * 6, [100, 100, 0, 0, 20, 20])
    apart = graphs(render_ok(weather_scenario(json.dumps(two), now=fx.at(9))))
    blues = [rain.color for _, rain in (*shown, *apart) if rain.color]
    assert blues and all(same(blue, blues[0]) for blue in blues)
    blue = blues[0]
    assert 190 <= hue_of(blue) <= 240, rt.describe_color(blue)
    assert rt.contrast(blue, surface) >= GRAPHIC_CONTRAST
    failures = []
    for celsius, (warmth, _) in zip(fx.DAY_TEMPERATURES, shown, strict=True):
        color = warmth.color
        assert color is not None, f"{celsius} °C shows nothing"
        if not (
            abs(hue_of(color) - scale_hue(celsius)) <= HUE_TOLERANCE
            and rt.hsl(color)[1] >= STRONG_SATURATION
            and rt.contrast(color, surface) >= GRAPHIC_CONTRAST
            and (
                celsius >= CHILLY_C or rt.contrast(color, blue) >= RAIN_CONTRAST
            )
        ):
            failures.append(f"{celsius} °C: {rt.describe_color(color)}")
    assert failures == []


def test_an_in_between_color_is_that_of_the_in_between_temperature() -> None:
    """Criterion 8: between an hour of 0 °C and one of 20 °C, the hue is that
    of the temperature the graph's width stands for."""
    scenario = weather_scenario(
        json.dumps(hourly_from(fx.at(10), [0, 20], [0, 0])), now=fx.at(9, 30)
    )
    ink = Ink(render_ok(scenario))
    for k in range(1, 15):
        warmth, _ = fills_at(ink, 10.5 * HOUR_DEG + k)
        assert warmth.color is not None
        want = scale_hue(20 * (warmth.px - 1) / 4)
        assert hue_of(warmth.color) == pytest.approx(want, abs=10), k


def test_fahrenheit_temperatures_are_converted_before_the_hue() -> None:
    """An entity reading in °F shows the graphs of one reading the same
    temperatures in °C."""
    chances = [CONSTANT_CHANCE] * 24
    celsius = weather_scenario(day_forecast(fx.DAY_TEMPERATURES, chances))
    fahrenheit = weather_scenario(
        day_forecast([fx.fahrenheit(t) for t in fx.DAY_TEMPERATURES], chances),
        states=(fx.weather_state(unit="°F"), fx._WEATHER_SKY),
    )
    got, want = (graphs(render_ok(s)) for s in (fahrenheit, celsius))
    assert_shows(got, want, "°F")


# ---------------------------------------------------------------------------
# How wide a value fills
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Graph:
    """The forecast hours from ``first`` on, and the px each hour fills
    outward and inward at its middle, at each instant the card is shown; an
    hour without a value is left out."""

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
              {20: 1, 21: 2.2, 22: 2.6, 23: 5}, {20: 0, 21: 3, 22: 6, 23: 6},
          )}, width=280),
    # The hour without a temperature is not a 0 °C one: 15 °C stays coldest.
    # 15.4 °C, not rounded, is 1 + 4 * 0.4 px.
    Graph("missing_values", fx.at(10),
          [15, None, 15.4, 16], [fx.OMIT, -20, 75, 0],
          {fx.at(9, 30): ({10: 1, 12: 2.6, 13: 5}, {11: 0, 12: 4.5, 13: 0})}),
    Graph("jumps", fx.at(10), [5, 30, 5], [0, 100, 0],
          {fx.at(9, 30): ({10: 1, 11: 5, 12: 1}, {10: 0, 11: 6, 12: 0})}),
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
    # No hour starts at 02:00, so both graphs end at 02:00 and start at 03:00.
    Graph("spring_forward", f"{fx.SPRING_DAY_ISO}T00:00:00+01:00",
          [0, 5, 10, 20], [50, 50, 100, 100],
          {f"{fx.SPRING_DAY_ISO}T00:30:00+01:00": (
              {0: 1, 1: 2, 3: 3, 4: 5}, {0: 3, 1: 3, 3: 6, 4: 6},
          )}),
]  # fmt: skip


@pytest.mark.parametrize("row", GRAPHS, ids=[g.id for g in GRAPHS])
def test_the_graphs_go_smoothly_through_each_hours_value(row: Graph) -> None:
    """Criterion 7: at each hour's middle the temperature reaches 1 to 5 px
    outward by its place in the shown hours' range (5 px when all are equal)
    and the chance, clamped, 6 px per 100 % inward. Between the middles the
    width goes one way, without a step and never beyond either value; it stays
    level from the start of a run of hours to its first middle and from its last
    middle to its end, and shows nothing beyond. The outermost px of the band
    stays dark."""
    scenario = weather_scenario(
        json.dumps(hourly_from(row.first, row.temperatures, row.chances)),
        now=next(iter(row.shown)),
        frames=list(row.shown),
        width=row.width,
    )
    for frame in render_frames(scenario).frames:
        ink = Ink(frame)
        # Every degree from half a degree past midnight on.
        shown = [fills_at(ink, k + 0.5) for k in range(360)]
        for side, values in enumerate(row.shown[frame.now]):
            got = [fills[side].px for fills in shown]
            what = f"{('outward', 'inward')[side]} at {frame.now}"
            for k, px in enumerate(got):
                low, high = _span(values, k)
                assert min(low, high) - 0.3 <= px <= max(low, high) + 0.3, (
                    f"{px:.1f} px at {k + 0.5} deg, want {low} to {high} {what}"
                )
                if low == high or k % 15 == 7:
                    continue
                on = (px - got[k - 1]) * (1 if high > low else -1)
                assert -0.15 <= on <= 1.2, f"{on:.1f} px on at {k} deg, {what}"
        for hour in range(24):
            angle = (hour + 0.5) * HOUR_DEG
            assert ink.bare(angle, ink.half - DARK_LINE_PX), (
                f"no dark px at {hour}"
            )


def _span(values: Mapping[int, float], k: int) -> tuple[float, float]:
    """The px at the hours' middles before and after half a degree past *k*,
    or the value of a middle itself and beside a hole; 0 in a hole."""
    hour, degree = divmod(k, 15)
    if hour not in values:
        return 0.0, 0.0
    own = values[hour]
    if degree < 7:
        return values.get(hour - 1, own), own
    return own, values.get(hour + 1, own) if degree > 7 else own


def test_the_weather_band_has_no_read_out_and_no_legend() -> None:
    """Criterion 7: the card has no tooltip and no text that the same card
    without the weather does not have (10:00 and 11:00 have no weather
    mark)."""
    scenario = weather_scenario(
        json.dumps(hourly_from(fx.at(10), [5, 9], [40, 80])), now=fx.at(9, 30)
    )
    frame, control = render_ok(scenario), control_of(scenario)
    assert_shows_weather(frame, "two forecast hours")
    tips, plain = (
        [t for el in f.root.iter() if (t := rt.tooltip_of(el))]
        for f in (frame, control)
    )
    assert tips == plain
    assert visible_text(frame) == visible_text(control)


# ---------------------------------------------------------------------------
# Missing hours and values
# ---------------------------------------------------------------------------


def test_ended_hours_and_hours_beyond_the_forecast_show_nothing() -> None:
    """At 10:30, with forecast hours from 08:00 to 18:00 (and the day before's
    last hour), both graphs run from 10:00, the hour that has not ended, to
    18:00."""
    ink = Ink(render_ok(fx.WEATHER_ENDED_AND_MISSING.scenario()))
    for at, lit in ((149.5, False), (150.5, True), (270.5, False)):
        assert bool(fills_at(ink, at)[0].px) is lit, at
    bare = [*range(10), *range(18, 24)]
    assert not any(
        fill.px for h in bare for fill in fills_at(ink, (h + 0.5) * HOUR_DEG)
    )


MISSING = [
    (0, fx.OMIT), (0, None), (0, "warm"), (0, {"value": 12}),
    (1, fx.OMIT), (1, None), (1, "lots"),
]  # fmt: skip


@pytest.mark.parametrize(("side", "value"), MISSING, ids=str)
def test_a_missing_value_leaves_a_hole_in_its_own_graph(
    side: int, value: object
) -> None:
    """An hour whose temperature (or chance) is missing or not a number shows
    only the other graph."""
    values: list[list[object]] = [
        [CONSTANT_TEMPERATURE] * 24,
        [CONSTANT_CHANCE] * 24,
    ]
    values[side][13] = value
    shown = graphs(render_ok(weather_scenario(day_forecast(*values))))
    got = [[bool(fill.px) for fill in fills] for fills in shown]
    want = [[True, True] for _ in range(24)]
    want[13][side] = False
    assert got == want


@dataclass(frozen=True)
class NoWeather:
    """A card that must show no graph."""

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
def test_without_a_usable_forecast_there_are_no_graphs(
    row: NoWeather,
) -> None:
    """With no weather entity named, the entity missing or unavailable (even
    when its subscription still sends hours), the subscription failing, or no
    forecast hour (``null``, empty, hours of other days only, entries without a
    time, every hour ended), the card shows no graph, no error and no other
    text for it. The control (a usable forecast on the same day) shows its
    graphs."""
    assert_shows_weather(render_ok(weather_scenario(_GOOD)), "the control")
    scenario = _no_weather_scenario(row)
    frame = render_ok(scenario)
    assert not shows_weather(frame)
    assert visible_text(frame) == visible_text(control_of(scenario))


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


def reference_graphs(forecast: str, now: str) -> list[Fills]:
    """The graphs of a card set up at *now* that shows *forecast* from the
    start."""
    frame = render_ok(weather_scenario(forecast, now=now))
    assert_shows_weather(frame, f"the reference card at {now}")
    return graphs(frame)


def assert_shows(
    got: Sequence[Fills], want: Sequence[Fills], what: str
) -> None:
    off = [
        f"{h:02d}:00 shows {g}, want {w}"
        for h, (g, w) in enumerate(zip(got, want, strict=True))
        if g != w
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
    cold); a minute later the graphs show it, as a card set up with it shows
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
        graphs(rendered.frame(START)),
        reference_graphs(COLD_DAY, START),
        "before the push",
    )
    assert_shows(
        graphs(rendered.frame(after)),
        reference_graphs(HOT_DAY, after),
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
    lit, dark = (graphs(rendered.frame(at))[10] for at in (before, after))
    assert all(fill.px for fill in lit), "10:00 shows nothing before it ends"
    assert not any(fill.px for fill in dark)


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
        graphs(rendered.frame(after)),
        reference_graphs(fx.day_forecast(), after),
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
        graphs(rendered.frame(after)),
        reference_graphs(HOT_DAY, after),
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
        graphs(rendered.frame(after)),
        reference_graphs(HOT_DAY, after),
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
        graphs(rendered.frame(after)),
        reference_graphs(HOT_DAY, after),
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
    minute later the graphs still show the current subscription's forecast."""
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
        graphs(rendered.frame(after)),
        reference_graphs(HOT_DAY, after),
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
        graphs(rendered.frame(after)),
        reference_graphs(HOT_DAY, after),
        "a minute after the reconnect",
    )


@pytest.mark.parametrize(
    "lost", [True, False], ids=["connection_lost", "error"]
)
def test_a_failed_reopen_after_a_forecast_showed(lost: bool) -> None:
    """The card shows a forecast, then Home Assistant reconnects with a new
    connection object and the new subscribe is rejected. Rejected because the
    connection dropped, the graphs keep the forecast and the card subscribes
    again at its next tick (within a minute of the reconnect); rejected with an
    error, the graphs look as they would without ``weather_entity`` and the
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
            graphs(rendered.frame(reconnect)),
            reference_graphs(COLD_DAY, reconnect),
            "right after the connection-lost rejection",
        )
        assert_holds_one(rendered.frame(soon))
        assert_shows(
            graphs(rendered.frame(soon)),
            reference_graphs(HOT_DAY, soon),
            "30 s after the connection-lost rejection",
        )
        return
    assert not shows_weather(failed), (
        "the graphs still show a forecast after the subscription error"
    )
    assert rendered.frame(soon).held() == [], "subscribed again within 30 s"
    assert_holds_one(rendered.frame(later))
    assert_shows(
        graphs(rendered.frame(later)),
        reference_graphs(HOT_DAY, later),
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
    assert not shows_weather(rendered.frame(frames[-1]))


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
    assert not shows_weather(unavailable)
    assert_holds_one(rendered.frame(after))
    assert_shows(
        graphs(rendered.frame(after)),
        reference_graphs(HOT_DAY, after),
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
        graphs(rendered.frame(frames[-1])),
        reference_graphs(pushes[-1][1], frames[-1]),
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
        graphs(rendered.frame(frames[5])),
        reference_graphs(COLD_DAY, frames[5]),
        "25 minutes in, before the subscription counts as dead",
    )
    end = frames[-1]
    now = assert_holds_one(rendered.frame(end))
    assert now.id == 2, rendered.frame(end).subscriptions
    assert_shows(
        graphs(rendered.frame(end)),
        reference_graphs(HOT_DAY, end),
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
    assert not shows_weather(rendered.frame(half))
    now = assert_holds_one(rendered.frame(after))
    assert now.id == 2, rendered.frame(after).subscriptions
    assert_shows(
        graphs(rendered.frame(after)),
        reference_graphs(HOT_DAY, after),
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
# The rest of the dial
# ---------------------------------------------------------------------------


def test_the_weather_graphs_leave_the_rest_of_the_dial_as_it_was() -> None:
    """With the graphs shown, the event wedges, sun markers and hour numbers
    render exactly as on the same card without a weather entity."""
    frame = render_ok(DAY_SCENARIO)
    control = control_of(DAY_SCENARIO)
    assert_shows_weather(frame, "a full day of forecast hours")
    assert sun.events_rendering(frame) == sun.events_rendering(control)
    for cls in (rt.SUN_MARKER_CLASS, "hour"):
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
  static get styles() { return css`:host { --dark: #252526; } .outer-clock { background: radial-gradient(closest-side, #252526, #252526); }`; }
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


def test_the_instrument_reads_a_stand_in_cards_graph_and_subscription(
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
    assert [f[0].color and f[0].color.hex() for f in graphs(frame)[:2]] == [
        "#cc2200",
        "#0022cc",
    ]
    (sub,) = frame.held()
    assert sub.state == "open" and sub.current and sub.messages == 1
    assert sub.msg == SUBSCRIBE_MESSAGE
    assert not shows_weather(control)
    missing = weather_scenario(_GOOD, calendars=(), states=())
    gone = rt.render(missing, card).frames[0]
    assert [s.state for s in gone.subscriptions] == ["failed"]
    assert not shows_weather(gone)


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

    def hour0(at: str) -> str | None:
        color = graphs(rendered.frame(at))[0][0].color
        return color.hex() if color else None

    assert hour0(START) == "#cc2200"
    assert hour0(push) == "#0022cc"
    held = rendered.frame(reconnect).held()
    # The stand-in keeps its first subscription and never asks again.
    assert [(s.connection, s.current) for s in held] == [(1, False)]
    assert hour0(stray) == "#cc2200", "the stray reached the old callback"
    assert rendered.subscriptions_after_disconnect == 0
    assert rendered.subscriptions[0].state == "closed"
