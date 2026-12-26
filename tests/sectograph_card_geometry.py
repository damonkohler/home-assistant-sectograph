"""Offline geometry of the sectograph card's SVG shapes.

The offline harness (``sectograph_card_runtime``) models no layout, but the
card draws its wedges and marks as SVG in a ``viewBox`` whose geometry is in
the rendered attributes. This module reads it: path outlines (arcs flattened),
shape points under their ``transform`` attributes, the angle of a point on the
dial, polygon area and the area two outlines share (sampled on a grid).

Angles are degrees clockwise from the top of the dial (00:00), as the card
draws them.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from tests import sectograph_card_runtime as rt

Point = tuple[float, float]
Polygon = list[Point]
Matrix = tuple[float, float, float, float, float, float]

IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
ARC_STEP_DEG = 1.0
SAMPLE_STEP_PX = 0.25

_NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_PATH_TOKEN = re.compile(rf"[A-Za-z]|{_NUMBER}")
_TRANSFORM = re.compile(
    r"(matrix|translate|scale|rotate|skewX|skewY)\s*\(([^)]*)\)"
)


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------


def _arc_points(
    start: Point,
    end: Point,
    rx: float,
    ry: float,
    phi_deg: float,
    large: bool,
    sweep: bool,
) -> list[Point]:
    """An SVG elliptical arc from *start* to *end*, flattened (endpoint to
    center parameterisation, SVG 1.1 F.6.5), *end* included."""
    (x1, y1), (x2, y2) = start, end
    if start == end:
        return []
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0:
        return [end]
    phi = math.radians(phi_deg)
    cos_p, sin_p = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp = cos_p * dx + sin_p * dy
    yp = -sin_p * dx + cos_p * dy
    scale = (xp * xp) / (rx * rx) + (yp * yp) / (ry * ry)
    if scale > 1:
        rx, ry = rx * math.sqrt(scale), ry * math.sqrt(scale)
    num = rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp
    den = rx * rx * yp * yp + ry * ry * xp * xp
    factor = math.sqrt(max(0.0, num / den)) if den else 0.0
    if large == sweep:
        factor = -factor
    cxp = factor * rx * yp / ry
    cyp = -factor * ry * xp / rx
    cx = cos_p * cxp - sin_p * cyp + (x1 + x2) / 2
    cy = sin_p * cxp + cos_p * cyp + (y1 + y2) / 2

    def angle(ux: float, uy: float, vx: float, vy: float) -> float:
        return math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)

    theta1 = angle(1, 0, (xp - cxp) / rx, (yp - cyp) / ry)
    delta = angle(
        (xp - cxp) / rx, (yp - cyp) / ry, (-xp - cxp) / rx, (-yp - cyp) / ry
    )
    if not sweep and delta > 0:
        delta -= 2 * math.pi
    elif sweep and delta < 0:
        delta += 2 * math.pi
    steps = max(1, math.ceil(abs(math.degrees(delta)) / ARC_STEP_DEG))
    out: list[Point] = []
    for k in range(1, steps + 1):
        t = theta1 + delta * k / steps
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        out.append((cos_p * ex - sin_p * ey + cx, sin_p * ex + cos_p * ey + cy))
    out[-1] = end
    return out


def path_subpaths(d: str) -> list[Polygon]:
    """The outlines a path ``d`` draws, one polygon per subpath: lines as
    drawn, arcs flattened, curves by their control and end points."""
    tokens = _PATH_TOKEN.findall(d)
    subpaths: list[Polygon] = []
    current: Polygon = []
    x = y = 0.0
    start = (0.0, 0.0)
    command = ""
    i = 0

    def number() -> float:
        nonlocal i
        value = float(tokens[i])
        i += 1
        return value

    def flag() -> bool:
        nonlocal i
        token = tokens[i]
        # Flags may be packed against the next number ("0 01 5 5").
        if len(token) > 1 and token[0] in "01" and not token.startswith("0."):
            tokens[i] = token[1:]
            return bool(token[0] == "1")
        i += 1
        return float(token) != 0

    while i < len(tokens):
        token = tokens[i]
        if token.isalpha():
            command = token
            i += 1
            if command in "Zz":
                if current:
                    subpaths.append(current)
                current = []
                x, y = start
                continue
        elif not command:
            raise rt.HarnessError(f"path data starts with a number: {d!r}")
        rel = command.islower()
        c = command.upper()
        ox, oy = (x, y) if rel else (0.0, 0.0)
        if c == "M":
            if current:
                subpaths.append(current)
            x, y = number() + ox, number() + oy
            start = (x, y)
            current = [(x, y)]
            command = "l" if rel else "L"
        elif c == "L" or c == "T":
            x, y = number() + ox, number() + oy
            current.append((x, y))
        elif c == "H":
            x = number() + ox
            current.append((x, y))
        elif c == "V":
            y = number() + oy
            current.append((x, y))
        elif c == "C":
            pts = [(number() + ox, number() + oy) for _ in range(3)]
            current.extend(pts)
            x, y = pts[-1]
        elif c in "SQ":
            pts = [(number() + ox, number() + oy) for _ in range(2)]
            current.extend(pts)
            x, y = pts[-1]
        elif c == "A":
            rx, ry, phi = number(), number(), number()
            large, sweep = flag(), flag()
            end = (number() + ox, number() + oy)
            current.extend(_arc_points((x, y), end, rx, ry, phi, large, sweep))
            x, y = end
        else:
            raise rt.HarnessError(f"unsupported path command {command!r}")
    if current:
        subpaths.append(current)
    return subpaths


# ---------------------------------------------------------------------------
# Transforms and shape points
# ---------------------------------------------------------------------------


def multiply(a: Matrix, b: Matrix) -> Matrix:
    """The matrix applying *b* first, then *a*."""
    a0, a1, a2, a3, a4, a5 = a
    b0, b1, b2, b3, b4, b5 = b
    return (
        a0 * b0 + a2 * b1,
        a1 * b0 + a3 * b1,
        a0 * b2 + a2 * b3,
        a1 * b2 + a3 * b3,
        a0 * b4 + a2 * b5 + a4,
        a1 * b4 + a3 * b5 + a5,
    )


def apply(m: Matrix, p: Point) -> Point:
    return (m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5])


def parse_transform(text: str) -> Matrix:
    """An SVG ``transform`` attribute as one matrix (functions applied
    right to left, as SVG does)."""
    m = IDENTITY
    for name, raw in _TRANSFORM.findall(text):
        args = [float(v) for v in re.findall(_NUMBER, raw)]
        if name == "matrix" and len(args) == 6:
            f: Matrix = (args[0], args[1], args[2], args[3], args[4], args[5])
        elif name == "translate":
            f = (1, 0, 0, 1, args[0], args[1] if len(args) > 1 else 0.0)
        elif name == "scale":
            sy = args[1] if len(args) > 1 else args[0]
            f = (args[0], 0, 0, sy, 0, 0)
        elif name == "rotate":
            a = math.radians(args[0])
            cos_a, sin_a = math.cos(a), math.sin(a)
            f = (cos_a, sin_a, -sin_a, cos_a, 0, 0)
            if len(args) == 3:
                cx, cy = args[1], args[2]
                f = multiply(
                    (1, 0, 0, 1, cx, cy), multiply(f, (1, 0, 0, 1, -cx, -cy))
                )
        elif name == "skewX":
            f = (1, 0, math.tan(math.radians(args[0])), 1, 0, 0)
        elif name == "skewY":
            f = (1, math.tan(math.radians(args[0])), 0, 1, 0, 0)
        else:
            raise rt.HarnessError(f"unreadable transform {text!r}")
        m = multiply(m, f)
    return m


def owning_svg(el: rt.Element) -> rt.Element | None:
    for node in el.chain():
        if node.tag == "svg":
            return node
    return None


def view_center(svg_el: rt.Element) -> Point:
    """The center of an ``<svg>``'s ``viewBox``."""
    raw = svg_el.attrs.get("viewbox") or svg_el.attrs.get("viewBox")
    if not raw:
        raise rt.HarnessError("the dial's <svg> has no viewBox")
    x, y, w, h = (float(v) for v in re.findall(_NUMBER, raw))
    return (x + w / 2, y + h / 2)


