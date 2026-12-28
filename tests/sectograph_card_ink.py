"""The color the sectograph card shows at a point of its dial, offline.

``Ink`` composites what the card draws in SVG over the dial's own surface: the
fills and strokes of paths, circles and lines under the card's CSS, with group
opacity and gradients in user space. It reads no text, no icon and nothing
drawn with CSS boxes. A drawing it can't read fails loudly, and the browser
fixture render (``look.ink``) compares its colors with Chromium's.

A place on the dial is an angle in degrees clockwise from 00:00 at the top and
a radius in CSS pixels from the center.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from tests import sectograph_card_geometry as geo
from tests import sectograph_card_runtime as rt

# Red, green and blue (0-255, times alpha) and alpha.
Rgba = tuple[float, float, float, float]
Paint = Callable[[geo.Point], Rgba]
Cell = tuple[int, int]
Edge = tuple[geo.Point, geo.Point]
CLEAR: Rgba = (0.0, 0.0, 0.0, 0.0)
CELL_PX = 6.0
_INHERITED = (
    "fill",
    "fill-opacity",
    "stroke",
    "stroke-opacity",
    "stroke-width",
    "stroke-linecap",
)
_UNREAD = ("clip-path", "mask", "fill-rule", "stroke-dasharray", "transform")
_NOT_DRAWN = frozenset(
    ["title", "defs", "lineargradient", "foreignobject", "text"]
)


def over(top: Rgba, below: Rgba) -> Rgba:
    keep = 1 - top[3]
    return (
        top[0] + below[0] * keep,
        top[1] + below[1] * keep,
        top[2] + below[2] * keep,
        top[3] + below[3] * keep,
    )


def faded(color: Rgba, alpha: float) -> Rgba:
    r, g, b, a = color
    return (r * alpha, g * alpha, b * alpha, a * alpha)


def _rgba(color: rt.Color, alpha: float = 1.0) -> Rgba:
    return faded((color.r, color.g, color.b, 1.0), color.a * alpha)


def _ramp(stops: Sequence[tuple[float, Rgba]], at: float) -> Rgba:
    """A gradient's color *at* a share of its length."""
    if at <= stops[0][0]:
        return stops[0][1]
    for (p0, c0), (p1, c1) in pairwise(stops):
        if at < p1:
            t = (at - p0) / (p1 - p0)
            r, g, b, a = (x + (y - x) * t for x, y in zip(c0, c1, strict=True))
            return (r, g, b, a)
    return stops[-1][1]


def _length(text: str | None) -> float:
    return float((text or "0").removesuffix("px"))


