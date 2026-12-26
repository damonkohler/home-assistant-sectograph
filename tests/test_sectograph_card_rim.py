"""The day and night rim of the sectograph card (``custom:sectograph-card``).

The rim is the band of the dial outside the hour numerals. Day runs from
sunrise to sunset, night from dusk to dawn, and twilight covers dawn to sunrise
and sunset to dusk, all the dial day's times from ``sun.sun``. The rim's
contrast with the tick marks and sun icons, its cover and the 1.5:1 day/night
separation as painted are checked by the browser fixture render
(``tests/sectograph_fixture_render.mjs``); the separation is also checked here
on the declared colours, as are the day colour's warmth and, as a backstop to
the browser render's paint-order check, the rim's place beneath the ticks and
sun markers in document order.

``sun.sun`` carries ``next_dawn``, ``next_rising``, ``next_setting`` and
``next_dusk`` (UTC ISO), each already tomorrow's once today's has passed. Every
row states the dial day's true times (civil dawn and dusk from the NOAA solar
equations for central Berlin), which move by about two minutes a day; across a
daylight-saving change tomorrow's wall-clock time is an hour away from today's,
so only the card's absolute 24-hour back-stepping places them within 5 minutes.

What the card must expose:

* the rim is painted by one or more ``.rim`` elements inside the dial
  (``.outer-clock``); with no visible ``.rim`` painting a colour, the rim
  is uncoloured;
* a ``.rim`` element's colour at a dial angle is readable in one of two
  ways: a ``conic-gradient()`` layer of its background (or of its
  ``::before``/``::after``), turned by any CSS ``rotate()`` on it and its
  ancestors in the dial; or, for an SVG ``.rim`` (a shape, or a group of
  shapes, inside an ``<svg>``), each ``<path>``'s fill over the arc it
  covers about the ``viewBox`` center (a gradient as many thin segments).
  Where several paint one angle, the last in document order (and
  ``::after`` over ``::before`` over the element) wins. Colours are
  composited at their opacity over the dial.

Angles are degrees clockwise from 00:00 at the top; 5 minutes is 1.25
degrees.
"""

from __future__ import annotations

import math
import re
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_runtime as rt
from tests import test_sectograph_card_refresh as refresh
from tests import test_sectograph_card_sun as sun

RIM_CLASS = "rim"
STEP_DEG = 0.25
TOLERANCE_DEG = 1.25
# Two colours are "the same" when every channel is within this (0..255).
SAME_CHANNEL = 2.0
DAY_NIGHT_CONTRAST = 1.5
# A gradient moves one way: its progress may step back by at most this.
PROGRESS_SLACK = 0.02

Painter = Callable[[float], rt.Color | None]


# ---------------------------------------------------------------------------
# Reading the rim
# ---------------------------------------------------------------------------


def rim_elements(frame: rt.Frame) -> list[rt.Element]:
    """The visible ``.rim`` elements inside the dial, in document order."""
    return [
        el
        for el in frame.root.iter()
        if not el.is_host
        and RIM_CLASS in el.classes
        and frame.visible(el)
        and any("outer-clock" in n.classes for n in el.chain())
    ]


_ANGLE = re.compile(
    r"^([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)(deg|grad|rad|turn|%)?$", re.I
)
_TO_DEG = {
    "deg": 1.0,
    "grad": 0.9,
    "rad": 180 / math.pi,
    "turn": 360.0,
    "%": 3.6,
}


def parse_angle(text: str) -> float:
    """A CSS angle or percentage of a turn, in degrees (``0`` unitless)."""
    m = _ANGLE.match(rt.eval_calc(text.strip()).strip())
    if not m:
        raise rt.HarnessError(f"not a conic-gradient angle: {text!r}")
    number, unit = float(m.group(1)), (m.group(2) or "").lower()
    if not unit:
        if number != 0:
            raise rt.HarnessError(f"unitless angle {text!r}")
        return 0.0
    return number * _TO_DEG[unit]