def to_svg(el: rt.Element) -> Matrix:
    """The matrix from *el*'s own coordinates to its ``<svg>``'s."""
    m = IDENTITY
    for node in el.chain():
        if node.tag == "svg":
            break
        raw = node.attrs.get("transform")
        if raw:
            m = multiply(parse_transform(raw), m)
    return m


def _f(el: rt.Element, name: str) -> float:
    try:
        return float(el.attrs.get(name, "0") or 0)
    except ValueError as e:
        raise rt.HarnessError(f"<{el.tag} {name}={el.attrs[name]!r}>") from e


def own_points(el: rt.Element) -> list[Point]:
    """The points that place one SVG element, in its own coordinates."""
    tag = el.tag
    if tag == "path":
        return [
            p for poly in path_subpaths(el.attrs.get("d", "")) for p in poly
        ]
    if tag in ("polygon", "polyline"):
        nums = [
            float(v) for v in re.findall(_NUMBER, el.attrs.get("points", ""))
        ]
        return list(zip(nums[0::2], nums[1::2], strict=False))
    if tag in ("circle", "ellipse"):
        return [(_f(el, "cx"), _f(el, "cy"))]
    if tag == "line":
        return [(_f(el, "x1"), _f(el, "y1")), (_f(el, "x2"), _f(el, "y2"))]
    if tag in ("rect", "foreignobject", "image", "use"):
        x, y = _f(el, "x"), _f(el, "y")
        return [(x + _f(el, "width") / 2, y + _f(el, "height") / 2)]
    if tag in ("text", "tspan"):
        return [(_f(el, "x"), _f(el, "y"))]
    return []


