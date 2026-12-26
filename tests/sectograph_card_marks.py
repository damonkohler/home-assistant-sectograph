"""What the weather marks of the sectograph card must show.

A *weather mark* is a condition icon plus a temperature, shown together in the
gutter for each forecast hour that has not ended and starts at 00, 03, 06, 09,
12, 15, 18 or 21 on the dial day (unless another icon in its place leaves it
out). This module works out, from a forecast message, which marks a card must
show and what each shows (``mark_hours``): the icon (one of the Home Assistant
weather icons for the condition, or a generic one), the temperature text
(rounded to a whole degree, halves up, never "−0°") and the read-out hovering
or pressing it shows (the hour, the condition's name, the temperature in °C and
the chance of precipitation, each left out when missing).
``tests/test_sectograph_card_weather_marks.py`` checks the card against it
offline, and ``sectograph_card_fixtures`` hands it to the browser fixture
render (``tests/sectograph_fixture_render.mjs``, which carries the same rules;
a test keeps the two equal on shared rows).

Temperatures are rounded exactly, in fractions of the forecast's decimal
reading (its shortest digits, as ``repr`` gives them), never through a
floating-point conversion: converting 32.9 °F, exactly 0.5 °C, in floating
point gives 0.4999999999999992, so a float oracle would agree with a card
that rounds it down.

A temperature or chance that is not a finite number reads as missing, as it
does for the stripes, and so does a °F reading whose conversion to °C overflows
a float; the read-out's chance is clamped to 0-100 %, as for the stripe, and
shown as a whole percent, halves up.
"""

from __future__ import annotations

import fractions
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from tests import sectograph_card_mdi as mdi
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_trips as trips

ZONE = ZoneInfo(rt.TIME_ZONE)
MARK_HOURS = (0, 3, 6, 9, 12, 15, 18, 21)
# The class of a weather mark: the element holding its icon and its
# temperature.
MARK_CLASS = "weather-mark"
MINUS = chr(0x2212)
_MINUSES = f"{MINUS}-"


@dataclass(frozen=True)
class Condition:
    """A forecast condition: its value in the forecast, the name its read-out
    shows, and the icons that show it (two conditions that share an icon word
    may each use either icon)."""

    value: str
    name: str
    icons: tuple[str, ...]


_RAIN = (mdi.WEATHER_RAINY, mdi.WEATHER_POURING)
_LIGHTNING = (mdi.WEATHER_LIGHTNING, mdi.WEATHER_LIGHTNING_RAINY)
_SNOW = (mdi.WEATHER_SNOWY, mdi.WEATHER_SNOWY_RAINY)
_WIND = (mdi.WEATHER_WINDY, mdi.WEATHER_WINDY_VARIANT)

CONDITIONS = (
    Condition("sunny", "Sunny", (mdi.WEATHER_SUNNY,)),
    Condition("clear-night", "Clear night", (mdi.WEATHER_NIGHT,)),
    Condition("partlycloudy", "Partly cloudy", (mdi.WEATHER_PARTLY_CLOUDY,)),
    Condition("cloudy", "Cloudy", (mdi.WEATHER_CLOUDY,)),
    Condition("fog", "Fog", (mdi.WEATHER_FOG,)),
    Condition("rainy", "Rainy", _RAIN),
    Condition("pouring", "Pouring", _RAIN),
    Condition("lightning", "Lightning", _LIGHTNING),
    Condition("lightning-rainy", "Lightning and rain", _LIGHTNING),
    Condition("snowy", "Snowy", _SNOW),
    Condition("snowy-rainy", "Snow and rain", _SNOW),
    Condition("hail", "Hail", (mdi.WEATHER_HAIL,)),
    Condition("windy", "Windy", _WIND),
    Condition("windy-variant", "Windy and cloudy", _WIND),
)
BY_VALUE = {c.value: c for c in CONDITIONS}
NAMES = tuple(c.name for c in CONDITIONS)


def icons_for(condition: str | None) -> tuple[str, ...]:
    """The icons that may show *condition*; ``()`` means the generic
    weather icon (a missing or any other condition)."""
    known = BY_VALUE.get(condition) if condition is not None else None
    return known.icons if known else ()


