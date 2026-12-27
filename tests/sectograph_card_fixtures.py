"""The fixtures of the sectograph card, shared by both test layers.

``tests/test_sectograph_card_*.py`` render them offline through
``sectograph_card_runtime``; ``tests/sectograph_fixture_render.py`` hands
the same fixtures, with their expected placement attached, to the browser
fixture render (``tests/sectograph_fixture_render.mjs``).

Every fixture is one card on 2031-02-12 in Europe/Berlin (UTC+1), with
invented events ("Fixture ...") whose summaries are unique within the
fixture. The sun fixtures also hold a ``sun.sun`` state and the dial day's
true sunrise and sunset. The groups:

* the ring fixtures: overlapping events in up to four rings, overflow,
  events at midnight, short wedges beside zero-duration marks;
* ``RIM_FIXTURES``: one card per place of the clock among dawn, sunrise,
  sunset and dusk, the cards whose sun times are partly or wholly
  unusable, and a 280 px dial. Each names what its rim must show
  (``Rim``);
* ``TRAVEL_FIXTURES``: cards with ``transit_entities``, which hand the
  browser render their trips (``Fixture.travel_payload``, built by
  ``sectograph_card_trips``). One of them, ``travel_late_sunset``, holds a
  synthetic 21:14 sunset on the dial day, so its ``sun.sun`` is not
  Berlin's;
* ``RADIAL_FIXTURES`` and ``ARC_FIXTURES``: the label cards. Two everyday
  views (one calendar, and two) at 380, 340 and 280 px; wedges at the
  quarters and either side of 180 degrees and of 00:00; short summaries; a
  4-ring day; a split-band wedge beside bars; and cards built for arc
  labels and for labels of several lines. Each may name what its labels
  are built to do (``Fixture.labels``), which the browser render checks
  before it judges them. The short-summary card is tuned to the 12 px
  Roboto label on a 15 px line: a different label font needs it re-tuned;
* ``GUTTER_FIXTURES``: sun icons at 00:00 and 23:59 with travel icons
  merged and moved beside one, and ``show_sun: false``, each at 380 and
  280 px;
* ``ALARM_FIXTURES``: an alarm in the morning (380 and 280 px), at 00:00,
  on a card with ``show_sun: false`` and switched off; an alarm 2 minutes
  after sunrise with a travel icon anchored between them (at 380 and 280
  px); an alarm exactly at a synthetic 07:30 sunrise (a tie); an alarm
  whose box lies about 15 px from the sunrise icon's (one obstacle), with a
  travel icon on the sun icon's side of that gap and, in another, one in
  the gap itself; an alarm about 18 px from it (two obstacles) with a
  travel icon in the gap; and an alarm and a trip that sun icons move
  across 06:00 and 18:00. Each names what its alarm icon must show
  (``Alarm``). Their alarm entities are ``input_datetime.fixture_alarm``
  and ``input_boolean.fixture_alarm``;
* ``WEATHER_FIXTURES``: a day of forecast hours across both ends of the
  temperature scale (380 and 280 px, and in °F), ended hours beside missing
  and non-numeric values, ``show_sun: false``, the three cards whose sky
  band shows no weather (``forecast: null``, a failed subscribe, an
  unavailable entity) and both daylight-saving change days. Each names
  ``weather.fixture_forecast`` and what its stripes must show
  (``WeatherCard``, ``dial_hours``);
* ``MARK_FIXTURES``: the weather marks beside each other edge icon, and
  beside travel icons in their wedges, which leave the gutter to them.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from tests import sectograph_card_marks as weather_marks
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_terms as terms
from tests import sectograph_card_trips as trips

ZONE = ZoneInfo(rt.TIME_ZONE)
DAY = datetime(2031, 2, 12, tzinfo=ZONE)
TRANSIT_ENTITY = "sensor.fixture_leave_time"


def at(hour: int, minute: int = 0, day: int = 0) -> str:
    """An instant on the dial day (or *day* days after it), ISO with offset."""
    return (DAY + timedelta(days=day, hours=hour, minutes=minute)).isoformat()


def ev(summary: str, start: str, end: str | None = None) -> rt.Event:
    """An event; without *end*, a zero-duration event at *start*."""
    return rt.Event(summary, start, start if end is None else end)


RIM_MODES = ("gradient", "switch", "none")


@dataclass(frozen=True)
class Rim:
    """What a card's rim must show.

    * ``gradient``: a day colour from sunrise to sunset, a night colour
      from dusk to dawn, and a gradient across each twilight stretch;
    * ``switch``: day and night meeting at sunrise and sunset, with no
      gradient (dawn or dusk unusable);
    * ``none``: the dark, uncoloured dial.

    Times are the dial day's true dawn, sunrise, sunset and dusk (ISO); a mode
    names only the ones it uses."""

    mode: str
    rise: str | None = None
    set: str | None = None
    dawn: str | None = None
    dusk: str | None = None

    def __post_init__(self) -> None:
        if self.mode not in RIM_MODES:
            raise ValueError(f"unknown rim mode {self.mode!r}")
        needs = {
            "gradient": ("dawn", "rise", "set", "dusk"),
            "switch": ("rise", "set"),
            "none": (),
        }[self.mode]
        missing = [n for n in needs if getattr(self, n) is None]
        if missing:
            raise ValueError(f"a {self.mode} rim needs {missing}")

    def payload(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "dawn": self.dawn,
            "rise": self.rise,
            "set": self.set,
            "dusk": self.dusk,
        }


@dataclass(frozen=True)
class Alarm:
    """What a card's alarm icon must show.

    * ``shown``: whether an ``mdi:alarm`` icon shows at all;
    * ``at``: the instant on the dial day the icon belongs at (its time of
      day), and ``clock`` the ``HH:MM`` its read-out names;
    * ``moves``: the card is built for the icon to overlap a sun icon at
      ``at`` and move off it; the browser render reports a card
      whose boxes say otherwise as inconclusive;
    * ``one_obstacle``: the card is built for the sun and alarm icons to
      count as one obstacle (``True``) or as two (``False``) for its travel
      icons, or not built for either (``None``); a mismatch with the boxes
      as laid out is inconclusive too."""

    shown: bool
    at: str | None = None
    clock: str | None = None
    moves: bool = False
    one_obstacle: bool | None = None

    def __post_init__(self) -> None:
        if self.shown and (self.at is None or self.clock is None):
            raise ValueError("a shown alarm needs `at` and `clock`")

    def payload(self) -> dict[str, Any]:
        return {
            "shown": self.shown,
            "at": self.at,
            "clock": self.clock,
            "moves": self.moves,
            "one_obstacle": self.one_obstacle,
        }


# ---------------------------------------------------------------------------
# The weather stripes. A synthetic weather entity answers the card's hourly
# forecast subscription; the dial day's forecast hours are worked out here
# (``dial_hours``), for the offline tests and the browser render alike.
# ---------------------------------------------------------------------------

WEATHER_ENTITY = "weather.fixture_forecast"
WEATHER_CONFIG: dict[str, object] = {"weather_entity": WEATHER_ENTITY}
# A forecast value left out of its entry altogether.
OMIT = "<omitted>"
STRIPE_MODES = ("stripes", "none")
CHANCE_MIN = 0.0
CHANCE_MAX = 100.0


def weather_state(
    state: str = "cloudy",
    unit: str = "°C",
    entity_id: str = WEATHER_ENTITY,
    last_updated: str | None = None,
) -> rt.State:
    """A ``weather`` entity as Home Assistant shows it, supporting the
    daily and hourly forecasts (``supported_features`` 3), reading its
    temperatures in *unit*, last written at *last_updated* (unset when
    ``None``)."""
    attributes = {
        "temperature": 4.0,
        "apparent_temperature": 1.5,
        "dew_point": 0.5,
        "temperature_unit": unit,
        "humidity": 81,
        "cloud_coverage": 75,
        "pressure": 1014.0,
        "pressure_unit": "hPa",
        "wind_bearing": 230.0,
        "wind_speed": 11.2,
        "wind_speed_unit": "km/h",
        "visibility_unit": "km",
        "precipitation_unit": "mm",
        "attribution": "Fixture forecast",
        "friendly_name": "Fixture Forecast",
        "supported_features": 3,
    }
    return rt.State(entity_id, state, json.dumps(attributes), last_updated)


def forecast_entry(
    start: datetime,
    temperature: object,
    precipitation: object,
    condition: object = "cloudy",
) -> dict[str, object]:
    """One hourly forecast entry as Home Assistant sends it (``datetime``
    in UTC ISO); a value of ``OMIT`` leaves its key out."""
    entry: dict[str, object] = {
        "datetime": start.astimezone(ZoneInfo("UTC")).isoformat(),
        "wind_bearing": 225.0,
        "wind_speed": 9.4,
        "humidity": 78,
        "precipitation": 0.2,
    }
    if condition != OMIT:
        entry["condition"] = condition
    if temperature != OMIT:
        entry["temperature"] = temperature
    if precipitation != OMIT:
        entry["precipitation_probability"] = precipitation
    return entry


def hourly(
    first: str,
    temperatures: Sequence[object],
    chances: Sequence[object],
) -> list[dict[str, object]]:
    """Consecutive hourly entries from the instant *first*, one per pair of
    *temperatures* and precipitation *chances*."""
    start = datetime.fromisoformat(first)
    return [
        forecast_entry(start + timedelta(hours=k), t, p)
        for k, (t, p) in enumerate(zip(temperatures, chances, strict=True))
    ]


def hourly_rows(
    first: str, rows: Sequence[tuple[object, object, object]]
) -> list[dict[str, object]]:
    """Consecutive hourly entries from the instant *first*, one per row of
    (temperature, precipitation chance, condition); ``OMIT`` leaves a key
    out."""
    start = datetime.fromisoformat(first)
    return [
        forecast_entry(start + timedelta(hours=k), t, p, c)
        for k, (t, p, c) in enumerate(rows)
    ]


def _numeric(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def celsius(value: object, unit: str) -> float | None:
    """A forecast temperature in °C (``None`` when missing or not a number, or
    when its conversion overflows), converted from °F when the entity reads in
    °F."""
    number = _numeric(value)
    if number is None:
        return None
    converted = (number - 32) * 5 / 9 if unit == "°F" else number
    return converted if math.isfinite(converted) else None


def chance(value: object) -> float | None:
    """A precipitation chance clamped to 0-100 % (``None`` when missing or not
    a number)."""
    number = _numeric(value)
    if number is None:
        return None
    return min(CHANCE_MAX, max(CHANCE_MIN, number))


@dataclass(frozen=True)
class DialHour:
    """One wall-clock hour of the dial day (``hour`` 0-23, the arc from
    ``hour`` x 15 degrees): the forecast hour that colours it (``start``,
    ``None`` when none does: ended, beyond the forecast or a spring-forward
    hour), its values (``None``: missing) and the px each fills of the weather
    band's halves."""

    hour: int
    start: str | None
    temperature: float | None
    precipitation: float | None
    temperature_px: float = 0.0
    precipitation_px: float = 0.0


def dial_hours(
    entries: Sequence[object] | None, now: str, unit: str = "°C"
) -> list[DialHour]:
    """The forecast hours on the dial day of *now*: an entry whose hour starts
    on that day in Europe/Berlin, not ended (its hour ends at or after *now*),
    colouring the wall-clock hour it starts in; on a fall-back day the later of
    the two forecast hours of the repeated hour."""
    current = datetime.fromisoformat(now)
    day = current.astimezone(ZONE).date()
    chosen: dict[int, tuple[datetime, dict[str, object]]] = {}
    for raw in entries or ():
        if not isinstance(raw, dict) or not isinstance(
            raw.get("datetime"), str
        ):
            continue
        start = datetime.fromisoformat(raw["datetime"])
        local = start.astimezone(ZONE)
        if local.date() != day:
            continue
        if start + timedelta(hours=1) < current:
            continue
        held = chosen.get(local.hour)
        if held is None or start > held[0]:
            chosen[local.hour] = (start, raw)
    out = []
    for hour in range(24):
        if hour not in chosen:
            out.append(DialHour(hour, None, None, None))
            continue
        start, raw = chosen[hour]
        out.append(
            DialHour(
                hour,
                start.isoformat(),
                celsius(raw.get("temperature", OMIT), unit),
                chance(raw.get("precipitation_probability", OMIT)),
            )
        )
    shown = [h.temperature for h in out if h.temperature is not None]
    low, high = min(shown, default=0), max(shown, default=0)

    def temperature_px(t: float | None) -> float:
        if t is None:
            return 0.0
        return 5.0 if low == high else 1 + 4 * (t - low) / (high - low)

    return [
        replace(
            h,
            temperature_px=temperature_px(h.temperature),
            precipitation_px=6 * (h.precipitation or 0) / 100,
        )
        for h in out
    ]


@dataclass(frozen=True)
class WeatherCard:
    """A card's weather: the forecast its entity's subscription sends
    (``forecast_json``, the message's ``forecast``), the entity's temperature
    unit, whether subscribing fails, and what the sky band must show:
    ``stripes`` (the day/night stripe and the fills of ``dial_hours``)
    or ``none`` (the day/night stripe alone)."""

    forecast_json: str
    unit: str = "°C"
    mode: str = "stripes"
    fails: bool = False

    def __post_init__(self) -> None:
        if self.mode not in STRIPE_MODES:
            raise ValueError(f"unknown stripe mode {self.mode!r}")

    def fake(self) -> rt.Weather:
        return rt.Weather(
            WEATHER_ENTITY,
            (rt.Forecast(None, self.forecast_json),),
            (rt.Subscribe(fails=True),) if self.fails else (),
        )

    def hours(self, now: str) -> list[DialHour]:
        return dial_hours(json.loads(self.forecast_json), now, self.unit)

    def marks(self, now: str) -> list[weather_marks.MarkHour]:
        """The weather marks the forecast gives, before any is left out
        beside another icon: none unless the stripes show (an unavailable
        entity or a failed subscribe shows no forecast hour)."""
        if self.mode != "stripes":
            return []
        return weather_marks.mark_hours(
            json.loads(self.forecast_json), now, self.unit
        )

    def expect_payload(self, now: str) -> dict[str, object]:
        return {
            "mode": self.mode,
            "unit": self.unit,
            "hours": [asdict(h) for h in self.hours(now)]
            if self.mode == "stripes"
            else [],
        }


MARK_SIDES = ("later", "earlier")


@dataclass(frozen=True)
class MarkPlan:
    """What a weather-mark fixture is built to exercise:

    * ``left_out``: the hours whose mark it is built to leave out (a sun,
      alarm or travel icon in its final place on the mark's box); every
      other mark is built to show. The browser render reports boxes that
      say otherwise as inconclusive.
    * ``temperature_only`` and ``side``: a travel icon built to lie on the
      temperature of the mark at that hour and not on its icon, when the
      card puts the temperature on that ``side`` of the icon ("later" or
      "earlier" round the dial). A card that puts it on the other side
      does not exercise the fixture; the browser render needs one fixture
      of its run exercised.
    * ``moved_onto``: the hour of a mark a travel icon is built to land on
      only once a sun icon has moved it (its box at its anchor clear of
      the mark's, in its final place on it), so a mark that yields to the
      travel icons' anchors shows. Whether the boxes as laid out do that
      depends on the mark's width; the browser render needs one fixture of
      its run exercised."""

    left_out: tuple[int, ...] = ()
    temperature_only: int | None = None
    side: str | None = None
    moved_onto: int | None = None

    def __post_init__(self) -> None:
        if (self.temperature_only is None) != (self.side is None):
            raise ValueError("temperature_only and side go together")
        if self.side is not None and self.side not in MARK_SIDES:
            raise ValueError(f"unknown side {self.side!r}")

    def payload(self) -> dict[str, object]:
        return {
            "left_out": list(self.left_out),
            "temperature_only": (
                None
                if self.temperature_only is None
                else {"hour": self.temperature_only, "side": self.side}
            ),
            "moved_onto": self.moved_onto,
        }