@dataclass
class _Shape:
    """Outlines, *closed* or open, looked up by cells of ``CELL_PX``. An open
    line *half* wide either side ends *square* or round."""

    lines: list[geo.Polygon]
    closed: bool
    half: float
    square: bool
    rows: dict[int, list[Edge]] = field(default_factory=dict)
    cells: dict[Cell, list[Edge]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for points in self.lines:
            ring = [*points, points[0]]
            for a, b in pairwise(ring):
                for row in _cells(a[1], b[1], 0):
                    self.rows.setdefault(row, []).append((a, b))
            for a, b in pairwise(ring if self.closed else points):
                for x in _cells(a[0], b[0], self.half):
                    for y in _cells(a[1], b[1], self.half):
                        self.cells.setdefault((x, y), []).append((a, b))

    def area(self) -> set[Cell]:
        """The cells of the shape's box."""
        xs, ys = zip(*(p for line in self.lines for p in line), strict=True)
        return {
            (x, y)
            for x in _cells(min(xs), max(xs), self.half)
            for y in _cells(min(ys), max(ys), self.half)
        }

    def filled(self, p: geo.Point) -> bool:
        x, y = p
        turns = 0
        for (ax, ay), (bx, by) in self.rows.get(math.floor(y / CELL_PX), ()):
            if (ay > y) == (by > y):
                continue
            if x < (bx - ax) * (y - ay) / (by - ay) + ax:
                turns += 1 if by > ay else -1
        return turns != 0

    def stroked(self, p: geo.Point) -> bool:
        x, y = p
        # The slack closes the joints of a flattened curve.
        slack = 0.02 if self.square and not self.closed else math.inf
        for (ax, ay), (bx, by) in self.cells.get(_cell(p), ()):
            dx, dy = bx - ax, by - ay
            size = dx * dx + dy * dy
            t = ((x - ax) * dx + (y - ay) * dy) / size if size else 0.0
            if not -slack <= t <= 1 + slack:
                continue
            t = min(1.0, max(0.0, t))
            if math.hypot(x - ax - t * dx, y - ay - t * dy) <= self.half:
                return True
        return False


def _cell(p: geo.Point) -> Cell:
    return math.floor(p[0] / CELL_PX), math.floor(p[1] / CELL_PX)


def _cells(a: float, b: float, pad: float) -> range:
    low, high = min(a, b) - pad, max(a, b) + pad
    return range(math.floor(low / CELL_PX), math.floor(high / CELL_PX) + 1)


@dataclass
class _Node:
    """An element: its own paints and its children, bottom first, then its
    group's opacity. ``area`` holds the cells it may color."""

    area: set[Cell]
    paints: list[tuple[Callable[[geo.Point], bool], Paint]]
    children: list[_Node]
    opacity: float
    index: dict[Cell, list[_Node]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for child in self.children:
            self.area = self.area | child.area
            for cell in child.area:
                self.index.setdefault(cell, []).append(child)

    def at(self, p: geo.Point) -> Rgba:
        color = CLEAR
        for covers, paint in self.paints:
            if covers(p):
                color = over(paint(p), color)
        for child in self.index.get(_cell(p), ()):
            color = over(child.at(p), color)
        return faded(color, self.opacity)


class Ink:
    """What the card's SVG drawings show, less those of the classes *skip*
    (by default the hand, which crosses everything)."""

    def __init__(
        self, frame: rt.Frame, skip: Collection[str] = ("hand",)
    ) -> None:
        self.frame = frame
        self._styles: dict[tuple[object, ...], rt.Computed] = {}
        (self.dial,) = frame.dials
        self._ids = {
            e.attrs["id"]: e for e in self.dial.iter() if "id" in e.attrs
        }
        drawings = [
            el
            for el in self.dial.iter()
            if el.tag == "svg" and self._width(el) >= 60 and frame.visible(el)
        ]
        self.half = max(self._width(el) for el in drawings) / 2
        self._skip = frozenset(skip)
        self._nodes = [
            self._drawing(el) for el in sorted(drawings, key=self._level)
        ]
        self._surface = self._surface_stops()

    def surface(self, radius: float) -> rt.Color:
        """The *dial color*: the dial's own background at *radius*."""
        r, g, b, _ = _ramp(self._surface, radius / self.half)
        return rt.Color(r, g, b)

    def at(self, angle: float, radius: float, off: float = 0.0) -> rt.Color:
        """The color at a place, *off* px clockwise of it across the
        radius."""
        a = math.radians(angle)
        x = radius * math.sin(a) + off * math.cos(a)
        y = -radius * math.cos(a) + off * math.sin(a)
        plain = self.surface(math.hypot(x, y))
        color = _rgba(plain)
        for node in self._nodes:
            color = over(node.at((x, y)), color)
        return rt.Color(*color[:3])

    def bare(self, angle: float, radius: float, off: float = 0.0) -> bool:
        """Nothing but the dial's surface shows there."""
        return same(
            self.at(angle, radius, off), self.surface(math.hypot(radius, off))
        )

    # -- reading the card ---------------------------------------------------

    def _width(self, svg: rt.Element) -> float:
        """The width of a square drawing; it has a unit per px and the dial's
        center in its middle."""
        box = svg.attrs.get("viewbox") or svg.attrs.get("viewBox") or "0"
        return float(box.split()[-1])

    def _level(self, el: rt.Element) -> int:
        level = 0
        for node in el.chain():
            if node is self.dial:
                break
            raw = self.frame.cascade.computed(node).value("z-index")
            level = int(raw) if raw and raw != "auto" else level
        return level

    def _surface_stops(self) -> list[tuple[float, Rgba]]:
        """The colors from the dial's center to its edge, evenly spaced."""
        image, _ = rt.background_of(self.frame.cascade.computed(self.dial))
        shape = r"radial-gradient\(\s*closest-side,(.*)\)"
        match = re.fullmatch(shape, image or "", re.S)
        colors = rt.split_top(match[1], ",") if match else []
        found = [c for c in map(rt.parse_color, colors) if c is not None]
        if len(found) < 2 or len(found) < len(colors):
            raise rt.HarnessError(f"cannot read the dial's {image!r}")
        return [(k / (len(found) - 1), _rgba(c)) for k, c in enumerate(found)]

    def _drawing(self, svg: rt.Element) -> _Node:
        half = self._width(svg) / 2
        place = (1.0, 0.0, 0.0, 1.0, -half, -half)
        css = self.frame.cascade.computed(svg).value("transform")
        if css:
            turn = geo.parse_transform(css.replace("deg", ""))
            place = geo.multiply(turn, place)
        chain = svg.chain()
        above = chain[1 : chain.index(self.dial)]
        if any(el.classes & self._skip for el in above):
            return _Node(set(), [], [], 0)
        return self._node(svg, place, {})

    def _prop(self, el: rt.Element, name: str) -> str | None:
        """A property of *el*, its own CSS first and its attribute second.
        Alike siblings share the CSS of the first of them, since a graph may
        have hundreds of paths and no rule of the card counts children."""
        names = ("class", "style", "id", rt.RING_ATTR)
        key = (id(el.parent), el.tag, *(el.attrs.get(a) for a in names))
        if key not in self._styles:
            self._styles[key] = self.frame.cascade.computed(el)
        return self._styles[key].value(name) or el.attrs.get(name)

    def _node(
        self, el: rt.Element, place: geo.Matrix, style: dict[str, str]
    ) -> _Node:
        """*el* in a group whose inherited *style* it takes on."""
        if el.classes & self._skip:
            return _Node(set(), [], [], 0)
        odd = [n for n in _UNREAD if self._prop(el, n) not in (None, "none")]
        if odd and el.tag != "svg":
            raise rt.HarnessError(f"cannot read the {odd} of a <{el.tag}>")
        style = dict(style)
        for name in _INHERITED:
            value = self._prop(el, name)
            if value is not None and value != "inherit":
                style[name] = value
        area, paints = self._paints(el, place, style)
        children = [
            self._node(child, place, style)
            for child in el.elements()
            if child.tag not in _NOT_DRAWN
        ]
        opacity = rt._opacity(self._prop(el, "opacity"))
        return _Node(area, paints, children, opacity)

    def _named(self, value: str) -> rt.Element:
        match = re.match(r"url\([\"']?#([^\"')]+)", value.strip())
        if not match or match[1] not in self._ids:
            raise rt.HarnessError(f"cannot find what {value!r} names")
        return self._ids[match[1]]

    def _paints(
        self, el: rt.Element, place: geo.Matrix, style: dict[str, str]
    ) -> tuple[set[Cell], list[tuple[Callable[[geo.Point], bool], Paint]]]:
        lines = self._lines(el)
        if not lines:
            return set(), []
        shape = _Shape(
            [[geo.apply(place, p) for p in line] for line in lines],
            el.tag == "circle" or "z" in el.attrs.get("d", "").lower(),
            _length(style.get("stroke-width", "1")) / 2,
            style.get("stroke-linecap", "butt") == "butt",
        )
        out: list[tuple[Callable[[geo.Point], bool], Paint]] = []
        for name, covers in (("fill", shape.filled), ("stroke", shape.stroked)):
            value = style.get(name, "black" if name == "fill" else "none")
            paint = self._paint(
                value, rt._opacity(style.get(f"{name}-opacity")), place
            )
            if paint is not None:
                out.append((covers, paint))
        order = self._prop(el, "paint-order") or ""
        if order.startswith("stroke"):
            out.reverse()
        return shape.area(), out

    def _lines(self, el: rt.Element) -> list[geo.Polygon]:
        def f(name: str) -> float:
            return _length(el.attrs.get(name))

        d = el.attrs.get("d", "")
        # ``path_subpaths`` keeps a curve's control points only.
        if el.tag == "path" and not re.search("[cqst]", d, re.I):
            return geo.path_subpaths(d)
        if el.tag == "circle":
            turns = [math.radians(3 * k) for k in range(120)]
            x, y, r = f("cx"), f("cy"), f("r")
            return [[(x + r * math.cos(t), y + r * math.sin(t)) for t in turns]]
        if el.tag == "line":
            return [[(f("x1"), f("y1")), (f("x2"), f("y2"))]]
        if el.tag in ("svg", "g"):
            return []
        raise rt.HarnessError(f"cannot read what a <{el.tag}> draws")

    def _paint(
        self, value: str, alpha: float, place: geo.Matrix
    ) -> Paint | None:
        if value in ("none", "transparent"):
            return None
        if not value.startswith("url("):
            color = rt.parse_color(value)
            if color is None:
                raise rt.HarnessError(f"cannot read the paint {value!r}")
            plain = _rgba(color, alpha)
            return lambda p: plain
        el = self._named(value)
        units = el.attrs.get("gradientunits") or el.attrs.get("gradientUnits")
        if units != "userSpaceOnUse" or any("transform" in a for a in el.attrs):
            raise rt.HarnessError(f"cannot read the gradient {value!r}")
        stops = []
        for stop in el.elements():
            color = rt.parse_color(self._prop(stop, "stop-color") or "black")
            assert color is not None
            at = _length(stop.attrs.get("offset"))
            stops.append((at, _rgba(color, alpha)))

        def f(name: str) -> float:
            return _length(el.attrs.get(name))

        # The gradient's own axes: the places of its zero and its one.
        if el.tag == "radialgradient":
            zero, one = (f("cx"), f("cy")), (f("cx") + f("r"), f("cy"))
        else:
            zero, one = (f("x1"), f("y1")), (f("x2"), f("y2"))
        (x0, y0), (x1, y1) = geo.apply(place, zero), geo.apply(place, one)
        dx, dy = x1 - x0, y1 - y0
        size = math.hypot(dx, dy)
        if el.tag == "radialgradient":
            return lambda p: _ramp(
                stops, math.hypot(p[0] - x0, p[1] - y0) / size
            )
        return lambda p: _ramp(
            stops, ((p[0] - x0) * dx + (p[1] - y0) * dy) / size**2
        )


def same(a: rt.Color, b: rt.Color, within: float = 2.0) -> bool:
    """The same color: every channel *within* so many of 255."""
    return max(abs(a.r - b.r), abs(a.g - b.g), abs(a.b - b.b)) <= within


def stretches(
    lit: Callable[[float], bool], low: float, high: float, step: float = 0.05
) -> list[tuple[float, float]]:
    """Where *lit* holds between *low* and *high*."""
    out: list[tuple[float, float]] = []
    for k in range(round((high - low) / step)):
        at = low + (k + 0.5) * step
        if not lit(at):
            continue
        if out and at - out[-1][1] < 1.01 * step:
            out[-1] = (out[-1][0], at + step / 2)
        else:
            out.append((at - step / 2, at + step / 2))
    return out


def sizes(found: Sequence[tuple[float, float]]) -> list[float]:
    return [round(b - a, 2) for a, b in found]


def across(
    ink: Ink,
    at: float,
    radius: float,
    test: Callable[[rt.Color], bool],
    reach: float = 6,
) -> list[tuple[float, float]]:
    """Where the color passes *test*, in px across the radius at *at*."""
    return stretches(lambda x: test(ink.at(at, radius, x)), -reach, reach)


def drawn(
    ink: Ink, at: float, radius: float, reach: float
) -> list[tuple[float, float]]:
    """Where anything is drawn, in px across the radius at *at*."""
    return stretches(lambda x: not ink.bare(at, radius, x), -reach, reach)


def along(
    ink: Ink,
    at: float,
    test: Callable[[rt.Color], bool],
    low: float,
    high: float,
) -> list[tuple[float, float]]:
    """Where the color passes *test* along the radius at *at*."""
    return stretches(lambda r: test(ink.at(at, r)), low, high)