@dataclass(frozen=True)
class Conic:
    """A conic gradient: its ``from`` angle and its stops (colour, degrees
    from ``from``), positions fixed up as CSS Images 3 does."""

    start: float
    stops: tuple[tuple[rt.Color, float], ...]

    def color(self, angle: float) -> rt.Color:
        """The colour at dial *angle* (premultiplied interpolation)."""
        x = (angle - self.start) % 360
        stops = self.stops
        if x <= stops[0][1]:
            return stops[0][0]
        for (c0, p0), (c1, p1) in zip(stops, stops[1:], strict=False):
            if x < p1 or (x == p1 and p0 == p1):
                if p1 == p0:
                    return c1
                t = (x - p0) / (p1 - p0)
                return _mix(c0, c1, t)
        return stops[-1][0]


def _mix(a: rt.Color, b: rt.Color, t: float) -> rt.Color:
    alpha = a.a + (b.a - a.a) * t
    if alpha == 0:
        return rt.Color(0, 0, 0, 0)

    def ch(x: float, y: float) -> float:
        return (x * a.a + (y * b.a - x * a.a) * t) / alpha

    return rt.Color(ch(a.r, b.r), ch(a.g, b.g), ch(a.b, b.b), alpha)


def parse_conic(image: str) -> Conic | None:
    """The first ``conic-gradient()`` layer of a ``background-image``."""
    for layer in rt.split_top(image, ","):
        layer = layer.strip()
        if layer.lower().startswith("repeating-conic-gradient("):
            raise rt.HarnessError("repeating-conic-gradient is not read")
        if not layer.lower().startswith("conic-gradient("):
            continue
        inner, _ = rt._paren_arg(layer, layer.index("("))
        parts = [p.strip() for p in rt.split_top(inner, ",")]
        start = 0.0
        if parts and rt.parse_color(rt.split_top(parts[0], " ")[0]) is None:
            prelude = parts.pop(0)
            m = re.match(r"^from\s+(\S+)", prelude, re.I)
            if m:
                start = parse_angle(m.group(1))
            at = re.search(r"\bat\s+(.*)$", prelude, re.I)
            if at and at.group(1).strip().lower() not in (
                "center",
                "center center",
                "50% 50%",
            ):
                raise rt.HarnessError(f"off-center conic {prelude!r}")
        raw: list[tuple[rt.Color, float | None]] = []
        for part in parts:
            tokens = [t for t in rt.split_top(part, " ") if t.strip()]
            color = rt.parse_color(tokens[0]) if tokens else None
            if color is None:
                raise rt.HarnessError(f"conic colour hint not read: {part!r}")
            positions = [parse_angle(t) for t in tokens[1:]]
            if not positions:
                raw.append((color, None))
            for p in positions[:2]:
                raw.append((color, p))
        if len(raw) < 2:
            raise rt.HarnessError(f"conic gradient with one stop: {layer!r}")
        return Conic(start, _fix_positions(raw))
    return None


def _fix_positions(
    raw: Sequence[tuple[rt.Color, float | None]],
) -> tuple[tuple[rt.Color, float], ...]:
    pos: list[float | None] = [p for _, p in raw]
    if pos[0] is None:
        pos[0] = 0.0
    if pos[-1] is None:
        pos[-1] = 360.0
    highest = -math.inf
    for i, p in enumerate(pos):
        if p is not None:
            highest = max(highest, p)
            pos[i] = highest
    i = 0
    while i < len(pos):
        if pos[i] is not None:
            i += 1
            continue
        j = i
        while pos[j] is None:
            j += 1
        lo, hi = pos[i - 1], pos[j]
        assert lo is not None and hi is not None
        for k in range(i, j):
            pos[k] = lo + (hi - lo) * (k - i + 1) / (j - i + 1)
        i = j
    return tuple(
        (color, p)
        for (color, _), p in zip(raw, pos, strict=True)
        if p is not None
    )


def _css_painters(frame: rt.Frame, el: rt.Element) -> list[Painter]:
    """*el*'s conic-gradient layers, bottom first (element, ::before,
    ::after), each composited over the dial."""
    rotation = sun.css_rotation(frame, el) or 0.0
    group = frame.paint_group(el)
    out: list[Painter] = []
    for pseudo in (None, "before", "after"):
        c = frame.cascade.computed(el, pseudo)
        if pseudo is not None and c.raw("content") is None:
            continue
        image, _ = rt.background_of(c)
        if not image or image == "none":
            continue
        parsed = parse_conic(image)
        if parsed is None:
            continue
        layer: Conic = parsed
        opacity = group.opacity * (
            rt._opacity(c.value("opacity")) if pseudo else 1.0
        )
        paint = rt.Paint(rt.WHITE, opacity, group.filters, group.backdrop)

        def painter(
            angle: float, conic: Conic = layer, paint: rt.Paint = paint
        ) -> rt.Color | None:
            color = conic.color(angle - rotation)
            return paint.render(color) if color.a > 0 else None

        out.append(painter)
    return out