def placed_points(el: rt.Element) -> list[Point]:
    """Every placing point of *el*'s subtree, in its ``<svg>``'s
    coordinates (``<title>`` and HTML inside a ``foreignObject`` aside)."""
    out: list[Point] = []

    def walk(node: rt.Element) -> None:
        if node.tag == "title":
            return
        m = to_svg(node)
        out.extend(apply(m, p) for p in own_points(node))
        if node.tag == "foreignobject":
            return
        for child in node.elements():
            walk(child)

    walk(el)
    return out


# ---------------------------------------------------------------------------
# Dial angles and areas
# ---------------------------------------------------------------------------


def dial_angle(center: Point, p: Point) -> float:
    """The dial angle of *p* about *center*: clockwise from the top."""
    return math.degrees(math.atan2(p[0] - center[0], center[1] - p[1])) % 360


def angle_gap(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def polygon_area(poly: Sequence[Point]) -> float:
    s = 0.0
    for (x1, y1), (x2, y2) in zip(poly, [*poly[1:], poly[0]], strict=True):
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def _inside(poly: Sequence[Point], x: float, y: float) -> bool:
    hit = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


@dataclass(frozen=True)
class Outline:
    """A painted outline: the union of polygons (even-odd within each)."""

    polygons: tuple[tuple[Point, ...], ...]

    def contains(self, x: float, y: float) -> bool:
        return any(_inside(p, x, y) for p in self.polygons)

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        xs = [x for p in self.polygons for x, _ in p]
        ys = [y for p in self.polygons for _, y in p]
        if not xs:
            return (0.0, 0.0, 0.0, 0.0)
        return (min(xs), min(ys), max(xs), max(ys))

    @property
    def area(self) -> float:
        return sum(polygon_area(p) for p in self.polygons if len(p) >= 3)

    def points(self) -> list[Point]:
        return [pt for p in self.polygons for pt in p]


def outline(paths: Iterable[rt.Element]) -> Outline:
    """The outline the given ``<path>`` elements paint, in their
    ``<svg>``'s coordinates."""
    polys: list[tuple[Point, ...]] = []
    for path in paths:
        m = to_svg(path)
        for poly in path_subpaths(path.attrs.get("d", "")):
            if len(poly) >= 3:
                polys.append(tuple(apply(m, p) for p in poly))
    return Outline(tuple(polys))


def shared_area(a: Outline, b: Outline, step: float = SAMPLE_STEP_PX) -> float:
    """The area painted by both outlines, sampled on a *step* grid."""
    ax0, ay0, ax1, ay1 = a.bbox
    bx0, by0, bx1, by1 = b.bbox
    x0, y0 = max(ax0, bx0), max(ay0, by0)
    x1, y1 = min(ax1, bx1), min(ay1, by1)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    hits = 0
    y = math.floor(y0 / step) * step + step / 2
    while y < y1:
        x = math.floor(x0 / step) * step + step / 2
        while x < x1:
            if a.contains(x, y) and b.contains(x, y):
                hits += 1
            x += step
        y += step
    return hits * step * step


# ---------------------------------------------------------------------------
# Angular spans
# ---------------------------------------------------------------------------

COVER_STEP_DEG = 0.25
COVER_REFINE_STEPS = 12


def painted_paths(el: rt.Element) -> list[rt.Element]:
    """The ``<path>`` elements *el* paints with: itself when it is one, and
    its descendant paths, leaving out a continuation marker
    (``.continues``), anything inside a ``foreignObject`` or a ``<defs>``
    (never painted), and a path that only carries text (a ``<textPath>``'s
    ``href`` target)."""
    out: list[rt.Element] = []
    tracks = {
        (e.attrs.get("href") or e.attrs.get("xlink:href") or "").lstrip("#")
        for e in el.iter()
        if e.tag.lower() == "textpath"
    } - {""}

    def walk(node: rt.Element) -> None:
        if (
            node.tag in ("foreignobject", "defs")
            or rt.MARKER_CLASS in node.classes
        ):
            return
        if node.tag == "path" and node.attrs.get("id") not in tracks:
            out.append(node)
        for child in node.elements():
            walk(child)

    walk(el)
    return out


def dial_arcs(el: rt.Element) -> list[tuple[float, float]]:
    """The arcs of the dial *el*'s painted paths cover, as ``(start, end)``
    angles (degrees clockwise from the top, ``0 <= start < 360``, ``start < end
    <= start + 360``; an arc across 00:00 ends past 360). Coverage is read at
    the middle of the shape's radial extent about its ``<svg>``'s ``viewBox``
    center, sampled every ``COVER_STEP_DEG``, and each edge is refined by
    bisection."""
    svg_el = owning_svg(el)
    if svg_el is None:
        raise rt.HarnessError(f"<{el.tag}> is not inside an <svg>")
    shape = outline(painted_paths(el))
    points = shape.points()
    if not points:
        raise rt.HarnessError(f"<{el.tag}> paints no path")
    cx, cy = view_center(svg_el)
    radii = [math.hypot(x - cx, y - cy) for x, y in points]
    r = (min(radii) + max(radii)) / 2

    def covered(angle: float) -> bool:
        a = math.radians(angle)
        return shape.contains(cx + r * math.sin(a), cy - r * math.cos(a))

    cells = round(360 / COVER_STEP_DEG)
    hit = [covered((k + 0.5) * COVER_STEP_DEG) for k in range(cells)]
    if all(hit):
        return [(0.0, 360.0)]
    if not any(hit):
        return []

    def edge(inside: float, outside: float) -> float:
        for _ in range(COVER_REFINE_STEPS):
            mid = (inside + outside) / 2
            if covered(mid):
                inside = mid
            else:
                outside = mid
        return (inside + outside) / 2

    k = hit.index(False)
    stop = k + cells
    arcs: list[tuple[float, float]] = []
    while k < stop:
        if not hit[k % cells]:
            k += 1
            continue
        first = k
        while k < stop and hit[k % cells]:
            k += 1
        lo = (first + 0.5) * COVER_STEP_DEG
        hi = (k - 0.5) * COVER_STEP_DEG
        start = edge(lo, lo - COVER_STEP_DEG)
        end = edge(hi, hi + COVER_STEP_DEG)
        # An arc starting at 00:00 refines to just under 360 from above.
        at = start % 360
        if 360 - at < 1e-3:
            at = 0.0
        arcs.append((at, end - (start - at)))
    return sorted(arcs)
