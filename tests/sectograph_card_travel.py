"""Leave-time sensors and transit wedges for the sectograph card tests.

A leave-time sensor is a timestamp sensor for the next event a person must
travel to: its state is the leave time (UTC ISO, as Home Assistant shows a
timestamp state) and its ``event_start_time`` attribute the destination
event's start (local ISO, or ``''`` when there is none). Its *window* runs
from the leave time to the event start.

This module builds such states, states the part of a window within a dial day
as dial angles, and reads the arcs the card's transit wedges
(``.event.transit``) cover from their SVG geometry.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_runtime as rt

# "within 5 minutes at each end"; the dial turns 15 degrees an hour.
SPAN_TOLERANCE_DEG = 5 * 15 / 60

Arc = tuple[float, float]


def local(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(fx.ZONE)


def leave_sensor(
    entity_id: str,
    leave: str | None,
    start: object,
    *,
    state: str | None = None,
    omit_start: bool = False,
) -> rt.State:
    """A leave-time sensor as Home Assistant shows it. *leave* and *start* are
    ISO instants; the state is *leave* in UTC (or *state* verbatim) and
    ``event_start_time`` is *start* in local time when it is a timestamp
    string, else *start* verbatim (``''``, ``None``, a malformed value).
    ``omit_start`` leaves the attribute out."""
    if state is None:
        if leave is None:
            raise rt.HarnessError("a leave-time sensor needs a leave or state")
        state = datetime.fromisoformat(leave).astimezone(UTC).isoformat()
    attributes: dict[str, object] = {
        "travel_mode": "driving",
        "travel_duration": "25 min",
        "route_summary": "Fixture Road",
        "early_arrival_minutes": 0,
        "early_departure_minutes": 0,
        "first_transit_departure": "",
        "first_transit_line": "",
        "pack_items": [],
        "device_class": "timestamp",
        "friendly_name": entity_id.removeprefix("sensor.")
        .replace("_", " ")
        .title(),
    }
    if not omit_start:
        if isinstance(start, str) and _is_instant(start):
            attributes["event_start_time"] = local(start).isoformat()
        else:
            attributes["event_start_time"] = start
    return rt.State(entity_id, state, json.dumps(attributes))


def _is_instant(text: str) -> bool:
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return False
    return "T" in text


def wall_angle(instant: datetime) -> float:
    """The dial angle of *instant*'s local wall-clock time."""
    t = instant.astimezone(fx.ZONE)
    return (t.hour + t.minute / 60 + t.second / 3600) * 15


def window_arc(leave: str, start: str, day: datetime) -> Arc | None:
    """The part of the window from *leave* to *start* within the dial day
    starting at local midnight *day*, as dial angles; ``None`` when the
    window shares no stretch of positive length with that day."""
    day_start = day.astimezone(fx.ZONE)
    day_end = (day_start + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    lo = max(datetime.fromisoformat(leave), day_start)
    hi = min(datetime.fromisoformat(start), day_end)
    if hi <= lo:
        return None
    a0 = 0.0 if lo == day_start else wall_angle(lo)
    a1 = 360.0 if hi == day_end else wall_angle(hi)
    return (a0, a1)


def wedge_arc(wedge: rt.Wedge) -> Arc:
    """The one arc a wedge covers."""
    arcs = geo.dial_arcs(wedge.element)
    if len(arcs) != 1:
        raise rt.HarnessError(
            f"at {wedge.frame.now}: a wedge ({wedge.summary!r}) covers "
            f"{len(arcs)} arcs: {_fmt(arcs)}"
        )
    return arcs[0]


def transit_arcs(frame: rt.Frame) -> list[Arc]:
    """The arc each transit wedge covers, in start order."""
    return sorted(wedge_arc(w) for w in frame.transit_wedges)


def arcs_match(found: Sequence[Arc], expected: Sequence[Arc]) -> bool:
    """Whether *found* and *expected* pair up one to one (in start order),
    each end within ``SPAN_TOLERANCE_DEG``."""
    if len(found) != len(expected):
        return False
    return all(
        abs(f0 - e0) <= SPAN_TOLERANCE_DEG
        and abs(f1 - e1) <= SPAN_TOLERANCE_DEG
        for (f0, f1), (e0, e1) in zip(
            sorted(found), sorted(expected), strict=True
        )
    )


def describe_arcs(arcs: Sequence[Arc]) -> str:
    return _fmt(arcs)


def _fmt(arcs: Sequence[Arc]) -> str:
    def clock(angle: float) -> str:
        minutes = round(angle * 4)
        return f"{minutes // 60:02d}:{minutes % 60:02d}"

    return (
        "["
        + ", ".join(f"{clock(a0)}-{clock(a1)}" for a0, a1 in sorted(arcs))
        + "]"
    )