def _svg_painters(frame: rt.Frame, el: rt.Element) -> list[Painter]:
    """Each painted ``<path>`` of an SVG ``.rim``: its fill over its arcs."""
    out: list[Painter] = []
    for path in geo.painted_paths(el):
        paint = frame.paint(path)
        if paint is None or paint.fill.a <= 0:
            continue
        arcs = geo.dial_arcs(path)
        color = paint.rendered

        def painter(
            angle: float,
            arcs: list[tuple[float, float]] = arcs,
            color: rt.Color = color,
        ) -> rt.Color | None:
            return color if any(in_arc(angle, a, b) for a, b in arcs) else None

        out.append(painter)
    return out


def rim_painters(frame: rt.Frame) -> list[Painter]:
    """What paints the rim, bottom first."""
    out: list[Painter] = []
    for el in rim_elements(frame):
        if geo.owning_svg(el) is not None and el.tag != "svg":
            out += _svg_painters(frame, el)
        else:
            out += _css_painters(frame, el)
    return out


def rim_profile(frame: rt.Frame) -> list[tuple[float, rt.Color | None]]:
    """The rim's colour every ``STEP_DEG`` round the dial (``None`` where
    nothing paints it)."""
    painters = rim_painters(frame)
    out = []
    for k in range(round(360 / STEP_DEG)):
        angle = k * STEP_DEG
        color = None
        for painter in reversed(painters):
            color = painter(angle)
            if color is not None:
                break
        out.append((angle, color))
    return out


# ---------------------------------------------------------------------------
# What the rim must show
# ---------------------------------------------------------------------------


def in_arc(angle: float, start: float, end: float) -> bool:
    """*angle* lies in the arc *start*..*end* (``end`` may pass 360)."""
    a = angle % 360
    return start <= a <= end or start <= a + 360 <= end


def same(a: rt.Color, b: rt.Color) -> bool:
    return max(abs(a.r - b.r), abs(a.g - b.g), abs(a.b - b.b)) <= SAME_CHANNEL


def median_color(colors: Sequence[rt.Color]) -> rt.Color:
    return rt.Color(
        statistics.median(c.r for c in colors),
        statistics.median(c.g for c in colors),
        statistics.median(c.b for c in colors),
    )


def progress(c: rt.Color, night: rt.Color, day: rt.Color) -> float:
    """How far *c* lies from *night* toward *day* (0 at night, 1 at day)."""
    d = (day.r - night.r, day.g - night.g, day.b - night.b)
    v = (c.r - night.r, c.g - night.g, c.b - night.b)
    norm = sum(x * x for x in d)
    return sum(x * y for x, y in zip(v, d, strict=True)) / norm if norm else 0.0


def _describe(c: rt.Color | None) -> str:
    return "nothing" if c is None else c.hex()


def _arc_samples(
    profile: Sequence[tuple[float, rt.Color | None]], start: float, end: float
) -> list[tuple[float, rt.Color | None]]:
    """Samples strictly inside *start*..*end* by ``TOLERANCE_DEG``, in
    order from *start*."""
    lo, hi = start + TOLERANCE_DEG, end - TOLERANCE_DEG
    picked = []
    for angle, color in profile:
        a = angle if angle >= lo else angle + 360
        if lo <= a <= hi:
            picked.append((a, color))
    return sorted(picked, key=lambda s: s[0])


def _steady(
    name: str,
    samples: Sequence[tuple[float, rt.Color | None]],
) -> tuple[rt.Color | None, list[str]]:
    """The one colour a stretch shows, or why it shows none."""
    colors = [c for _, c in samples if c is not None]
    if not samples:
        return None, [f"no {name} samples"]
    if len(colors) < len(samples):
        bare = [a % 360 for a, c in samples if c is None]
        return None, [
            f"the rim paints nothing over {len(bare)} {name} samples "
            f"(first at {bare[0]:.2f} deg)"
        ]
    color = median_color(colors)
    off = [
        (a % 360, c) for a, c in samples if c is not None and not same(c, color)
    ]
    if off:
        return color, [
            f"{name} is not one colour: {color.hex()} but "
            + ", ".join(f"{c.hex()} at {a:.2f} deg" for a, c in off[:4])
        ]
    return color, []