def name_for(condition: str | None) -> str | None:
    """The name a read-out shows for *condition*: the listed name, any
    other value as given, nothing when missing."""
    if condition is None or condition == "":
        return None
    known = BY_VALUE.get(condition)
    return known.name if known else condition


def exact(value: float | fractions.Fraction) -> fractions.Fraction:
    """*value* as an exact fraction: a float as its decimal reading (its
    shortest digits), so 32.9 is 329/10, not the nearest binary value."""
    if isinstance(value, fractions.Fraction):
        return value
    return fractions.Fraction(repr(float(value)))


def rounded(celsius: float | fractions.Fraction) -> int:
    """A whole degree, halves up (-0.5 to 0, 1.5 to 2, -1.5 to -1), worked
    out exactly (see ``exact``)."""
    return math.floor(exact(celsius) + fractions.Fraction(1, 2))


def to_celsius(reading: float, unit: str) -> float | fractions.Fraction | None:
    """A finite forecast *reading* in °C: as given for °C, and for °F the
    exact fraction (``exact``) converted, ``None`` when the card's float
    conversion would overflow (a reading too large to convert)."""
    if unit != "°F":
        return reading
    if not math.isfinite((reading - 32) * 5 / 9):
        return None
    return (exact(reading) - 32) * 5 / 9


def whole_percent(chance: float) -> int:
    """The read-out's chance: a whole percent, halves up, worked out on the
    float exactly (as the card's ``Math.round`` does)."""
    return math.floor(fractions.Fraction(chance) + fractions.Fraction(1, 2))


def degrees_text(value: int) -> str:
    """The mark's temperature text: ``-1`` as "−1°", zero as "0°"."""
    return f"{MINUS}{-value}°" if value < 0 else f"{value}°"


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _chance(value: object) -> float | None:
    number = _finite(value)
    return None if number is None else min(100.0, max(0.0, number))


@dataclass(frozen=True)
class MarkHour:
    """One weather mark the forecast gives (before any is left out): the
    wall-clock *hour* it starts at, its forecast hour's start (ISO), the raw
    condition (``None`` when missing or not a string), the temperature in °C
    and the chance of precipitation (each ``None`` when missing or not a finite
    number)."""

    hour: int
    start: str
    condition: str | None
    temperature: float | fractions.Fraction | None
    chance: float | None

    @property
    def angle(self) -> float:
        """The dial angle of the hour's start."""
        return self.hour * 15.0

    @property
    def clock(self) -> str:
        return f"{self.hour:02d}:00"

    @property
    def degrees(self) -> int | None:
        return None if self.temperature is None else rounded(self.temperature)

    @property
    def text(self) -> str | None:
        """The temperature text the mark shows, ``None`` for icon only."""
        return None if self.degrees is None else degrees_text(self.degrees)

    @property
    def icons(self) -> tuple[str, ...]:
        return icons_for(self.condition)

    @property
    def name(self) -> str | None:
        return name_for(self.condition)

    def payload(self) -> dict[str, object]:
        return {
            "hour": self.hour,
            "start": self.start,
            "angle": self.angle,
            "clock": self.clock,
            "condition": self.condition,
            "icons": [mdi.WEATHER_ICON_PATHS[n] for n in self.icons],
            "generic": not self.icons,
            "name": self.name,
            "temperature": (
                None if self.temperature is None else float(self.temperature)
            ),
            "degrees": self.degrees,
            "text": self.text,
            "chance": self.chance,
        }


def mark_hours(
    entries: Sequence[object] | None, now: str, unit: str = "°C"
) -> list[MarkHour]:
    """The weather marks of a forecast message's *entries* on the dial day
    of *now* (Europe/Berlin): one per entry whose hour starts on that day
    at 00, 03, ..., 21 o'clock and has not ended (its hour ends at or after
    *now*), temperatures converted from °F when *unit* says so."""
    current = datetime.fromisoformat(now)
    day = current.astimezone(ZONE).date()
    out: dict[str, MarkHour] = {}
    for raw in entries or ():
        if not isinstance(raw, dict) or not isinstance(
            raw.get("datetime"), str
        ):
            continue
        start = datetime.fromisoformat(raw["datetime"])
        local = start.astimezone(ZONE)
        if local.date() != day or local.hour not in MARK_HOURS:
            continue
        if local.minute or local.second:
            continue
        if start + timedelta(hours=1) < current:
            continue
        reading = _finite(raw.get("temperature"))
        condition = raw.get("condition")
        out[start.isoformat()] = MarkHour(
            local.hour,
            start.isoformat(),
            condition if isinstance(condition, str) else None,
            None if reading is None else to_celsius(reading, unit),
            _chance(raw.get("precipitation_probability")),
        )
    return sorted(out.values(), key=lambda m: m.start)


