"""Trips and travel icons for the sectograph card tests.

A *trip* is one leave-time sensor whose window shares a stretch with the dial
day (``sectograph_card_travel``): its state is the leave time,
``event_start_time`` the destination event's start, and beside them it carries
``travel_mode`` (``drive``, ``transit``, ``walk`` or ``bicycle``, else
``unknown``) and ``travel_duration`` (for example ``"20 min"``, or ``''``).
Its entry in ``transit_entities`` is its entity ID, or a mapping with
``entity`` and an optional ``name``.

This module builds such sensors (``trip_state``) and their entries
(``entries``), turns a card's sensors
into the trips it must show (``trips_of``) with the icon and the details
expected of each, and reads the travel icons and tooltips the card renders.

Words used throughout:

* a trip's *anchor* is its leave time's dial angle, or 00:00 when the leave
  time is before the dial day;
* a trip's *middle* is the middle angle of its wedge's part of the dial day,
  where its icon sits when the wedge holds it (``wedge_places``);
* a trip is *past* once its event has started;
* a trip's *person* is the ``name`` its entry gives; an entry with no name or
  a blank one has no person, whatever the sensor's friendly name is;
* the mode a tooltip shows is left out when it is missing or ``unknown``,
  as are a missing person and an empty or missing duration.

What the card must expose:

* each travel icon is a ``.travel-icon`` element inside the dial
  (``.outer-clock``), not an ``.event`` and not a ``.sun-marker``;
* inside it, an element carries the icon name as an attribute value
  (``data-icon="mdi:car"``; the attribute's name is free) and draws that
  icon's ``@mdi/js`` path (``tests/sectograph_card_mdi.py``), as the sun
  markers do;
* its angle reads as a sun marker's does (a CSS ``rotate()`` on it or its
  ancestors in the dial, else SVG geometry), in its wedge as in the gutter;
* its tooltip (a ``title`` attribute or an SVG ``<title>``, on it or an
  element inside it) shows, for each trip it stands for, the real leave
  time as ``H:MM`` or ``HH:MM`` (24-hour, local), the ``travel_duration``
  text, the mode, and the person;
* a transit wedge (``.event.transit``), or an element around it, has a
  tooltip showing the same for its trip and for every other trip whose
  wedge lies under it.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from tests import sectograph_card_mdi as mdi
from tests import sectograph_card_runtime as rt

ZONE = ZoneInfo(rt.TIME_ZONE)
TRAVEL_ICON_CLASS = "travel-icon"
# "within 5 minutes"; the dial turns 15 degrees an hour.
ANCHOR_TOLERANCE_DEG = 5 * 15 / 60


class _Omit:
    """Leave the attribute out of the sensor (``trip_state``)."""


OMIT = _Omit()

# The width a dial has unless a fixture gives one.
DIAL_PX = 380

# The four modes Home Assistant's travel-time sensors give, and the words a
# tooltip may use for each. Any other mode is shown as it is written.
MODE_WORDS: Mapping[str, tuple[str, ...]] = {
    "drive": ("drive", "driving", "car"),
    "transit": ("transit", "public transport", "bus", "train"),
    "walk": ("walk", "walking", "on foot"),
    "bicycle": ("bicycle", "bike", "cycle", "cycling"),
}
# A word of the fixtures' friendly names, which no tooltip may show.
NOT_A_PERSON = "Quokka"

Entry = str | dict[str, Any]


@dataclass(frozen=True)
class Sensor(rt.State):
    """A leave-time sensor, with the ``name`` its entry in
    ``transit_entities`` gives it (``OMIT``: the entry is the entity ID
    alone)."""

    name: object = OMIT


def entries(sensors: Iterable[rt.State]) -> list[Entry]:
    """The ``transit_entities`` of a card showing *sensors*."""
    out: list[Entry] = []
    for sensor in sensors:
        name = sensor.name if isinstance(sensor, Sensor) else OMIT
        if name is OMIT:
            out.append(sensor.entity_id)
        else:
            out.append({"entity": sensor.entity_id, "name": name})
    return out


def entity_of(entry: Entry) -> str:
    """The entity ID a ``transit_entities`` entry gives."""
    return entry if isinstance(entry, str) else str(entry["entity"])


def person_of(entry: Entry) -> str | None:
    """The *person* a ``transit_entities`` entry gives, else ``None``."""
    name = None if isinstance(entry, str) else entry.get("name")
    return name if isinstance(name, str) and name.strip() else None


def shown_mode(mode: object) -> str | None:
    """The mode a tooltip shows, or ``None`` when it must be left out."""
    if not isinstance(mode, str) or mode.strip() in ("", "unknown"):
        return None
    return mode


def mode_words(mode: object) -> tuple[str, ...]:
    """The words that show *mode* in a tooltip (empty when left out)."""
    shown = shown_mode(mode)
    if shown is None:
        return ()
    return MODE_WORDS.get(shown, (shown,))


def trip_state(
    entity_id: str,
    leave: str | None,
    start: object,
    *,
    mode: object = "drive",
    duration: object = "20 min",
    friendly_name: object = OMIT,
    state: str | None = None,
    name: object = OMIT,
) -> Sensor:
    """A leave-time sensor as Home Assistant shows it: the state is *leave* in
    UTC (or *state* verbatim), ``event_start_time`` is *start* in local time
    when it is an instant (else verbatim), and ``travel_mode``,
    ``travel_duration`` and ``friendly_name`` are as given (``OMIT`` leaves one
    out; the default friendly name is ``OMIT``). *name* is what its entry
    calls it (see ``entries``)."""
    if state is None:
        if leave is None:
            raise rt.HarnessError("a leave-time sensor needs a leave or state")
        state = datetime.fromisoformat(leave).astimezone(UTC).isoformat()
    attributes: dict[str, object] = {
        "travel_mode": mode,
        "travel_duration": duration,
        "route_summary": "Fixture Road",
        "early_arrival_minutes": 0,
        "early_departure_minutes": 0,
        "first_transit_departure": "",
        "first_transit_line": "",
        "pack_items": [],
        "device_class": "timestamp",
        "friendly_name": friendly_name,
        "event_start_time": (
            datetime.fromisoformat(start).astimezone(ZONE).isoformat()
            if isinstance(start, str) and _is_instant(start)
            else start
        ),
    }
    attributes = {k: v for k, v in attributes.items() if v is not OMIT}
    return Sensor(entity_id, state, json.dumps(attributes), name=name)


def _is_instant(text: str) -> bool:
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return False
    return "T" in text


def _instant(value: object) -> datetime | None:
    if not isinstance(value, str) or not _is_instant(value):
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(ZONE)


def wall_angle(instant: datetime) -> float:
    t = instant.astimezone(ZONE)
    return (t.hour + t.minute / 60 + t.second / 3600) * 15


def clock(instant: datetime) -> str:
    """*instant*'s local wall-clock time as ``HH:MM``."""
    return f"{instant.astimezone(ZONE):%H:%M}"