def _gradient(
    name: str,
    samples: Sequence[tuple[float, rt.Color | None]],
    night: rt.Color,
    day: rt.Color,
    rising: bool,
) -> list[str]:
    """A twilight stretch: every sample between night and day (neither of
    them), moving one way."""
    out = []
    last = None
    for angle, color in samples:
        a = angle % 360
        if color is None:
            out.append(f"{name}: the rim paints nothing at {a:.2f} deg")
            continue
        if same(color, night) or same(color, day):
            which = "night" if same(color, night) else "day"
            out.append(f"{name}: {which} colour {color.hex()} at {a:.2f} deg")
            continue
        t = progress(color, night, day)
        if not 0 < t < 1:
            out.append(f"{name}: {color.hex()} at {a:.2f} deg is not between")
        if last is not None:
            back = last - t if rising else t - last
            if back > PROGRESS_SLACK:
                out.append(f"{name}: the gradient turns back at {a:.2f} deg")
        last = t
    return out[:6]


@dataclass(frozen=True)
class Sky:
    """The dial day's true dawn, sunrise, sunset and dusk (ISO); dawn and
    dusk are ``None`` when the rim must switch at sunrise and sunset."""

    rise: str
    set: str
    dawn: str | None = None
    dusk: str | None = None


def rim_failures(frame: rt.Frame, sky: Sky) -> list[str]:
    """Day and night colours where they belong, a gradient across each twilight
    stretch (or none, when *sky* has no dawn and dusk), each boundary within 5
    minutes, and a day/night contrast of at least 1.5:1."""
    profile = rim_profile(frame)
    if all(c is None for _, c in profile):
        return ["the rim is not colored (no .rim paints a colour)"]
    rise, set_ = sun.clock_angle(sky.rise), sun.clock_angle(sky.set)
    if sky.dawn is None or sky.dusk is None:
        night_start, night_end = set_, rise + 360
    else:
        night_start = sun.clock_angle(sky.dusk)
        night_end = sun.clock_angle(sky.dawn) + 360
    day, out = _steady("day", _arc_samples(profile, rise, set_))
    night, night_out = _steady(
        "night", _arc_samples(profile, night_start, night_end)
    )
    out += night_out
    if day is None or night is None:
        return out
    ratio = rt.contrast(day, night)
    if ratio < DAY_NIGHT_CONTRAST:
        out.append(
            f"day {day.hex()} and night {night.hex()} contrast "
            f"{ratio:.2f}:1, under {DAY_NIGHT_CONTRAST}:1"
        )
    if sky.dawn is not None and sky.dusk is not None:
        dawn, dusk = sun.clock_angle(sky.dawn), sun.clock_angle(sky.dusk)
        out += _gradient(
            "dawn twilight", _arc_samples(profile, dawn, rise), night, day, True
        )
        out += _gradient(
            "dusk twilight",
            _arc_samples(profile, set_, dusk),
            night,
            day,
            False,
        )
    return out


def uncolored_failures(frame: rt.Frame) -> list[str]:
    """The dial stays dark and uncoloured: no ``.rim`` paints anything but
    the dial's own colour, and the dial keeps its plain dark background."""
    (dial,) = frame.dials
    image, color = rt.background_of(frame.cascade.computed(dial))
    out = []
    if image not in (None, "none"):
        out.append(f"the dial paints {image!r}")
    dark = rt.parse_color(color or "")
    if dark is None or not same(dark, rt.Color(0x25, 0x25, 0x26)):
        out.append(f"the dial's background is {color!r}, not the dark #252526")
    painted = [
        (a, c)
        for a, c in rim_profile(frame)
        if c is not None and not same(c, frame.backdrop(dial))
    ]
    if painted:
        a, c = painted[0]
        out.append(
            f"the rim is colored: {c.hex()} at {a:.2f} deg "
            f"({len(painted)} samples)"
        )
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
# A day colour, a night colour and twilight between them
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("row", SKY_DAYS, ids=[r.id for r in SKY_DAYS])
def test_rim_shows_day_night_and_twilight_gradients(row: SkyDay) -> None:
    """With valid dawn, rising, setting and dusk in that order, the rim shows
    one day colour from sunrise to sunset and one night colour from dusk to
    dawn, a gradient across each twilight stretch, each boundary within 5
    minutes, at least 1.5:1 apart; before dawn, in each twilight, by day and at
    night, on the eves of both daylight-saving changes and on both change
    days."""
    frame = sun.render_ok(errand_scenario(row.now, row.state))
    assert rim_failures(frame, row.sky) == []