@dataclass(frozen=True)
class Fixture:
    """One card: its calendars, the instant it is shown at, any extra
    states and card config, and what the fixture is about."""

    id: str
    calendars: tuple[rt.Calendar, ...]
    now: str
    about: str = ""
    states: tuple[rt.State, ...] = ()
    config_json: str = "{}"
    # The dial day's true sunrise and sunset (ISO), for a fixture whose
    # states hold a valid ``sun.sun``; the markers must sit at these.
    sun: tuple[str, str] | None = None
    # What the rim must show, for the browser render's rim checks.
    rim: Rim | None = None
    # The dial's width in the browser render (its default when ``None``).
    width: int | None = None
    # What the fixture is built to make a label do, per summary: "whole",
    # "truncated" or "hidden"; the browser render reports a mismatch as
    # inconclusive.
    labels: tuple[tuple[str, str], ...] = ()
    # The orientation each label is built to take per summary, "arc" or
    # "radial"; ``labels`` then names the regime of the best text in that
    # orientation. The browser render reports a mismatch as inconclusive.
    orientations: tuple[tuple[str, str], ...] = ()
    # Per summary, whether its best text is built to need more than one line
    # ("wrapped") or exactly one ("one") in its orientation. The browser
    # render reports a mismatch as inconclusive.
    lines: tuple[tuple[str, str], ...] = ()
    # What the alarm icon must show, for a card naming the alarm entities.
    alarm: Alarm | None = None
    # The forecast the card's weather entity answers with, and what the
    # stripes must show.
    weather: WeatherCard | None = None
    # What the card's weather marks are built to exercise; the marks
    # themselves follow from ``weather``.
    mark_plan: MarkPlan | None = None

    def marks_payload(self) -> dict[str, Any] | None:
        """The weather marks' expectation: each mark the forecast gives
        (``sectograph_card_marks.mark_hours``) and what the fixture is
        built for (``left_out`` ``None``: not built for any). ``None`` for
        a card naming no weather entity."""
        if self.weather is None:
            return None
        plan = self.mark_plan
        return {
            "hours": [m.payload() for m in self.weather.marks(self.now)],
            "left_out": None if plan is None else list(plan.left_out),
            "temperature_only": (
                None if plan is None else plan.payload()["temperature_only"]
            ),
            "moved_onto": None if plan is None else plan.moved_onto,
        }

    def scenario(self, frames: Sequence[str] | None = None) -> rt.Scenario:
        return rt.Scenario(
            self.calendars,
            tuple(frames) if frames is not None else (self.now,),
            None,
            self.states,
            self.config_json,
            weather=None if self.weather is None else self.weather.fake(),
        )

    @property
    def placement(self) -> terms.Placement:
        return terms.place(self.calendars)

    @property
    def transit_entities(self) -> list[str]:
        """The entity IDs in the card's ``transit_entities``, in
        configuration order."""
        return [trips.entity_of(e) for e in self.transit_entries]

    @property
    def transit_entries(self) -> list[trips.Entry]:
        """The card's ``transit_entities`` as configured."""
        configured = json.loads(self.config_json).get("transit_entities")
        return list(configured) if isinstance(configured, list) else []

    @property
    def shown_trips(self) -> list[trips.Trip]:
        """The trips the card must show (a sensor with no usable window on the
        dial day is none), in configuration order."""
        return trips.trips_of(self.transit_entries, self.states, DAY)

    def travel_payload(self) -> dict[str, Any] | None:
        """The travel icons' expectation: each trip, the angle its icon sits
        at in its wedge (``None``: in the gutter) and whether it is past, and
        each configured sensor that adds none. ``None`` for a card with no
        ``transit_entities``."""
        if not self.transit_entities:
            return None
        shown = {t.entity_id for t in self.shown_trips}
        by_id = {s.entity_id: s for s in self.states}
        excluded = []
        for entity in self.transit_entities:
            if entity in shown:
                continue
            state = by_id.get(entity)
            leave = trips._instant(state.state) if state else None
            excluded.append(
                {
                    "entity": entity,
                    "leave_clock": None
                    if leave is None
                    else trips.clock(leave),
                }
            )
        places = trips.wedge_places(
            self.shown_trips, self.width or trips.DIAL_PX
        )
        now = datetime.fromisoformat(self.now)
        return {
            "trips": [
                {**t.payload(), "wedge": place, "past": t.start < now}
                for t, place in zip(self.shown_trips, places, strict=True)
            ],
            "excluded": excluded,
        }

    def render_payload(self) -> dict[str, Any]:
        """What the browser fixture render reads: the scenario payload plus
        the expected placement (ring per event, overflow, stretches), the
        transit windows (one per trip, in configuration order, as the card
        draws them) and the travel icons' trips."""
        placement = self.placement
        payload = self.scenario().payload()
        payload["id"] = self.id
        payload["about"] = self.about
        payload["expect"] = {
            "events": [
                {
                    "summary": t.summary,
                    "start": t.event.start,
                    "end": t.event.end,
                    "ring": ring,
                    "overflow": ring is None,
                    "zero_duration": t.zero_duration,
                }
                for t, ring in zip(
                    placement.ordered, placement.rings, strict=True
                )
            ],
            "stretches": [
                [t.summary for t in stretch]
                for stretch in placement.stretches()
            ],
            "transit": [
                {"leave": t.leave_raw, "start": t.start_raw}
                for t in self.shown_trips
            ],
            "sun": (
                None
                if self.sun is None
                else {"rise": self.sun[0], "set": self.sun[1]}
            ),
            "rim": None if self.rim is None else self.rim.payload(),
            "travel": self.travel_payload(),
            "labels": dict(self.labels),
            "orientations": dict(self.orientations),
            "lines": dict(self.lines),
            "alarm": None if self.alarm is None else self.alarm.payload(),
            "weather": (
                None
                if self.weather is None
                else self.weather.expect_payload(self.now)
            ),
            "marks": self.marks_payload(),
        }
        if self.width is not None:
            payload["width"] = self.width
        return payload


def one(entity: str, *events: rt.Event) -> tuple[rt.Calendar, ...]:
    return (rt.Calendar(entity, events),)


def walls(prefix: str, start: str, end_hour: int) -> tuple[rt.Event, ...]:
    """Four mutually overlapping events from *start* to *end_hour* (each
    ten minutes longer than the one before), filling every ring over their
    span."""
    return tuple(
        ev(f"{prefix} {i + 1}", start, at(end_hour, 10 * i)) for i in range(4)
    )


TRANSIT_CONFIG = '{"transit_entities": ["' + TRANSIT_ENTITY + '"]}'

SUN_ENTITY = "sun.sun"


FAR_DAWN_UTC = "2031-02-14T03:03:03.030303+00:00"
FAR_DUSK_UTC = "2031-02-14T21:21:21.212121+00:00"


def sun_state(
    next_rising: object,
    next_setting: object,
    state: str = "below_horizon",
    *,
    omit: Sequence[str] = (),
    next_dawn: object = FAR_DAWN_UTC,
    next_dusk: object = FAR_DUSK_UTC,
) -> rt.State:
    """``sun.sun`` as Home Assistant's sun integration shows it: UTC ISO
    ``next_rising``/``next_setting`` (each already tomorrow's once today's
    has passed) beside its other attributes, whose times are deliberately
    far from both unless *next_dawn* and *next_dusk* are given. Attributes
    named in *omit* are left out; any value may be given, a malformed one
    included."""
    attributes: dict[str, object] = {
        "next_dawn": next_dawn,
        "next_dusk": next_dusk,
        "next_midnight": "2031-02-14T23:11:00+00:00",
        "next_noon": "2031-02-14T11:11:00+00:00",
        "next_rising": next_rising,
        "next_setting": next_setting,
        "elevation": -12.5,
        "azimuth": 61.2,
        "rising": state == "below_horizon",
        "friendly_name": "Sun",
    }
    for key in omit:
        del attributes[key]
    return rt.State(SUN_ENTITY, state, json.dumps(attributes))


# The dial day's sunrise and sunset, and the next day's, in Europe/Berlin
# on 2031-02-12 (computed for central Berlin; each day's moves by about two
# minutes).
SUNRISE = "2031-02-12T07:30:58+01:00"
SUNSET = "2031-02-12T17:12:46+01:00"
NEXT_SUNRISE_UTC = "2031-02-13T06:29:03.418215+00:00"
NEXT_SUNSET_UTC = "2031-02-13T16:14:40.093577+00:00"
SUNRISE_UTC = "2031-02-12T06:30:58.504118+00:00"
SUNSET_UTC = "2031-02-12T16:12:46.771204+00:00"
# Civil dawn and dusk (the sun 6 degrees below the horizon, as Home
# Assistant's ``next_dawn``/``next_dusk``) for central Berlin, from the
# NOAA solar equations, on the dial day and the next.
DAWN = "2031-02-12T06:53:17+01:00"
DUSK = "2031-02-12T17:48:42+01:00"
DAWN_UTC = "2031-02-12T05:53:17+00:00"
DUSK_UTC = "2031-02-12T16:48:42+00:00"
NEXT_DAWN_UTC = "2031-02-13T05:51:28+00:00"
NEXT_DUSK_UTC = "2031-02-13T16:50:30+00:00"


def sky_state(
    next_dawn: object,
    next_rising: object,
    next_setting: object,
    next_dusk: object,
    state: str = "below_horizon",
    *,
    omit: Sequence[str] = (),
) -> rt.State:
    """``sun.sun`` with all four of the rim's times (``sun_state``)."""
    return sun_state(
        next_rising,
        next_setting,
        state,
        omit=omit,
        next_dawn=next_dawn,
        next_dusk=next_dusk,
    )


# The ring fixtures.
BACK_TO_BACK = Fixture(
    "back_to_back",
    one(
        "calendar.fixture_rings",
        ev("Fixture Oak", at(9), at(10)),
        ev("Fixture Pine", at(10), at(11)),
        ev("Fixture Yew", at(11), at(12)),
    ),
    at(8),
    "back-to-back events",
)
NESTED = Fixture(
    "nested_overlap",
    one(
        "calendar.fixture_rings",
        ev("Fixture Outer", at(8), at(14)),
        ev("Fixture Middle", at(9), at(13)),
        ev("Fixture Inner", at(10), at(12)),
    ),
    at(7),
    "nested overlap",
)
CHAIN = Fixture(
    "chain",
    one(
        "calendar.fixture_rings",
        ev("Fixture Chain A", at(9), at(10)),
        ev("Fixture Chain B", at(9, 30), at(10, 30)),
        ev("Fixture Chain C", at(10), at(11)),
    ),
    at(8),
    "a chain A 09-10 / B 09:30-10:30 / C 10-11",
)
LONG_THREE_SHORT = Fixture(
    "long_three_short",
    one(
        "calendar.fixture_rings",
        ev("Fixture Long", at(8), at(20)),
        ev("Fixture Short 1", at(10), at(11)),
        ev("Fixture Short 2", at(13), at(14)),
        ev("Fixture Short 3", at(16), at(17)),
    ),
    at(7),
    "one long event containing three short ones",
)
FIVE_AND_PAIR = Fixture(
    "five_mutual_and_pair",
    one(
        "calendar.fixture_rings",
        *(
            ev(f"Fixture Stack {i + 1}", at(9, 10 * i), at(11, 10 * i))
            for i in range(5)
        ),
        ev("Fixture Pair A", at(14), at(15)),
        ev("Fixture Pair B", at(14, 30), at(15, 30)),
    ),
    at(8),
    "5 mutually overlapping events alongside a separate 2-way overlap",
)
INNER_SHORT = Fixture(
    "inner_ring_short",
    one(
        "calendar.fixture_rings",
        ev("Fixture Base 1", at(8), at(14)),
        ev("Fixture Base 2", at(9), at(13)),
        ev("Fixture Base 3", at(10), at(12)),
        ev(
            "Fixture Quarterly Planning Review With Everyone",
            at(10, 30),
            at(10, 45),
        ),
    ),
    at(7),
    "a 15-minute inner-ring event",
)
ZERO_DURATION = Fixture(
    "zero_duration",
    one(
        "calendar.fixture_rings",
        ev("Fixture Midnight Pin", at(0)),
        ev("Fixture Lunch", at(11), at(13)),
        ev("Fixture Noon Pin", at(12)),
        ev("Fixture Tea Pin", at(16)),
        ev("Fixture Late", at(23), at(0, 30, day=1)),
    ),
    at(6),
    "zero-duration events, one of them at 00:00",
)
ZERO_OVERFLOW = Fixture(
    "zero_duration_overflow",
    one(
        "calendar.fixture_rings",
        *walls("Fixture Wall", at(9), 13),
        ev("Fixture Ghost Pin", at(10)),
    ),
    at(8),
    "a zero-duration overflow event",
)
TRANSIT_OVERLAP = Fixture(
    "transit_overlap",
    one("calendar.fixture_rings", ev("Fixture Dentist", at(9), at(11))),
    at(8),
    "a transit window overlapping an event",
    states=(rt.transit_state(TRANSIT_ENTITY, at(9, 30), at(10, 30)),),
    config_json=TRANSIT_CONFIG,
)
MIDNIGHT_SEAM = Fixture(
    "midnight_seam",
    one(
        "calendar.fixture_rings",
        ev("Fixture Early", at(0), at(1)),
        ev("Fixture Late Film", at(22, 30), at(23, 59)),
        ev("Fixture Night Owl", at(23), at(1, day=1)),
    ),
    at(21),
    "a 23:00-01:00 event overlapping a 22:30-23:59 event, next to a "
    "00:00-01:00 event",
)
OVERFLOW_MIDNIGHT = Fixture(
    "overflow_midnight",
    one(
        "calendar.fixture_rings",
        ev("Fixture Dawn", at(0), at(1)),
        *(
            ev(f"Fixture Gala {i + 1}", at(21), at(0, 30 + 10 * i, day=1))
            for i in range(4)
        ),
        ev("Fixture Encore", at(23), at(1, 30, day=1)),
    ),
    at(20),
    "an overflow event crossing midnight",
)

RING_FIXTURES = (
    BACK_TO_BACK,
    NESTED,
    CHAIN,
    LONG_THREE_SHORT,
    FIVE_AND_PAIR,
    INNER_SHORT,
    ZERO_DURATION,
    ZERO_OVERFLOW,
    TRANSIT_OVERLAP,
    MIDNIGHT_SEAM,
    OVERFLOW_MIDNIGHT,
)

# Further ring fixtures, each for a boundary.
FOUR_MUTUAL = Fixture(
    "four_mutual",
    one("calendar.fixture_rings", *walls("Fixture Quad", at(9), 12)),
    at(8),
)
TWO_STRETCHES = Fixture(
    "two_stretches",
    one(
        "calendar.fixture_rings",
        *walls("Fixture Wall", at(9), 13),
        ev("Fixture Spill X", at(10), at(11)),
        ev("Fixture Spill Y", at(11), at(12)),
        ev("Fixture Spill Z", at(12, 30), at(12, 45)),
    ),
    at(8),
)
SIX_MUTUAL = Fixture(
    "six_mutual",
    one(
        "calendar.fixture_rings",
        *(
            ev(f"Fixture Heap {i + 1}", at(9, 5 * i), at(12, 5 * i))
            for i in range(6)
        ),
    ),
    at(8),
)
# Span overlaps six short events. With six hues, a card that colors by time
# order alone (each event avoiding only the one before it) lands the sixth
# short event on Span's hue.
LONG_FIVE_SHORT = Fixture(
    "long_five_short",
    one(
        "calendar.fixture_rings",
        ev("Fixture Span", at(8), at(20)),
        *(
            ev(f"Fixture Slot {i + 1}", at(9 + 2 * i), at(10 + 2 * i))
            for i in range(6)
        ),
    ),
    at(7),
)
# Ring 0 holds Anchor then Follow, back to back, with five ring-1 events
# chronologically between them: consecutive in a ring, six apart in time,
# so a six-hue cycle by time order alone gives the two the same hue.
SAME_RING_FAR = Fixture(
    "same_ring_far",
    one(
        "calendar.fixture_rings",
        ev("Fixture Anchor", at(8), at(9)),
        *(
            ev(f"Fixture Inlay {i + 1}", at(8, 5 + 10 * i), at(8, 15 + 10 * i))
            for i in range(5)
        ),
        ev("Fixture Follow", at(9), at(10)),
    ),
    at(7),
)
# Overlapping events from two calendars.
CROSS_CALENDAR = Fixture(
    "cross_calendar",
    (
        rt.Calendar(
            "calendar.fixture_north",
            (
                ev("Fixture North 1", at(9), at(12)),
                ev("Fixture North 2", at(14), at(16)),
            ),
        ),
        rt.Calendar(
            "calendar.fixture_south",
            (
                ev("Fixture South 1", at(10), at(11)),
                ev("Fixture South 2", at(15), at(17)),
                ev("Fixture South 3", at(11), at(15, 30)),
            ),
        ),
    ),
    at(8),
)

