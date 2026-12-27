"""The weather marks of the sectograph card (``custom:sectograph-card``).

Each forecast hour that has not ended and starts at 00, 03, ..., 21 o'clock on
the dial day shows a weather mark in the gutter at that hour: the condition's
icon and the temperature rounded to a whole degree, halves up
(``sectograph_card_marks``). A mark whose box would overlap a sun, alarm or
travel icon in its final place is left out, and the other icon stays; marks
never move. Hovering over or pressing a mark shows the hour, the condition's
name, the temperature and the chance of precipitation, each left out when
missing. The marks follow the forecast, the ending hours and the dial day
within a minute.

What is checked where:

* here, offline, through the card's own module
  (``tests/sectograph_card_runtime.py``, whose fake ``hass.connection``
  answers the subscription): which marks render, their angle (the DOM's
  rotation of the mark, else the mean of its icon's and its text's), the
  icon each draws, its text, its tooltip, the marks left out beside other
  icons (cards whose outcome holds for any 12 to 16 px icon beside a
  temperature up to the gutter's width), and the updates over time;
* by the browser fixture render (``tests/sectograph_fixture_render.mjs``,
  the ``marks`` verdicts) on every card with a weather entity
  (``sectograph_card_fixtures.WEATHER_FIXTURES`` and ``MARK_FIXTURES``):
  the 12 px icon minimum, the gutter, the icon's 3:1 and the temperature's
  4.5:1 contrast against the gutter, the painted position (the mean angle
  of the icon's and the temperature's boxes), the marks left out by the
  boxes as the page lays them out (a travel icon on a mark's temperature
  only among them), hover and press.

The interface the card must expose: inside the dial (``.outer-clock``) each
weather mark is one element of class ``weather-mark``
(``sectograph_card_marks.MARK_CLASS``) holding its icon, drawn as inline SVG
with the condition's ``@mdi/js`` path (``tests/sectograph_card_mdi.py``), and
its temperature as text; the tooltip nearest its icon's path (``title`` or an
SVG ``<title>``, on the path, an ancestor inside the dial, else any inside the
mark) is its read-out, as a pointer over the icon shows it. Angles are degrees
clockwise from 00:00 at the top; 5 minutes is 1.25 degrees.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_marks as marks
from tests import sectograph_card_mdi as mdi
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_trips as trips
from tests import test_sectograph_card_alarm as alarm_tests
from tests import test_sectograph_card_sun as sun
from tests import test_sectograph_card_travel_icons as travel_icons
from tests import test_sectograph_card_weather as weather_tests

TOLERANCE_DEG = 1.25
OTHER_PAINTERS = frozenset(
    ["event", rt.SUN_MARKER_CLASS, trips.TRAVEL_ICON_CLASS, "overflow-mark"]
)
_ALL_WEATHER_PATHS = tuple(mdi.WEATHER_ICON_PATHS.values())


# ---------------------------------------------------------------------------
# Reading the card
# ---------------------------------------------------------------------------


def _in_title(el: rt.Element) -> bool:
    return any(n.tag == "title" for n in el.chain())


def mark_elements(frame: rt.Frame) -> list[rt.Element]:
    """The visible ``.weather-mark`` elements in the card, outermost of
    nested ones."""
    found = [
        el
        for el in frame.root.iter()
        if not el.is_host
        and marks.MARK_CLASS in el.classes
        and frame.visible(el)
    ]
    ids = {id(el) for el in found}
    return [el for el in found if not any(id(a) in ids for a in el.chain()[1:])]


def drawn_paths(frame: rt.Frame, el: rt.Element) -> list[rt.Element]:
    return [
        p
        for p in el.iter()
        if p.tag == "path"
        and p.attrs.get("d", "").strip()
        and not _in_title(p)
        and frame.visible(p)
    ]


def _own_text(el: rt.Element) -> str:
    return "".join(c for c in el.children if isinstance(c, str)).strip()


def text_carriers(frame: rt.Frame, el: rt.Element) -> list[rt.Element]:
    """The visible elements of *el* holding text of their own (a
    ``<title>`` aside)."""
    return [
        n
        for n in el.iter()
        if n.tag != "title"
        and not _in_title(n)
        and _own_text(n)
        and frame.visible(n)
    ]


def mean_angle(angles: Sequence[float]) -> float:
    x = sum(math.sin(math.radians(a)) for a in angles)
    y = sum(math.cos(math.radians(a)) for a in angles)
    return math.degrees(math.atan2(x, y)) % 360


def _angle_of(frame: rt.Frame, el: rt.Element) -> float | None:
    try:
        return sun.marker_angle(frame, el)
    except rt.HarnessError:
        return None


def mark_angle(frame: rt.Frame, el: rt.Element) -> float:
    """The mark's angle: the DOM's rotation of the mark (or its SVG
    geometry), else the mean of its icon's and its text's."""
    whole = sun.css_rotation(frame, el)
    if whole is not None:
        return whole
    if geo.owning_svg(el) is not None:
        return sun.marker_angle(frame, el)
    parts = [geo.owning_svg(p) or p for p in drawn_paths(frame, el)[:1]]
    parts += text_carriers(frame, el)
    angles = [a for p in parts if (a := _angle_of(frame, p)) is not None]
    if not angles:
        raise rt.HarnessError("a weather mark shows no angle")
    return mean_angle(angles)


@dataclass(frozen=True)
class Mark:
    element: rt.Element
    angle: float
    paths: tuple[str, ...]
    text: str
    tooltip: str

    @property
    def hour(self) -> float:
        return self.angle / 15

    @property
    def icon_names(self) -> list[str]:
        """The weather icons whose ``@mdi/js`` path the mark draws."""
        return [
            name
            for name, d in mdi.WEATHER_ICON_PATHS.items()
            if any(mdi.same_path(p, d) for p in self.paths)
        ]

    @property
    def generic(self) -> bool:
        """It draws an icon, and none of the listed condition icons."""
        return bool(self.paths) and not self.icon_names


def read_marks(frame: rt.Frame) -> list[Mark]:
    """The weather marks in the dial, each checked to be no event wedge,
    sun marker, travel icon or alarm icon, by angle."""
    (dial,) = frame.dials
    out = []
    for el in mark_elements(frame):
        assert any(n is dial for n in el.chain()), (
            "a weather mark outside the dial"
        )
        for node in el.chain():
            hit = OTHER_PAINTERS & node.classes
            assert not hit, f"a weather mark is inside a .{sorted(hit)[0]}"
        assert alarm_tests.alarm_carriers(frame, el) == [], (
            "a weather mark holds the alarm icon"
        )
        paths = drawn_paths(frame, el)
        # What a pointer over the mark's icon shows: its nearest tooltip.
        tip_of = paths[0] if paths else el
        out.append(
            Mark(
                el,
                mark_angle(frame, el),
                tuple(p.attrs["d"] for p in paths),
                el.text(lambda e: e.tag == "title" or not frame.visible(e)),
                trips.tooltip_within(tip_of, dial),
            )
        )
    return sorted(out, key=lambda m: m.angle)


def marks_by_hour(frame: rt.Frame) -> dict[int, Mark]:
    """The marks by the mark hour each sits within 5 minutes of; a mark
    near no mark hour, or two near one, fails."""
    out: dict[int, Mark] = {}
    stray = []
    for m in read_marks(frame):
        near = [
            h
            for h in marks.MARK_HOURS
            if geo.angle_gap(m.angle, h * 15) <= TOLERANCE_DEG
        ]
        if len(near) != 1:
            stray.append(f"a mark at {m.angle:.2f} deg ({m.hour:.3f} h)")
            continue
        assert near[0] not in out, f"two marks at {near[0]:02d}:00"
        out[near[0]] = m
    assert stray == [], (
        f"at {frame.now}: {stray}, want each within {TOLERANCE_DEG} deg of a mark hour"
    )
    return out


def shown_hours(frame: rt.Frame) -> list[int]:
    return sorted(marks_by_hour(frame))


def weather_icons_anywhere(frame: rt.Frame) -> list[str]:
    """Every visible weather condition icon path in the card, and every
    ``.weather-mark``."""
    out = [
        f"<{e.tag} class={e.attrs.get('class')!r}>"
        for e in mark_elements(frame)
    ]
    for p in frame.root.iter():
        if p.tag != "path" or not frame.visible(p):
            continue
        d = p.attrs.get("d", "")
        if any(mdi.same_path(d, w) for w in _ALL_WEATHER_PATHS):
            out.append(
                f"a weather icon path in <{p.parent.tag if p.parent else '?'}>"
            )
    return out


# ---------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------

NO_SUN = (fx.weather_state(),)
DAY_A = fx.mark_day(fx.MARK_ROWS_A)
DAY_B = fx.mark_day(fx.MARK_ROWS_B)


def marks_scenario(
    forecast: str | None = None,
    *,
    now: str = fx.at(0, 30),
    states: Sequence[rt.State] = NO_SUN,
    frames: Sequence[str] | None = None,
    config: dict[str, object] | None = None,
    timeline: Sequence[tuple[str | None, str]] | None = None,
    strays: Sequence[rt.Stray] = (),
    frame_steps: Sequence[rt.FrameStep] = (),
) -> rt.Scenario:
    """A card at *now* on that day's errands with no sun icons (unless
    *states* says otherwise), naming the fixture weather entity, whose
    subscription sends *forecast* or the *timeline* of forecasts
    (``weather_tests.weather_scenario``)."""
    return weather_tests.weather_scenario(
        forecast,
        now=now,
        states=states,
        frames=frames,
        config=config,
        timeline=timeline,
        strays=strays,
        frame_steps=frame_steps,
    )


def render_frames(scenario: rt.Scenario) -> rt.Rendered:
    return weather_tests.render_frames(scenario)


def render_ok(scenario: rt.Scenario) -> rt.Frame:
    return weather_tests.render_ok(scenario)


@cache
def _rendered_fixture(fixture_id: str) -> rt.Frame:
    (fixture,) = [f for f in fx.ALL_FIXTURES if f.id == fixture_id]
    return render_ok(fixture.scenario())


def expected_marks(
    forecast: str, now: str, unit: str = "°C"
) -> dict[int, marks.MarkHour]:
    return {
        m.hour: m for m in marks.mark_hours(json.loads(forecast), now, unit)
    }


def _later(text: str, seconds: int) -> str:
    return (
        datetime.fromisoformat(text) + timedelta(seconds=seconds)
    ).isoformat()


def assert_hours(
    frame: rt.Frame, want: Sequence[int], what: str
) -> dict[int, Mark]:
    got = marks_by_hour(frame)
    assert sorted(got) == sorted(want), (
        f"{what}: at {frame.now} weather marks at {sorted(got)} o'clock, "
        f"want {sorted(want)}"
    )
    return got


# ---------------------------------------------------------------------------
# Which marks show, where
# ---------------------------------------------------------------------------


def test_each_three_hourly_forecast_hour_shows_one_mark_at_its_hour() -> None:
    """With a forecast hour for every hour of the day, none ended, the dial
    shows exactly eight weather marks, one within 5 minutes of each of 00:00,
    03:00, ..., 21:00, and none at any other hour."""
    frame = render_ok(marks_scenario(DAY_A))
    assert_hours(frame, marks.MARK_HOURS, "a full day of forecast hours")


@pytest.mark.parametrize(
    ("now", "want"),
    [
        pytest.param(fx.at(10, 30), (12, 15, 18, 21), id="at_10_30"),
        pytest.param(
            fx.at(10, 0), (9, 12, 15, 18, 21), id="at_10_00_not_ended"
        ),
        pytest.param(fx.at(10, 1), (12, 15, 18, 21), id="at_10_01_ended"),
        pytest.param(fx.at(21, 59), (21,), id="at_21_59"),
    ],
)
def test_ended_hours_and_the_next_days_hours_show_no_mark(
    now: str, want: tuple[int, ...]
) -> None:
    """An hour has ended when it ends before the current time, so at 10:00 the
    09:00 mark still shows and by 10:01 it does not; the forecast runs into the
    next day, whose 00:00 to 09:00 hours never show on this dial day."""
    frame = render_ok(marks_scenario(DAY_A, now=now))
    assert_hours(frame, want, f"set up at {now}")


def test_a_forecast_starting_at_14_shows_marks_from_15() -> None:
    """The forecast starts at 14:00 (an hour that starts at no mark hour), so
    the dial shows marks at 15:00, 18:00 and 21:00 only."""
    assert fx.MARKS_FROM_14.weather is not None
    frame = render_ok(marks_scenario(fx.MARKS_FROM_14.weather.forecast_json))
    assert_hours(frame, (15, 18, 21), "a forecast from 14:00")


def test_the_mark_fixtures_hold_the_marks_offline() -> None:
    """On the browser render's mark fixtures, offline: each shows a mark at
    every hour its forecast gives one, but those it is built to leave out."""
    failures = []
    for fixture in fx.MARK_FIXTURES:
        payload = fixture.marks_payload()
        assert payload is not None
        want = {h["hour"] for h in payload["hours"]} - set(
            payload["left_out"] or ()
        )
        got = set(marks_by_hour(_rendered_fixture(fixture.id)))
        if got != want:
            failures.append(
                f"{fixture.id}: marks at {sorted(got)}, want {sorted(want)}"
            )
    assert failures == [], failures


# ---------------------------------------------------------------------------
# The icon
# ---------------------------------------------------------------------------

_LISTED = [(c.value, c.value) for c in marks.CONDITIONS]
_OTHER = [
    ("exceptional", "exceptional"),
    ("Fixture haze", "synthetic_unknown"),
    (fx.OMIT, "missing"),
    (None, "null"),
]


def _all_marks(condition: object) -> str:
    return fx.mark_day({h: (10, 50, condition) for h in marks.MARK_HOURS})


@pytest.mark.parametrize(
    "condition", [c for c, _ in _LISTED], ids=[i for _, i in _LISTED]
)
def test_a_mark_shows_its_conditions_icon(condition: str) -> None:
    """Every mark of a day whose hours are all *condition* draws that
    condition's icon (``sunny`` the sun, ``clear-night`` the moon,
    ``partlycloudy`` the part-cloud, ``cloudy`` the cloud, ``fog`` the fog;
    ``rainy``/``pouring`` rain, ``lightning``/``lightning-rainy`` lightning,
    ``snowy``/``snowy-rainy`` snow, ``hail`` hail, ``windy``/``windy-variant``
    wind), as Home Assistant draws them (``@mdi/js``), and no other condition's
    icon."""
    frame = render_ok(marks_scenario(_all_marks(condition)))
    shown = assert_hours(frame, marks.MARK_HOURS, condition)
    want = set(marks.icons_for(condition))
    failures = [
        f"{h:02d}:00 draws {m.icon_names or 'no weather icon'}, want one of {sorted(want)}"
        for h, m in shown.items()
        if len(m.icon_names) != 1 or m.icon_names[0] not in want
    ]
    assert failures == [], failures[:4]


@pytest.mark.parametrize(
    "condition", [c for c, _ in _OTHER], ids=[i for _, i in _OTHER]
)
def test_an_unknown_or_missing_condition_shows_the_generic_icon(
    condition: object,
) -> None:
    """A missing condition (no key, or ``null``) or any other value (Home
    Assistant's ``exceptional``, a synthetic one) shows a generic weather icon:
    an icon, and none of the listed conditions'."""
    frame = render_ok(marks_scenario(_all_marks(condition)))
    shown = assert_hours(frame, marks.MARK_HOURS, str(condition))
    failures = [
        f"{h:02d}:00 draws {m.icon_names or 'no icon'} ({len(m.paths)} paths)"
        for h, m in shown.items()
        if not m.generic
    ]
    assert failures == [], failures[:4]


def test_every_unknown_or_missing_condition_shows_one_generic_icon() -> None:
    """ "a generic weather icon" is one icon: the unknown and missing
    conditions all draw the same paths."""
    drawn = {}
    for condition, key in _OTHER:
        frame = render_ok(marks_scenario(_all_marks(condition)))
        shown = assert_hours(frame, marks.MARK_HOURS, key)
        drawn[key] = {
            tuple(tuple(mdi.path_tokens(p)) for p in m.paths)
            for m in shown.values()
        }
    assert all(len(v) == 1 for v in drawn.values()), drawn
    assert len({next(iter(v)) for v in drawn.values()}) == 1, sorted(drawn)


# ---------------------------------------------------------------------------
# The temperature
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Reading:
    id: str
    value: object
    text: str | None


ROUNDING = [
    Reading("minus_0_4", -0.4, "0°"),
    Reading("minus_0_5", -0.5, "0°"),
    Reading("one_and_a_half", 1.5, "2°"),
    Reading("two_and_a_half", 2.5, "3°"),
    Reading("minus_1_5", -1.5, f"{marks.MINUS}1°"),
    Reading("minus_0_51", -0.51, f"{marks.MINUS}1°"),
    Reading("minus_1_2", -1.2, f"{marks.MINUS}1°"),
    Reading("minus_12_5", -12.5, f"{marks.MINUS}12°"),
    Reading("zero", 0, "0°"),
    Reading("minus_zero", -0.0, "0°"),
    Reading("zero_point_4", 0.4, "0°"),
    Reading("twelve_49", 12.49, "12°"),
    # Just below a half: float addition of 0.5 carries it over to 1.0.
    Reading("just_below_half", 0.49999999999999994, "0°"),
    Reading("minus_25", -25, f"{marks.MINUS}25°"),
    Reading("thirty", 30, "30°"),
    Reading("missing", fx.OMIT, None),
    Reading("null", None, None),
]


@pytest.mark.parametrize("row", ROUNDING, ids=[r.id for r in ROUNDING])
def test_a_marks_temperature_is_rounded_halves_up(row: Reading) -> None:
    """A mark's temperature is rounded to a whole degree, halves up (-0.5 to
    "0°", 1.5 to "2°", -1.5 to "−1°"), a value that rounds to zero shows "0°",
    never "−0°", and a missing temperature (no key, or ``null``) leaves only
    the icon: no text at all."""
    frame = render_ok(
        marks_scenario(
            fx.mark_day(
                {h: (row.value, 50, "cloudy") for h in marks.MARK_HOURS}
            )
        )
    )
    shown = assert_hours(frame, marks.MARK_HOURS, row.id)
    value = row.value if isinstance(row.value, int | float) else None
    failures = []
    for h, m in shown.items():
        mark = marks.MarkHour(h, "", "cloudy", value, 50.0)
        assert mark.text == row.text, (mark.text, row.text)
        failures += marks.text_failures(m.text, mark)
        if not m.icon_names:
            failures.append(f"{h:02d}:00 draws no cloud icon")
    assert failures == [], failures[:4]


def test_a_temperature_that_is_not_a_number_leaves_only_the_icon() -> None:
    """A word for a temperature reads as missing (only finite numbers
    count): the mark shows its icon and no text."""
    frame = render_ok(
        marks_scenario(
            fx.mark_day({h: ("warm", 50, "cloudy") for h in marks.MARK_HOURS})
        )
    )
    shown = assert_hours(frame, marks.MARK_HOURS, "a word for a temperature")
    failures = [
        f"{h:02d}:00 shows {m.text!r}" for h, m in shown.items() if m.text
    ]
    assert failures == [], failures[:4]


FAHRENHEIT = {
    0: (27.5, 50, "cloudy"),  # -2.5 °C: "−2°"
    3: (50, 50, "cloudy"),  # 10 °C
    6: (14, 50, "cloudy"),  # -10 °C
    9: (32, 50, "cloudy"),  # 0 °C
    12: (95, 50, "cloudy"),  # 35 °C
    15: (-4, 50, "cloudy"),  # -20 °C
    18: (33.8, 50, "cloudy"),  # 1 °C
    21: (0, 50, "cloudy"),  # -17.8 °C: "−18°"
}


def test_fahrenheit_temperatures_show_in_celsius() -> None:
    """An entity reading in °F shows each mark's temperature converted to °C,
    then rounded (27.5 °F is -2.5 °C, so "−2°"), and its read-out says °C."""
    forecast = fx.mark_day(FAHRENHEIT)
    frame = render_ok(
        marks_scenario(forecast, states=(fx.weather_state(unit="°F"),))
    )
    shown = assert_hours(frame, marks.MARK_HOURS, "°F")
    want = expected_marks(forecast, fx.at(0, 30), "°F")
    failures = []
    for h, m in shown.items():
        failures += marks.text_failures(m.text, want[h])
        failures += marks.readout_failures(m.tooltip, want[h])
    assert failures == [], failures[:4]


# °F readings that are exact halves in °C, but whose floating-point
# conversion lands off the half (32.9 °F gives 0.4999999999999992, 23.9 °F
# -4.500000000000001), and a control that converts exactly (34.7 °F).
FAHRENHEIT_HALVES = [
    Reading("f_23_9", 23.9, f"{marks.MINUS}4°"),  # -4.5 °C
    Reading("f_25_7", 25.7, f"{marks.MINUS}3°"),  # -3.5 °C
    Reading("f_32_9", 32.9, "1°"),  # 0.5 °C
    Reading("f_38_3", 38.3, "4°"),  # 3.5 °C
    Reading("f_41_9", 41.9, "6°"),  # 5.5 °C
    Reading("f_47_3", 47.3, "9°"),  # 8.5 °C
    Reading("f_56_3", 56.3, "14°"),  # 13.5 °C
    Reading("f_67_1", 67.1, "20°"),  # 19.5 °C
    Reading("f_76_1", 76.1, "25°"),  # 24.5 °C
    Reading("f_34_7", 34.7, "2°"),  # 1.5 °C, the control
]


@pytest.mark.parametrize(
    "row", FAHRENHEIT_HALVES, ids=[r.id for r in FAHRENHEIT_HALVES]
)
def test_a_fahrenheit_reading_that_is_a_half_in_celsius_rounds_up(
    row: Reading,
) -> None:
    """A °F reading that is exactly a half in °C (32.9 °F is 0.5 °C) rounds up,
    on the mark ("1°") and in its read-out ("1 °C"), however its conversion
    lands in floating point."""
    assert row.text is not None
    forecast = fx.mark_day(
        {h: (row.value, 50, "cloudy") for h in marks.MARK_HOURS}
    )
    frame = render_ok(
        marks_scenario(forecast, states=(fx.weather_state(unit="°F"),))
    )
    shown = assert_hours(frame, marks.MARK_HOURS, row.id)
    want = expected_marks(forecast, fx.at(0, 30), "°F")
    failures = []
    for h, m in shown.items():
        assert want[h].text == row.text, (want[h].text, row.text)
        if marks.shown_degrees(m.text) != [row.text]:
            failures.append(f"{h:02d}:00 shows {m.text!r}, want {row.text!r}")
        if f"{row.text[:-1]} °C" not in (m.tooltip or ""):
            failures.append(
                f"{h:02d}:00 reads {m.tooltip!r}, want {row.text[:-1]} °C"
            )
        failures += marks.readout_failures(m.tooltip, want[h])
    assert failures == [], failures[:4]


def test_a_fahrenheit_reading_too_large_to_convert_leaves_only_the_icon() -> (
    None
):
    """A finite °F reading whose conversion to °C overflows (1.7e308 °F) reads
    as a missing temperature: the mark shows its icon and no "Infinity°", and
    its read-out no temperature."""
    forecast = fx.mark_day({h: (1.7e308, 50, "cloudy") for h in (0, 3)})
    frame = render_ok(
        marks_scenario(forecast, states=(fx.weather_state(unit="°F"),))
    )
    shown = assert_hours(frame, marks.MARK_HOURS, "1.7e308 °F")
    want = expected_marks(forecast, fx.at(0, 30), "°F")
    assert want[0].text is None and want[3].text is None
    failures = []
    for h in (0, 3):
        failures += marks.text_failures(shown[h].text, want[h])
        failures += marks.readout_failures(shown[h].tooltip, want[h])
    assert failures == [], failures[:4]


def test_the_read_outs_chance_is_a_whole_percent() -> None:
    """The chance, shown as a whole percent, halves up: 33.333… % reads "33 %",
    83.5 % reads "84 %"."""
    forecast = fx.mark_day({6: (2, 100 / 3, "fog"), 9: (2, 83.5, "fog")})
    frame = render_ok(marks_scenario(forecast))
    shown = assert_hours(frame, marks.MARK_HOURS, "fractional chances")
    want = expected_marks(forecast, fx.at(0, 30))
    for h, text in ((6, "33 % precipitation"), (9, "84 % precipitation")):
        tooltip = shown[h].tooltip or ""
        assert text in tooltip and "." not in tooltip, tooltip
        assert marks.readout_failures(tooltip, want[h]) == []


# ---------------------------------------------------------------------------
# No forecast hour, no mark
# ---------------------------------------------------------------------------


def test_the_base_card_of_the_no_forecast_cases_shows_marks() -> None:
    """The control: the card each case below changes shows its marks, so a card
    with none below is the change's doing."""
    frame = render_ok(weather_tests.weather_scenario(weather_tests._GOOD))
    assert_hours(frame, marks.MARK_HOURS, "the control")


@pytest.mark.parametrize(
    "row",
    weather_tests.NO_WEATHER,
    ids=[r.id for r in weather_tests.NO_WEATHER],
)
def test_no_mark_without_a_forecast_hour(row: weather_tests.NoWeather) -> None:
    """With no weather entity named, the entity missing or unavailable, the
    subscription failing, or no forecast hour that has not ended, the card
    shows no weather mark and no weather icon, and renders no error."""
    frame = render_ok(weather_tests._no_weather_scenario(row))
    assert weather_icons_anywhere(frame) == []


# ---------------------------------------------------------------------------
# Marks yield to the other edge icons and never move
# ---------------------------------------------------------------------------


def _left_out(fixture: fx.Fixture) -> tuple[int, ...]:
    assert fixture.mark_plan is not None
    return fixture.mark_plan.left_out


def _shown_beside(fixture: fx.Fixture) -> dict[int, Mark]:
    frame = _rendered_fixture(fixture.id)
    want = [h for h in marks.MARK_HOURS if h not in _left_out(fixture)]
    return assert_hours(frame, want, fixture.id)


def test_a_mark_on_a_sun_icon_is_left_out_and_the_sun_icon_stays() -> None:
    """The 09:00 mark would overlap the 09:02 sunrise icon, so it is left out;
    both sun icons keep their places (the 15:50 sunset icon is clear of the
    15:00 mark, which shows at its hour)."""
    fixture = fx.MARKS_BESIDE_SUN
    _shown_beside(fixture)
    assert fixture.sun is not None
    assert sun.angle_failures(_rendered_fixture(fixture.id), *fixture.sun) == []


def test_a_mark_on_the_alarm_icon_is_left_out_and_the_alarm_icon_stays() -> (
    None
):
    """The 12:00 mark would overlap the 12:02 alarm icon, so it is left out,
    and the alarm icon stays at 12:02."""
    fixture = fx.MARKS_BESIDE_ALARM
    _shown_beside(fixture)
    icon = alarm_tests.the_alarm_icon(_rendered_fixture(fixture.id))
    want = sun.clock_angle(fx.at(12, 2))
    assert geo.angle_gap(icon.angle, want) <= TOLERANCE_DEG, icon.angle


@pytest.mark.parametrize(
    "fixture",
    [
        fx.MARKS_BESIDE_TRAVEL,
        fx.MARKS_TRAVEL_ON_TEMPERATURE_LATER,
        fx.MARKS_TRAVEL_ON_TEMPERATURE_EARLIER,
    ],
    ids=lambda f: f.id,
)
def test_a_mark_on_a_travel_icon_is_left_out_and_the_travel_icon_stays(
    fixture: fx.Fixture,
) -> None:
    """The 15:00 mark would overlap a travel icon (at 15:02, or 18 minutes
    either side, on the mark's temperature on one side and its icon on the
    other, for any layout of a 12 to 16 px icon beside its text), so it is left
    out; the travel icon stays at its anchor, since a mark never moves another
    icon."""
    _shown_beside(fixture)
    icons = travel_icons.read_icons(_rendered_fixture(fixture.id))
    (trip,) = fixture.shown_trips
    assert len(icons) == 1, travel_icons.describe(icons)
    assert geo.angle_gap(icons[0].angle, trip.anchor) <= TOLERANCE_DEG, (
        f"travel icon at {icons[0].angle:.2f} deg, want its anchor "
        f"{trip.anchor:.2f} ({trip.leave_clock})"
    )


def test_a_mark_yields_only_to_a_travel_icon_in_the_gutter() -> None:
    """Icons and Weather Graphs, criterion 12: a mark yields to gutter travel
    icons only. The trips leaving 15:02 and 11:31, whose icons sit in their
    wedges at 15:32 and 12:01, leave the 15:00 and the 12:00 mark shown, and
    the 18:02 trip's gutter icon leaves out the 18:00 mark."""
    _shown_beside(fx.MARKS_BESIDE_TRIPS_IN_WEDGES)


def test_a_mark_yields_to_a_travel_icon_in_its_final_place() -> None:
    """The icons' final places count: the 08:25:30 trip overlaps the 08:20:30
    sunrise icon, so it moves later, off it and onto the 09:00 mark (its box at
    its anchor clear of the mark's on a card whose mark is up to about 36 px
    along the gutter), which is left out; the sun icons keep their places, and
    the travel icon sits after the sun icon."""
    fixture = fx.MARKS_TRAVEL_MOVED_ONTO
    _shown_beside(fixture)
    frame = _rendered_fixture(fixture.id)
    assert fixture.sun is not None
    assert sun.angle_failures(frame, *fixture.sun) == []
    (icon,) = travel_icons.read_icons(frame)
    off = travel_icons.signed_gap(icon.angle, sun.clock_angle(fixture.sun[0]))
    assert alarm_tests.CLEAR_DEG <= off <= alarm_tests.FAR_DEG, off


_CLEAR_SKY = fx.sky_state(
    fx.DAWN_UTC,
    "2031-02-12T08:50:00+00:00",
    "2031-02-12T13:10:00+00:00",
    fx.DUSK_UTC,
)


def test_marks_beside_edge_icons_they_clear_stay_at_their_hours() -> None:
    """The other side: a sun icon 50 minutes after the 09:00 mark (a 09:50
    sunrise), the 14:10 sunset 50 minutes before 15:00, an alarm icon at 12:50
    and a travel icon at 17:10 clear every mark's box, so all eight marks show,
    each at its hour (marks never move), and the other icons stay at their
    times."""
    sensors = (
        fx.trip("wm9", fx.at(17, 10), mode="walk", duration="5 min",
                name="Xeno"),
    )  # fmt: skip
    config = {
        **fx.WEATHER_CONFIG,
        **fx.ALARM_CONFIG,
        "transit_entities": trips.entries(sensors),
    }
    scenario = marks_scenario(
        DAY_A,
        states=(
            fx.weather_state(),
            _CLEAR_SKY,
            *sensors,
            fx.alarm_time_state("12:50:00"),
            fx.alarm_switch_state("on"),
        ),
        config=config,
    )
    frame = render_ok(scenario)
    assert_hours(frame, marks.MARK_HOURS, "edge icons clear of every mark")
    assert sun.angle_failures(frame, fx.at(9, 50), fx.at(14, 10)) == []
    alarm = alarm_tests.the_alarm_icon(frame)
    assert (
        geo.angle_gap(alarm.angle, sun.clock_angle(fx.at(12, 50)))
        <= TOLERANCE_DEG
    )
    (icon,) = travel_icons.read_icons(frame)
    assert (
        geo.angle_gap(icon.angle, sun.clock_angle(fx.at(17, 10)))
        <= TOLERANCE_DEG
    )


# ---------------------------------------------------------------------------
# The read-out
# ---------------------------------------------------------------------------


def test_the_read_out_example_names_hour_condition_temperature_and_chance() -> (
    None
):
    """Hovering over the 15:00 mark (snowy, -1.2 °C, 83 %) shows "15:00 · Snowy
    · −1 °C · 83 % precipitation": the hour, the condition's name, the
    temperature rounded as on the mark, and the chance of precipitation."""
    frame = _rendered_fixture(fx.MARKS_EXAMPLE.id)
    mark = marks_by_hour(frame).get(15)
    assert mark is not None, "no mark at 15:00 to read"
    want = expected_marks(fx.MARK_EXAMPLE, fx.at(0, 30))[15]
    assert marks.readout_failures(mark.tooltip, want) == []


_READ_OUT_ROWS = [
    (fixture, h, rows[h][2])
    for fixture, rows in (
        (fx.MARKS_CONDITIONS_A, fx.MARK_ROWS_A),
        (fx.MARKS_CONDITIONS_B, fx.MARK_ROWS_B),
    )
    for h in marks.MARK_HOURS
]


@pytest.mark.parametrize(
    ("fixture", "hour"),
    [(f, h) for f, h, _ in _READ_OUT_ROWS],
    ids=[
        f"{h:02d}_{'missing' if c == fx.OMIT else c}"
        for _, h, c in _READ_OUT_ROWS
    ],
)
def test_a_marks_read_out_shows_each_value_it_has(
    fixture: fx.Fixture, hour: int
) -> None:
    """Each mark's read-out shows its hour (``H:MM`` or ``HH:MM``), the
    condition's name (Sunny, Clear night, Partly cloudy, Cloudy, Fog, Rainy,
    Pouring, Lightning, Lightning and rain, Snowy, Snow and rain, Hail, Windy,
    Windy and cloudy; any other value as given), the temperature in °C rounded
    as on the mark (never "−0") and the chance of precipitation; a missing
    condition, temperature or chance is left out, not shown as a blank."""
    frame = _rendered_fixture(fixture.id)
    shown = marks_by_hour(frame)
    assert hour in shown, f"no mark at {hour:02d}:00 to read"
    assert fixture.weather is not None
    want = expected_marks(fixture.weather.forecast_json, fixture.now)[hour]
    assert marks.readout_failures(shown[hour].tooltip, want) == []


def test_a_read_out_with_every_value_missing_shows_only_the_hour() -> None:
    """A forecast hour with no condition, temperature or chance shows a mark
    (the generic icon) whose read-out names its hour and nothing blank."""
    forecast = fx.mark_day({6: (fx.OMIT, fx.OMIT, fx.OMIT)})
    frame = render_ok(marks_scenario(forecast))
    mark = marks_by_hour(frame).get(6)
    assert mark is not None, "no mark at 06:00"
    assert mark.generic, mark.icon_names
    want = expected_marks(forecast, fx.at(0, 30))[6]
    assert marks.readout_failures(mark.tooltip, want) == []


# ---------------------------------------------------------------------------
# The marks over time
# ---------------------------------------------------------------------------

SUNNY_AT_9 = fx.mark_day({9: (4, 30, "sunny")})
SNOWY_AT_9 = fx.mark_day({9: (-3, 90, "snowy")})


def _mark_at(frame: rt.Frame, hour: int) -> Mark | None:
    return marks_by_hour(frame).get(hour)


def test_the_09_mark_goes_within_a_minute_of_10_with_no_push() -> None:
    """09:00's mark shows at 09:59:30; by 10:01 its hour has ended and its mark
    is gone, with no new message, while the later marks stay."""
    before = _later(fx.at(9, 59), 30)
    after = fx.at(10, 1)
    rendered = render_frames(
        marks_scenario(SUNNY_AT_9, now=before, frames=(before, after))
    )
    assert_hours(rendered.frame(before), (9, 12, 15, 18, 21), "at 09:59:30")
    assert_hours(rendered.frame(after), (12, 15, 18, 21), "at 10:01")


def test_a_pushed_forecast_shows_on_the_marks_and_ended_hours_still_go() -> (
    None
):
    """Home Assistant pushes a forecast at 09:58 that makes 09:00 snowy at -3
    °C; a minute later its mark shows the snow icon and "−3°". A push at
    10:00:20 still lists 09:00; by 10:01:20 its mark is gone all the same."""
    start = fx.at(9, 57)
    push = fx.at(9, 58)
    seen = fx.at(9, 59)
    late_push = _later(fx.at(10, 0), 20)
    after = _later(fx.at(10, 1), 20)
    rendered = render_frames(
        marks_scenario(
            now=start,
            frames=(start, push, seen, late_push, after),
            timeline=[
                (None, SUNNY_AT_9),
                (push, SNOWY_AT_9),
                (late_push, SNOWY_AT_9),
            ],
        )
    )
    first = _mark_at(rendered.frame(start), 9)
    assert first is not None, f"no 09:00 mark at {start}"
    assert first.icon_names == [mdi.WEATHER_SUNNY], first.icon_names
    pushed = _mark_at(rendered.frame(seen), 9)
    assert pushed is not None, "no 09:00 mark a minute after the push"
    assert (
        set(pushed.icon_names) <= set(marks.icons_for("snowy"))
        and pushed.icon_names
    )
    assert marks.shown_degrees(pushed.text) == [f"{marks.MINUS}3°"], pushed.text
    assert_hours(rendered.frame(after), (12, 15, 18, 21), "after the late push")


ROLL_ROWS = {
    0: (2, 10, "sunny"),
    9: (5, 20, "cloudy"),
    21: (5, 10, "sunny"),
    24: (-6, 40, "fog"),
    33: (-1, 50, "hail"),
    45: (-3, 80, "snowy"),
}
ROLL_DAY = fx.mark_day(ROLL_ROWS)


def test_after_a_day_rollover_the_marks_follow_the_new_day() -> None:
    """At 21:30 the dial shows 21:00's mark (sunny) and, by 23:59:30, no mark
    (every mark hour of the day has ended); a minute after midnight, from the
    same message, it shows the new day's marks (00:00 fog, 09:00 hail, 21:00
    snowy); and on the new day the 09:00 mark goes within a minute of 10:00."""
    evening = fx.at(21, 30)
    before = _later(fx.at(23, 59), 30)
    after = fx.at(0, 1, day=1)
    morning = _later(fx.at(9, 59, day=1), 30)
    ten = fx.at(10, 1, day=1)
    rendered = render_frames(
        marks_scenario(
            ROLL_DAY, now=evening, frames=(evening, before, after, morning, ten)
        )
    )
    old = assert_hours(rendered.frame(evening), (21,), "at 21:30")
    assert old[21].icon_names == [mdi.WEATHER_SUNNY], old[21].icon_names
    assert_hours(rendered.frame(before), (), "at 23:59:30")
    new = assert_hours(
        rendered.frame(after), marks.MARK_HOURS, "a minute after midnight"
    )
    assert new[0].icon_names == [mdi.WEATHER_FOG], new[0].icon_names
    assert (
        set(new[21].icon_names) <= set(marks.icons_for("snowy"))
        and new[21].icon_names
    )
    assert new[9].icon_names == [mdi.WEATHER_HAIL], new[9].icon_names
    assert_hours(
        rendered.frame(morning), (9, 12, 15, 18, 21), "the new day at 09:59:30"
    )
    assert_hours(rendered.frame(ten), (12, 15, 18, 21), "the new day at 10:01")


HAIL_DAY = fx.mark_day({h: (45, 0, "hail") for h in marks.MARK_HOURS})
FOG_DAY = fx.mark_day({h: (-4, 60, "fog") for h in marks.MARK_HOURS})
START = fx.at(9, 0)


def _icons(frame: rt.Frame) -> dict[int, list[str]]:
    return {h: m.icon_names for h, m in marks_by_hour(frame).items()}


@pytest.mark.parametrize("how", ["reconnect", "back_on_the_page"])
def test_the_marks_show_the_latest_subscription_and_ignore_a_stray(
    how: str,
) -> None:
    """After a reconnect (a new ``hass.connection`` with a new forecast), or
    after the card left the page and came back while a new forecast was pushed,
    within a minute the marks show that forecast (fog); a late message to the
    closed or replaced subscription (hail at 45 °C) changes nothing."""
    change = _later(START, 60)
    stray = _later(change, 60)
    after = _later(stray, 60)
    if how == "reconnect":
        steps: tuple[rt.FrameStep, ...] = (
            rt.FrameStep(change, ("reconnect", "hass")),
        )
        frames: tuple[str, ...] = (START, change, stray, after)
        timeline = [(None, SUNNY_AT_9), (change, FOG_DAY)]
    else:
        gone = _later(START, 20)
        push = _later(START, 40)
        steps = (
            rt.FrameStep(gone, ("disconnectedCallback",)),
            rt.FrameStep(change, ("connectedCallback",)),
        )
        frames = (START, gone, push, change, stray, after)
        timeline = [(None, SUNNY_AT_9), (push, FOG_DAY)]
    rendered = render_frames(
        marks_scenario(
            now=START,
            frames=frames,
            timeline=timeline,
            strays=(rt.Stray(stray, HAIL_DAY),),
            frame_steps=steps,
        )
    )
    before = _icons(rendered.frame(START))
    assert before.get(9) == [mdi.WEATHER_SUNNY], (
        f"at {START} marks (by hour, their icons): {before}, want a sunny 09:00"
    )
    got = _icons(rendered.frame(after))
    assert sorted(got) == [9, 12, 15, 18, 21], got
    wrong = {h: n for h, n in got.items() if n != [mdi.WEATHER_FOG]}
    assert wrong == {}, (
        f"a minute after the stray: {wrong}, want fog everywhere"
    )


def test_an_unavailable_weather_entity_takes_the_marks_away_and_back() -> None:
    """The weather entity goes ``unavailable``; the card shows no mark; when it
    returns, within a minute the marks show again."""
    gone = _later(START, 60)
    back = _later(START, 120)
    after = _later(back, 60)
    rendered = render_frames(
        marks_scenario(
            FOG_DAY,
            now=START,
            frames=(START, gone, back, after),
            frame_steps=(
                rt.FrameStep(
                    gone, ("hass",), (fx.weather_state("unavailable"),)
                ),
                rt.FrameStep(back, ("hass",), (fx.weather_state(),)),
            ),
        )
    )
    assert_hours(rendered.frame(START), (9, 12, 15, 18, 21), "at the start")
    assert weather_icons_anywhere(rendered.frame(gone)) == []
    assert_hours(
        rendered.frame(after), (9, 12, 15, 18, 21), "after it came back"
    )


# ---------------------------------------------------------------------------
# The numerals, and the instrument
# ---------------------------------------------------------------------------


def test_the_marks_leave_the_rest_of_the_dial_as_it_was() -> None:
    """With the marks shown, the event wedges, sun markers and tick marks
    render exactly as on the same card without a weather entity."""
    scenario = weather_tests.weather_scenario(DAY_A)
    frame = render_ok(scenario)
    assert_hours(frame, marks.MARK_HOURS, "a full day of forecast hours")
    control = weather_tests.control_of(scenario)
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


def test_the_mark_fixtures_cover_the_plan_list() -> None:
    """The instrument: the mark fixtures hold every case the browser render
    judges (every listed condition, an unknown and a missing one, a missing
    temperature, -0.4, -0.5 and 1.5 °C, a mark beside each other edge icon, a
    travel icon on a mark's temperature only, on either side, the forecast
    starting at 14:00, and a 280 px dial). The updates over time are offline
    rows above."""
    conditions = {
        c
        for rows in (fx.MARK_ROWS_A, fx.MARK_ROWS_B)
        for _, _, c in rows.values()
    }
    assert {c.value for c in marks.CONDITIONS} | {
        "exceptional",
        fx.OMIT,
    } <= conditions
    temperatures = {
        t
        for rows in (fx.MARK_ROWS_A, fx.MARK_ROWS_B)
        for t, _, _ in rows.values()
    }
    assert {-0.4, -0.5, 1.5, fx.OMIT} <= temperatures
    plans = {f.id: f.mark_plan for f in fx.MARK_FIXTURES}
    assert all(p is not None for p in plans.values())
    sides = {p.side for p in plans.values() if p is not None and p.side}
    assert sides == set(fx.MARK_SIDES)
    assert any(p is not None and p.moved_onto == 9 for p in plans.values())
    assert any(f.width == 280 for f in fx.MARK_FIXTURES)
    assert fx.MARKS_BESIDE_SUN.sun == (fx.at(9, 2), fx.at(15, 50))
    assert fx.MARKS_BESIDE_ALARM.alarm is not None
    assert all(f.weather is not None for f in fx.MARK_FIXTURES)


@pytest.mark.parametrize(
    ("value", "want"),
    [
        (-0.5, 0),
        (-0.4, 0),
        (-0.51, -1),
        (1.5, 2),
        (-1.5, -1),
        (2.5, 3),
        (-2.5, -2),
        (12.49, 12),
    ],
)
def test_instrument_rounds_halves_up(value: float, want: int) -> None:
    assert marks.rounded(value) == want
    assert marks.degrees_text(want) == (
        f"{marks.MINUS}{-want}°" if want < 0 else f"{want}°"
    )


@pytest.mark.parametrize(
    ("value", "want"),
    [
        (0.49999999999999994, 0),  # float 0.5 + this is 1.0
        (-0.5000000000000001, -1),
        (0.5, 1),
    ],
)
def test_instrument_rounds_the_decimal_reading_exactly(
    value: float, want: int
) -> None:
    """The instrument rounds a reading's decimal digits exactly, never
    through float addition."""
    assert marks.rounded(value) == want


@pytest.mark.parametrize(
    ("reading", "want"),
    [(23.9, -4), (32.9, 1), (38.3, 4), (34.7, 2), (-40, -40), (1.7e308, None)],
)
def test_instrument_converts_fahrenheit_exactly(
    reading: float, want: int | None
) -> None:
    """The instrument converts °F to °C in exact fractions (32.9 °F is
    exactly 0.5 °C, so "1°"), and reads a reading too large to convert as
    missing."""
    forecast = fx.mark_day({0: (reading, 1, "fog")}, hours=1)
    (mark,) = marks.mark_hours(json.loads(forecast), fx.at(0, 30), "°F")
    assert mark.degrees == want


def test_instrument_mark_hours_follow_the_terms() -> None:
    """The instrument: ``mark_hours`` gives one mark per forecast hour of the
    dial day starting at a mark hour that has not ended (at its end exactly it
    has not), reads °F as °C, and skips the next day's hours and entries off
    the hour."""
    entries = json.loads(DAY_A)
    assert [m.hour for m in marks.mark_hours(entries, fx.at(0, 30))] == list(
        marks.MARK_HOURS
    )
    assert [m.hour for m in marks.mark_hours(entries, fx.at(10, 0))] == [
        9,
        12,
        15,
        18,
        21,
    ]
    later = [m.hour for m in marks.mark_hours(entries, _later(fx.at(10, 0), 1))]
    assert later == [12, 15, 18, 21]
    off = [dict(entries[3], datetime="2031-02-12T02:30:00+00:00")]
    assert marks.mark_hours(off, fx.at(0, 30)) == []
    (f,) = marks.mark_hours(
        json.loads(fx.mark_day({0: (27.5, 1, "fog")}, hours=1)),
        fx.at(0, 30),
        "°F",
    )
    assert (f.temperature, f.text) == (-2.5, f"{marks.MINUS}2°")


def test_instrument_clamps_the_read_outs_chance() -> None:
    """The instrument: a chance outside 0-100 % reads as clamped, as for the
    stripe."""
    rows = {0: (1, -20, "fog"), 3: (1, 130, "fog"), 6: (1, "lots", "fog")}
    got = marks.mark_hours(json.loads(fx.mark_day(rows, hours=7)), fx.at(0, 30))
    assert [m.chance for m in got] == [0.0, 100.0, None]


_EXAMPLE = marks.MarkHour(15, "", "snowy", -1.2, 83.0)


@pytest.mark.parametrize(
    "text",
    [
        f"15:00 · Snowy · {marks.MINUS}1 °C · 83 % precipitation",
        "15:00 · Snowy · -1 °C · 83 % precipitation",
        "15:00 Snowy −1°C 83% precipitation",
    ],
)
def test_instrument_accepts_the_read_out_example(text: str) -> None:
    assert marks.readout_failures(text, _EXAMPLE) == []


@pytest.mark.parametrize(
    "text",
    [
        "Snowy · −1 °C · 83 % precipitation",  # no hour
        "15:00 · −1 °C · 83 % precipitation",  # no name
        "15:00 · Snow and rain · −1 °C · 83 % precipitation",  # wrong name
        "15:00 · Snowy · −1.2 °C · 83 % precipitation",  # not rounded
        "15:00 · Snowy · −2 °C · 83 % precipitation",  # rounded wrong
        "15:00 · Snowy · 83 % precipitation",  # no temperature
        "15:00 · Snowy · −1 °C",  # no chance
        "15:00 · Snowy · −1 °C · 83 %",  # no "precipitation"
        "15:00 · Snowy · −1 °C · · 83 % precipitation",  # a blank
        "15:00 · Snowy · −1 °C · undefined · 83 % precipitation",
        None,
    ],
)
def test_instrument_refuses_a_wrong_read_out(text: str | None) -> None:
    assert marks.readout_failures(text, _EXAMPLE) != []


@pytest.mark.parametrize(
    ("text", "mark", "ok"),
    [
        (
            "3:00 · Clear night",
            marks.MarkHour(3, "", "clear-night", None, None),
            True,
        ),
        (
            "3:00 · Clear night · 0 °C",
            marks.MarkHour(3, "", "clear-night", None, None),
            False,
        ),
        (
            "3:00 · Clear night · 0 °C",
            marks.MarkHour(3, "", "clear-night", -0.5, None),
            True,
        ),
        (
            "3:00 · Clear night · −0 °C",
            marks.MarkHour(3, "", "clear-night", -0.5, None),
            False,
        ),
        (
            "3:00 · Clear night · 10 % precipitation",
            marks.MarkHour(3, "", "clear-night", None, None),
            False,
        ),
        (
            "21:00 · 21 °C · 65 % precipitation",
            marks.MarkHour(21, "", None, 21.0, 65.0),
            True,
        ),
        (
            "21:00 · undefined · 21 °C · 65 % precipitation",
            marks.MarkHour(21, "", None, 21.0, 65.0),
            False,
        ),
        (
            "18:00 · exceptional · 8 °C · 35 % precipitation",
            marks.MarkHour(18, "", "exceptional", 7.5, 35.0),
            True,
        ),
        (
            "12:00 · Windy · 19 °C · 55 % precipitation",
            marks.MarkHour(12, "", "windy", 18.6, 55.0),
            True,
        ),
        (
            "12:00 · Windy and cloudy · 19 °C · 55 % precipitation",
            marks.MarkHour(12, "", "windy", 18.6, 55.0),
            False,
        ),
        (
            "12:00 · Windy and cloudy · 19 °C · 55 % precipitation",
            marks.MarkHour(12, "", "windy-variant", 18.6, 55.0),
            True,
        ),
    ],
)
def test_instrument_reads_missing_values_and_names(
    text: str, mark: marks.MarkHour, ok: bool
) -> None:
    assert (marks.readout_failures(text, mark) == []) is ok, (
        marks.readout_failures(text, mark)
    )


@pytest.mark.parametrize(
    ("text", "value", "ok"),
    [
        ("0°", -0.4, True),
        (f"{marks.MINUS}0°", -0.4, False),
        ("-0°", -0.5, False),
        ("2°", 1.5, True),
        ("1°", 1.5, False),
        ("1.5°", 1.5, False),
        (f"{marks.MINUS}1°", -1.2, True),
        ("-1°", -1.2, True),
        ("", None, True),
        ("10°", None, False),
        ("", 3.0, False),
    ],
)
def test_instrument_reads_a_marks_temperature(
    text: str, value: float | None, ok: bool
) -> None:
    mark = marks.MarkHour(0, "", "cloudy", value, None)
    assert (marks.text_failures(text, mark) == []) is ok


def _markup(inner: str) -> rt.Frame:
    root = rt.parse_html(f'<div class="outer-clock">{inner}</div>')
    return rt.Frame("2031-02-12T05:00:00+01:00", None, root, ())


def _mark(
    angle: float, d: str, text: str = "3°", title: str = "3:00", extra: str = ""
) -> str:
    return (
        f'<div class="weather-mark" style="transform: rotate({angle}deg)" {extra}>'
        f'<svg viewBox="0 0 24 24"><title>{title}</title><path d="{d}"></path></svg>'
        f"<span>{text}</span></div>"
    )


def test_instrument_finds_and_reads_a_weather_mark() -> None:
    """The instrument: a visible ``.weather-mark`` is read with its rotation,
    the weather icon it draws, its text (the ``<title>`` aside) and its
    tooltip; a hidden one, and one inside a travel icon, are not marks."""
    frame = _markup(
        _mark(45, mdi.WEATHER_SNOWY_PATH, f"{marks.MINUS}1°", "3:00 · Snowy")
        + _mark(90, mdi.WEATHER_FOG_PATH, extra='hidden=""')
    )
    (m,) = read_marks(frame)
    assert m.angle == pytest.approx(45)
    assert m.icon_names == [mdi.WEATHER_SNOWY]
    assert m.text == f"{marks.MINUS}1°"
    assert "Snowy" in m.tooltip
    assert sorted(marks_by_hour(frame)) == [3]
    nested = _markup(
        f'<div class="travel-icon">{_mark(45, mdi.WEATHER_FOG_PATH)}</div>'
    )
    with pytest.raises(AssertionError):
        read_marks(nested)


def test_instrument_reads_a_mark_from_its_parts_angles() -> None:
    """The instrument: a mark that is not rotated itself reads as the mean
    angle of its icon and its text, each rotated."""
    frame = _markup(
        '<div class="weather-mark">'
        '<div style="transform: rotate(43deg)"><svg viewBox="0 0 24 24">'
        f'<path d="{mdi.WEATHER_HAIL_PATH}"></path></svg></div>'
        '<div style="transform: rotate(47deg)"><span>3°</span></div></div>'
    )
    (m,) = read_marks(frame)
    assert m.angle == pytest.approx(45)
    assert m.icon_names == [mdi.WEATHER_HAIL]


def test_instrument_tells_the_generic_icon_from_the_listed_ones() -> None:
    frame = _markup(
        _mark(0, mdi.ALARM_PATH) + _mark(45, mdi.WEATHER_SUNNY_PATH)
    )
    by_hour = marks_by_hour(frame)
    assert by_hour[0].generic and not by_hour[3].generic
    assert weather_icons_anywhere(_markup("")) == []
    assert weather_icons_anywhere(
        _markup(f'<svg><path d="{mdi.WEATHER_FOG_PATH}"></path></svg>')
    )


def test_instrument_refuses_a_mark_off_its_hour() -> None:
    frame = _markup(_mark(50, mdi.WEATHER_FOG_PATH))
    with pytest.raises(AssertionError):
        marks_by_hour(frame)


def test_the_weather_icon_paths_are_the_mdi_package_strings() -> None:
    """The instrument: the fourteen condition icons are distinct ``@mdi/js``
    strings, and the readers tell each from a respelled copy of itself
    (equal) and from every other (not equal)."""
    paths = list(mdi.WEATHER_ICON_PATHS.values())
    assert len(paths) == 14
    for i, a in enumerate(paths):
        assert mdi.same_path(a, a.replace(",", " "))
        assert not any(mdi.same_path(a, b) for b in paths[i + 1 :])
    assert {n for c in marks.CONDITIONS for n in c.icons} == set(
        mdi.WEATHER_ICON_PATHS
    )