# ---------------------------------------------------------------------------
# No twilight, or no rim at all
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
def test_without_usable_twilight_the_rim_switches_at_sunrise_and_sunset(
    row: Fallback,
) -> None:
    """When dawn or dusk is missing, invalid or out of order but rising and
    setting are valid, the rim switches between day and night at sunrise and
    sunset (within 5 minutes) with no gradient; the control, with both valid,
    shows its twilight gradients."""
    assert rim_failures(_control(), FEB) == [], "control: no twilight rim"
    frame = sun.render_ok(errand_scenario(NOON, row.state))
    assert rim_failures(frame, Sky(fx.SUNRISE, fx.SUNSET)) == []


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
def test_without_rising_or_setting_the_rim_is_uncolored(row: Bare) -> None:
    """When rising or setting is missing or invalid, or the card sets
    ``show_sun: false``, the rim is the dark, uncoloured dial, even with valid
    dawn and dusk. The control (all four valid) shows a coloured rim, so the
    absence is the card's decision, not a card that draws no rim."""
    assert rim_failures(_control(), FEB) == [], "control: no twilight rim"
    frame = sun.render_ok(errand_scenario(NOON, row.state, row.config))
    assert uncolored_failures(frame) == []


# ---------------------------------------------------------------------------
# The day colour, and the rim beneath the ticks and sun icons
# ---------------------------------------------------------------------------

# The rim is a warm light arc from sunrise to sunset and dark blue for
# night (the 3:1 contrast of the ticks and icons over it rules out a light
# one). Warm is an HSL hue from red-orange to yellow, saturated enough for
# the hue to show (the colour tests' 0.35).
WARM_HUE_DEG = (20.0, 60.0)
MIN_HUE_SATURATION = 0.35
# The day colour differs from the transit wedges' orange in lightness.
TRANSIT_CONTRAST = 1.5


def test_the_day_colour_is_warm_and_unlike_the_transit_orange() -> None:
    """The rim's day colour has an HSL hue of 20 to 60 degrees at a saturation
    of at least 0.35, and differs from the transit wedges' orange
    (``--transit``) by a WCAG contrast of at least 1.5:1. A blue day fails."""
    frame = _control()
    rise, set_ = sun.clock_angle(fx.SUNRISE), sun.clock_angle(fx.SUNSET)
    day, out = _steady("day", _arc_samples(rim_profile(frame), rise, set_))
    assert out == [] and day is not None, out
    hue, saturation, _ = rt.hsl(day)
    lo, hi = WARM_HUE_DEG
    assert lo <= hue <= hi and saturation >= MIN_HUE_SATURATION, (
        f"the day colour {rt.describe_color(day)} is not warm"
    )
    text = frame.cascade.computed(frame.root).custom.get("--transit")
    transit = rt.parse_color(text) if text else None
    assert transit is not None, "the card declares no --transit colour"
    ratio = rt.contrast(day, transit)
    assert ratio >= TRANSIT_CONTRAST, (
        f"the day colour {rt.describe_color(day)} against transit "
        f"{rt.describe_color(transit)}: {ratio:.2f}:1"
    )


def _z_index_lifts(value: str | None) -> bool:
    """A ``z-index`` that paints its element over later siblings' layer
    (zero or positive); ``auto``, unset and negative do not."""
    if value is None or value.strip() == "auto":
        return False
    return not value.strip().startswith("-")


def test_the_rim_paints_beneath_the_ticks_and_sun_icons() -> None:
    """Inside the dial every ``.rim`` comes before every tick mark
    (``.marking``) and sun marker in document order, and no ``.rim`` sets a
    ``z-index`` that lifts it over them, so the ticks and icons paint over the
    rim."""
    frame = _control()
    order = {id(el): n for n, el in enumerate(frame.root.iter())}
    rims = rim_elements(frame)
    assert rims, "control: no rim"
    above = [
        el
        for el in frame.root.iter()
        if ("marking" in el.classes or "sun-marker" in el.classes)
        and frame.visible(el)
    ]
    assert any("sun-marker" in el.classes for el in above), "no sun marker"
    assert any("marking" in el.classes for el in above), "no tick mark"
    last_rim = max(order[id(el)] for el in rims)
    first_above = min(order[id(el)] for el in above)
    assert last_rim < first_above, "a .rim comes after a tick or sun marker"
    lifted = [
        el
        for el in rims
        if _z_index_lifts(frame.cascade.computed(el).value("z-index"))
    ]
    assert lifted == [], "a .rim sets a z-index over the ticks"


