"""Travel-time wedges of the sectograph card (``custom:sectograph-card``).

The card takes leave-time sensors (``sectograph_card_travel``) as
``transit_entities`` and draws one transit wedge for each whose window
touches the dial day. A sensor with no usable window adds none, and the card
renders as it does without the sensor.

A transit wedge's span is read from its SVG geometry
(``sectograph_card_geometry.dial_arcs``): the arc it covers at the middle
of its radial extent.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_travel as travel

NOW = fx.at(6)

# Four windows that overlap. Starts are at least ten minutes apart, more
# than twice the 5-minute tolerance, so spans pair up unambiguously.
OVERLAPPING_WINDOWS = {
    "sensor.fixture_one_leave_time": (fx.at(12), fx.at(12, 45)),
    "sensor.fixture_two_leave_time": (fx.at(12, 10), fx.at(12, 50)),
    "sensor.fixture_three_leave_time": (fx.at(12, 20), fx.at(12, 55)),
    "sensor.fixture_four_leave_time": (fx.at(12, 30), fx.at(13)),
}


def render_ok(scenario: rt.Scenario) -> rt.Frame:
    rendered = rt.render(scenario)
    assert rendered.errors() == [], rendered.errors()
    (frame,) = rendered.frames
    assert len(frame.dials) == 1, "the card rendered no dial"
    return frame


# ---------------------------------------------------------------------------
# Windows that touch the dial day
# ---------------------------------------------------------------------------

SUBJECT = "sensor.fixture_leave_time"
COMPANION = "sensor.fixture_companion_leave_time"
COMPANION_WINDOW = (fx.at(17), fx.at(17, 30))
EVENTS = fx.one(
    "calendar.fixture_travel",
    fx.ev("Fixture Dentist", fx.at(9), fx.at(10)),
    fx.ev("Fixture Supper", fx.at(18), fx.at(19)),
)


def card_scenario(
    sensors: dict[str, rt.State | None], now: str = NOW
) -> rt.Scenario:
    """The fixture card with *sensors* as its ``transit_entities`` (in
    order); a ``None`` value configures the sensor with no state."""
    return rt.Scenario(
        EVENTS,
        (now,),
        states=tuple(s for s in sensors.values() if s is not None),
        config_json=json.dumps({"transit_entities": list(sensors)}),
    )


@dataclass(frozen=True)
class Window:
    id: str
    leave: str
    start: str
    arc: travel.Arc


SHOWN = [
    Window("valid", fx.at(7, 30), fx.at(8), (112.5, 120.0)),
    Window("past", fx.at(5), fx.at(5, 30), (75.0, 82.5)),
    Window(
        "from_previous_day",
        fx.at(23, 40, day=-1),
        fx.at(0, 20),
        (0.0, 5.0),
    ),
    Window(
        "into_next_day",
        fx.at(23, 40),
        fx.at(0, 20, day=1),
        (355.0, 360.0),
    ),
    Window(
        "ends_at_next_midnight",
        fx.at(23, 30),
        fx.at(0, day=1),
        (352.5, 360.0),
    ),
    Window("starts_at_dial_midnight", fx.at(0), fx.at(0, 30), (0.0, 7.5)),
    Window(
        "whole_day",
        fx.at(23, day=-1),
        fx.at(1, day=1),
        (0.0, 360.0),
    ),
]


@pytest.mark.parametrize("window", SHOWN, ids=[w.id for w in SHOWN])
def test_a_window_touching_the_dial_day_shows_its_part_of_the_day(
    window: Window,
) -> None:
    """A valid window touching the dial day shows one transit wedge spanning
    the part of it within the dial day (within 5 minutes at each end), crossing
    midnight included."""
    assert travel.window_arc(window.leave, window.start, fx.DAY) == window.arc
    frame = render_ok(
        card_scenario(
            {SUBJECT: travel.leave_sensor(SUBJECT, window.leave, window.start)}
        )
    )
    found = travel.transit_arcs(frame)
    assert travel.arcs_match(found, [window.arc]), (
        f"transit wedges cover {travel.describe_arcs(found)}, expected "
        f"{travel.describe_arcs([window.arc])}"
    )


def test_four_overlapping_sensors_show_four_wedges() -> None:
    """Four sensors with overlapping windows show one wedge each, each spanning
    its own window."""
    frame = render_ok(
        card_scenario(
            {
                entity: travel.leave_sensor(entity, leave, start)
                for entity, (leave, start) in OVERLAPPING_WINDOWS.items()
            }
        )
    )
    expected = [
        travel.window_arc(leave, start, fx.DAY)
        for leave, start in OVERLAPPING_WINDOWS.values()
    ]
    found = travel.transit_arcs(frame)
    assert travel.arcs_match(found, [a for a in expected if a]), (
        travel.describe_arcs(found)
    )


# ---------------------------------------------------------------------------
# Sensors that add no wedge
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Excluded:
    id: str
    state: rt.State | None


def _excluded(
    id: str, leave: str | None, start: object, **kwargs: Any
) -> Excluded:
    return Excluded(id, travel.leave_sensor(SUBJECT, leave, start, **kwargs))


EXCLUDED = [
    Excluded("missing_from_states", None),
    _excluded("unavailable", None, fx.at(8), state="unavailable"),
    _excluded("unknown", None, fx.at(8), state="unknown"),
    _excluded("leave_not_a_time", None, fx.at(8), state="soon"),
    _excluded("start_missing", fx.at(7, 30), None, omit_start=True),
    _excluded("start_empty", fx.at(7, 30), ""),
    _excluded("start_none", fx.at(7, 30), None),
    _excluded("start_not_a_time", fx.at(7, 30), "not a time"),
    # Text the browser's Date parser still reads as a time: a weekday and a
    # number (May 2001), February 30 (rolled over into March), and a date and
    # time with no offset.
    _excluded("leave_lenient_text", None, fx.at(8), state="Sunday 5"),
    _excluded("start_rolls_over", fx.at(7, 30), "2031-02-30T08:00:00+01:00"),
    _excluded("start_without_offset", fx.at(7, 30), "2031-02-12 08:00"),
    _excluded("leave_at_start", fx.at(8), fx.at(8)),
    _excluded("leave_after_start", fx.at(8, 30), fx.at(8)),
    _excluded("next_day", fx.at(7, 30, day=1), fx.at(8, day=1)),
    _excluded("previous_day", fx.at(7, 30, day=-1), fx.at(8, day=-1)),
    _excluded("ends_at_dial_midnight", fx.at(23, 30, day=-1), fx.at(0)),
    _excluded("starts_at_next_midnight", fx.at(0, day=1), fx.at(0, 30, day=1)),
]


def _companion() -> rt.State:
    return travel.leave_sensor(COMPANION, *COMPANION_WINDOW)


def _serialise(el: rt.Element) -> str:
    attrs = " ".join(f'{k}="{v}"' for k, v in sorted(el.attrs.items()))
    inner = "".join(
        _serialise(c) if isinstance(c, rt.Element) else " ".join(c.split())
        for c in el.children
    )
    return f"<{el.tag} {attrs}>{inner}</{el.tag}>"


@pytest.mark.parametrize("row", EXCLUDED, ids=[r.id for r in EXCLUDED])
def test_an_excluded_sensor_adds_no_wedge_and_changes_nothing(
    row: Excluded,
) -> None:
    """A mapped sensor that is missing, unavailable or unknown, lacks a valid
    ``event_start_time``, leaves at or after the event start, or has a window
    that misses the dial day adds no wedge, and the card renders exactly as it
    does without it. A window ending exactly at the dial day's 00:00, or
    starting exactly at the next 00:00, shares no stretch of positive length
    with the day. The valid companion sensor's wedge shows the card does draw
    transit."""
    with_it = render_ok(
        card_scenario({COMPANION: _companion(), SUBJECT: row.state})
    )
    without = render_ok(card_scenario({COMPANION: _companion()}))
    companion_arc = travel.window_arc(*COMPANION_WINDOW, fx.DAY)
    assert companion_arc is not None
    assert travel.arcs_match(travel.transit_arcs(without), [companion_arc])
    assert travel.transit_arcs(with_it) == travel.transit_arcs(without)
    assert _serialise(with_it.root) == _serialise(without.root)


def test_only_valid_sensors_add_wedges_among_excluded_ones() -> None:
    """A card configured with every excluded sensor and one valid sensor shows
    exactly the valid one's wedge."""
    sensors: dict[str, rt.State | None] = {}
    for k, row in enumerate(EXCLUDED):
        entity = f"sensor.fixture_excluded_{k}_leave_time"
        sensors[entity] = (
            None
            if row.state is None
            else rt.State(entity, row.state.state, row.state.attributes_json)
        )
    sensors[COMPANION] = _companion()
    frame = render_ok(card_scenario(sensors))
    companion_arc = travel.window_arc(*COMPANION_WINDOW, fx.DAY)
    assert companion_arc is not None
    found = travel.transit_arcs(frame)
    assert travel.arcs_match(found, [companion_arc]), travel.describe_arcs(
        found
    )