# Zero-duration events at one instant from two calendars, and two more five
# minutes apart: none overlaps another, so all four share ring 0, where
# their bars would lie on each other.
PINS_TOGETHER = Fixture(
    "pins_together",
    (
        rt.Calendar(
            "calendar.fixture_north",
            (ev("Fixture Bins", at(9)), ev("Fixture Post", at(15))),
        ),
        rt.Calendar(
            "calendar.fixture_south",
            (ev("Fixture Meds", at(9)), ev("Fixture Plants", at(15, 5))),
        ),
    ),
    at(8),
)
# One ring of short wedges beside their ring-mates: a 5-minute wedge before
# a back-to-back event, and short wedges starting or ending at a
# zero-duration event.
SHORT_NEIGHBORS = Fixture(
    "short_neighbors",
    one(
        "calendar.fixture_rings",
        ev("Fixture Dose", at(8), at(8, 5)),
        ev("Fixture Breakfast", at(8, 5), at(8, 30)),
        ev("Fixture Alarm", at(10)),
        ev("Fixture Call", at(10), at(10, 10)),
        ev("Fixture Bell", at(14)),
        ev("Fixture Standup", at(14), at(14, 20)),
        ev("Fixture Review", at(16), at(16, 30)),
        ev("Fixture Chime", at(16, 30)),
    ),
    at(7),
)
# An all-day badge (it sits over the top of the dial) beside wedges just
# before and just after 00:00.
BADGE_AT_MIDNIGHT = Fixture(
    "badge_at_midnight",
    one(
        "calendar.fixture_rings",
        ev("Fixture Holiday", at(0), at(0, day=1)),
        ev("Fixture Late Call", at(23), at(23, 45)),
        ev("Fixture Early Run", at(0, 15), at(1)),
    ),
    at(7),
)
# Two overflow stretches 10 minutes apart, so their "+N" marks would sit a
# few pixels apart.
CLOSE_STRETCHES = Fixture(
    "close_stretches",
    one(
        "calendar.fixture_rings",
        *walls("Fixture Wall", at(9), 12),
        ev("Fixture Spill X", at(10), at(10, 20)),
        ev("Fixture Spill Y", at(10, 30), at(10, 50)),
    ),
    at(8),
)
# Two overflow stretches on either side of 00:00 (00:00-00:20 and
# 23:40-24:00), whose marks would meet at the top of the dial.
CLOSE_STRETCHES_MIDNIGHT = Fixture(
    "close_stretches_midnight",
    one(
        "calendar.fixture_rings",
        *(
            ev(f"Fixture Night {i + 1}", at(23, day=-1), at(1, 10 * i))
            for i in range(4)
        ),
        ev("Fixture Owl Early", at(0), at(0, 20)),
        *(
            ev(f"Fixture Gig {i + 1}", at(22), at(1, 10 * i, day=1))
            for i in range(4)
        ),
        ev("Fixture Owl Late", at(23, 40), at(0, day=1)),
    ),
    at(20),
)

EXTRA_FIXTURES = (
    FOUR_MUTUAL,
    TWO_STRETCHES,
    SIX_MUTUAL,
    LONG_FIVE_SHORT,
    SAME_RING_FAR,
    CROSS_CALENDAR,
    PINS_TOGETHER,
    SHORT_NEIGHBORS,
    BADGE_AT_MIDNIGHT,
    CLOSE_STRETCHES,
    CLOSE_STRETCHES_MIDNIGHT,
)


def ring_fill(
    prefix: str, count: int, start: str, end_hour: int
) -> tuple[rt.Event, ...]:
    """*count* mutually overlapping events from *start* to *end_hour* (each
    ten minutes longer than the one before), filling the outer *count*
    rings over their span."""
    return tuple(
        ev(f"{prefix} {i + 1}", start, at(end_hour, 10 * i))
        for i in range(count)
    )


# Short wedges whose edges meet a zero-duration event on both sides, or one on
# one side and a ring-mate on the other: too short for both bars and their
# clearance, the wedge must still share no painted area with them. One ring,
# then ring 3 of 4.
PIN_EDGES_ONE_RING = Fixture(
    "pin_edges_one_ring",
    one(
        "calendar.fixture_rings",
        ev("Fixture Alarm", at(8)),
        ev("Fixture Dose", at(8), at(8, 5)),
        ev("Fixture Bell", at(8, 5)),
    ),
    at(7),
)
PIN_AND_MATE_ONE_RING = Fixture(
    "pin_and_mate_one_ring",
    one(
        "calendar.fixture_rings",
        ev("Fixture Alarm", at(8)),
        ev("Fixture Dose", at(8), at(8, 2)),
        ev("Fixture Breakfast", at(8, 2), at(8, 30)),
    ),
    at(7),
)
MATE_AND_PIN_ONE_RING = Fixture(
    "mate_and_pin_one_ring",
    one(
        "calendar.fixture_rings",
        ev("Fixture Shower", at(7, 30), at(8)),
        ev("Fixture Dose", at(8), at(8, 2)),
        ev("Fixture Bell", at(8, 2)),
    ),
    at(7),
)
PIN_EDGES_TWO_RINGS = Fixture(
    "pin_edges_two_rings",
    one(
        "calendar.fixture_rings",
        ev("Fixture Work", at(9), at(17)),
        ev("Fixture Remind", at(10)),
        ev("Fixture Check", at(10), at(10, 5)),
        ev("Fixture Ping", at(10, 5)),
    ),
    at(7),
)
PIN_EDGES_FOUR_RINGS = Fixture(
    "pin_edges_four_rings",
    one(
        "calendar.fixture_rings",
        *ring_fill("Fixture Shift", 3, at(7), 9),
        ev("Fixture Alarm", at(8)),
        ev("Fixture Dose", at(8), at(8, 10)),
        ev("Fixture Bell", at(8, 10)),
    ),
    at(6),
)
PIN_AND_MATE_FOUR_RINGS = Fixture(
    "pin_and_mate_four_rings",
    one(
        "calendar.fixture_rings",
        *ring_fill("Fixture Shift", 3, at(7), 9),
        ev("Fixture Alarm", at(8)),
        ev("Fixture Dose", at(8), at(8, 4)),
        ev("Fixture Breakfast", at(8, 4), at(8, 30)),
    ),
    at(6),
)
PIN_EDGE_FIXTURES = (
    PIN_EDGES_ONE_RING,
    PIN_AND_MATE_ONE_RING,
    MATE_AND_PIN_ONE_RING,
    PIN_EDGES_TWO_RINGS,
    PIN_EDGES_FOUR_RINGS,
    PIN_AND_MATE_FOUR_RINGS,
)

# Short wedges between two zero-duration events that cutting along both bars,
# even at their narrowest, would leave under 2 px wide but not gone: one ring,
# then ring 2 of 2.
PIN_SLIVER_ONE_RING = Fixture(
    "pin_sliver_one_ring",
    one(
        "calendar.fixture_rings",
        ev("Fixture Alarm", at(8)),
        ev("Fixture Dose", at(8), at(8, 7)),
        ev("Fixture Bell", at(8, 7)),
    ),
    at(7),
)
PIN_SLIVER_TWO_RINGS = Fixture(
    "pin_sliver_two_rings",
    one(
        "calendar.fixture_rings",
        ev("Fixture Work", at(9), at(17)),
        ev("Fixture Remind", at(10)),
        ev("Fixture Check", at(10), at(10, 9)),
        ev("Fixture Ping", at(10, 9)),
    ),
    at(7),
)
PIN_SLIVER_FIXTURES = (PIN_SLIVER_ONE_RING, PIN_SLIVER_TWO_RINGS)

# Three zero-duration events close enough to split their ring's band
# between them, beside a 1-minute wedge too short to cut along its bars.
# Only P2 and P3 lie within the wedge's reach; P1, 14 minutes before it,
# does not, yet it shares the band with them.
PIN_GROUP_BESIDE_SPLIT = Fixture(
    "pin_group_beside_split",
    one(
        "calendar.fixture_rings",
        ev("Fixture P1", at(7, 46)),
        ev("Fixture P2", at(7, 47)),
        ev("Fixture W", at(8), at(8, 1)),
        ev("Fixture P3", at(8, 1)),
    ),
    at(7),
)
PIN_GROUP_FIXTURES = (PIN_GROUP_BESIDE_SPLIT,)

# Sun markers beside event wedges: a 4-ring stack spanning sunrise and
# sunset, shown at noon (``next_rising`` already tomorrow's); short wedges
# and a zero-duration event at sunrise and sunset in one ring, before
# sunrise; and the same after sunset (both attributes tomorrow's). Sunset
# (17:13) lies 3 degrees from numeral 17.
SUN_FOUR_RINGS = Fixture(
    "sun_four_rings",
    one("calendar.fixture_rings", *ring_fill("Fixture Watch", 4, at(6), 19)),
    at(12),
    "a 4-ring stack spanning sunrise and sunset",
    states=(sun_state(NEXT_SUNRISE_UTC, SUNSET_UTC, "above_horizon"),),
    sun=(SUNRISE, SUNSET),
)
_AT_SUN_EVENTS = one(
    "calendar.fixture_rings",
    ev("Fixture Dawn Walk", at(7), at(7, 45)),
    ev("Fixture First Light", at(7, 31)),
    ev("Fixture Dusk Walk", at(17), at(17, 30)),
    ev("Fixture Lamps On", at(17, 13)),
)
SUN_BEFORE_SUNRISE = Fixture(
    "sun_before_sunrise",
    _AT_SUN_EVENTS,
    at(6),
    "before sunrise",
    states=(sun_state(SUNRISE_UTC, SUNSET_UTC),),
    sun=(SUNRISE, SUNSET),
)
SUN_AFTER_SUNSET = Fixture(
    "sun_after_sunset",
    _AT_SUN_EVENTS,
    at(20),
    "after sunset",
    states=(sun_state(NEXT_SUNRISE_UTC, NEXT_SUNSET_UTC),),
    sun=(SUNRISE, SUNSET),
)

# The rim fixtures. Each card has an event wedge whose label reaches the outer
# ring, a zero-duration event at sunrise, an event across sunset and dusk, and
# a transit wedge, so the browser render can check that the rim covers none of
# them. ``sun.sun`` reads as it does at the card's instant: each time already
# passed names tomorrow's.
_RIM_EVENTS = one(
    "calendar.fixture_rim",
    ev("Fixture Long Shift", at(9), at(15)),
    ev("Fixture Sunrise Call", at(7, 31)),
    ev("Fixture Late Tea", at(17), at(18)),
)
_RIM_TRANSIT = rt.transit_state(TRANSIT_ENTITY, at(16, 30), at(17))
_RIM_GRADIENT = Rim("gradient", SUNRISE, SUNSET, DAWN, DUSK)


def _rim_fixture(
    id_: str,
    now: str,
    about: str,
    sky: rt.State,
    rim: Rim,
    *,
    markers: bool = True,
    config: dict[str, object] | None = None,
    width: int | None = None,
) -> Fixture:
    return Fixture(
        id_,
        _RIM_EVENTS,
        now,
        about,
        states=(sky, _RIM_TRANSIT),
        config_json=json.dumps(
            {"transit_entities": [TRANSIT_ENTITY], **(config or {})}
        ),
        sun=(SUNRISE, SUNSET) if markers else None,
        rim=rim,
        width=width,
    )


RIM_BEFORE_DAWN = _rim_fixture(
    "rim_before_dawn",
    at(5),
    "before dawn",
    sky_state(DAWN_UTC, SUNRISE_UTC, SUNSET_UTC, DUSK_UTC),
    _RIM_GRADIENT,
)
RIM_DAWN_TWILIGHT = _rim_fixture(
    "rim_dawn_twilight",
    at(7, 10),
    "within dawn twilight",
    sky_state(NEXT_DAWN_UTC, SUNRISE_UTC, SUNSET_UTC, DUSK_UTC),
    _RIM_GRADIENT,
)
RIM_DAY = _rim_fixture(
    "rim_day",
    at(12),
    "day",
    sky_state(
        NEXT_DAWN_UTC, NEXT_SUNRISE_UTC, SUNSET_UTC, DUSK_UTC, "above_horizon"
    ),
    _RIM_GRADIENT,
)
RIM_DUSK_TWILIGHT = _rim_fixture(
    "rim_dusk_twilight",
    at(17, 30),
    "within dusk twilight",
    sky_state(NEXT_DAWN_UTC, NEXT_SUNRISE_UTC, NEXT_SUNSET_UTC, DUSK_UTC),
    _RIM_GRADIENT,
)
RIM_NIGHT = _rim_fixture(
    "rim_night",
    at(21),
    "night",
    sky_state(NEXT_DAWN_UTC, NEXT_SUNRISE_UTC, NEXT_SUNSET_UTC, NEXT_DUSK_UTC),
    _RIM_GRADIENT,
)
RIM_NO_TWILIGHT = _rim_fixture(
    "rim_no_twilight",
    at(12),
    "missing dawn/dusk",
    sky_state(
        None,
        NEXT_SUNRISE_UTC,
        SUNSET_UTC,
        None,
        "above_horizon",
        omit=["next_dawn", "next_dusk"],
    ),
    Rim("switch", SUNRISE, SUNSET),
)
RIM_INVALID_RISING = _rim_fixture(
    "rim_invalid_rising",
    at(12),
    "invalid rising",
    sky_state(
        NEXT_DAWN_UTC, "soon after dawn", SUNSET_UTC, DUSK_UTC, "above_horizon"
    ),
    Rim("none"),
    markers=False,
)
RIM_SHOW_SUN_FALSE = _rim_fixture(
    "rim_show_sun_false",
    at(12),
    "`show_sun: false`",
    sky_state(
        NEXT_DAWN_UTC, NEXT_SUNRISE_UTC, SUNSET_UTC, DUSK_UTC, "above_horizon"
    ),
    Rim("none"),
    markers=False,
    config={"show_sun": False},
)
RIM_DAY_NARROW = _rim_fixture(
    "rim_day_narrow",
    at(12),
    "a dial 280 px wide",
    sky_state(
        NEXT_DAWN_UTC, NEXT_SUNRISE_UTC, SUNSET_UTC, DUSK_UTC, "above_horizon"
    ),
    _RIM_GRADIENT,
    width=280,
)
RIM_FIXTURES = (
    RIM_BEFORE_DAWN,
    RIM_DAWN_TWILIGHT,
    RIM_DAY,
    RIM_DUSK_TWILIGHT,
    RIM_NIGHT,
    RIM_NO_TWILIGHT,
    RIM_INVALID_RISING,
    RIM_SHOW_SUN_FALSE,
    RIM_DAY_NARROW,
)