# ---------------------------------------------------------------------------
# Reading what a mark shows
# ---------------------------------------------------------------------------

_DEGREES = re.compile(rf"([{_MINUSES}]?)(\d+(?:[.,]\d+)?)\s?°(?!\s?[CF])")
_CELSIUS = re.compile(rf"([{_MINUSES}]?)(\d+(?:[.,]\d+)?)\s?°\s?C")


def shown_degrees(text: str) -> list[str]:
    """The temperatures a mark's own text shows ("−1°", "0°"), minus signs
    spelled as U+2212."""
    return [f"{MINUS if s else ''}{n}°" for s, n in _DEGREES.findall(text)]


def text_failures(text: str, mark: MarkHour) -> list[str]:
    """Why a mark's own text (its visible text, tooltips aside) is not what
    must stand on it: its temperature rounded, halves up, "0°" never "−0°", and
    nothing at all for a missing temperature."""
    flat = " ".join(text.split())
    if mark.text is None:
        return (
            [f"{mark.clock}: a missing temperature leaves only the icon, "
             f"but the mark shows {flat!r}"]
            if flat
            else []
        )  # fmt: skip
    shown = shown_degrees(flat)
    if shown != [mark.text]:
        return [
            f"{mark.clock}: the mark shows {flat!r} (temperatures {shown}), "
            f"want {mark.text!r} for {mark.temperature} °C"
        ]
    return []


def readout_failures(text: str | None, mark: MarkHour) -> list[str]:
    """Why *text* is not the read-out of *mark*: the hour (``H:MM`` or
    ``HH:MM``), the condition's name, the temperature in °C rounded as on the
    mark, and the chance of precipitation as a whole percent
    (``whole_percent``), each left out (never blank) when missing."""
    if not text:
        return [f"{mark.clock}: no read-out"]
    flat = " ".join(text.split())
    out = []
    if mark.clock not in trips.clocks_in(flat):
        out.append(f"{mark.clock}: the read-out {flat!r} names no {mark.clock}")
    name = mark.name
    others = [n for n in NAMES if n != name and (name is None or n not in name)]
    if name is not None and name not in flat:
        out.append(f"{mark.clock}: the read-out {flat!r} names no {name!r}")
    wrong = [n for n in others if re.search(rf"\b{re.escape(n)}\b", flat)]
    if wrong:
        out.append(f"{mark.clock}: the read-out {flat!r} names {wrong}")
    celsius = [f"{MINUS if s else ''}{n}" for s, n in _CELSIUS.findall(flat)]
    if mark.degrees is None:
        if "°" in flat:
            out.append(
                f"{mark.clock}: a missing temperature is left out, but the "
                f"read-out is {flat!r}"
            )
    else:
        want = degrees_text(mark.degrees)[:-1]
        if celsius != [want]:
            out.append(
                f"{mark.clock}: the read-out {flat!r} shows {celsius} °C, "
                f"want {want} °C"
            )
    has_chance = "%" in flat or "precipitation" in flat.casefold()
    if mark.chance is None:
        if has_chance:
            out.append(
                f"{mark.clock}: a missing chance is left out, but the "
                f"read-out is {flat!r}"
            )
    else:
        shown = str(whole_percent(mark.chance))
        if not (
            re.search(rf"(?<![\d.]){re.escape(shown)}\s?%", flat)
            and "precipitation" in flat.casefold()
        ):
            out.append(
                f"{mark.clock}: the read-out {flat!r} shows no {shown} % "
                "precipitation"
            )
    out += [f"{mark.clock}: {b}" for b in trips.blank_failures(flat)]
    return out