@dataclass(frozen=True)
class Trip:
    """One trip the card must show, with its icon and details."""

    entity_id: str
    leave: datetime
    start: datetime
    leave_raw: str
    start_raw: str
    mode: object
    duration: object
    person: str | None
    day: datetime

    @property
    def clamped(self) -> bool:
        """Whether the leave time is before the dial day (anchor 00:00)."""
        return self.leave < self.day

    @property
    def anchor(self) -> float:
        return 0.0 if self.clamped else wall_angle(self.leave)

    @property
    def middle(self) -> float:
        end = _day_bounds(self.day)[1]
        a1 = 360.0 if self.start >= end else wall_angle(self.start)
        return (self.anchor + a1) / 2

    @property
    def icon(self) -> str:
        """The icon a single-trip icon shows."""
        return mdi.travel_icon(self.mode)

    @property
    def shown_mode(self) -> str | None:
        return shown_mode(self.mode)

    @property
    def mode_words(self) -> tuple[str, ...]:
        return mode_words(self.mode)

    @property
    def shown_duration(self) -> str | None:
        if not isinstance(self.duration, str) or not self.duration.strip():
            return None
        return self.duration

    @property
    def leave_clock(self) -> str:
        return clock(self.leave)

    def payload(self) -> dict[str, Any]:
        return {
            "entity": self.entity_id,
            "leave": self.leave.isoformat(),
            "start": self.start.isoformat(),
            "leave_raw": self.leave_raw,
            "start_raw": self.start_raw,
            "leave_clock": self.leave_clock,
            "anchor": self.anchor,
            "clamped": self.clamped,
            "mode": self.shown_mode,
            "mode_words": list(self.mode_words),
            "icon": self.icon,
            "duration": self.shown_duration,
            "person": self.person,
        }