# The travel fixtures. Each card shows a ring of events and a coloured rim with
# both sun icons, beside leave-time sensors built as Home Assistant shows them
# (``sectograph_card_trips.trip_state``). Their entries in ``transit_entities``
# name invented people, and the entity ids and friendly names never do, so a
# name read from either fails. Within a card every leave time is a distinct
# minute, and no window start or event time repeats one, so a tooltip's times
# name its trips unambiguously. A window runs 25 minutes unless a row says
# otherwise: too short for its wedge to hold the icon, which stays in the
# gutter.
TRIP_MINUTES = 25
_TRAVEL_EVENTS = one(
    "calendar.fixture_travel",
    ev("Fixture Desk Work", at(9, 5), at(11, 55)),
    ev("Fixture Sunrise Pin", at(7, 31)),
    ev("Fixture Supper", at(18, 5), at(19, 25)),
)
_EARLY_SKY = sky_state(DAWN_UTC, SUNRISE_UTC, SUNSET_UTC, DUSK_UTC)
_DAY_SKY = sky_state(NEXT_DAWN_UTC, NEXT_SUNRISE_UTC, SUNSET_UTC, DUSK_UTC)
_NIGHT_SKY = sky_state(
    NEXT_DAWN_UTC, NEXT_SUNRISE_UTC, NEXT_SUNSET_UTC, NEXT_DUSK_UTC
)


def trip(
    key: str,
    leave: str,
    *,
    mode: object = "drive",
    duration: object = "20 min",
    name: object = trips.OMIT,
    start: str | None = None,
    state: str | None = None,
) -> trips.Sensor:
    """The leave-time sensor ``sensor.fixture_trip_<key>_leave_time``
    leaving at *leave* for a window of ``TRIP_MINUTES`` (or to *start*). Its
    entry in ``transit_entities`` gives it *name* (``OMIT``: the entry is the
    entity ID alone)."""
    if start is None:
        start = (
            datetime.fromisoformat(leave) + timedelta(minutes=TRIP_MINUTES)
        ).isoformat()
    return trips.trip_state(
        f"sensor.fixture_trip_{key}_leave_time",
        leave,
        start,
        mode=mode,
        duration=duration,
        name=name,
        friendly_name=f"{trips.NOT_A_PERSON} {key}",
        state=state,
    )


def _travel_fixture(
    id_: str,
    about: str,
    sensors: Sequence[rt.State],
    *,
    now: str | None = None,
    sky: rt.State = _EARLY_SKY,
    sun: tuple[str, str] = (SUNRISE, SUNSET),
    rim: Rim = _RIM_GRADIENT,
    width: int | None = None,
    events: tuple[rt.Calendar, ...] = _TRAVEL_EVENTS,
) -> Fixture:
    return Fixture(
        id_,
        events,
        now or at(5),
        about,
        states=(sky, *sensors),
        config_json=json.dumps({"transit_entities": trips.entries(sensors)}),
        sun=sun,
        rim=rim,
        width=width,
    )


TRAVEL_MODES = _travel_fixture(
    "travel_modes",
    "each `travel_mode`",
    [
        trip("m1", at(5, 50), mode="drive", duration="11 min",
             name="Ada"),
        trip("m2", at(9, 20), mode="transit", duration="12 min",
             name="Bram"),
        trip("m3", at(11), mode="walk", duration="13 min",
             name="Cleo"),
        trip("m4", at(12, 40), mode="bicycle", duration="14 min",
             name="Dov"),
        trip("m5", at(14, 20), mode="unknown", duration="15 min",
             name="Edda"),
        trip("m6", at(15, 50), mode="scooter", duration="16 min",
             name="Fynn"),
        trip("m7", at(19, 10), mode=trips.OMIT, duration="17 min",
             name="Gus"),
        trip("m8", at(20, 50), mode="driving", duration="18 min",
             name="Hedy"),
        trip("m9", at(22, 30), mode="", duration="19 min",
             name="Ines"),
    ],
)  # fmt: skip
# Durations and names, each value present, empty or missing. Every sensor's
# friendly name holds "Quokka" (see trip), which must never show.
TRAVEL_DETAILS = _travel_fixture(
    "travel_details",
    "a missing duration",
    [
        trip("d1", at(5, 45), mode="drive", duration="21 min",
             name="Ida"),
        trip("d2", at(9, 10), mode="walk", duration="",
             name="Anna Lena"),
        trip("d3", at(11, 15), mode="bicycle", duration=trips.OMIT,
             name="Jory"),
        trip("d4", at(13, 20), mode="transit", duration="23 min"),
        trip("d5", at(15, 25), mode="drive", duration="24 min",
             name=""),
        trip("d6", at(19, 30), mode="transit", duration="26 min"),
        trip("d7", at(21, 35), mode="unknown", duration="",
             name="  "),
    ],
)  # fmt: skip
TRAVEL_BESIDE_SUNRISE = _travel_fixture(
    "travel_beside_sunrise",
    "a leave time beside sunrise",
    [
        trip("s1", at(7, 32), mode="walk", duration="8 min",
             name="Kira"),
    ],
)  # fmt: skip
TRAVEL_TEN_FROM_SUNRISE = _travel_fixture(
    "travel_ten_from_sunrise",
    "a leave time 10 minutes from sunrise",
    [
        trip("s2", at(7, 21), mode="bicycle", duration="9 min",
             name="Lars"),
    ],
)  # fmt: skip
# A synthetic late sunset (21:14, Berlin's latest is about 21:34 in June) on
# the dial day, and a leave time exactly at it: a tie, so the icon moves later.
LATE_SUNSET = at(21, 14)
LATE_DUSK = at(21, 50)
TRAVEL_LATE_SUNSET = _travel_fixture(
    "travel_late_sunset",
    "a sunset near 21:14 with a leave time at sunset",
    [
        trip("s3", LATE_SUNSET, mode="drive", duration="13 min",
             name="Mona"),
    ],
    sky=sky_state(
        DAWN_UTC,
        SUNRISE_UTC,
        "2031-02-12T20:14:00+00:00",
        "2031-02-12T20:50:00+00:00",
    ),
    sun=(SUNRISE, LATE_SUNSET),
    rim=Rim("gradient", SUNRISE, LATE_SUNSET, DAWN, LATE_DUSK),
)  # fmt: skip
# Twelve minutes either side of sunrise: each icon overlaps the sun icon at its
# anchor and not the other, so each moves away on its own side.
TRAVEL_EITHER_SIDE = _travel_fixture(
    "travel_either_side",
    "two trips on either side of one sun icon",
    [
        trip("e1", at(7, 19), mode="drive", duration="31 min",
             name="Nia"),
        trip("e2", at(7, 43), mode="walk", duration="32 min",
             name="Otto"),
    ],
)  # fmt: skip
# Three minutes either side: the two icons overlap each other at their anchors,
# so they merge there first (before any move) and the merged icon, at the
# earlier anchor, moves away earlier.
TRAVEL_EITHER_SIDE_CLOSE = _travel_fixture(
    "travel_either_side_close",
    "two trips on either side of one sun icon, close together",
    [
        trip("e3", at(7, 28), mode="transit", duration="33 min",
             name="Pia"),
        trip("e4", at(7, 34), mode="drive", duration="34 min",
             name="Quin"),
    ],
)  # fmt: skip
# Rhea leaves a minute after sunrise and moves later, onto Sami's icon 26
# minutes after it (clear of the sun icon at its own anchor); the two merge
# at Rhea's anchor, and the merged icon moves later again.
TRAVEL_MOVED_ONTO_ANOTHER = _travel_fixture(
    "travel_moved_onto_another",
    "a moved icon that lands on another travel icon",
    [
        trip("v1", at(7, 32), mode="walk", duration="35 min",
             name="Rhea"),
        trip("v2", at(7, 58), mode="walk", duration="36 min",
             name="Sami"),
    ],
)  # fmt: skip
# Twelve minutes apart: each overlaps its neighbour, the first and last do
# not overlap each other.
TRAVEL_CHAIN = _travel_fixture(
    "travel_chain",
    "a chain of three icons",
    [
        trip("c1", at(10), mode="drive", duration="41 min",
             name="Tova"),
        trip("c2", at(10, 12), mode="walk", duration="42 min",
             name="Uma"),
        trip("c3", at(10, 24), mode="drive", duration="43 min",
             name="Vik"),
    ],
)  # fmt: skip
TRAVEL_DAY_BEFORE_GROUP = _travel_fixture(
    "travel_day_before_group",
    "a merge group whose earliest trip starts the day before",
    [
        trip("g1", at(23, 50, day=-1), mode="walk", duration="44 min",
             name="Wren"),
        trip("g2", at(0, 3), mode="walk", duration="45 min",
             name="Xavi"),
    ],
)  # fmt: skip
TRAVEL_FOUR = _travel_fixture(
    "travel_four",
    "four sensors with near-equal leave times",
    [
        trip("f1", at(12), mode="drive", duration="51 min",
             name="Kai"),
        trip("f2", at(12, 1), mode="transit", duration="52 min",
             name="Lior"),
        trip("f3", at(12, 2), mode="walk", duration="53 min",
             name="Mina"),
        trip("f4", at(12, 4), mode="bicycle", duration="54 min",
             name="Noor"),
    ],
)  # fmt: skip
TRAVEL_SHARED_MODE = _travel_fixture(
    "travel_shared_mode",
    "near-equal leave times sharing one mode",
    [
        trip("h1", at(14, 30), mode="transit", duration="55 min",
             name="Ola"),
        trip("h2", at(14, 31), mode="transit", duration="56 min",
             name="Pim"),
        trip("h3", at(14, 33), mode="transit", duration="57 min",
             name="Rio"),
    ],
)  # fmt: skip
TRAVEL_EXCLUDED = _travel_fixture(
    "travel_excluded",
    "a sensor that adds no wedge",
    [
        trip("x1", at(10, 30), mode="drive", duration="61 min",
             name="Yuri"),
        trip("x2", at(11, 11), start="", mode="walk", duration="62 min",
             name="Zoe"),
        trip("x3", at(13, 13), start=at(13), mode="walk",
             duration="63 min", name="Zoe"),
        trip("x4", at(15, 15), state="unavailable", mode="walk",
             duration="64 min", name="Zoe"),
    ],
)  # fmt: skip
TRAVEL_MIDNIGHT = _travel_fixture(
    "travel_midnight",
    "a window crossing midnight",
    [
        trip("n1", at(23, 40), start=at(0, 20, day=1), mode="drive",
             duration="65 min", name="Yara"),
        trip("n2", at(6), mode="walk", duration="66 min",
             name="Zane"),
    ],
    now=at(21),
    sky=_NIGHT_SKY,
)  # fmt: skip
TRAVEL_FROM_PREVIOUS_DAY = _travel_fixture(
    "travel_from_previous_day",
    "a window from the day before",
    [
        trip("p1", at(23, 30, day=-1), start=at(0, 40), mode="transit",
             duration="67 min", name="Abe"),
    ],
)  # fmt: skip
TRAVEL_NARROW = _travel_fixture(
    "travel_narrow",
    "a 280 px dial",
    [
        trip("w1", at(7, 32), mode="drive", duration="71 min",
             name="Bea"),
        trip("w2", at(9), mode="walk", duration="72 min",
             name="Cy"),
        trip("w3", at(9, 1), mode="walk", duration="73 min",
             name="Dee"),
        trip("w4", at(16), mode="bicycle", duration="74 min",
             name="Eli"),
        # In its wedge, on an event.
        trip("w5", at(10, 31), start=at(11, 41), mode="walk",
             duration="75 min", name="Gus"),
    ],
    width=280,
)  # fmt: skip
# Trips whose wedges hold their icons (``trips.wedge_places``). Three rings,
# so the outer one (101 to 126 px from the center) has its label, bar and
# continuation arrow where the icons sit (113 to 125 px). The icon at 10:16
# lies across the end of an event in progress, half on its glow. Of the two
# trips under the bar the second leaves the wedge to the first, and its own
# wedge lies under the first one's icon.
TRAVEL_IN_WEDGE_OVER_EVENTS = _travel_fixture(
    "travel_in_wedge_over_events",
    "icons in wedges over an active event's glow, a label, a bar, a "
    "continuation arrow and a past event",
    [
        trip("i1", at(6, 11), start=at(7, 12), mode="walk",
             duration="51 min", name="Ada"),
        trip("i2", at(9, 41), start=at(10, 51), mode="transit",
             duration="52 min", name="Bram"),
        trip("i4", at(14, 6), start=at(15, 8), mode="drive",
             duration="54 min", name="Dov"),
        trip("i3", at(14, 1), start=at(15, 3), mode="unknown",
             duration="53 min", name="Cleo"),
        trip("i5", at(23, 21), start=at(0, 21, day=1), mode="drive",
             duration="55 min", name="Edda"),
    ],
    now=at(10, 1),
    sky=_DAY_SKY,
    events=one(
        "calendar.fixture_travel",
        ev("Fixture Early Rehearsal Downtown", at(5, 5), at(8, 55)),
        ev("Fixture Workshop", at(9, 5), at(10, 11)),
        ev("Fixture Bar", at(14, 32)),
        ev("Fixture Supper", at(17, 5), at(21, 5)),
        ev("Fixture Choir", at(17, 35), at(20, 35)),
        ev("Fixture Chess", at(18, 5), at(20, 5)),
        ev("Fixture Night Train", at(22, 5), at(6, day=1)),
    ),
)  # fmt: skip
TRAVEL_FIXTURES = (
    TRAVEL_MODES,
    TRAVEL_DETAILS,
    TRAVEL_BESIDE_SUNRISE,
    TRAVEL_TEN_FROM_SUNRISE,
    TRAVEL_LATE_SUNSET,
    TRAVEL_EITHER_SIDE,
    TRAVEL_EITHER_SIDE_CLOSE,
    TRAVEL_MOVED_ONTO_ANOTHER,
    TRAVEL_CHAIN,
    TRAVEL_DAY_BEFORE_GROUP,
    TRAVEL_FOUR,
    TRAVEL_SHARED_MODE,
    TRAVEL_EXCLUDED,
    TRAVEL_MIDNIGHT,
    TRAVEL_FROM_PREVIOUS_DAY,
    TRAVEL_NARROW,
    TRAVEL_IN_WEDGE_OVER_EVENTS,
)

# ---------------------------------------------------------------------------
# The label fixtures. Widths are the browser render's dial widths (380 px
# when None, 340 px a phone, 280 px narrow); the offline harness draws every
# card at 380 px.
# ---------------------------------------------------------------------------

# Two everyday views: one calendar (home), and home and work together.
EVERYDAY_HOME_EVENTS = (
    rt.Calendar(
        "calendar.fixture_home",
        (
            ev("Bakery", at(8), at(13)),
            ev("Milk", at(13), at(14)),
            ev("Park hike with Flora", at(14), at(17)),
        ),
    ),
)
EVERYDAY_WORK_EVENTS = (
    rt.Calendar(
        "calendar.fixture_work",
        (
            ev("Painting", at(9), at(10)),
            ev("Walk dog", at(15), at(15, 30)),
        ),
    ),
)
# What each everyday card is built to make its labels do, by view and dial
# width: the regime of the best text (``labels``) and, for a shown label,
# its orientation (``orientations``), the best text taking as many lines as
# it needs. A wedge whose two orientations come within a character of each
# other in the 12 px Roboto label ("Bakery" in the home-and-work view at
# 380 px) is left unpinned: the browser render judges whichever it measures.
# "Park hike with Flora" fits whole both ways on lines side by side (radial)
# and on concentric lines (arc) on one ring at 380 and 340 px, so it is
# radial on the tie there. On the home-and-work view's outer, 37 px ring at
# 380 px it fits whole radially only as one short word per line, the
# outermost line just holding "Flora" inside the rim, so it is left unpinned
# there too. On the home view's 26 px ring at 280 px and the home-and-work
# view's outer ring at 340 px, Home Assistant's Roboto gives its radial
# lines side by side room that overlaps the arc's (radial 0-7 against arc
# 6-8, and 7-12 against 9-13), so the render cannot tell which orientation
# shows more: it is left unpinned at both, and the render still checks its
# text against the orientation it shows.
_EVERYDAY_LABELS: dict[tuple[str, int], tuple[tuple[str, str, str], ...]] = {
    ("home", 380): (
        ("Bakery", "whole", "radial"),
        ("Milk", "whole", "radial"),
        ("Park hike with Flora", "whole", "radial"),
    ),
    ("home", 340): (
        ("Bakery", "whole", "radial"),
        ("Milk", "whole", "radial"),
        ("Park hike with Flora", "whole", "radial"),
    ),
    # A 26 px ring: no radial line holds "Bak…", the arc holds "Bakery".
    ("home", 280): (
        ("Bakery", "whole", "arc"),
        ("Milk", "hidden", ""),
    ),
    # In the home-and-work view Painting overlaps Bakery and Walk dog
    # overlaps Park hike, so the dial has two rings.
    ("home_and_work", 380): (
        ("Milk", "whole", "radial"),
        ("Painting", "hidden", ""),
        ("Walk dog", "hidden", ""),
    ),
    ("home_and_work", 340): (
        ("Bakery", "whole", "arc"),
        ("Milk", "whole", "radial"),
        ("Painting", "hidden", ""),
        ("Walk dog", "hidden", ""),
    ),
    # Two 12 px rings: thinner than the 15 px line box.
    ("home_and_work", 280): tuple(
        (summary, "hidden", "")
        for summary in (
            "Bakery",
            "Milk",
            "Park hike with Flora",
            "Painting",
            "Walk dog",
        )
    ),
}


