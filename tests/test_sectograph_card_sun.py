"""Sunrise and sunset markers of the sectograph card (``custom:sectograph-card``).

That no marker covers an event wedge or an hour numeral is checked by the
browser fixture render (``tests/sectograph_fixture_render.mjs``) on the sun
fixtures of ``sectograph_card_fixtures``.

``sun.sun`` carries ``next_rising`` and ``next_setting`` as UTC ISO
strings, each already tomorrow's once today's has passed. The dial day is
the day the card is set up on. Every row states the dial day's true sunrise
and sunset (computed for central Berlin), which move by about two minutes a
day; across a daylight-saving change, tomorrow's wall-clock time is an hour
away from today's.

What the card must expose:

* each marker is a ``.sun-marker`` element inside the dial
  (``.outer-clock``), not an ``.event``, naming its kind in ``data-kind``:
  ``rise`` or ``set``;
* its angle on the dial is readable from the rendered DOM in one of two
  ways: a CSS ``rotate()`` in the ``transform`` (or ``rotate``) property of
  the marker or of its ancestors inside the dial, which add up (as the hour
  markings and the hand are placed); or, with no such rotation, SVG
  geometry: the centroid of the marker subtree's placing points (path,
  polygon and line points, circle centers, ``x``/``y``) under their
  ``transform`` attributes, taken about the center of the ``<svg>``'s
  ``viewBox``;
* the two markers differ in something other than colour: a glyph (text or
  ``content``), an element or attribute, a non-colour CSS declaration
  (rotations aside), or the shape of their SVG geometry seen from the dial
  center (an outward and an inward arrow differ; one glyph moved round the
  dial does not).
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_runtime as rt

ev = fx.ev
ANGLE_TOLERANCE_DEG = 1.25
KINDS = ("rise", "set")

_NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_ROTATE_FN = re.compile(
    rf"rotate(?:Z)?\(\s*({_NUMBER})\s*(deg|rad|turn|grad)?\s*\)"
)
_ROTATE_PROP = re.compile(rf"^(?:z\s+)?({_NUMBER})\s*(deg|rad|turn|grad)?$")
_UNIT = {"deg": 1.0, "rad": 180 / math.pi, "turn": 360.0, "grad": 0.9, "": 1.0}


def local(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(fx.ZONE)


def clock_angle(text: str) -> float:
    """The dial angle of an instant's local time (00:00 at the top)."""
    t = local(text)
    return (t.hour + t.minute / 60 + t.second / 3600) * 15