def _day_bounds(day: datetime) -> tuple[datetime, datetime]:
    start = day.astimezone(ZONE).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    end = (start + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return start, end


def trip_of(
    state: rt.State | None, day: datetime, person: str | None = None
) -> Trip | None:
    """*state* as *person*'s trip on the dial day starting at *day*, or
    ``None`` when it
    is none: missing, unavailable or unknown, no valid ``event_start_time``, a
    leave time at or after the start, or a window sharing no stretch of
    positive length with the dial day."""
    if state is None or state.state in ("", "unavailable", "unknown"):
        return None
    attributes = json.loads(state.attributes_json)
    leave = _instant(state.state)
    start_raw = attributes.get("event_start_time")
    start = _instant(start_raw)
    if leave is None or start is None or start <= leave:
        return None
    day_start, day_end = _day_bounds(day)
    if start <= day_start or leave >= day_end:
        return None
    return Trip(
        state.entity_id,
        leave,
        start,
        state.state,
        str(start_raw),
        attributes.get("travel_mode"),
        attributes.get("travel_duration"),
        person,
        day_start,
    )


def trips_of(
    configured: Sequence[Entry], states: Sequence[rt.State], day: datetime
) -> list[Trip]:
    """The trips a card configured with *configured* as its
    ``transit_entities`` must show, in configuration order."""
    by_id = {s.entity_id: s for s in states}
    out = []
    for entry in configured:
        trip = trip_of(by_id.get(entity_of(entry)), day, person_of(entry))
        if trip is not None:
            out.append(trip)
    return out


# An icon in its wedge is this wide, level, its middle this far inside the
# rings' outer edge, which lies 64 px inside the dial's.
WEDGE_ICON_PX = 10
WEDGE_ICON_IN_PX = 10
RINGS_IN_PX = 64


def wedge_icon_middle(half: float, degrees: float) -> tuple[float, float]:
    """The middle of an icon in a wedge whose middle angle is *degrees*, in
    px from the center of a dial of radius *half* (y down)."""
    r, a = half - RINGS_IN_PX - WEDGE_ICON_IN_PX, math.radians(degrees)
    return r * math.sin(a), -r * math.cos(a)


def wedge_places(
    shown: Sequence[Trip], width: int = DIAL_PX
) -> list[float | None]:
    """Per trip of *shown* (in configuration order), the angle its icon sits at
    in its wedge on a dial *width* px across, or ``None`` when it stays in the
    gutter.

    A circle as wide as the icon around its middle keeps 2 px from the wedge's
    sides, h either side of its middle angle. The icon's box, which stays
    level, overlaps none placed before it, by leave time."""
    r = width / 2 - RINGS_IN_PX - WEDGE_ICON_IN_PX
    placed: list[tuple[float, float]] = []
    out: list[float | None] = [None] * len(shown)
    for k in sorted(range(len(shown)), key=lambda k: (shown[k].leave, k)):
        trip = shown[k]
        h = math.radians(trip.middle - trip.anchor)
        room = r if h >= math.pi / 2 else r * math.sin(h)
        x, y = wedge_icon_middle(width / 2, trip.middle)
        if room >= WEDGE_ICON_PX / 2 + 2 and all(
            max(abs(x - px), abs(y - py)) >= WEDGE_ICON_PX for px, py in placed
        ):
            placed.append((x, y))
            out[k] = trip.middle
    return out


# ---------------------------------------------------------------------------
# Reading the card
# ---------------------------------------------------------------------------

_TIME = re.compile(r"(?<![\d:])(\d{1,2})[:.](\d{2})(?![\d:])")
_BLANK_WORDS = re.compile(
    r"\b(?:undefined|null|none|nan|unknown|invalid date)\b", re.I
)
_SEPARATORS = "·•|,;/–—"
_EMPTY_FIELD = re.compile(
    rf"(?:^|[{_SEPARATORS}])\s*(?=[{_SEPARATORS}]|$)"
    rf"|[A-Za-z]:\s*(?=[{_SEPARATORS}]|$)"
    r"|\(\s*\)",
    re.M,
)


def travel_icons(frame: rt.Frame) -> list[rt.Element]:
    """The visible travel icons inside the dial, in document order."""
    return [
        el
        for el in frame.root.iter()
        if not el.is_host
        and TRAVEL_ICON_CLASS in el.classes
        and frame.visible(el)
        and any("outer-clock" in n.classes for n in el.chain())
    ]


def tooltip_texts(el: rt.Element) -> list[str]:
    """The tooltips in *el*'s subtree (itself included), in document
    order."""
    return [t for node in el.iter() if (t := rt.tooltip_of(node)) is not None]


def tooltip_within(el: rt.Element, stop: rt.Element | None = None) -> str:
    """The tooltip a pointer over *el* shows: *el*'s own, else its nearest
    ancestor's below *stop* (the dial), else its subtree's."""
    for node in el.chain():
        if node is stop or node.is_host:
            break
        tip = rt.tooltip_of(node)
        if tip is not None:
            return tip
    return "\n".join(tooltip_texts(el))


def clocks_in(text: str) -> set[str]:
    """The ``HH:MM`` times *text* shows (``7:05`` reads as ``07:05``)."""
    return {f"{int(h):02d}:{m}" for h, m in _TIME.findall(text)}


def trips_named(text: str, trips: Sequence[Trip]) -> list[Trip]:
    """The trips whose real leave time *text* shows."""
    shown = clocks_in(text)
    return [t for t in trips if t.leave_clock in shown]


def blank_failures(text: str) -> list[str]:
    """Why *text* shows a blank where a value was left out: a placeholder
    word (``undefined``, ``unknown``...), an empty field between
    separators, a label with nothing after it, or empty brackets."""
    out = []
    for m in _BLANK_WORDS.finditer(text):
        out.append(f"shows {m.group(0)!r}")
    for line in text.splitlines() or [text]:
        for m in _EMPTY_FIELD.finditer(line.strip()):
            out.append(f"an empty field at {m.start()} in {line.strip()!r}")
    return out


def detail_failures(text: str, trip: Trip) -> list[str]:
    """Why *text* does not show the details of *trip*: its real leave time, its
    ``travel_duration``, its mode and its person, each where present, and
    nothing of the sensor's friendly name."""
    out = []
    low = text.lower()
    if trip.leave_clock not in clocks_in(text):
        out.append(f"no leave time {trip.leave_clock}")
    duration = trip.shown_duration
    if duration is not None and duration.lower() not in low:
        out.append(f"no duration {duration!r}")
    words = trip.mode_words
    if words and not any(re.search(rf"\b{re.escape(w)}\b", low) for w in words):
        out.append(f"no mode {trip.shown_mode!r} (as any of {list(words)})")
    if trip.person is not None and trip.person not in text:
        out.append(f"no person {trip.person!r}")
    if NOT_A_PERSON in text:
        out.append(f"shows {NOT_A_PERSON!r} of a friendly name")
    return out