def _everyday(view: str, width: int | None) -> Fixture:
    both = view == "home_and_work"
    calendars = EVERYDAY_HOME_EVENTS + (EVERYDAY_WORK_EVENTS if both else ())
    rows = _EVERYDAY_LABELS[(view, width or 380)]
    return Fixture(
        f"radial_everyday_{view}_{width or 380}",
        calendars,
        at(7),
        about=f"the everyday wedges, {view} view, {width or 380} px",
        width=width,
        labels=tuple((summary, regime) for summary, regime, _ in rows),
        orientations=tuple(
            (summary, orientation)
            for summary, _, orientation in rows
            if orientation
        ),
    )


RADIAL_EVERYDAY = tuple(
    _everyday(view, width)
    for view in ("home", "home_and_work")
    for width in (None, 340, 280)
)

# Wedges centered at 90, 180 and 270 degrees, and just either side of 180.
RADIAL_QUARTERS = Fixture(
    "radial_quarters",
    one(
        "calendar.fixture_rings",
        ev("Fixture Dawn", at(5), at(7)),
        ev("Fixture Noon", at(11), at(13)),
        ev("Fixture Dusk", at(17), at(19)),
    ),
    at(4),
    about="wedges centered at 90, 180 and 270 degrees",
    labels=(
        ("Fixture Dawn", "whole"),
        ("Fixture Noon", "whole"),
        ("Fixture Dusk", "whole"),
    ),
    orientations=(
        ("Fixture Dawn", "radial"),
        ("Fixture Noon", "radial"),
        ("Fixture Dusk", "radial"),
    ),
)
RADIAL_BEFORE_NOON = Fixture(
    "radial_before_noon",
    one("calendar.fixture_rings", ev("Fixture Am", at(10, 58), at(12, 58))),
    at(4),
    about="a wedge centered just before 180 degrees",
    labels=(("Fixture Am", "whole"),),
    orientations=(("Fixture Am", "radial"),),
)
RADIAL_AFTER_NOON = Fixture(
    "radial_after_noon",
    one("calendar.fixture_rings", ev("Fixture Pm", at(11, 2), at(13, 2))),
    at(4),
    about="a wedge centered just after 180 degrees",
    labels=(("Fixture Pm", "whole"),),
    orientations=(("Fixture Pm", "radial"),),
)
# Events 00:00-00:30 and 23:30-24:00 (the second continues past midnight), and
# longer ones at the same seam.
RADIAL_MIDNIGHT_SHORT = Fixture(
    "radial_midnight_short",
    one(
        "calendar.fixture_rings",
        ev("Fixture First Half", at(0), at(0, 30)),
        ev("Fixture Last Half", at(23, 30), at(0, day=1)),
    ),
    at(12),
    about="events 00:00-00:30 and 23:30-24:00",
    labels=(
        ("Fixture First Half", "hidden"),
        ("Fixture Last Half", "hidden"),
    ),
)
RADIAL_MIDNIGHT_LONG = Fixture(
    "radial_midnight_long",
    one(
        "calendar.fixture_rings",
        ev("Fixture Early", at(0), at(2)),
        ev("Fixture Late", at(22), at(0, day=1)),
    ),
    at(12),
    about="two-hour events either side of 00:00",
    labels=(("Fixture Early", "whole"), ("Fixture Late", "whole")),
    orientations=(("Fixture Early", "radial"), ("Fixture Late", "radial")),
)
# Summaries of 2 and 3 characters, and "Yoga", each in the outer ring of a
# 2-ring dial 345 px wide: about 27.7 px along the radius, room for the
# whole text (Yoga 26.9 px at 12 px Roboto) but not for "Yog…" (28.4 px).
RADIAL_SHORT_SUMMARIES = Fixture(
    "radial_short_summaries",
    one(
        "calendar.fixture_rings",
        ev("Fixture Base A", at(0, 30), at(5, 30)),
        ev("Fixture Base B", at(1), at(5)),
        ev("Ab", at(7), at(9)),
        ev("Gym", at(11), at(13)),
        ev("Yoga", at(15), at(17)),
    ),
    at(6),
    about="2- and 3-character summaries and Yoga where only the whole fits",
    width=345,
    labels=(
        ("Ab", "whole"),
        ("Gym", "whole"),
        ("Yoga", "whole"),
        ("Fixture Base A", "whole"),
        ("Fixture Base B", "truncated"),
    ),
    # Whole both ways: radial on the tie. The two long base wedges show far
    # more along the arc.
    orientations=(
        ("Ab", "radial"),
        ("Gym", "radial"),
        ("Yoga", "radial"),
        ("Fixture Base A", "arc"),
        ("Fixture Base B", "arc"),
    ),
)


# A 4-ring day. At 380 px each ring is 17.5 px thick, room for "Ab" along
# the radius but for none of the others, and the arc holds every short
# summary whole and the long one in part ("Ab" fits whole both ways:
# radial). At 340 and 280 px the rings (12.5 and 5 px) are thinner than the
# 15 px line box, so no label shows.
_FOUR_RING_SUMMARIES = (
    "Run",
    "Swim",
    "Gym",
    "Fixture Long Meeting",
    "Ab",
    "Yoga",
)
_FOUR_RING_LABELS = (
    ("Run", "whole"),
    ("Swim", "whole"),
    ("Gym", "whole"),
    ("Fixture Long Meeting", "truncated"),
    ("Ab", "whole"),
    ("Yoga", "whole"),
)
_FOUR_RING_ORIENTATIONS = (
    ("Run", "arc"),
    ("Swim", "arc"),
    ("Gym", "arc"),
    ("Fixture Long Meeting", "arc"),
    ("Ab", "radial"),
    ("Yoga", "arc"),
)
_FOUR_RING_HIDDEN = tuple((s, "hidden") for s in _FOUR_RING_SUMMARIES)


def _four_rings(width: int | None) -> Fixture:
    return Fixture(
        f"radial_four_rings_{width or 380}",
        one(
            "calendar.fixture_rings",
            ev("Run", at(6), at(18)),
            ev("Swim", at(7), at(17)),
            ev("Gym", at(8), at(16)),
            ev("Fixture Long Meeting", at(9), at(15)),
            ev("Ab", at(19), at(21)),
            ev("Yoga", at(21), at(23)),
        ),
        at(5),
        about=f"a 4-ring day at {width or 380} px",
        width=width,
        labels=_FOUR_RING_LABELS if width is None else _FOUR_RING_HIDDEN,
        orientations=_FOUR_RING_ORIENTATIONS if width is None else (),
    )


RADIAL_FOUR_RINGS = tuple(_four_rings(w) for w in (None, 340, 280))

# A split-band wedge beside zero-duration bars, and a wedge whose edges are
# cut along bars.
RADIAL_BESIDE_BARS = Fixture(
    "radial_beside_bars",
    one(
        "calendar.fixture_rings",
        ev("Fixture Bar A", at(9)),
        ev("Cut", at(9), at(9, 40)),
        ev("Fixture Bar B", at(9, 40)),
        ev("Fixture Bar C", at(13)),
        ev("Fixture Split", at(13), at(13, 1)),
        ev("Fixture Bar D", at(13, 1)),
    ),
    at(8),
    about="a split-band wedge beside zero-duration bars",
    labels=(("Fixture Split", "hidden"), ("Cut", "hidden")),
)

RADIAL_FIXTURES = (
    *RADIAL_EVERYDAY,
    RADIAL_QUARTERS,
    RADIAL_BEFORE_NOON,
    RADIAL_AFTER_NOON,
    RADIAL_MIDNIGHT_SHORT,
    RADIAL_MIDNIGHT_LONG,
    RADIAL_SHORT_SUMMARIES,
    *RADIAL_FOUR_RINGS,
    RADIAL_BESIDE_BARS,
)


# ---------------------------------------------------------------------------
# The arc label fixtures (every label one line). The everyday wedges, the
# 1-ring and 4-ring days at 380, 340 and 280 px and the split-band wedge
# beside bars above also name the orientation of their labels (``labels``
# and ``orientations``). The cards below add a tie, a blank title, umlauts
# and an emoji, arc labels at 89, 90, 180, 269 and 270 degrees and either
# side of 00:00 (no wedge straddles 00:00 on a one-day dial, so no label's
# angle is 0 itself), one crossing 90 degrees over about 90 degrees of arc,
# a long title on a 13-hour wedge (an arc line spans at most 180 degrees),
# and wedges beside a "+N" mark and a continuation arrow. Arc cards use two
# or four rings, where a radial line has little room; tuned to the 12 px
# Roboto label with margins of several characters either way.
# ---------------------------------------------------------------------------

# A title whose whole text fits both ways: radial on the tie.
ARC_TIE = Fixture(
    "arc_tie",
    one("calendar.fixture_arcs", ev("Fixture Tie", at(10), at(15))),
    at(4),
    about="a title that fits whole both ways",
    labels=(("Fixture Tie", "whole"),),
    orientations=(("Fixture Tie", "radial"),),
)

# A blank summary: its title is empty. (Empty rather than spaces: the
# offline harness reads text with whitespace collapsed, so a tooltip of
# spaces would read as "" there.)
ARC_BLANK_TITLE = Fixture(
    "arc_blank_title",
    one(
        "calendar.fixture_arcs",
        ev("", at(10), at(15)),
        ev("Fixture Beside Blank", at(16), at(18)),
    ),
    at(4),
    about="a blank title",
    labels=(("", "hidden"), ("Fixture Beside Blank", "whole")),
    orientations=(("Fixture Beside Blank", "radial"),),
    lines=(("Fixture Beside Blank", "wrapped"),),
)

# Umlauts and an emoji with a skin-tone modifier (one grapheme, four UTF-16
# units), cut after the emoji. The 30-minute base puts the title in the
# outer of two rings and hides its own label on any font: in the inner ring
# (50-87 px) no 15 px radial line box fits across 7.5 degrees, and its arc
# is under 10 px, shorter than any 3 characters plus "…".
THUMBS_UP = chr(0x1F44D) + chr(0x1F3FD)
UMLAUT_TITLE = f"Grüße {THUMBS_UP} Übung mit Jürgen und Bärbel am Försterhaus"
ARC_UMLAUT_EMOJI = Fixture(
    "arc_umlaut_emoji",
    one(
        "calendar.fixture_arcs",
        ev(UMLAUT_TITLE, at(8), at(13)),
        ev("Fixture Umlaut Base", at(9), at(9, 30)),
    ),
    at(4),
    about="a title with umlauts and an emoji",
    labels=((UMLAUT_TITLE, "truncated"), ("Fixture Umlaut Base", "hidden")),
    orientations=((UMLAUT_TITLE, "arc"),),
)

# Arc labels centered at 89 and 90 degrees (overlapping, so in two rings)
# and at 269 and 270.
_QUARTER_SUMMARIES = (
    "Fixture Arc Eighty-Nine Degrees",
    "Fixture Arc Ninety Degrees",
    "Fixture Arc Two Sixty-Nine Degrees",
    "Fixture Arc Two Seventy Degrees",
)
ARC_QUARTERS = Fixture(
    "arc_quarters",
    one(
        "calendar.fixture_arcs",
        ev("Fixture Arc Eighty-Nine Degrees", at(4, 26), at(7, 26)),
        ev("Fixture Arc Ninety Degrees", at(4, 30), at(7, 30)),
        ev("Fixture Arc Two Sixty-Nine Degrees", at(16, 26), at(19, 26)),
        ev("Fixture Arc Two Seventy Degrees", at(16, 30), at(19, 30)),
    ),
    at(3),
    about="arc labels at 89, 90, 269 and 270 degrees",
    labels=tuple((s, "truncated") for s in _QUARTER_SUMMARIES),
    orientations=tuple((s, "arc") for s in _QUARTER_SUMMARIES),
)

# An arc label at 180 degrees beside a long title on a 13-hour wedge, and
# arc labels either side of 00:00 (the later one continues past midnight).
# The 13-hour title fits whole on two concentric lines of at most 180
# degrees each; the title after midnight is long enough that two lines
# leave text over.
AFTER_MIDNIGHT_TITLE = (
    "Fixture Arc After Midnight With A Title Longer Than Two Lines Hold"
)
THIRTEEN_HOUR_TITLE = (
    "Fixture Thirteen Hours With A Title Far Too Long For Half The Dial "
    "To Hold Even On Its Outer Ring"
)
_HALF_AND_SEAM_SUMMARIES = (
    AFTER_MIDNIGHT_TITLE,
    THIRTEEN_HOUR_TITLE,
    "Fixture Arc One Eighty Degrees",
    "Fixture Arc Before Midnight",
)
ARC_HALF_AND_SEAM = Fixture(
    "arc_half_and_seam",
    one(
        "calendar.fixture_arcs",
        ev(AFTER_MIDNIGHT_TITLE, at(0), at(3)),
        ev(THIRTEEN_HOUR_TITLE, at(6), at(19)),
        ev("Fixture Arc One Eighty Degrees", at(10, 30), at(13, 30)),
        ev("Fixture Arc Before Midnight", at(21), at(0, 30, day=1)),
    ),
    at(5),
    about="an arc label at 180 degrees, either side of 00:00, and a long "
    "title on a 13-hour event",
    labels=tuple(
        (s, "whole" if s == THIRTEEN_HOUR_TITLE else "truncated")
        for s in _HALF_AND_SEAM_SUMMARIES
    ),
    orientations=tuple((s, "arc") for s in _HALF_AND_SEAM_SUMMARIES),
)

# An arc label centered at 75 degrees that runs across 90 degrees, over
# about 90 degrees of arc. The 30-minute filler puts it in the outer of two
# rings and, like the umlaut card's base, has no room for a label either way.
# The title is longer than two concentric lines hold.
ACROSS_NINETY_TITLE = (
    "Fixture Across Ninety With A Title Longer Than Its Wedge Holds On Two "
    "Lines Of Arc"
)
ARC_ACROSS_NINETY = Fixture(
    "arc_across_ninety",
    one(
        "calendar.fixture_arcs",
        ev(ACROSS_NINETY_TITLE, at(2), at(8)),
        ev("Fixture Filler", at(3), at(3, 30)),
    ),
    at(1),
    about="an arc label running across 90 degrees",
    labels=((ACROSS_NINETY_TITLE, "truncated"), ("Fixture Filler", "hidden")),
    orientations=((ACROSS_NINETY_TITLE, "arc"),),
)