def errand_day(day: str) -> tuple[rt.Calendar, ...]:
    """A plain day of events in one ring and two, on *day* (YYYY-MM-DD)."""
    noon = datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=fx.ZONE)
    off = noon.utcoffset()
    assert off is not None
    hours = int(off.total_seconds() // 3600)
    z = f"+{hours:02d}:00"
    return fx.one(
        "calendar.fixture_sun",
        ev("Fixture Errand", f"{day}T10:00:00{z}", f"{day}T11:00:00{z}"),
        ev("Fixture Market", f"{day}T10:30:00{z}", f"{day}T12:00:00{z}"),
        ev("Fixture Supper", f"{day}T18:00:00{z}", f"{day}T19:00:00{z}"),
    )


def scenario(
    calendars: tuple[rt.Calendar, ...],
    now: str,
    states: Sequence[rt.State],
    config: dict[str, object] | None = None,
) -> rt.Scenario:
    return rt.Scenario(
        calendars,
        (now,),
        None,
        tuple(states),
        json.dumps(config or {}),
    )


def render_ok(sc: rt.Scenario) -> rt.Frame:
    rendered = rt.render(sc)
    assert rendered.errors() == [], rendered.errors()
    errors = [c["text"] for c in rendered.console if c["level"] == "error"]
    assert errors == []
    (frame,) = rendered.frames
    assert len(frame.dials) == 1
    return frame


def markers_by_kind(frame: rt.Frame) -> dict[str, list[rt.Element]]:
    out: dict[str, list[rt.Element]] = {}
    for el in frame.sun_markers:
        out.setdefault(el.attrs.get("data-kind", ""), []).append(el)
    return out


def the_markers(frame: rt.Frame) -> dict[str, rt.Element]:
    """The one sunrise and the one sunset marker, inside the dial and not
    event wedges."""
    found = markers_by_kind(frame)
    counts = {k: len(v) for k, v in found.items()}
    assert counts == {"rise": 1, "set": 1}, (
        f"at {frame.now}: expected one rise and one set .sun-marker, "
        f"found {counts}"
    )
    markers = {k: v[0] for k, v in found.items()}
    for kind, el in markers.items():
        assert "event" not in el.classes, f"the {kind} marker is an .event"
        assert any("outer-clock" in n.classes for n in el.chain()), (
            f"the {kind} marker is not inside the dial"
        )
    return markers


# ---------------------------------------------------------------------------
# Reading a marker's angle and its colour-free appearance
# ---------------------------------------------------------------------------


def _in_dial(el: rt.Element) -> list[rt.Element]:
    """*el* and its ancestors below the dial (``.outer-clock``)."""
    out = []
    for node in el.chain():
        if node.is_host or "outer-clock" in node.classes:
            break
        out.append(node)
    return out


def css_rotation(frame: rt.Frame, el: rt.Element) -> float | None:
    """The sum of CSS rotations on *el* and its ancestors in the dial, or
    ``None`` when none of them rotates."""
    total: float | None = None
    for node in _in_dial(el):
        computed = frame.cascade.computed(node)
        transform = computed.value("transform") or ""
        for number, unit in _ROTATE_FN.findall(transform):
            total = (total or 0.0) + float(number) * _UNIT[unit or ""]
        prop = (computed.value("rotate") or "").strip()
        m = _ROTATE_PROP.match(prop)
        if m:
            total = (total or 0.0) + float(m.group(1)) * _UNIT[m.group(2) or ""]
    return None if total is None else total % 360


def svg_frame(el: rt.Element) -> tuple[geo.Point, list[geo.Point]]:
    """The marker's ``<svg>`` center and its placing points."""
    svg_el = geo.owning_svg(el)
    if svg_el is None:
        raise rt.HarnessError(
            "a .sun-marker shows its angle neither by a CSS rotate() nor "
            "as SVG geometry"
        )
    points = geo.placed_points(el)
    if not points:
        raise rt.HarnessError("an SVG .sun-marker has no placing points")
    return geo.view_center(svg_el), points


def marker_angle(frame: rt.Frame, el: rt.Element) -> float:
    rotation = css_rotation(frame, el)
    if rotation is not None:
        return rotation
    center, points = svg_frame(el)
    cx = sum(x for x, _ in points) / len(points)
    cy = sum(y for _, y in points) / len(points)
    return geo.dial_angle(center, (cx, cy))


def placed_angle(frame: rt.Frame, el: rt.Element) -> float:
    """The dial angle an icon is placed at: that of its outermost rotated
    element in the dial. An icon turned in place rotates further in, which
    leaves its place alone. Without a CSS rotation, as ``marker_angle``."""
    for node in reversed(_in_dial(el)):
        rotation = css_rotation(frame, node)
        if rotation is not None:
            return rotation
    return marker_angle(frame, el)


_COLOR_PROPS = re.compile(
    r"^(color|fill|stroke|background(-.*)?|.*-color|opacity|fill-opacity|"
    r"stroke-opacity|filter|box-shadow|text-shadow|cursor|pointer-events|"
    r"z-index|transition(-.*)?|will-change)$"
)
_GEOMETRY_ATTRS = frozenset(
    ["d", "points", "x", "y", "cx", "cy", "x1", "y1", "x2", "y2", "transform"]
)
_COLOR_VALUE = re.compile(
    r"#[0-9a-fA-F]{3,8}\b|(?:rgba?|hsla?)\([^()]*\)|var\(--[\w-]+\)"
)


def _style_signature(frame: rt.Frame, node: rt.Element) -> list[str]:
    out = []
    for pseudo in (None, "before", "after"):
        computed = frame.cascade.computed(node, pseudo)
        for prop, value in sorted(computed.resolved().items()):
            if prop.startswith("--") or _COLOR_PROPS.match(prop):
                continue
            if prop == "rotate":
                continue
            text = _ROTATE_FN.sub("", value) if prop == "transform" else value
            text = _COLOR_VALUE.sub("C", " ".join(text.split()))
            out.append(f"{pseudo or ''}::{prop}={text}")
    return out


def _shape_seen_from_center(el: rt.Element, angle: float) -> list[str]:
    """The SVG placing points turned back by the marker's own angle about
    the dial center and taken from their centroid, to the half pixel: the
    marker's shape as it would sit at 00:00."""
    if geo.owning_svg(el) is None:
        return []
    center, points = svg_frame(el)
    a = math.radians(-angle)
    turned = [
        (
            center[0]
            + (x - center[0]) * math.cos(a)
            - (y - center[1]) * math.sin(a),
            center[1]
            + (x - center[0]) * math.sin(a)
            + (y - center[1]) * math.cos(a),
        )
        for x, y in points
    ]
    mx = sum(x for x, _ in turned) / len(turned)
    my = sum(y for _, y in turned) / len(turned)
    return sorted(
        f"{round((x - mx) * 2) / 2:g},{round((y - my) * 2) / 2:g}"
        for x, y in turned
    )


def _nested_geometry(el: rt.Element, node: rt.Element) -> list[str]:
    """*node*'s geometry attributes when it lies in an ``<svg>`` inside the
    marker (an icon drawn in its own frame, turned with the marker by a CSS
    rotation): there the shape is already as it sits at 00:00. Path data is
    compared token by token."""
    svg_el = geo.owning_svg(node)
    if svg_el is None or svg_el not in list(el.iter()):
        return []
    out = []
    for k in sorted(_GEOMETRY_ATTRS & set(node.attrs)):
        tokens = re.findall(r"[A-Za-z]|" + _NUMBER, node.attrs[k])
        out.append(f"{k}=" + " ".join(tokens))
    return out


def appearance(frame: rt.Frame, el: rt.Element) -> tuple[str, ...]:
    """What tells a marker apart without colour: per element of its
    subtree, its tag, its own text, its non-geometry attributes (classes,
    ids, ``data-*`` and tooltips aside, as they paint nothing), the
    geometry of an icon ``<svg>`` drawn inside it, and its non-colour
    declarations; then its SVG shape seen from the center."""
    out: list[str] = []
    for node in el.iter():
        if node.tag == "title":
            continue
        own = " ".join(
            "".join(c for c in node.children if isinstance(c, str)).split()
        )
        attrs = sorted(
            f"{k}={v}"
            for k, v in node.attrs.items()
            if k not in _GEOMETRY_ATTRS
            and k not in ("class", "id", "style", "title")
            and not k.startswith("data-")
        )
        out.append(f"<{node.tag}> {own!r} {attrs}")
        out.extend(_nested_geometry(el, node))
        out.extend(_style_signature(frame, node))
    out.extend(_shape_seen_from_center(el, marker_angle(frame, el)))
    return tuple(out)


# ---------------------------------------------------------------------------
# Markers at the dial day's sunrise and sunset
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SunDay:
    """A card set up at *now* with ``sun.sun`` as it reads then, and the
    dial day's true sunrise and sunset."""

    id: str
    day: str
    now: str
    next_rising: str
    next_setting: str
    sunrise: str
    sunset: str
    state: str = "below_horizon"

    def scenario(self, config: dict[str, object] | None = None) -> rt.Scenario:
        return scenario(
            errand_day(self.day),
            self.now,
            [fx.sun_state(self.next_rising, self.next_setting, self.state)],
            config,
        )


SUN_DAYS = [
    SunDay(
        "before_sunrise",
        "2031-02-12",
        "2031-02-12T06:00:00+01:00",
        fx.SUNRISE_UTC,
        fx.SUNSET_UTC,
        fx.SUNRISE,
        fx.SUNSET,
    ),
    SunDay(
        "between_sunrise_and_sunset",
        "2031-02-12",
        "2031-02-12T12:00:00+01:00",
        fx.NEXT_SUNRISE_UTC,
        fx.SUNSET_UTC,
        fx.SUNRISE,
        fx.SUNSET,
        "above_horizon",
    ),
    SunDay(
        "after_sunset",
        "2031-02-12",
        "2031-02-12T20:00:00+01:00",
        fx.NEXT_SUNRISE_UTC,
        fx.NEXT_SUNSET_UTC,
        fx.SUNRISE,
        fx.SUNSET,
    ),
    # The eve of the autumn change (2026-10-25, CEST to CET): tomorrow's
    # 06:50 CET sunrise is 05:50 UTC, two minutes after today's.
    SunDay(
        "autumn_change_eve_after_sunrise",
        "2026-10-24",
        "2026-10-24T12:00:00+02:00",
        "2026-10-25T05:50:14.381920+00:00",
        "2026-10-24T15:54:50.227016+00:00",
        "2026-10-24T07:48:24+02:00",
        "2026-10-24T17:54:50+02:00",
        "above_horizon",
    ),
    SunDay(
        "autumn_change_eve_after_sunset",
        "2026-10-24",
        "2026-10-24T21:00:00+02:00",
        "2026-10-25T05:50:14.381920+00:00",
        "2026-10-25T15:52:47.660412+00:00",
        "2026-10-24T07:48:24+02:00",
        "2026-10-24T17:54:50+02:00",
    ),
    # The eve of the spring change (2027-03-28, CET to CEST).
    SunDay(
        "spring_change_eve_after_sunrise",
        "2027-03-27",
        "2027-03-27T12:00:00+01:00",
        "2027-03-28T04:52:28.905133+00:00",
        "2027-03-27T17:31:06.118047+00:00",
        "2027-03-27T05:54:50+01:00",
        "2027-03-27T18:31:06+01:00",
        "above_horizon",
    ),
    SunDay(
        "spring_change_eve_after_sunset",
        "2027-03-27",
        "2027-03-27T21:00:00+01:00",
        "2027-03-28T04:52:28.905133+00:00",
        "2027-03-28T17:32:51.480216+00:00",
        "2027-03-27T05:54:50+01:00",
        "2027-03-27T18:31:06+01:00",
    ),
    # The change days themselves (25 h and 23 h). Away from a change a
    # marker a whole day off sits at the same wall-clock angle; here it is
    # an hour off.
    SunDay(
        "autumn_change_day_before_sunrise",
        "2026-10-25",
        "2026-10-25T05:00:00+01:00",
        "2026-10-25T05:49:56+00:00",
        "2026-10-25T15:50:06+00:00",
        "2026-10-25T06:49:56+01:00",
        "2026-10-25T16:50:06+01:00",
    ),
    SunDay(
        "autumn_change_day_after_sunset",
        "2026-10-25",
        "2026-10-25T20:00:00+01:00",
        "2026-10-26T05:51:45+00:00",
        "2026-10-26T15:48:03+00:00",
        "2026-10-25T06:49:56+01:00",
        "2026-10-25T16:50:06+01:00",
    ),
    SunDay(
        "spring_change_day_noon",
        "2027-03-28",
        "2027-03-28T12:00:00+02:00",
        "2027-03-29T04:48:53+00:00",
        "2027-03-28T17:32:48+00:00",
        "2027-03-28T06:51:14+02:00",
        "2027-03-28T19:32:48+02:00",
        "above_horizon",
    ),
    SunDay(
        "spring_change_day_before_jump",
        "2027-03-28",
        "2027-03-28T01:30:00+01:00",
        "2027-03-28T04:51:14+00:00",
        "2027-03-28T17:32:48+00:00",
        "2027-03-28T06:51:14+02:00",
        "2027-03-28T19:32:48+02:00",
    ),
]


def angle_failures(frame: rt.Frame, sunrise: str, sunset: str) -> list[str]:
    markers = the_markers(frame)
    out = []
    for kind, truth in (("rise", sunrise), ("set", sunset)):
        got = marker_angle(frame, markers[kind])
        want = clock_angle(truth)
        if geo.angle_gap(got, want) > ANGLE_TOLERANCE_DEG:
            out.append(
                f"{kind} marker at {got:.2f} deg ({got / 15:.3f} h), want "
                f"{want:.2f} deg ({local(truth):%H:%M}) within "
                f"{ANGLE_TOLERANCE_DEG} deg"
            )
    return out


@pytest.mark.parametrize("row", SUN_DAYS, ids=[r.id for r in SUN_DAYS])
def test_markers_sit_at_the_dial_days_sunrise_and_sunset(row: SunDay) -> None:
    """With a valid ``sun.sun`` and no ``show_sun: false``, the dial shows one
    sunrise and one sunset marker within 5 minutes (1.25 deg) of the dial day's
    sunrise and sunset in the browser's time zone, before either, between them,
    after both, on the eve of both daylight-saving changes, where tomorrow's
    wall-clock time is an hour off today's, and on both change days."""
    frame = render_ok(row.scenario())
    assert angle_failures(frame, row.sunrise, row.sunset) == []


def test_show_sun_true_shows_the_markers() -> None:
    """A card that sets ``show_sun: true`` (not ``false``) shows both markers
    where they belong."""
    row = SUN_DAYS[1]
    frame = render_ok(row.scenario({"show_sun": True}))
    assert angle_failures(frame, row.sunrise, row.sunset) == []


@pytest.mark.parametrize("fixture", fx.SUN_FIXTURES, ids=lambda f: f.id)
def test_markers_beside_rings_sit_at_sunrise_and_sunset(
    fixture: fx.Fixture,
) -> None:
    """Against the ring layout: on a 4-ring stack spanning sunrise and sunset,
    and beside wedges and zero-duration marks at sunrise and sunset, both
    markers render at the dial day's times (the browser fixture render checks
    that they cover no wedge or numeral)."""
    assert fixture.sun is not None
    frame = render_ok(fixture.scenario())
    assert angle_failures(frame, *fixture.sun) == []


@pytest.mark.parametrize(
    "row",
    [SUN_DAYS[0], SUN_DAYS[2], SUN_DAYS[4]],
    ids=lambda r: r.id,
)
def test_markers_can_be_told_apart_without_color(row: SunDay) -> None:
    """The sunrise and the sunset marker differ in shape or glyph, not only in
    colour, opacity or position."""
    frame = render_ok(row.scenario())
    markers = the_markers(frame)
    assert appearance(frame, markers["rise"]) != appearance(
        frame, markers["set"]
    )


# ---------------------------------------------------------------------------
# No markers without valid sun data, or with show_sun: false
# ---------------------------------------------------------------------------

CONTROL = SUN_DAYS[0]
VALID_SUN = fx.sun_state(CONTROL.next_rising, CONTROL.next_setting)


@dataclass(frozen=True)
class NoSun:
    id: str
    states: tuple[rt.State, ...]
    config: dict[str, object]


NO_SUN = [
    NoSun("no_sun_entity", (), {}),
    NoSun(
        "sun_unavailable",
        (rt.State(fx.SUN_ENTITY, "unavailable", '{"friendly_name": "Sun"}'),),
        {},
    ),
    NoSun(
        "rising_missing",
        (
            fx.sun_state(
                CONTROL.next_rising, CONTROL.next_setting, omit=["next_rising"]
            ),
        ),
        {},
    ),
    NoSun(
        "setting_missing",
        (
            fx.sun_state(
                CONTROL.next_rising, CONTROL.next_setting, omit=["next_setting"]
            ),
        ),
        {},
    ),
    NoSun(
        "rising_not_a_timestamp",
        (fx.sun_state("soon after dawn", CONTROL.next_setting),),
        {},
    ),
    NoSun("setting_empty", (fx.sun_state(CONTROL.next_rising, ""),), {}),
    # new Date(null) is the 1970 epoch, a valid Date.
    NoSun("rising_null", (fx.sun_state(None, CONTROL.next_setting),), {}),
    NoSun(
        "setting_month_13",
        (fx.sun_state(CONTROL.next_rising, "2031-13-12T16:12:46+00:00"),),
        {},
    ),
    # The browser's Date parser alone reads "Sunday 5" as 2001-05-01 and
    # rolls February 30 over into March 2, which steps back onto the dial
    # day.
    NoSun(
        "rising_lenient_date",
        (fx.sun_state("Sunday 5", CONTROL.next_setting),),
        {},
    ),
    NoSun(
        "setting_february_30",
        (fx.sun_state(CONTROL.next_rising, "2031-02-30T16:12:46+00:00"),),
        {},
    ),
    NoSun("show_sun_false", (VALID_SUN,), {"show_sun": False}),
]


def _serialise(el: rt.Element) -> str:
    attrs = " ".join(f'{k}="{v}"' for k, v in sorted(el.attrs.items()))
    inner = "".join(
        _serialise(c) if isinstance(c, rt.Element) else " ".join(c.split())
        for c in el.children
    )
    return f"<{el.tag} {attrs}>{inner}</{el.tag}>"


def events_rendering(frame: rt.Frame) -> list[str]:
    """Every event wedge, transit wedge, "+N" mark and all-day badge as
    rendered (element trees with their attributes and text)."""
    kinds = {"event", rt.OVERFLOW_MARK_CLASS, "full-day-event"}
    out = []
    for el in frame.root.iter():
        if el.is_host or not (kinds & el.classes):
            continue
        if any(kinds & a.classes for a in el.chain()[1:]):
            continue
        out.append(_serialise(el))
    return out


@pytest.mark.parametrize("row", NO_SUN, ids=[r.id for r in NO_SUN])
def test_no_markers_without_valid_sun_data_and_events_unchanged(
    row: NoSun,
) -> None:
    """When ``sun.sun`` is missing, its rising or setting attribute is missing
    or not a valid timestamp, or the card sets ``show_sun: false``, no sun
    markers render, the card renders without error, and its events render
    exactly as with ``show_sun: false``. The control (same day, valid
    ``sun.sun``) shows both markers, so the absence is the card's decision, not
    a card that draws none."""
    calendars = errand_day(CONTROL.day)
    control = render_ok(scenario(calendars, CONTROL.now, [VALID_SUN]))
    assert {k: len(v) for k, v in markers_by_kind(control).items()} == {
        "rise": 1,
        "set": 1,
    }, "control: a valid sun.sun shows no sunrise and sunset markers"
    frame = render_ok(scenario(calendars, CONTROL.now, row.states, row.config))
    assert frame.sun_markers == []
    hidden = render_ok(
        scenario(calendars, CONTROL.now, row.states, {"show_sun": False})
    )
    assert events_rendering(frame) != []
    assert events_rendering(frame) == events_rendering(hidden)


def test_ring_layout_renders_the_same_without_sun_data() -> None:
    """Against the ring layout: on the 4-ring stack, a card with no ``sun.sun``
    renders its events exactly as with ``show_sun: false``, and with a valid
    ``sun.sun`` it shows markers (the control)."""
    fixture = fx.SUN_FOUR_RINGS
    shown = render_ok(fixture.scenario())
    assert len(shown.sun_markers) == 2, "control: no markers on the stack"
    bare = render_ok(scenario(fixture.calendars, fixture.now, ()))
    hidden = render_ok(
        scenario(fixture.calendars, fixture.now, (), {"show_sun": False})
    )
    assert bare.sun_markers == []
    assert events_rendering(bare) == events_rendering(hidden)


# ---------------------------------------------------------------------------
# The instruments, on hand-written markup
# ---------------------------------------------------------------------------

_SELF_TEST_CSS = """
:host { --dark: #252526; }
.outer-clock { background: var(--dark); }
.sun-marker { position: absolute; height: 100%; width: 4px; }
.sun-marker.rise::before { content: "\\25B2"; color: gold; }
.sun-marker.set::before { content: "\\25B2"; color: purple; }
.sun-marker.down::before { content: "\\25BC"; }
"""


def _frame(markup: str) -> rt.Frame:
    return rt.Frame(
        "2031-02-12T06:00:00+01:00",
        None,
        rt.parse_html(markup),
        rt.parse_stylesheet(_SELF_TEST_CSS),
    )


def _pair(frame: rt.Frame) -> tuple[rt.Element, rt.Element]:
    markers = {m.attrs["data-kind"]: m for m in frame.sun_markers}
    return markers["rise"], markers["set"]


def test_instrument_reads_css_and_svg_marker_angles() -> None:
    """The angle reader takes a CSS rotation (summed with an ancestor's)
    and, without one, SVG geometry about the viewBox center under a
    ``transform`` attribute."""
    css = _frame(
        '<div class="outer-clock"><div style="transform: rotate(10deg)">'
        '<div class="sun-marker rise" data-kind="rise" '
        'style="transform: rotate(103.5deg)"></div></div>'
        '<svg viewBox="0 0 380 380"><g class="sun-marker" data-kind="set" '
        'transform="rotate(90 190 190)"><circle cx="190" cy="30" r="4">'
        "</circle></g></svg></div>"
    )
    rise, sunset = _pair(css)
    assert marker_angle(css, rise) == pytest.approx(113.5)
    assert marker_angle(css, sunset) == pytest.approx(90.0)
    path = _frame(
        '<div class="outer-clock"><svg viewBox="0 0 380 380">'
        '<path class="sun-marker" data-kind="rise" '
        'd="M 30 186 L 22 190 L 30 194 Z"></path></svg></div>'
    )
    (marker,) = path.sun_markers
    assert marker_angle(path, marker) == pytest.approx(270.0, abs=0.5)


def test_instrument_tells_shapes_apart_but_not_colors() -> None:
    """The appearance signature ignores colour and position: two markers
    that differ only in colour and angle look the same; a different glyph,
    or an SVG arrow pointing inward instead of outward, looks different."""
    same = _frame(
        '<div class="outer-clock">'
        '<div class="sun-marker rise" data-kind="rise" '
        'style="transform: rotate(110deg)"></div>'
        '<div class="sun-marker set" data-kind="set" '
        'style="transform: rotate(260deg)"></div></div>'
    )
    rise, sunset = _pair(same)
    assert appearance(same, rise) == appearance(same, sunset)
    glyph = _frame(
        '<div class="outer-clock">'
        '<div class="sun-marker rise" data-kind="rise" '
        'style="transform: rotate(110deg)"></div>'
        '<div class="sun-marker set down" data-kind="set" '
        'style="transform: rotate(260deg)"></div></div>'
    )
    rise, sunset = _pair(glyph)
    assert appearance(glyph, rise) != appearance(glyph, sunset)

    def arrow(kind: str, angle: float, tip_out: bool) -> str:
        base, tip = (176, 184) if tip_out else (184, 176)
        pts = [(-4, base), (0, tip), (4, base)]
        a = math.radians(angle)
        placed = [
            (
                190 + x * math.cos(a) + r * math.sin(a),
                190 + x * math.sin(a) - r * math.cos(a),
            )
            for x, r in pts
        ]
        d = "M " + " L ".join(f"{x:.2f} {y:.2f}" for x, y in placed) + " Z"
        return f'<path class="sun-marker" data-kind="{kind}" d="{d}"></path>'

    def svg(*paths: str) -> rt.Frame:
        return _frame(
            '<div class="outer-clock"><svg viewBox="0 0 380 380">'
            + "".join(paths)
            + "</svg></div>"
        )

    moved = svg(arrow("rise", 110, True), arrow("set", 260, True))
    rise, sunset = _pair(moved)
    assert marker_angle(moved, rise) == pytest.approx(110, abs=0.5)
    assert appearance(moved, rise) == appearance(moved, sunset)
    flipped = svg(arrow("rise", 110, True), arrow("set", 260, False))
    rise, sunset = _pair(flipped)
    assert appearance(flipped, rise) != appearance(flipped, sunset)


def test_instrument_tells_nested_icon_shapes_apart() -> None:
    """Icons drawn in their own ``<svg>`` inside CSS-rotated markers (the
    sunset-up and sunset-down icons, told apart only by their path data under
    ``data-*`` names): different paths look different, the same path in another
    spelling and at another angle looks the same."""

    def marker(kind: str, angle: float, d: str) -> str:
        return (
            f'<div class="sun-marker" data-kind="{kind}" '
            f'style="transform: rotate({angle}deg)"><svg viewBox="0 0 24 24" '
            f'data-icon="mdi:fixture-{kind}"><path d="{d}"></path></svg></div>'
        )

    up = "M12,2L15,6H9Z"
    down = "M12,6L15,2H9Z"
    told = _frame(
        f'<div class="outer-clock">{marker("rise", 110, up)}'
        f"{marker('set', 260, down)}</div>"
    )
    rise, sunset = _pair(told)
    assert appearance(told, rise) != appearance(told, sunset)
    same = _frame(
        f'<div class="outer-clock">{marker("rise", 110, up)}'
        f"{marker('set', 260, 'M 12 2 L 15 6 H 9 Z')}</div>"
    )
    rise, sunset = _pair(same)
    assert appearance(same, rise) == appearance(same, sunset)