# ---------------------------------------------------------------------------
# The new day's rim and sun icons within a minute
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
def test_the_new_days_rim_and_sun_icons_show_within_a_minute(
    row: Rollover,
) -> None:
    """With the card left open across midnight, by 00:01 the rim and the sun
    icons show the new dial day's times (an hour later on the wall clock across
    the daylight-saving change), and just before midnight the old day's (the
    control)."""
    rendered = _rolled(row)
    assert rendered.errors() == []
    failures = []
    for at, sky in ((row.frames[1], row.old), (row.frames[-1], row.new)):
        frame = rendered.frame(at)
        failures += [f"{at}: {f}" for f in rim_failures(frame, sky)]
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


# ---------------------------------------------------------------------------
# The instruments, on hand-written markup
# ---------------------------------------------------------------------------

_DIAL_CSS = """
:host { --dark: #252526; }
.outer-clock { background: var(--dark); }
.rim { position: absolute; inset: 0; border-radius: 50%; }
"""
DAY = "#3d6a99"
NIGHT = "#10142a"


def conic_for(sky: Sky, shift: float = 0.0, *, hard: bool = False) -> str:
    """A ``conic-gradient`` showing *sky* (every boundary moved *shift*
    degrees; twilight as a hard switch at its midpoint when *hard*)."""
    rise = sun.clock_angle(sky.rise) + shift
    set_ = sun.clock_angle(sky.set) + shift
    if sky.dawn is None or sky.dusk is None:
        return (
            f"conic-gradient({NIGHT} 0deg {rise:.3f}deg, {DAY} {rise:.3f}deg "
            f"{set_:.3f}deg, {NIGHT} {set_:.3f}deg)"
        )
    dawn = sun.clock_angle(sky.dawn) + shift
    dusk = sun.clock_angle(sky.dusk) + shift
    if hard:
        m1, m2 = (dawn + rise) / 2, (set_ + dusk) / 2
        return (
            f"conic-gradient({NIGHT} 0deg {m1:.3f}deg, {DAY} {m1:.3f}deg "
            f"{m2:.3f}deg, {NIGHT} {m2:.3f}deg)"
        )
    return (
        f"conic-gradient({NIGHT} {dawn:.3f}deg, {DAY} {rise:.3f}deg "
        f"{set_:.3f}deg, {NIGHT} {dusk:.3f}deg)"
    )


def _frame(markup: str, css: str = _DIAL_CSS) -> rt.Frame:
    return rt.Frame(
        "2031-02-12T12:00:00+01:00",
        None,
        rt.parse_html(markup),
        rt.parse_stylesheet(css),
    )


def _dial(rim: str) -> rt.Frame:
    return _frame(f'<div class="outer-clock">{rim}</div>')


def _css_rim(image: str, style: str = "") -> rt.Frame:
    return _dial(f'<div class="rim" style="background: {image};{style}"></div>')


def test_instrument_reads_a_conic_rim_with_its_from_angle_and_rotation() -> (
    None
):
    """The reader takes a conic gradient's stops, its ``from`` angle and a
    CSS rotation (summed with an ancestor's), and composites at the
    element's opacity over the dial."""
    plain = _css_rim(f"conic-gradient({NIGHT} 90deg, {DAY} 90deg 180deg)")
    profile = dict(rim_profile(plain))
    assert profile[45.0] is not None and profile[45.0].hex() == NIGHT
    assert profile[120.0] is not None and profile[120.0].hex() == DAY
    turned = _dial(
        '<div style="transform: rotate(10deg)"><div class="rim" style="'
        f"background: conic-gradient(from 20deg, {NIGHT} 90deg, {DAY} 90deg "
        '180deg); transform: rotate(5deg)"></div></div>'
    )
    profile = dict(rim_profile(turned))
    # 90deg after "from 20deg", turned 15deg: the switch is at 125deg.
    assert profile[124.0] is not None and profile[124.0].hex() == NIGHT
    assert profile[126.0] is not None and profile[126.0].hex() == DAY
    faded = _css_rim(f"conic-gradient({DAY} 0deg, {DAY})", " opacity: 0.5")
    color = dict(rim_profile(faded))[0.0]
    day = rt.parse_color(DAY)
    assert color is not None and day is not None
    assert same(color, rt.composite(day, 0.5, _dark()))