# Four rings and a fifth event, so a "+N" mark sits in the innermost ring
# beside a wedge there, and a wedge continuing past midnight with its
# continuation arrow.
ARC_BESIDE_MARKS = Fixture(
    "arc_beside_marks",
    one(
        "calendar.fixture_arcs",
        *walls("Fixture Wall", at(9), 14),
        ev("Fixture Over", at(10), at(12)),
        ev("Fixture Overnight With A Long Title", at(19), at(2, day=1)),
    ),
    at(8),
    about="wedges beside a +N mark and a continuation arrow",
    labels=(
        ("Fixture Wall 1", "whole"),
        ("Fixture Wall 2", "whole"),
        ("Fixture Wall 3", "whole"),
        ("Fixture Wall 4", "truncated"),
        ("Fixture Overnight With A Long Title", "truncated"),
    ),
    orientations=(
        ("Fixture Wall 1", "arc"),
        ("Fixture Wall 2", "arc"),
        ("Fixture Wall 3", "arc"),
        ("Fixture Wall 4", "arc"),
        ("Fixture Overnight With A Long Title", "arc"),
    ),
)

ARC_FIXTURES = (
    ARC_TIE,
    ARC_BLANK_TITLE,
    ARC_UMLAUT_EMOJI,
    ARC_QUARTERS,
    ARC_HALF_AND_SEAM,
    ARC_ACROSS_NINETY,
    ARC_BESIDE_MARKS,
)


# ---------------------------------------------------------------------------
# Labels of more than one line: "Park hike with Flora" over 3 hours
# on a 1-ring day, a 2-hour wedge with a long title, a word longer than
# any line, a title with doubled spaces, text left over after the last
# line, wrapped labels on both halves of the dial in both orientations, on
# 1- and 2-ring days at 380 px; and a wedge whose two orientations truncate
# its title to the same shown count (a tie, so radial). Per summary,
# ``orientations`` names the orientation, unless the two are close. On a
# ring this thick, three or four radial lines and four or five arc lines
# hold about as much of a long title, so the browser render judges whichever
# it measures.
# ---------------------------------------------------------------------------

PARK_HIKE = "Park hike with Flora"
SWIMMING = "Fixture Swimming Lesson"
LONG_WORD_TITLE = "Kindergeburtstagsfeier mit Torte"
DOUBLED_SPACES = "  Fixture  Doubled   Spaces "
LEFTOVER_TITLE = (
    "Fixture Leftover Words On A Long Evening That No Wedge Could Ever "
    "Hold In Full"
)
WRAP_ONE_RING = Fixture(
    "wrap_one_ring",
    one(
        "calendar.fixture_wraps",
        ev(SWIMMING, at(2), at(5)),
        ev(LONG_WORD_TITLE, at(9), at(11)),
        ev(PARK_HIKE, at(14), at(17)),
        ev(DOUBLED_SPACES, at(17), at(20)),
        ev(LEFTOVER_TITLE, at(20), at(23)),
    ),
    at(1),
    about="Park hike with Flora over 3 hours on a 1-ring day, a word longer "
    "than any line, doubled spaces, leftover text, wrapped radial labels "
    "on both halves",
    labels=(
        (SWIMMING, "whole"),
        (LONG_WORD_TITLE, "truncated"),
        (PARK_HIKE, "whole"),
        (DOUBLED_SPACES, "whole"),
    ),
    orientations=(
        (SWIMMING, "radial"),
        (LONG_WORD_TITLE, "radial"),
        (PARK_HIKE, "radial"),
        (DOUBLED_SPACES, "radial"),
    ),
    lines=(
        (SWIMMING, "wrapped"),
        (LONG_WORD_TITLE, "one"),
        (PARK_HIKE, "wrapped"),
        (DOUBLED_SPACES, "wrapped"),
    ),
)

# A 2-ring day: two 2-hour wedges with long titles in the outer, 37 px
# ring, one on each half of the dial, each beside a 30-minute event that
# puts it there (and, like the umlaut card's base, has no room for a label
# either way). One radial line holds about 4 characters there, two
# concentric arc lines about 14: text is left over after the last line.
WRAP_UPPER = "Fixture Wrapped Arc In The Upper Half Of The Dial"
WRAP_LOWER = "Fixture Wrapped Arc In The Lower Half Of The Dial"
WRAP_TWO_RINGS = Fixture(
    "wrap_two_rings",
    one(
        "calendar.fixture_wraps",
        ev(WRAP_UPPER, at(2), at(4)),
        ev("Fixture Base Upper", at(2, 30), at(3)),
        ev(WRAP_LOWER, at(14), at(16)),
        ev("Fixture Base Lower", at(14, 30), at(15)),
    ),
    at(1),
    about="2-hour wedges with long titles on a 2-ring day, wrapped arc "
    "labels on both halves",
    labels=(
        (WRAP_UPPER, "truncated"),
        (WRAP_LOWER, "truncated"),
        ("Fixture Base Upper", "hidden"),
        ("Fixture Base Lower", "hidden"),
    ),
    orientations=((WRAP_UPPER, "arc"), (WRAP_LOWER, "arc")),
    lines=((WRAP_UPPER, "wrapped"), (WRAP_LOWER, "wrapped")),
)

# A 3-ring day (24 px rings): in the innermost ring an 84-minute wedge whose
# arc and radius both hold "iii…" but not "iiiW…" (the "W" is about 11 px
# wide), so both orientations show 3 graphemes: a tie, below the whole title,
# which is radial. The first word is wider than any line, so neither
# orientation can wrap.
TIE_TITLE = "iiiWWWWWW Tie"
WRAP_TIE_TRUNCATED = Fixture(
    "wrap_tie_truncated",
    one(
        "calendar.fixture_wraps",
        ev("Fixture Tie Ring A", at(6), at(18)),
        ev("Fixture Tie Ring B", at(7), at(17)),
        ev(TIE_TITLE, at(10), at(11, 24)),
    ),
    at(5),
    about="both orientations truncate to the same shown count",
    labels=((TIE_TITLE, "truncated"),),
    orientations=((TIE_TITLE, "radial"),),
    lines=((TIE_TITLE, "one"),),
)

# A 1-ring day (rings 50-126 px, middle 88): a 4-hour wedge on the upper half,
# 01:00-05:00, whose title's first word, "Schwimmunterricht" (about 106 px in
# Roboto, 112 px by the offline estimate), is too long for the outer of two arc
# lines a line box apart (radius 95.5, about 97 px of arc) but fits on the
# outer of two lines spread toward the ring's edges (radius 110 or more, about
# 112 px and up), while "Halle" still fits on the inner one. The lines need
# only not overlap and center on the middle radius, so the arc's best text is
# the whole title on two lines; along the radius no line holds the first word
# (one line holds about "Schwimmu…"). Expected: arc, whole, wrapped.
SPREAD_TITLE = "Schwimmunterricht Halle"
WRAP_SPREAD_ARC = Fixture(
    "wrap_spread_arc",
    one(
        "calendar.fixture_wraps",
        ev(SPREAD_TITLE, at(1), at(5)),
    ),
    at(6),
    about="a 2-word title with a long first word on a 4-hour wedge on the "
    "upper half of a 1-ring day: arc lines spread apart",
    labels=((SPREAD_TITLE, "whole"),),
    orientations=((SPREAD_TITLE, "arc"),),
    lines=((SPREAD_TITLE, "wrapped"),),
)

# The same 1-ring day and 4-hour wedge (01:00-05:00, upper half), a title that
# breaks into three arc lines whose middle word, "Weihnachtsstück" (93 px in
# Roboto, 99 px by the offline estimate), is the longest. Evenly spaced lines
# put the middle one on the ring's middle radius (88), about 90 px of arc in
# Roboto, at any spread. A line between the outermost and innermost is free,
# though: packed a line box inside the outermost (radius 91.5 or more), it
# holds the word, with "Theaterprobe" (72 px) on the outermost and "Aula" (25
# px) on the innermost. Even spacing shows "Theaterprobe" / "Weihnachtss…".
# Expected: arc, whole, wrapped on three lines.
PACKED_TITLE = "Theaterprobe Weihnachtsstück Aula"
WRAP_PACKED_ARC = Fixture(
    "wrap_packed_arc",
    one(
        "calendar.fixture_wraps",
        ev(PACKED_TITLE, at(1), at(5)),
    ),
    at(6),
    about="a 3-word title with the longest word in the middle on a 4-hour "
    "wedge on the upper half of a 1-ring day: the middle arc line off the "
    "middle radius",
    labels=((PACKED_TITLE, "whole"),),
    orientations=((PACKED_TITLE, "arc"),),
    lines=((PACKED_TITLE, "wrapped"),),
)

# Offline only (not in WRAP_FIXTURES, so not rendered in a browser: it is built
# on the offline estimate of 6.6 px a character, and the window it needs is a
# few degrees wide). A 1-ring day, a 2-hour-40 wedge on the upper half,
# 21:20-24:00, of an event that continues past the day, so a continuation arrow
# sits at the wedge's end about the ring's middle radius. The title breaks into
# four arc lines; the third, "Badesee" (7 characters), fits on no circle that
# crosses the arrow's reach (the lines packed a line box inside the outermost
# put it on radius 87.5, cut short by the arrow), but fits on radius 73.5,
# clear of it, with "Nachtangeln", "Fischerhof" and "Nord" on circles 117.5,
# 102.5 and 58.5.
ARROW_TITLE = "Nachtangeln Fischerhof Badesee Nord"
WRAP_ARC_BESIDE_ARROW = Fixture(
    "wrap_arc_beside_arrow",
    one(
        "calendar.fixture_wraps",
        ev(ARROW_TITLE, at(21, 20), at(1, day=1)),
    ),
    at(12),
    about="a 4-word title on a wedge ending at a continuation arrow: an arc "
    "line between the outermost and innermost moved clear of the arrow",
    labels=((ARROW_TITLE, "whole"),),
    orientations=((ARROW_TITLE, "arc"),),
    lines=((ARROW_TITLE, "wrapped"),),
)

WRAP_FIXTURES = (
    WRAP_ONE_RING,
    WRAP_TWO_RINGS,
    WRAP_TIE_TRUNCATED,
    WRAP_SPREAD_ARC,
    WRAP_PACKED_ARC,
)


# ---------------------------------------------------------------------------
# The gutter fixtures: 380 and 280 px
# dials, a sun icon at 00:00 and one at 23:59, travel icons merged and
# moved beside each, and `show_sun: false`. The browser render runs its
# gutter checks on every fixture; these put icons at the top of the
# dial, right over the "0" numeral and its tick, with a ring-0 wedge under
# every other numeral. The two seam sun icons are on separate cards, since
# icons 15 seconds apart overlap and only one of them can take the
# pointer. Neither card has a usable twilight (its far-off dawn or dusk is
# out of order), so its rim switches at sunrise and sunset.
# ---------------------------------------------------------------------------

GUTTER_SUNRISE = at(0)
GUTTER_SUNSET = at(23, 59)
_GUTTER_EVENTS = one(
    "calendar.fixture_gutter",
    ev("Fixture Long Day", at(0, 40), at(23, 20)),
    ev("Fixture Morning Block", at(6, 10), at(8, 50)),
    ev("Fixture Evening Pin", at(20, 35)),
)
# Four minutes apart, both just after the 00:00 sunrise icon: they merge at
# 00:03 and the merged icon moves later, clear of the sun icon.
_AFTER_MIDNIGHT_TRIPS = (
    trip("gs1", at(0, 3), mode="walk", duration="12 min",
         name="Gwen"),
    trip("gs2", at(0, 7), mode="walk", duration="13 min",
         name="Hal"),
)  # fmt: skip
# Four minutes apart, both just before the 23:59 sunset icon: they merge at
# 23:42 (4.25 degrees from the sun icon, inside a 14 px icon's reach near the
# edge) and the merged icon moves earlier, clear of it. Both windows end before
# midnight, each 3 degrees or more, wide enough for the browser render to read
# its transit colour on a 280 px dial.
_BEFORE_MIDNIGHT_TRIPS = (
    trip("gt1", at(23, 42), start=at(23, 55), mode="drive",
         duration="14 min", name="Ines"),
    trip("gt2", at(23, 46), start=at(23, 58), mode="drive",
         duration="15 min", name="Jon"),
)  # fmt: skip
# As at noon on the dial day: a rising already passed names tomorrow's.
# Sunrise at 00:00 (tomorrow's 00:00 is 23:00 UTC today), sunset as in
# Berlin; and sunrise as in Berlin, sunset at 23:59.
_SUNRISE_SEAM_SKY = sun_state(
    "2031-02-12T23:00:00+00:00", SUNSET_UTC, "above_horizon"
)
_SUNSET_SEAM_SKY = sun_state(
    NEXT_SUNRISE_UTC, "2031-02-12T22:59:00+00:00", "above_horizon"
)


def _gutter_fixture(
    id_: str,
    about: str,
    sky: rt.State,
    sensors: Sequence[rt.State],
    sun: tuple[str, str] | None,
    rim: Rim,
    *,
    width: int | None = None,
    show_sun: bool = True,
) -> Fixture:
    config: dict[str, object] = {"transit_entities": trips.entries(sensors)}
    if not show_sun:
        config["show_sun"] = False
    return Fixture(
        id_,
        _GUTTER_EVENTS,
        at(12),
        about,
        states=(sky, *sensors),
        config_json=json.dumps(config),
        sun=sun,
        rim=rim,
        width=width,
    )


def _seam_fixtures(
    id_: str,
    at_seam: str,
    sky: rt.State,
    sensors: Sequence[rt.State],
    sun: tuple[str, str],
) -> tuple[Fixture, Fixture]:
    def make(suffix: str, px: int, width: int | None) -> Fixture:
        return _gutter_fixture(
            f"{id_}{suffix}",
            f"a sun icon at {at_seam}, travel icons merged and moved "
            f"beside it, on a {px} px dial",
            sky,
            sensors,
            sun,
            Rim("switch", *sun),
            width=width,
        )

    return make("", 380, None), make("_narrow", 280, 280)


GUTTER_SUNRISE_SEAM, GUTTER_SUNRISE_SEAM_NARROW = _seam_fixtures(
    "gutter_sunrise_seam",
    "00:00",
    _SUNRISE_SEAM_SKY,
    _AFTER_MIDNIGHT_TRIPS,
    (GUTTER_SUNRISE, SUNSET),
)
GUTTER_SUNSET_SEAM, GUTTER_SUNSET_SEAM_NARROW = _seam_fixtures(
    "gutter_sunset_seam",
    "23:59",
    _SUNSET_SEAM_SKY,
    _BEFORE_MIDNIGHT_TRIPS,
    (SUNRISE, GUTTER_SUNSET),
)
GUTTER_SHOW_SUN_FALSE = _gutter_fixture(
    "gutter_show_sun_false",
    "`show_sun: false` on a 380 px dial (ticks stay in the sky band)",
    _SUNRISE_SEAM_SKY,
    _AFTER_MIDNIGHT_TRIPS,
    None,
    Rim("none"),
    show_sun=False,
)
GUTTER_SHOW_SUN_FALSE_NARROW = _gutter_fixture(
    "gutter_show_sun_false_narrow",
    "`show_sun: false` on a 280 px dial (ticks stay in the sky band)",
    _SUNRISE_SEAM_SKY,
    _AFTER_MIDNIGHT_TRIPS,
    None,
    Rim("none"),
    width=280,
    show_sun=False,
)
GUTTER_FIXTURES = (
    GUTTER_SUNRISE_SEAM,
    GUTTER_SUNRISE_SEAM_NARROW,
    GUTTER_SUNSET_SEAM,
    GUTTER_SUNSET_SEAM_NARROW,
    GUTTER_SHOW_SUN_FALSE,
    GUTTER_SHOW_SUN_FALSE_NARROW,
)

# ---------------------------------------------------------------------------
# The alarm fixtures. Each card shows the travel fixtures' events
# and a coloured rim with both sun icons (unless it sets `show_sun:
# false`), and names a synthetic alarm time and switch. Angles below are
# for a 14 px alarm icon beside the 14 px sun icon on a 380 px dial: their
# boxes overlap within about 4.6 degrees (18.5 minutes) of each other.
# ---------------------------------------------------------------------------