# ---------------------------------------------------------------------------
# The instrument
# ---------------------------------------------------------------------------


def _sector_frame(*sectors: tuple[float, float]) -> rt.Frame:
    paths = "".join(
        f'<path class="event transit" d="{_sector_d(a0, a1)}"></path>'
        for a0, a1 in sectors
    )
    markup = f'<div class="outer-clock"><svg viewBox="0 0 380 380">{paths}</svg></div>'
    root = rt.parse_html(markup)
    return rt.Frame(fx.at(6), None, root, ())


def _sector_d(a0: float, a1: float) -> str:
    def pt(r: float, a: float) -> str:
        x = 190 + r * math.sin(math.radians(a))
        y = 190 - r * math.cos(math.radians(a))
        return f"{x:.2f} {y:.2f}"

    mid = (a0 + a1) / 2
    return (
        f"M {pt(146, a0)} A 146 146 0 0 1 {pt(146, mid)} "
        f"A 146 146 0 0 1 {pt(146, a1)} L {pt(50, a1)} "
        f"A 50 50 0 0 0 {pt(50, mid)} A 50 50 0 0 0 {pt(50, a0)} Z"
    )


@pytest.mark.parametrize(
    "sector",
    [(112.5, 120.0), (0.0, 5.0), (355.0, 360.0), (0.0, 360.0), (75.0, 82.5)],
    ids=["morning", "from_midnight", "to_midnight", "whole_day", "dawn"],
)
def test_the_arc_reader_measures_a_drawn_sector(
    sector: tuple[float, float],
) -> None:
    """The instrument: ``dial_arcs`` reads back the angles a sector was drawn
    with, to well within the 5-minute tolerance, at both ends of the day."""
    frame = _sector_frame(sector)
    (wedge,) = frame.transit_wedges
    ((a0, a1),) = geo.dial_arcs(wedge.element)
    assert abs(a0 - sector[0]) < 0.05 and abs(a1 - sector[1]) < 0.05