def _dark() -> rt.Color:
    color = rt.parse_color("#252526")
    assert color is not None
    return color


def test_instrument_reads_an_svg_rim_of_arc_segments() -> None:
    """The reader takes an SVG ``.rim``'s paths, each filling the arc it
    covers about the ``viewBox`` center."""

    def sector(a0: float, a1: float, fill: str) -> str:
        def pt(r: float, a: float) -> str:
            rad = math.radians(a)
            return (
                f"{190 + r * math.sin(rad):.3f} {190 - r * math.cos(rad):.3f}"
            )

        large = 1 if a1 - a0 > 180 else 0
        return (
            f'<path fill="{fill}" d="M {pt(190, a0)} A 190 190 0 {large} 1 '
            f"{pt(190, a1)} L {pt(170, a1)} A 170 170 0 {large} 0 "
            f'{pt(170, a0)} Z"></path>'
        )

    frame = _dial(
        '<svg viewBox="0 0 380 380"><g class="rim">'
        + sector(0, 100, NIGHT)
        + sector(100, 260, DAY)
        + sector(260, 359.99, NIGHT)
        + "</g></svg>"
    )
    profile = dict(rim_profile(frame))
    assert profile[50.0] is not None and profile[50.0].hex() == NIGHT
    assert profile[180.0] is not None and profile[180.0].hex() == DAY
    assert profile[300.0] is not None and profile[300.0].hex() == NIGHT


@pytest.mark.parametrize(
    ("image", "sky", "ok"),
    [
        (conic_for(FEB), FEB, True),
        # Dawn, sunrise, sunset and dusk all 8 minutes late.
        (conic_for(FEB, 2.0), FEB, False),
        # Twilight as a hard switch.
        (conic_for(FEB, hard=True), FEB, False),
        # A switch at sunrise and sunset where twilight was wanted, and a
        # gradient where a switch was wanted.
        (conic_for(Sky(fx.SUNRISE, fx.SUNSET)), FEB, False),
        (conic_for(FEB), Sky(fx.SUNRISE, fx.SUNSET), False),
        (
            conic_for(Sky(fx.SUNRISE, fx.SUNSET)),
            Sky(fx.SUNRISE, fx.SUNSET),
            True,
        ),
        # Day and night too close (about 1.2:1).
        (conic_for(FEB).replace(DAY, "#1e2440"), FEB, False),
    ],
    ids=[
        "gradient",
        "late_8_minutes",
        "hard_twilight",
        "switch_for_gradient",
        "gradient_for_switch",
        "switch",
        "low_contrast",
    ],
)
def test_instrument_judges_the_rim(image: str, sky: Sky, ok: bool) -> None:
    """The judgement passes a rim showing the sky and fails a rim 8 minutes
    late, a twilight drawn as a hard switch, a switch where a gradient belongs
    and back, and a day/night pair under 1.5:1."""
    assert (rim_failures(_css_rim(image), sky) == []) is ok


def test_instrument_tells_an_uncolored_rim_from_a_colored_one() -> None:
    """No ``.rim``, or one painting the dial's own colour, is uncolored;
    any colour on the rim does not."""
    assert uncolored_failures(_dial("")) == []
    assert (
        uncolored_failures(_css_rim("conic-gradient(#252526 0deg, #252526)"))
        == []
    )
    assert uncolored_failures(_css_rim(conic_for(FEB))) != []


def test_instrument_refuses_a_rim_it_cannot_read() -> None:
    """A colour hint or a repeating gradient fails loudly, not silently."""
    with pytest.raises(rt.HarnessError):
        rim_profile(_css_rim(f"conic-gradient({NIGHT}, 30%, {DAY})"))
    with pytest.raises(rt.HarnessError):
        rim_profile(
            _css_rim(
                f"repeating-conic-gradient({NIGHT} 0 10deg, {DAY} 0 20deg)"
            )
        )