ALARM_TIME_ENTITY = "input_datetime.fixture_alarm"
ALARM_SWITCH_ENTITY = "input_boolean.fixture_alarm"
ALARM_CONFIG: dict[str, object] = {
    "alarm_time_entity": ALARM_TIME_ENTITY,
    "alarm_switch_entity": ALARM_SWITCH_ENTITY,
}
_TIME_ONLY = re.compile(r"^(\d{2}):(\d{2}):(\d{2})$")
_DATE_TIME = re.compile(r"^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})$")
_DATE_ONLY = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def _clock_fields(h: str, m: str, s: str) -> dict[str, int] | None:
    hour, minute, second = int(h), int(m), int(s)
    if hour > 23 or minute > 59 or second > 59:
        return None
    return {"hour": hour, "minute": minute, "second": second}


def alarm_time_state(
    value: str, entity_id: str = ALARM_TIME_ENTITY
) -> rt.State:
    """An ``input_datetime`` as Home Assistant shows it holding *value*: a
    time (``HH:MM:SS``, ``has_date`` false), a date and a time
    (``YYYY-MM-DD HH:MM:SS``) or a date only, with the attributes Home
    Assistant gives each (``hour``/``minute``/``second``, ``year``/
    ``month``/``day``, ``timestamp``). Any other value (``unknown``,
    ``unavailable``, an hour past 23) carries no time attributes, so it
    reads as no valid time from the state and the attributes alike."""
    attributes: dict[str, object] = {"friendly_name": "Fixture Alarm Time"}
    if m := _TIME_ONLY.match(value):
        fields = _clock_fields(*m.groups())
        if fields is not None:
            attributes |= {"has_date": False, "has_time": True, **fields}
            attributes["timestamp"] = (
                fields["hour"] * 3600 + fields["minute"] * 60 + fields["second"]
            )
    elif m := _DATE_TIME.match(value):
        fields = _clock_fields(*m.groups()[3:])
        if fields is not None:
            year, month, day = (int(g) for g in m.groups()[:3])
            stamp = datetime(year, month, day, tzinfo=ZONE).replace(
                hour=fields["hour"],
                minute=fields["minute"],
                second=fields["second"],
            )
            attributes |= {
                "has_date": True,
                "has_time": True,
                "year": year,
                "month": month,
                "day": day,
                **fields,
                "timestamp": stamp.timestamp(),
            }
    elif m := _DATE_ONLY.match(value):
        year, month, day = (int(g) for g in m.groups())
        attributes |= {
            "has_date": True,
            "has_time": False,
            "year": year,
            "month": month,
            "day": day,
            "timestamp": datetime(year, month, day, tzinfo=ZONE).timestamp(),
        }
    if "has_date" in attributes:
        attributes["editable"] = True
    return rt.State(entity_id, value, json.dumps(attributes))


def alarm_switch_state(
    state: str, entity_id: str = ALARM_SWITCH_ENTITY
) -> rt.State:
    """The alarm's ``input_boolean`` in *state*."""
    return rt.State(
        entity_id,
        state,
        json.dumps({"editable": True, "friendly_name": "Fixture Alarm"}),
    )


_FAR_TRIP = (
    trip("al0", at(15, 40), mode="drive", duration="9 min",
         name="Odo"),
)  # fmt: skip


def _alarm_fixture(
    id_: str,
    about: str,
    time: str,
    alarm: Alarm,
    *,
    switch: str = "on",
    sensors: Sequence[rt.State] = (),
    sky: rt.State = _EARLY_SKY,
    sun: tuple[str, str] | None = (SUNRISE, SUNSET),
    rim: Rim = _RIM_GRADIENT,
    width: int | None = None,
    show_sun: bool = True,
) -> Fixture:
    # A card with no trip of its own gets one far from its alarm and sun
    # icons, a transit wedge for its rim and icons to keep clear of.
    sensors = tuple(sensors) or _FAR_TRIP
    config: dict[str, object] = {
        "transit_entities": trips.entries(sensors),
        **ALARM_CONFIG,
    }
    if not show_sun:
        config["show_sun"] = False
    return Fixture(
        id_,
        _TRAVEL_EVENTS,
        at(5),
        about,
        states=(
            sky,
            *sensors,
            alarm_time_state(time),
            alarm_switch_state(switch),
        ),
        config_json=json.dumps(config),
        sun=sun,
        rim=rim,
        width=width,
        alarm=alarm,
    )


def _shown(
    hour: int,
    minute: int,
    *,
    moves: bool = False,
    one_obstacle: bool | None = None,
) -> Alarm:
    return Alarm(
        True,
        at(hour, minute),
        f"{hour:02d}:{minute:02d}",
        moves=moves,
        one_obstacle=one_obstacle,
    )


ALARM_MORNING = _alarm_fixture(
    "alarm_morning",
    "alarm on at 06:15 on a 380 px dial",
    "06:15:00",
    _shown(6, 15),
)
ALARM_MORNING_NARROW = _alarm_fixture(
    "alarm_morning_narrow",
    "alarm on at 06:15 on a 280 px dial",
    "06:15:00",
    _shown(6, 15),
    width=280,
)
ALARM_MIDNIGHT = _alarm_fixture(
    "alarm_midnight",
    "alarm at 00:00",
    "00:00:00",
    _shown(0, 0),
)
ALARM_SHOW_SUN_FALSE = _alarm_fixture(
    "alarm_show_sun_false",
    "alarm on with `show_sun: false`",
    "06:15:00",
    _shown(6, 15),
    sun=None,
    rim=Rim("none"),
    show_sun=False,
)
ALARM_OFF = _alarm_fixture(
    "alarm_off",
    "alarm switched off",
    "06:15:00",
    Alarm(False),
    switch="off",
)
# 07:33 is 2 minutes after the 07:30:58 sunrise: the alarm icon would overlap
# the sun icon, so it moves later, off it. The 07:32 trip is anchored between
# them, nearer the obstacle's earlier end (the sun icon's far side): it crosses
# the sun icon to that end, where the Sun Icons rule alone would have moved it
# later, away from the sun icon.
_BETWEEN_TRIP = (
    trip("al1", at(7, 32), mode="walk", duration="6 min",
         name="Pim"),
)  # fmt: skip
ALARM_BESIDE_SUNRISE = _alarm_fixture(
    "alarm_beside_sunrise",
    "an alarm 2 minutes from sunrise with a travel icon anchored between "
    "them, nearer the far end",
    "07:33:00",
    _shown(7, 33, moves=True, one_obstacle=True),
    sensors=_BETWEEN_TRIP,
)
ALARM_BESIDE_SUNRISE_NARROW = _alarm_fixture(
    "alarm_beside_sunrise_narrow",
    "an alarm 2 minutes from sunrise with a travel icon anchored between "
    "them, on a 280 px dial",
    "07:33:00",
    _shown(7, 33, moves=True, one_obstacle=True),
    sensors=_BETWEEN_TRIP,
    width=280,
)
# A synthetic sunrise at exactly 07:30 and the alarm at 07:30:00: a tie, so the
# alarm icon moves later.
TIE_SUNRISE = at(7, 30)
ALARM_TIE_AT_SUNRISE = _alarm_fixture(
    "alarm_tie_at_sunrise",
    "an alarm exactly at sunrise (a tie)",
    "07:30:00",
    _shown(7, 30, moves=True),
    sky=sky_state(DAWN_UTC, "2031-02-12T06:30:00+00:00", SUNSET_UTC, DUSK_UTC),
    sun=(TIE_SUNRISE, SUNSET),
    rim=Rim("gradient", TIE_SUNRISE, SUNSET, DAWN, DUSK),
)
# 08:09 puts the alarm icon's box 14.7 px from the sunrise icon's (15.8 px for
# a 12 px alarm icon, 13.7 px for a 16 px one): less than a travel icon's 14 px
# plus 2, so the two are one obstacle. The 07:39 trip overlaps the sun icon
# from the gap's side and is nearer the obstacle's earlier end: it moves before
# the sun icon, where the Sun Icons rule alone would have left it in the gap
# (0.5 px from the sun icon, 0.2 px from the alarm icon).
_GAP_TRIP = (
    trip("al2", at(7, 39), mode="bicycle", duration="7 min",
         name="Quill"),
)  # fmt: skip
ALARM_SUN_GAP = _alarm_fixture(
    "alarm_sun_gap",
    "a sun-alarm gap of 15 px with a travel icon on the sun icon's side",
    "08:09:00",
    _shown(8, 9, one_obstacle=True),
    sensors=_GAP_TRIP,
)
# The same pair with a trip leaving at 07:50:15 in its gap: the travel
# icon's box is about 0.55 px from the sun icon's and 0.15 px from the
# alarm icon's, so it overlaps neither, but it lies between the obstacle's
# ends, nearer the later one (by about 0.4 px), so it moves past the alarm
# icon.
_MID_GAP_TRIP = (
    trip("al4", (DAY + timedelta(hours=7, minutes=50, seconds=15)).isoformat(),
         mode="drive", duration="8 min", name="Sable"),
)  # fmt: skip
ALARM_SUN_GAP_MIDDLE = _alarm_fixture(
    "alarm_sun_gap_middle",
    "a sun-alarm gap of 15 px with a travel icon in the gap, on neither icon",
    "08:09:00",
    _shown(8, 9, one_obstacle=True),
    sensors=_MID_GAP_TRIP,
)
# 08:13 puts the alarm icon's box 17.7 px from the sunrise icon's (19.0 px
# for a 12 px alarm icon, 16.7 px for a 16 px one): more than a travel
# icon's 14 px plus 2, so the two are separate obstacles, and the 07:52
# trip in the gap (its box 1.9 px from each) stays at its time.
_TWO_GAP_TRIP = (
    trip("al5", at(7, 52), mode="walk", duration="4 min",
         name="Tamsin"),
)  # fmt: skip
ALARM_TWO_OBSTACLES = _alarm_fixture(
    "alarm_two_obstacles",
    "a sun-alarm gap of 18 px (two obstacles) with a travel icon in the gap",
    "08:13:00",
    _shown(8, 13, one_obstacle=False),
    sensors=_TWO_GAP_TRIP,
)
# An icon's way up changes at 06:00 and 18:00, by its anchor. The sunrise a
# minute before the alarm moves the alarm icon past 06:00, and the sunset a
# minute before the trip leaves moves the travel icon past 18:00.
_TURN_SUN = (at(5, 58), at(17, 57))
ALARM_MOVED_OVER_THE_TURNS = _alarm_fixture(
    "alarm_moved_over_the_turns",
    "an alarm at 05:59 moved past 06:00 and a trip at 17:58 moved past "
    "18:00, each by a sun icon",
    "05:59:00",
    _shown(5, 59, moves=True),
    sensors=(
        trip("al6", at(17, 58), mode="bicycle", duration="29 min",
             name="Zita"),
    ),
    sky=sun_state(
        "2031-02-12T04:58:00+00:00",
        "2031-02-12T16:57:00+00:00",
        omit=("next_dawn", "next_dusk"),
    ),
    sun=_TURN_SUN,
    rim=Rim("switch", *_TURN_SUN),
)  # fmt: skip
ALARM_FIXTURES = (
    ALARM_MORNING,
    ALARM_MORNING_NARROW,
    ALARM_MIDNIGHT,
    ALARM_SHOW_SUN_FALSE,
    ALARM_OFF,
    ALARM_BESIDE_SUNRISE,
    ALARM_BESIDE_SUNRISE_NARROW,
    ALARM_TIE_AT_SUNRISE,
    ALARM_SUN_GAP,
    ALARM_SUN_GAP_MIDDLE,
    ALARM_TWO_OBSTACLES,
    ALARM_MOVED_OVER_THE_TURNS,
)

# ---------------------------------------------------------------------------
# The weather fixtures. Each card
# names the synthetic weather entity and holds one short event; the
# day-long ones start at 00:30, before any forecast hour of the day has
# ended. Neighbouring hours differ in both values, so every hour's arc has
# both edges to find, and the values span the temperature clamps (-10 and
# 30 °C, with -25 and 45 beyond them) and the chance clamps (0 and 100 %,
# with -20 and 130 beyond them).
# ---------------------------------------------------------------------------

DAY_TEMPERATURES = (
    -25, 30, -10, 35, -5, 20, 0, 25, 5, 12.5, 10, -15,
    45, 2, 15, 7, 18, -2, 22, 28, 9, -12, 33, 14,
)  # fmt: skip
DAY_CHANCES = (
    100, 10, 0, 60, 130, 30, -20, 80, 50, 20, 90, 40,
    70, 5, 100, 15, 55, 0, 35, 85, 25, 65, 45, 75,
)  # fmt: skip
# The next day's hours (the forecast runs 48 hours), each shifted.
NEXT_TEMPERATURES = DAY_TEMPERATURES[7:] + DAY_TEMPERATURES[:7]
NEXT_CHANCES = DAY_CHANCES[5:] + DAY_CHANCES[:5]
DAY_START_UTC = "2031-02-11T23:00:00+00:00"
_WEATHER_EVENTS = one(
    "calendar.fixture_weather",
    ev("Fixture Weather Call", at(12, 10), at(12, 50)),
)
_WEATHER_SKY = sky_state(DAWN_UTC, SUNRISE_UTC, SUNSET_UTC, DUSK_UTC)


def day_forecast(
    temperatures: Sequence[object] = DAY_TEMPERATURES + NEXT_TEMPERATURES,
    chances: Sequence[object] = DAY_CHANCES + NEXT_CHANCES,
    first: str = DAY_START_UTC,
) -> str:
    """The forecast JSON of the dial day's 48 hours from 00:00."""
    return json.dumps(hourly(first, temperatures, chances))


def fahrenheit(value: object) -> object:
    number = _numeric(value)
    return value if number is None else round(number * 9 / 5 + 32, 6)


def _weather_fixture(
    id_: str,
    about: str,
    weather: WeatherCard,
    *,
    now: str = at(0, 30),
    width: int | None = None,
    config: dict[str, object] | None = None,
    state: rt.State | None = None,
    sky: rt.State | None = _WEATHER_SKY,
    sun: tuple[str, str] | None = (SUNRISE, SUNSET),
    calendars: tuple[rt.Calendar, ...] = _WEATHER_EVENTS,
) -> Fixture:
    states = [state if state is not None else weather_state(unit=weather.unit)]
    if sky is not None:
        states.append(sky)
    return Fixture(
        id_,
        calendars,
        now,
        about,
        tuple(states),
        json.dumps({**WEATHER_CONFIG, **(config or {})}),
        sun=sun,
        width=width,
        weather=weather,
    )


def _dst_events(day: str, offset: str) -> tuple[rt.Calendar, ...]:
    return one(
        "calendar.fixture_weather",
        ev("Fixture Weather Call", f"{day}T12:10:00{offset}",
           f"{day}T12:50:00{offset}"),
    )  # fmt: skip


WEATHER_DAY = _weather_fixture(
    "weather_day",
    "a day of forecast hours across both clamps, on a 380 px dial",
    WeatherCard(day_forecast()),
)
WEATHER_DAY_NARROW = _weather_fixture(
    "weather_day_narrow",
    "a day of forecast hours across both clamps, on a 280 px dial",
    WeatherCard(day_forecast()),
    width=280,
)
# At 10:30: 08:00 and 09:00 have ended, 10:00 has not; the forecast covers
# 08:00 to 18:00; 13:00 has no temperature, 14:00 a null one, 15:00 a word,
# 16:00 no chance and 17:00 a word for one. The day before's last hour
# comes too.
ENDED_START = "2031-02-11T22:00:00+00:00"
WEATHER_ENDED_AND_MISSING = _weather_fixture(
    "weather_ended_and_missing",
    "ended hours, hours beyond the forecast, and missing or non-numeric values",
    WeatherCard(
        json.dumps(
            hourly(ENDED_START, [3], [50])
            + hourly(
                "2031-02-12T07:00:00+00:00",
                [5, 6, 7, 8, 9, OMIT, None, "warm", 13, 14],
                [40, 50, 60, 70, 80, 90, 40, 50, OMIT, "lots"],
            )
        )
    ),
    now=at(10, 30),
)
FALL_DAY_ISO = "2031-10-26"
# The fall-back day: 02:00 CEST (00:00Z) at -10 °C and 20 %, then 02:00 CET
# (01:00Z) at 30 °C and 90 %; the arc shows the later.
WEATHER_FALL_BACK = _weather_fixture(
    "weather_fall_back",
    "the fall-back day's repeated hour",
    WeatherCard(
        json.dumps(
            hourly(
                "2031-10-25T22:00:00+00:00",
                [
                    4,
                    6,
                    -10,
                    30,
                    8,
                    10,
                    12,
                    14,
                    16,
                    18,
                    20,
                    22,
                    24,
                    21,
                    19,
                    17,
                    15,
                    13,
                    11,
                    9,
                    7,
                    5,
                    3,
                    1,
                    -1,
                ],
                [
                    10,
                    30,
                    20,
                    90,
                    40,
                    60,
                    0,
                    100,
                    50,
                    70,
                    15,
                    85,
                    35,
                    65,
                    45,
                    75,
                    25,
                    95,
                    5,
                    55,
                    80,
                    20,
                    60,
                    40,
                    10,
                ],
            )
        )
    ),
    now=f"{FALL_DAY_ISO}T00:30:00+02:00",
    sky=None,
    sun=None,
    calendars=_dst_events(FALL_DAY_ISO, "+01:00"),
)
SPRING_DAY_ISO = "2031-03-30"
# The spring-forward day: no forecast hour starts at 02:00.
WEATHER_SPRING_FORWARD = _weather_fixture(
    "weather_spring_forward",
    "the spring-forward day's missing hour",
    WeatherCard(
        json.dumps(
            hourly(
                "2031-03-29T23:00:00+00:00",
                [
                    4,
                    6,
                    8,
                    10,
                    12,
                    14,
                    16,
                    18,
                    20,
                    22,
                    24,
                    26,
                    23,
                    21,
                    19,
                    17,
                    15,
                    13,
                    11,
                    9,
                    7,
                    5,
                    3,
                ],
                [
                    10,
                    30,
                    50,
                    70,
                    90,
                    20,
                    40,
                    60,
                    80,
                    100,
                    15,
                    35,
                    55,
                    75,
                    95,
                    5,
                    25,
                    45,
                    65,
                    85,
                    0,
                    60,
                    30,
                ],
            )
        )
    ),
    now=f"{SPRING_DAY_ISO}T00:30:00+01:00",
    sky=None,
    sun=None,
    calendars=_dst_events(SPRING_DAY_ISO, "+02:00"),
)
WEATHER_FAHRENHEIT = _weather_fixture(
    "weather_fahrenheit",
    "a day of forecast hours in °F",
    WeatherCard(
        day_forecast(
            [fahrenheit(t) for t in DAY_TEMPERATURES + NEXT_TEMPERATURES]
        ),
        unit="°F",
    ),
)
WEATHER_SHOW_SUN_FALSE = _weather_fixture(
    "weather_show_sun_false",
    "`show_sun: false` with a forecast (the day/night stripe dark)",
    WeatherCard(day_forecast()),
    config={"show_sun": False},
    sun=None,
)
WEATHER_NO_FORECAST = _weather_fixture(
    "weather_no_forecast",
    "a subscription that yields `forecast: null`",
    WeatherCard("null", mode="none"),
)
WEATHER_SUBSCRIBE_FAILS = _weather_fixture(
    "weather_subscribe_fails",
    "a subscription that fails",
    WeatherCard(day_forecast(), mode="none", fails=True),
)
WEATHER_UNAVAILABLE = _weather_fixture(
    "weather_unavailable",
    "an unavailable weather entity whose subscription still sends hours",
    WeatherCard(day_forecast(), mode="none"),
    state=weather_state("unavailable"),
)
WEATHER_FIXTURES = (
    WEATHER_DAY,
    WEATHER_DAY_NARROW,
    WEATHER_ENDED_AND_MISSING,
    WEATHER_FAHRENHEIT,
    WEATHER_SHOW_SUN_FALSE,
    WEATHER_NO_FORECAST,
    WEATHER_SUBSCRIBE_FAILS,
    WEATHER_UNAVAILABLE,
    WEATHER_FALL_BACK,
    WEATHER_SPRING_FORWARD,
)

# ---------------------------------------------------------------------------
# The weather mark fixtures. Each card
# names the synthetic weather entity, whose forecast runs 48 hours from the
# dial day's 00:00; the mark hours (00, 03, ..., 21) carry the values each
# fixture is built for and every other hour 10 °C, 50 % and `cloudy`. The
# two condition cards between them show every listed condition, an unknown
# one (`exceptional`, shown as given) and a missing one, with the rounding
# cases -0.4, -0.5, 1.5, 2.5, -1.5 and -12.5 °C and missing values. The
# cards built to leave a mark out put a sun, alarm or travel icon 2 minutes
# after a mark's hour (its box on the mark's for any 12 to 16 px icon and
# any temperature text up to the gutter's width), and travel icons 18
# minutes either side of the 15:00 mark: on its temperature only on the
# side the card puts the temperature (for icons of 12 to 16 px, gaps up to
# 4 px and texts 14 to 26 px wide), on its icon on the other.
# ---------------------------------------------------------------------------

_PLAIN_HOUR: tuple[object, object, object] = (10, 50, "cloudy")


def mark_day(
    rows: Mapping[int, tuple[object, object, object]],
    first: str = DAY_START_UTC,
    hours: int = 48,
) -> str:
    """The forecast JSON of *hours* hours from *first* (the dial day's 00:00),
    each hour's (temperature, chance, condition) from *rows* by its index (0 is
    00:00), else 10 °C, 50 % and `cloudy`."""
    return json.dumps(
        hourly_rows(first, [rows.get(k, _PLAIN_HOUR) for k in range(hours)])
    )


MARK_ROWS_A: dict[int, tuple[object, object, object]] = {
    0: (-0.4, 83, "sunny"),
    3: (-0.5, 0, "clear-night"),
    6: (1.5, 100, "partlycloudy"),
    9: (2.5, 45, "cloudy"),
    12: (-1.5, OMIT, "fog"),
    15: (-12.5, 7, "rainy"),
    18: (30, 60, "pouring"),
    21: (-1.2, 20, "lightning"),
}
MARK_ROWS_B: dict[int, tuple[object, object, object]] = {
    0: (OMIT, 10, "lightning-rainy"),
    3: (None, 90, "snowy"),
    6: (-25, OMIT, "snowy-rainy"),
    9: (0, 0, "hail"),
    12: (18.6, 55, "windy"),
    15: (-1, 83, "windy-variant"),
    18: (7.5, 35, "exceptional"),
    21: (21, 65, OMIT),
}
# 15:00 snowy at -1.2 °C and 83 %.
MARK_EXAMPLE = mark_day({15: (-1.2, 83, "snowy")})


def _mark_fixture(
    id_: str,
    about: str,
    forecast_json: str,
    *,
    mark_plan: MarkPlan | None = None,
    now: str = at(0, 30),
    width: int | None = None,
    unit: str = "°C",
    sky: rt.State = _WEATHER_SKY,
    sun: tuple[str, str] = (SUNRISE, SUNSET),
    sensors: Sequence[rt.State] = (),
    alarm_at: tuple[int, int] | None = None,
) -> Fixture:
    config: dict[str, object] = dict(WEATHER_CONFIG)
    states: list[rt.State] = [weather_state(unit=unit), sky, *sensors]
    alarm = None
    if sensors:
        config["transit_entities"] = trips.entries(sensors)
    if alarm_at is not None:
        hour, minute = alarm_at
        config |= ALARM_CONFIG
        states += [
            alarm_time_state(f"{hour:02d}:{minute:02d}:00"),
            alarm_switch_state("on"),
        ]
        alarm = _shown(hour, minute)
    return Fixture(
        id_,
        _WEATHER_EVENTS,
        now,
        about,
        tuple(states),
        json.dumps(config),
        sun=sun,
        width=width,
        alarm=alarm,
        weather=WeatherCard(forecast_json, unit=unit),
        mark_plan=mark_plan,
    )


MARKS_CONDITIONS_A = _mark_fixture(
    "marks_conditions_a",
    "weather marks for sunny to lightning, with -0.4, -0.5, 1.5, 2.5, -1.5 "
    "and -12.5 °C and a missing chance",
    mark_day(MARK_ROWS_A),
    mark_plan=MarkPlan(),
)
MARKS_CONDITIONS_B = _mark_fixture(
    "marks_conditions_b",
    "weather marks for lightning and rain to windy and cloudy, an unknown "
    "and a missing condition, and a missing temperature",
    mark_day(MARK_ROWS_B),
    mark_plan=MarkPlan(),
)
MARKS_NARROW = _mark_fixture(
    "marks_narrow",
    "weather marks on a 280 px dial",
    mark_day(MARK_ROWS_A),
    mark_plan=MarkPlan(),
    width=280,
)
MARKS_EXAMPLE = _mark_fixture(
    "marks_example",
    "the read-out example: 15:00, snowy, -1.2 °C, 83 %",
    MARK_EXAMPLE,
    mark_plan=MarkPlan(),
)
# 09:02 sunrise (synthetic): the 09:00 mark is left out, the sun icon stays.
_MARK_SUN_SKY = sky_state(
    DAWN_UTC, "2031-02-12T08:02:00+00:00", "2031-02-12T14:50:00+00:00", DUSK_UTC
)
MARKS_BESIDE_SUN = _mark_fixture(
    "marks_beside_sun",
    "a weather mark beside a sun icon (09:02 sunrise; 15:50 sunset clear)",
    mark_day({}),
    mark_plan=MarkPlan(left_out=(9,)),
    sky=_MARK_SUN_SKY,
    sun=(at(9, 2), at(15, 50)),
)
MARKS_BESIDE_ALARM = _mark_fixture(
    "marks_beside_alarm",
    "a weather mark beside the alarm icon (12:02)",
    mark_day({}),
    mark_plan=MarkPlan(left_out=(12,)),
    alarm_at=(12, 2),
)
MARKS_BESIDE_TRAVEL = _mark_fixture(
    "marks_beside_travel",
    "a weather mark beside a travel icon (15:02)",
    mark_day({}),
    mark_plan=MarkPlan(left_out=(15,)),
    sensors=(
        trip("wm1", at(15, 2), mode="drive", duration="12 min",
             name="Ursa"),
    ),
)  # fmt: skip
# The 15:02 and 11:31 trips sit in their wedges, at 15:32 and 12:01; the
# 18:02 one, 25 minutes long, in the gutter.
MARKS_BESIDE_TRIPS_IN_WEDGES = _mark_fixture(
    "marks_beside_trips_in_wedges",
    "weather marks beside trips whose icons sit in their wedges",
    mark_day({}),
    mark_plan=MarkPlan(left_out=(18,)),
    sensors=(
        trip("wm5", at(15, 2), start=at(16, 2), mode="drive",
             duration="13 min", name="Zane"),
        trip("wm6", at(11, 31), start=at(12, 31), mode="walk",
             duration="15 min", name="Abe"),
        trip("wm7", at(18, 2), mode="transit", duration="16 min",
             name="Bea"),
    ),
)  # fmt: skip
MARKS_TRAVEL_ON_TEMPERATURE_LATER = _mark_fixture(
    "marks_travel_on_temperature_later",
    "a travel icon on a mark's temperature only (18 minutes later)",
    mark_day({15: (-12, 40, "rainy")}),
    mark_plan=MarkPlan(left_out=(15,), temperature_only=15, side="later"),
    sensors=(
        trip("wm2", at(15, 18), mode="walk", duration="9 min",
             name="Vela"),
    ),
)  # fmt: skip
MARKS_TRAVEL_ON_TEMPERATURE_EARLIER = _mark_fixture(
    "marks_travel_on_temperature_earlier",
    "a travel icon on a mark's temperature only (18 minutes earlier)",
    mark_day({15: (-12, 40, "rainy")}),
    mark_plan=MarkPlan(left_out=(15,), temperature_only=15, side="earlier"),
    sensors=(
        trip("wm3", at(14, 42), mode="bicycle", duration="11 min",
             name="Wren"),
    ),
)  # fmt: skip
# A 08:20:30 sunrise (synthetic) about 31 px before the 09:00 mark and a trip
# at 08:25:30 on the sun icon's later side: it moves later off the sun icon,
# onto the mark, whose box its anchor's clears (for a mark up to about 36 px
# along the gutter, a 14 px icon beside a "10°").
_MARK_MOVED_SKY = sky_state(
    DAWN_UTC, "2031-02-12T07:20:30+00:00", "2031-02-12T14:50:00+00:00", DUSK_UTC
)
MARKS_TRAVEL_MOVED_ONTO = _mark_fixture(
    "marks_travel_moved_onto",
    "a travel icon moved off a sun icon onto a mark (its anchor clear)",
    mark_day({}),
    mark_plan=MarkPlan(left_out=(9,), moved_onto=9),
    sky=_MARK_MOVED_SKY,
    sun=(
        (DAY + timedelta(hours=8, minutes=20, seconds=30)).isoformat(),
        at(15, 50),
    ),
    sensors=(
        trip("wm4", (DAY + timedelta(hours=8, minutes=25, seconds=30)).isoformat(),
             mode="transit", duration="14 min", name="Yara"),
    ),
)  # fmt: skip
MARKS_FROM_14 = _mark_fixture(
    "marks_from_14",
    "the forecast starting at 14:00",
    json.dumps(
        hourly_rows(
            "2031-02-12T13:00:00+00:00",
            [(4 + k % 5, 20 + k, "snowy") for k in range(34)],
        )
    ),
    mark_plan=MarkPlan(),
)
MARKS_ENDED = _mark_fixture(
    "marks_ended",
    "weather marks at 10:30: 00:00 to 09:00 ended, the next day's not shown",
    mark_day(MARK_ROWS_A),
    mark_plan=MarkPlan(),
    now=at(10, 30),
)
MARK_FIXTURES = (
    MARKS_CONDITIONS_A,
    MARKS_CONDITIONS_B,
    MARKS_NARROW,
    MARKS_EXAMPLE,
    MARKS_BESIDE_SUN,
    MARKS_BESIDE_ALARM,
    MARKS_BESIDE_TRAVEL,
    MARKS_BESIDE_TRIPS_IN_WEDGES,
    MARKS_TRAVEL_ON_TEMPERATURE_LATER,
    MARKS_TRAVEL_ON_TEMPERATURE_EARLIER,
    MARKS_TRAVEL_MOVED_ONTO,
    MARKS_FROM_14,
    MARKS_ENDED,
)

SUN_FIXTURES = (
    SUN_FOUR_RINGS,
    SUN_BEFORE_SUNRISE,
    SUN_AFTER_SUNSET,
    *(f for f in RIM_FIXTURES if f.sun is not None),
    *(f for f in TRAVEL_FIXTURES if f.sun is not None),
    *(f for f in GUTTER_FIXTURES if f.sun is not None),
    *(f for f in ALARM_FIXTURES if f.sun is not None),
    *(f for f in WEATHER_FIXTURES if f.sun is not None),
    *(f for f in MARK_FIXTURES if f.sun is not None),
)

ALL_FIXTURES = (
    RING_FIXTURES
    + EXTRA_FIXTURES
    + PIN_EDGE_FIXTURES
    + PIN_SLIVER_FIXTURES
    + PIN_GROUP_FIXTURES
    + SUN_FIXTURES
    + tuple(f for f in RIM_FIXTURES if f.sun is None)
    + tuple(f for f in TRAVEL_FIXTURES if f.sun is None)
    + RADIAL_FIXTURES
    + ARC_FIXTURES
    + WRAP_FIXTURES
    + tuple(f for f in GUTTER_FIXTURES if f.sun is None)
    + tuple(f for f in ALARM_FIXTURES if f.sun is None)
    + tuple(f for f in WEATHER_FIXTURES if f.sun is None)
    + tuple(f for f in MARK_FIXTURES if f.sun is None)
)
