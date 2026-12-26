"""Event labels on the sectograph card, radial or along the arc, offline.

A label follows its arc when that shows more of the title, else it runs
along the radius, and either kind may take more than one line (the
multi-line rows are at the end).

The offline harness (``sectograph_card_runtime``) lays nothing out, so text
widths, fit, the glyphs' circle and centering are measured by the browser
fixture render (``tests/sectograph_fixture_render.mjs``, its ``labels``
verdicts) on the same fixtures (``sectograph_card_fixtures.RADIAL_FIXTURES``
and ``ARC_FIXTURES`` among ``ALL_FIXTURES``). The card estimates text widths
offline, so only wedges whose choice holds by a margin of several characters
are pinned here, on the 380 px dial the harness draws:

* a radial label's *axis* (the direction its text runs, read
  from its transform) points at the dial's center within 1 degree, and
  runs center to rim when its *angle* is below 180 degrees, rim to center
  otherwise (bottom to top at exactly 180);
* a wedge built so that its arc shows far more of the title
  draws an arc label, one built for a tie draws a radial one, and a shown
  label shows the whole title or a prefix of at least 3 characters plus
  "…";
* a blank title, and a wedge in which neither orientation
  holds any text, draw no label, and the tooltip is still the full
  summary.

A label's *orientation* is read from its rendered template: an arc label lays
its text on a ``<textPath>``, or runs its text carriers across the radius (more
than 45 degrees off it, as glyphs set one by one along a circle do); a radial
label does neither. The axis is read from each text-bearing element: the
``transform`` of every SVG element and the CSS ``transform`` of every element
from it up to the dial's ``<svg>``, applied to its inline direction
(``writing-mode``, ``direction``). A label's angle is that of its placing point
(a ``foreignObject``'s box center, a ``<text>``'s x and y) seen from the center
of the dial's ``viewBox``, taken along the axis; for a label of several
elements, the mean of their placing points (the whole block's midpoint,
``block_point``).

A label's *lines* (``label_lines``) are read in document order: each text
carrier's own text, split at each element child it holds (a ``<br>``),
whitespace collapsed. One ``<textPath>``, ``<tspan>``, ``<div>`` or
``foreignObject`` per line all read the same way.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from datetime import datetime

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_runtime as rt

AXIS_TOLERANCE_DEG = 1.0
# A carrier more than this far off the radius runs along the arc.
ARC_DEVIATION_DEG = 45.0
# At exactly 180 degrees the label reads bottom to top: angles within this
# of 180 count as 180.
SIDE_TOLERANCE_DEG = 0.01
# The label's line box (its rendered height).
LINE_BOX_PX = 15.0
VERTICAL_MODES = {"vertical-rl", "vertical-lr", "sideways-rl"}
ELLIPSIS = "…"
MIN_PREFIX = 3


def render(fixture: fx.Fixture) -> rt.Frame:
    rendered = rt.render(fixture.scenario())
    assert rendered.errors() == [], rendered.errors()
    return rendered.frames[0]


def ids(fixtures: Sequence[fx.Fixture]) -> list[str]:
    return [f.id for f in fixtures]


# ---------------------------------------------------------------------------
# Reading labels
# ---------------------------------------------------------------------------


def label_elements(wedge: rt.Wedge) -> list[rt.Element]:
    """A wedge's label: its element children carrying text, other than an
    SVG ``<title>`` and the ``.continues`` marker."""
    return [
        c
        for c in wedge.element.elements()
        if c.tag != "title"
        and "continues" not in c.classes
        and c.text().strip() != ""
    ]


def text_carriers(frame: rt.Frame, label: rt.Element) -> list[rt.Element]:
    """The visible elements of *label* holding text of their own."""
    return [
        e
        for e in label.iter()
        if e.tag not in ("title", "style")
        and frame.visible(e)
        and any(isinstance(c, str) and c.strip() for c in e.children)
    ]


def shown_labels(frame: rt.Frame, wedge: rt.Wedge) -> list[rt.Element]:
    return [
        e
        for label in label_elements(wedge)
        for e in text_carriers(frame, label)
    ]


def shown_text(frame: rt.Frame, wedge: rt.Wedge) -> str:
    return " ".join(
        " ".join(
            c.strip()
            for e in text_carriers(frame, label)
            for c in e.children
            if isinstance(c, str) and c.strip()
        )
        for label in label_elements(wedge)
    )


def run_direction(frame: rt.Frame, el: rt.Element) -> tuple[float, float]:
    """The unit vector, in the dial's ``<svg>`` coordinates, along which
    *el*'s text runs."""
    m = geo.IDENTITY
    for node in el.chain():
        if node.tag == "svg":
            break
        css = (frame.cascade.computed(node).value("transform") or "").strip()
        raw = css if css and css != "none" else node.attrs.get("transform")
        if raw:
            m = geo.multiply(geo.parse_transform(raw), m)
    own = frame.cascade.computed(el)
    mode = (own.value("writing-mode") or "horizontal-tb").strip()
    v = (0.0, 1.0) if mode in VERTICAL_MODES else (1.0, 0.0)
    if mode == "sideways-lr":
        v = (0.0, -1.0)
    if (own.value("direction") or "ltr").strip() == "rtl":
        v = (-v[0], -v[1])
    dx = m[0] * v[0] + m[2] * v[1]
    dy = m[1] * v[0] + m[3] * v[1]
    length = math.hypot(dx, dy)
    if length == 0:
        raise rt.HarnessError(f"<{el.tag}> has a degenerate transform")
    return (dx / length, dy / length)


def placing_point(label: rt.Element) -> geo.Point:
    points = geo.placed_points(label)
    if not points:
        raise rt.HarnessError(f"<{label.tag}> has no placing point")
    return points[0]


def block_point(wedge: rt.Wedge) -> geo.Point:
    """The midpoint of a wedge's whole label: the mean of the placing
    points of its label elements (``<defs>`` aside), so a label of several
    lines takes its angle from the whole block, not from one line. For a
    one-element label it is that element's placing points' mean."""
    points = [
        p
        for label in label_elements(wedge)
        if label.tag != "defs"
        for p in geo.placed_points(label)
    ]
    if not points:
        raise rt.HarnessError(f"{wedge.summary}: no placing point")
    return (
        sum(p[0] for p in points) / len(points),
        sum(p[1] for p in points) / len(points),
    )


def axis_reading(
    direction: tuple[float, float], point: geo.Point, center: geo.Point
) -> tuple[float, float, bool]:
    """(angle, deviation, outward) of a label: its angle taken along its axis
    on the side of the center its point lies, how many degrees the axis is off
    the line to the center, and whether the text runs away from the center."""
    rx, ry = point[0] - center[0], point[1] - center[1]
    r = math.hypot(rx, ry)
    if r == 0:
        raise rt.HarnessError("a label placed at the dial's center")
    along = (direction[0] * rx + direction[1] * ry) / r
    deviation = math.degrees(math.acos(min(1.0, abs(along))))
    sx, sy = direction if along >= 0 else (-direction[0], -direction[1])
    angle = math.degrees(math.atan2(sx, -sy)) % 360
    return angle, deviation, along > 0


def reads_as_required(angle: float, outward: bool) -> bool:
    """Center to rim below 180 degrees, rim to center from 180 on."""
    if angle >= 360 - SIDE_TOLERANCE_DEG:
        return outward
    if angle >= 180 - SIDE_TOLERANCE_DEG:
        return not outward
    return outward


def on_a_path(label: rt.Element) -> bool:
    return any(e.tag.lower() == "textpath" for e in label.iter())


def orientation(frame: rt.Frame, wedge: rt.Wedge) -> str | None:
    """ "arc", "radial" or ``None`` (no label shown): arc when the label's
    text lies on a ``<textPath>`` or any text carrier runs more than 45
    degrees off the radius at its placing point."""
    carriers = shown_labels(frame, wedge)
    if not carriers:
        return None
    if any(on_a_path(label) for label in label_elements(wedge)):
        return "arc"
    svg = geo.owning_svg(carriers[0])
    assert svg is not None
    center = geo.view_center(svg)
    for carrier in carriers:
        direction = run_direction(frame, carrier)
        point = block_point(wedge)
        _, deviation, _ = axis_reading(direction, point, center)
        if deviation > ARC_DEVIATION_DEG:
            return "arc"
    return "radial"


def radial_failures(frame: rt.Frame) -> list[str]:
    dials = [el for el in frame.root.iter() if el.tag == "svg"]
    failures = []
    for wedge in frame.event_wedges:
        if orientation(frame, wedge) != "radial":
            continue
        for carrier in shown_labels(frame, wedge):
            svg = geo.owning_svg(carrier)
            if svg is None or svg not in dials:
                failures.append(f"{wedge.summary}: label outside the dial")
                continue
            center = geo.view_center(svg)
            direction = run_direction(frame, carrier)
            point = block_point(wedge)
            angle, deviation, outward = axis_reading(direction, point, center)
            if deviation > AXIS_TOLERANCE_DEG:
                failures.append(
                    f"{wedge.summary}: axis {deviation:.2f} deg off the "
                    f"radius at {angle:.2f} deg"
                )
            elif not reads_as_required(angle, outward):
                failures.append(
                    f"{wedge.summary}: at {angle:.2f} deg reads "
                    f"{'center to rim' if outward else 'rim to center'}"
                )
    return failures


def title_of(summary: str) -> str:
    return " ".join(summary.split())


def is_best_text_form(summary: str, text: str) -> bool:
    """The whole title, or a prefix of at least 3 characters (a trailing
    space not counted) plus "…". Characters are code points here; every
    pinned title is plain Latin text."""
    title = title_of(summary)
    shown = " ".join(text.split())
    if shown == title:
        return True
    if not shown.endswith(ELLIPSIS):
        return False
    head = shown[: -len(ELLIPSIS)].rstrip()
    return len(head) >= MIN_PREFIX and title.startswith(head) and head != title


# ---------------------------------------------------------------------------
# Radial labels
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fixture", fx.ALL_FIXTURES, ids=ids(fx.ALL_FIXTURES))
def test_every_radial_label_runs_along_the_radius(fixture: fx.Fixture) -> None:
    """On every card, each radial label's axis points within 1 degree of the
    dial's center, reading center to rim below 180 degrees and rim to center
    from 180, whatever its wedge's length."""
    assert radial_failures(render(fixture)) == []


def pinned(
    fixtures: Sequence[fx.Fixture], want: str
) -> list[tuple[fx.Fixture, str]]:
    """The (fixture, summary) rows of the 380 px cards whose label is built
    to take orientation *want* (``Fixture.orientations``)."""
    return [
        (f, summary)
        for f in fixtures
        if f.width is None
        for summary, o in f.orientations
        if o == want
    ]


LABEL_FIXTURES = (*fx.RADIAL_FIXTURES, *fx.ARC_FIXTURES)
RADIAL_AT_380 = pinned(LABEL_FIXTURES, "radial")


@pytest.mark.parametrize(
    ("fixture", "summary"),
    RADIAL_AT_380,
    ids=[f"{f.id}-{s}" for f, s in RADIAL_AT_380],
)
def test_the_wedges_built_for_a_radial_label_label_along_the_radius(
    fixture: fx.Fixture, summary: str
) -> None:
    """The wedges built so their radial best text shows at least as much as
    their arc's (the everyday "Bakery", "Milk" and "Park hike with Flora", the
    quarters and either side of 180 and 00:00, a 4-ring day's "Ab", the tie,
    the wedge beside a blank title) carry a radial label, and each runs along
    the radius through the label's angle in its half's direction."""
    frame = render(fixture)
    wedge = frame.wedge(summary)
    carriers = shown_labels(frame, wedge)
    assert carriers, f"{summary} draws no label"
    assert orientation(frame, wedge) == "radial", summary
    svg = geo.owning_svg(carriers[0])
    assert svg is not None
    center = geo.view_center(svg)
    for carrier in carriers:
        direction = run_direction(frame, carrier)
        point = block_point(wedge)
        angle, deviation, outward = axis_reading(direction, point, center)
        assert deviation <= AXIS_TOLERANCE_DEG, (summary, angle, deviation)
        assert reads_as_required(angle, outward), (summary, angle, outward)


# The boundary rows: which way each label must run on screen (y down).
DIRECTIONS = [
    # 90 degrees: center to rim is rightward.
    (fx.RADIAL_QUARTERS, "Fixture Dawn", (1.0, 0.0)),
    # Exactly 180 degrees: bottom to top.
    (fx.RADIAL_QUARTERS, "Fixture Noon", (0.0, -1.0)),
    # 270 degrees: rim to center is rightward.
    (fx.RADIAL_QUARTERS, "Fixture Dusk", (1.0, 0.0)),
    # Just before 180 (179.5): center to rim, downward.
    (fx.RADIAL_BEFORE_NOON, "Fixture Am", (0.0, 1.0)),
    # Just after 180 (180.5): rim to center, upward.
    (fx.RADIAL_AFTER_NOON, "Fixture Pm", (0.0, -1.0)),
    # Just after 00:00 (15 degrees): center to rim, upward.
    (fx.RADIAL_MIDNIGHT_LONG, "Fixture Early", (0.0, -1.0)),
    # Just before 24:00 (345 degrees): rim to center, downward.
    (fx.RADIAL_MIDNIGHT_LONG, "Fixture Late", (0.0, 1.0)),
]


@pytest.mark.parametrize(
    ("fixture", "summary", "screen"),
    DIRECTIONS,
    ids=[s for _, s, _ in DIRECTIONS],
)
def test_labels_at_the_quarters_and_either_side_of_the_turns_read_upright(
    fixture: fx.Fixture, summary: str, screen: tuple[float, float]
) -> None:
    """Boundaries: these 2-hour wedges on one ring keep a radial label (their
    whole summary fits along the radius), and its text runs, on screen, the way
    its half requires (within 45 degrees of the named screen direction), so the
    direction flips between 179.5 and 180.5 degrees, and between 345 and 15,
    and at exactly 180 reads bottom to top."""
    frame = render(fixture)
    wedge = frame.wedge(summary)
    carriers = shown_labels(frame, wedge)
    assert carriers, f"{summary} draws no label"
    assert orientation(frame, wedge) == "radial", summary
    for carrier in carriers:
        dx, dy = run_direction(frame, carrier)
        assert dx * screen[0] + dy * screen[1] > math.cos(math.radians(45)), (
            summary,
            (round(dx, 3), round(dy, 3)),
        )


# ---------------------------------------------------------------------------
# Arc or radial, and what is shown
# ---------------------------------------------------------------------------

ARC_AT_380 = pinned(LABEL_FIXTURES, "arc")


def test_the_arc_rows_cover_the_plan_cases() -> None:
    """The arc rows pinned offline, on the 380 px dial: the long event on a
    4-ring day, the umlaut and emoji title, the wedges at 89, 90, 180, 269 and
    270 degrees and either side of 00:00, the 13-hour wedge, the one across 90
    degrees and those beside a "+N" mark and a continuation arrow. "Park hike
    with Flora" in the home-and-work view is not among them: on lines side by
    side, one short word each, its radial label may hold the whole title, as
    two arc lines do, so it is left unpinned."""
    rows = {(f.id, s) for f, s in ARC_AT_380}
    assert (
        "radial_everyday_home_and_work_380",
        "Park hike with Flora",
    ) not in {(f.id, s) for f, s in (*ARC_AT_380, *RADIAL_AT_380)}
    assert {
        ("radial_four_rings_380", "Fixture Long Meeting"),
        (fx.ARC_UMLAUT_EMOJI.id, fx.UMLAUT_TITLE),
        (fx.ARC_HALF_AND_SEAM.id, fx.THIRTEEN_HOUR_TITLE),
        (fx.ARC_BESIDE_MARKS.id, "Fixture Wall 4"),
        (fx.ARC_BESIDE_MARKS.id, "Fixture Overnight With A Long Title"),
    } <= rows
    assert {(fx.ARC_QUARTERS.id, s) for s in fx._QUARTER_SUMMARIES} <= rows


@pytest.mark.parametrize(
    ("fixture", "summary"),
    ARC_AT_380,
    ids=[f"{f.id}-{s[:40]}" for f, s in ARC_AT_380],
)
def test_a_wedge_whose_arc_shows_more_draws_an_arc_label(
    fixture: fx.Fixture, summary: str
) -> None:
    """A wedge whose best text along its arc shows several more characters of
    the title than any radial line can (a thin ring, a long wedge) draws an arc
    label, showing the whole title or a prefix of at least 3 characters plus
    "…"."""
    frame = render(fixture)
    wedge = frame.wedge(summary)
    got = orientation(frame, wedge)
    text = shown_text(frame, wedge)
    assert got == "arc", f"{summary!r}: {got} label {text!r}"
    assert is_best_text_form(summary, text), (summary, text)


@pytest.mark.parametrize("fixture", fx.ALL_FIXTURES, ids=ids(fx.ALL_FIXTURES))
def test_every_shown_label_shows_the_title_or_a_long_enough_prefix(
    fixture: fx.Fixture,
) -> None:
    """Whichever its orientation, every shown label shows its title (whitespace
    collapsed) or a prefix of at least 3 characters plus "…", never a stub like
    "C…"."""
    frame = render(fixture)
    bad = []
    for wedge in frame.event_wedges:
        if not shown_labels(frame, wedge):
            continue
        summary = wedge.title if wedge.title is not None else wedge.summary
        text = shown_text(frame, wedge)
        if not is_best_text_form(summary, text):
            bad.append((summary, text))
    assert bad == []


# ---------------------------------------------------------------------------
# Hidden labels
# ---------------------------------------------------------------------------


def ring_radii(frame: rt.Frame, ring: int) -> tuple[float, float]:
    """The inner and outer radius of *ring*, from the outlines of its
    wedges and bars."""
    radii = []
    for wedge in frame.event_wedges:
        if wedge.ring != ring:
            continue
        svg = geo.owning_svg(wedge.element)
        assert svg is not None
        center = geo.view_center(svg)
        for path in geo.painted_paths(wedge.element):
            for poly in geo.path_subpaths(path.attrs.get("d", "")):
                m = geo.to_svg(path)
                for p in poly:
                    x, y = geo.apply(m, p)
                    radii.append(math.hypot(x - center[0], y - center[1]))
    assert radii, f"ring {ring} draws nothing"
    return min(radii), max(radii)


def wedge_radii(frame: rt.Frame, wedge: rt.Wedge) -> tuple[float, float]:
    svg = geo.owning_svg(wedge.element)
    assert svg is not None
    center = geo.view_center(svg)
    radii = [
        math.hypot(x - center[0], y - center[1])
        for x, y in (
            geo.apply(geo.to_svg(path), p)
            for path in geo.painted_paths(wedge.element)
            for poly in geo.path_subpaths(path.attrs.get("d", ""))
            for p in poly
        )
    ]
    return min(radii), max(radii)


# The shortest text either orientation could show, 3 characters plus "…",
# is at least this long in the 12 px label font (about 1.25 em).
MIN_TEXT_PX = 15.0

NO_ROOM = [
    (fx.RADIAL_EVERYDAY[3], "Walk dog"),
    (fx.RADIAL_MIDNIGHT_SHORT, "Fixture First Half"),
    (fx.RADIAL_MIDNIGHT_SHORT, "Fixture Last Half"),
    (fx.RADIAL_BESIDE_BARS, "Fixture Split"),
    (fx.ARC_UMLAUT_EMOJI, "Fixture Umlaut Base"),
    (fx.ARC_ACROSS_NINETY, "Fixture Filler"),
]


@pytest.mark.parametrize(
    ("fixture", "summary"), NO_ROOM, ids=[s for _, s in NO_ROOM]
)
def test_a_wedge_without_room_in_either_orientation_draws_no_label(
    fixture: fx.Fixture, summary: str
) -> None:
    """A wedge in which no radial line box (15 px tall) fits centered on its
    ring's middle radius, and whose arc at that radius is shorter than any 3
    characters plus "…", draws no label, and hovering over it still shows the
    full summary. The rows: Walk dog (15:00-15:30 in the inner ring beside
    Bakery, 380 px), 00:00-00:30 and 23:30-24:00 on one ring, a 1-minute
    split-band wedge beside zero-duration bars, and the arc cards' 30-minute
    inner-ring wedges, whose "hidden" pin must hold on any font."""
    assert fixture.width is None
    frame = render(fixture)
    wedge = frame.wedge(summary)
    assert wedge.ring is not None
    inner, outer = ring_radii(frame, wedge.ring)
    middle = (inner + outer) / 2
    # Precondition: no angle lets the line box fit centered, and the arc
    # through the wedge, even along the line box's outer edge, is shorter
    # than any 3 characters plus "…".
    low, _ = wedge_radii(frame, wedge)
    event = next(
        e for c in fixture.calendars for e in c.events if e.summary == summary
    )
    minutes = (
        datetime.fromisoformat(event.end) - datetime.fromisoformat(event.start)
    ).total_seconds() / 60
    half_angle = minutes / 4 / 2
    needs = math.degrees(math.atan((LINE_BOX_PX / 2) / middle))
    assert low > middle or needs > half_angle, (summary, middle, needs)
    arc_px = math.radians(2 * half_angle) * (middle + LINE_BOX_PX / 2)
    assert arc_px < MIN_TEXT_PX, (summary, arc_px)
    assert shown_labels(frame, wedge) == [], (
        f"{summary} draws {[c.text() for c in shown_labels(frame, wedge)]}"
    )
    assert wedge.title == summary


def test_a_blank_title_draws_no_label_and_keeps_its_tooltip() -> None:
    """An empty summary has an empty title: its wedge draws no label in either
    orientation, and its tooltip is still the (empty) summary, while the wedge
    beside it is labelled."""
    frame = render(fx.ARC_BLANK_TITLE)
    assert len(frame.event_wedges) == 2
    blank = [w for w in frame.event_wedges if w.title == ""]
    assert len(blank) == 1
    assert shown_labels(frame, blank[0]) == []
    assert label_elements(blank[0]) == []
    beside = frame.wedge("Fixture Beside Blank")
    assert shown_labels(frame, beside), "the control wedge draws no label"


HIDDEN_AT_380 = [
    (f, summary)
    for f in LABEL_FIXTURES
    if f.width is None
    for summary, regime in f.labels
    if regime == "hidden" and summary.strip()
]


@pytest.mark.parametrize(
    ("fixture", "summary"),
    HIDDEN_AT_380,
    ids=[f"{f.id}-{s}" for f, s in HIDDEN_AT_380],
)
def test_the_wedges_built_to_hide_their_label_draw_none(
    fixture: fx.Fixture, summary: str
) -> None:
    """The wedges built so that neither orientation's best text fits (Painting
    and Walk dog in the home-and-work view, the umlaut card's 30-minute inner
    wedge, the filler beside the wedge across 90 degrees, the 40-minute and
    1-minute wedges between bars) draw no label, and their tooltip is the full
    summary."""
    frame = render(fixture)
    wedge = frame.wedge(summary)
    assert shown_labels(frame, wedge) == [], (
        summary,
        shown_text(frame, wedge),
    )
    assert wedge.title == summary


# ---------------------------------------------------------------------------
# Labels of more than one line
# ---------------------------------------------------------------------------


def label_lines(frame: rt.Frame, wedge: rt.Wedge) -> list[str]:
    """A shown label's lines in reading (document) order: each text
    carrier's own text, split at each element child it holds (a ``<br>``),
    whitespace collapsed, empty runs dropped."""
    lines: list[str] = []
    for label in label_elements(wedge):
        for carrier in text_carriers(frame, label):
            run: list[str] = []
            for child in [*carrier.children, None]:
                if isinstance(child, str):
                    run.append(child)
                    continue
                text = " ".join("".join(run).split())
                if text:
                    lines.append(text)
                run = []
    return lines


def lines_by_element(
    frame: rt.Frame, wedge: rt.Wedge
) -> list[tuple[rt.Element, str]]:
    """(label element, line) per label element holding exactly one line, or
    ``[]`` when any label element holds more than one."""
    out = []
    for label in label_elements(wedge):
        if label.tag == "defs":
            continue
        own = [
            " ".join(c.split())
            for carrier in text_carriers(frame, label)
            for c in carrier.children
            if isinstance(c, str) and c.strip()
        ]
        if len(own) != 1:
            return []
        out.append((label, own[0]))
    return out


def track_radius(frame: rt.Frame, label: rt.Element) -> float | None:
    """The radius, about the dial's center, of the path a label element's
    ``<textPath>`` follows (the mean distance of its points), or ``None``
    when its text lies on no ``<textPath>``."""
    points = track_points(frame, label)
    if points is None:
        return None
    svg = geo.owning_svg(label)
    assert svg is not None
    center = geo.view_center(svg)
    return sum(
        math.hypot(x - center[0], y - center[1]) for x, y in points
    ) / len(points)


def track_points(frame: rt.Frame, label: rt.Element) -> list[geo.Point] | None:
    """The points, in the dial's ``<svg>`` coordinates, of the path a label
    element's ``<textPath>`` follows, or ``None`` when its text lies on no
    ``<textPath>``."""
    for el in label.iter():
        if el.tag.lower() != "textpath":
            continue
        ref = el.attrs.get("href") or el.attrs.get("xlink:href") or ""
        target = next(
            (
                e
                for e in frame.root.iter()
                if ref.startswith("#") and e.attrs.get("id") == ref[1:]
            ),
            None,
        )
        if target is None:
            raise rt.HarnessError(f"textPath {ref!r} has no target")
        m = geo.to_svg(target)
        points = [
            geo.apply(m, p)
            for poly in geo.path_subpaths(target.attrs.get("d", ""))
            for p in poly
        ]
        if not points:
            raise rt.HarnessError(f"textPath {ref!r} follows an empty path")
        return points
    return None


def wrap_rows(kind: str) -> list[tuple[fx.Fixture, str]]:
    return [
        (f, summary)
        for f in fx.WRAP_FIXTURES
        if f.width is None
        for summary, lines in f.lines
        if lines == kind and dict(f.orientations).get(summary)
    ]


# The tie card's "iii…" is pinned in the browser only: the offline harness
# estimates every character at the same width, so it reads no "W" window there.
WRAPPED_AT_380 = wrap_rows("wrapped")


def test_the_wrapped_rows_cover_the_plan_cases() -> None:
    """The rows built to wrap include "Park hike with Flora" over 3 hours on a
    1-ring day, the doubled spaces, and wrapped labels on both halves of the
    dial in both orientations (a 2-hour wedge with a long title on each half of
    a 2-ring day, whose text is left over after its last line)."""
    rows = {(f.id, s) for f, s in WRAPPED_AT_380}
    assert {
        (fx.WRAP_ONE_RING.id, fx.PARK_HIKE),
        (fx.WRAP_ONE_RING.id, fx.SWIMMING),
        (fx.WRAP_ONE_RING.id, fx.DOUBLED_SPACES),
        (fx.WRAP_TWO_RINGS.id, fx.WRAP_UPPER),
        (fx.WRAP_TWO_RINGS.id, fx.WRAP_LOWER),
    } <= rows
    orientations = {
        (f.id, s): dict(f.orientations)[s] for f, s in WRAPPED_AT_380
    }
    # Radial on both sides of 180 degrees, arc on both halves.
    assert orientations[(fx.WRAP_ONE_RING.id, fx.SWIMMING)] == "radial"
    assert orientations[(fx.WRAP_ONE_RING.id, fx.PARK_HIKE)] == "radial"
    assert orientations[(fx.WRAP_TWO_RINGS.id, fx.WRAP_UPPER)] == "arc"
    assert orientations[(fx.WRAP_TWO_RINGS.id, fx.WRAP_LOWER)] == "arc"


@pytest.mark.parametrize(
    ("fixture", "summary"),
    WRAPPED_AT_380,
    ids=[f"{f.id}-{title_of(s)[:30]}" for f, s in WRAPPED_AT_380],
)
def test_a_title_built_to_wrap_shows_its_best_text_on_several_lines(
    fixture: fx.Fixture, summary: str
) -> None:
    """A wedge whose best text needs more than one line takes the orientation
    that shows more, shows its whole title (or, for text left over after the
    last line, a prefix plus "…") on more than one line, and its lines joined
    by single spaces are that text: "Park hike" / "with Flora" radial on a
    1-ring day, the swimming lesson and the doubled spaces radial, and the
    2-ring titles along the arc."""
    frame = render(fixture)
    wedge = frame.wedge(title_of(summary))
    want = dict(fixture.orientations)[summary]
    regime = dict(fixture.labels)[summary]
    lines = label_lines(frame, wedge)
    got = orientation(frame, wedge)
    assert len(lines) >= 2, f"{summary!r}: {got} label on lines {lines}"
    assert got == want, f"{summary!r}: {got} label on lines {lines}"
    shown = " ".join(lines)
    if regime == "whole":
        assert shown == title_of(summary), lines
    else:
        assert shown.endswith(ELLIPSIS) and is_best_text_form(summary, shown), (
            lines
        )


@pytest.mark.parametrize("fixture", fx.ALL_FIXTURES, ids=ids(fx.ALL_FIXTURES))
def test_every_line_break_falls_at_a_space_in_the_title(
    fixture: fx.Fixture,
) -> None:
    """On every card, every shown label's lines, joined by single spaces, are
    the title or a prefix of it plus "…" (so each break falls at a space in the
    title), and only the last line may end in "…"."""
    frame = render(fixture)
    bad = []
    for wedge in frame.event_wedges:
        lines = label_lines(frame, wedge)
        if not lines:
            continue
        summary = wedge.title if wedge.title is not None else wedge.summary
        shown = " ".join(lines)
        if not is_best_text_form(summary, shown) or any(
            ELLIPSIS in line for line in lines[:-1]
        ):
            bad.append((summary, lines))
    assert bad == []


def test_a_word_wider_than_any_line_ends_the_label_on_its_one_line() -> None:
    """ "Kindergeburtstagsfeier" is wider than any line of its 2-hour wedge, so
    the label is that word cut with "…" on one radial line, and nothing wraps
    after it ("mit Torte" is not shown). The card wraps elsewhere: "Park hike
    with Flora" on the same card takes more than one line."""
    frame = render(fx.WRAP_ONE_RING)
    control = label_lines(frame, frame.wedge(fx.PARK_HIKE))
    assert len(control) >= 2, f"the control label is on lines {control}"
    wedge = frame.wedge(fx.LONG_WORD_TITLE)
    lines = label_lines(frame, wedge)
    assert orientation(frame, wedge) == "radial", lines
    assert len(lines) == 1, lines
    (line,) = lines
    head = line.removesuffix(ELLIPSIS)
    assert line.endswith(ELLIPSIS), line
    assert len(head) >= MIN_PREFIX, line
    assert "Kindergeburtstagsfeier".startswith(head), line


def test_doubled_spaces_collapse_to_single_spaces_across_the_lines() -> None:
    """A summary with leading, trailing, doubled and tripled spaces has the
    title "Fixture Doubled Spaces", which its radial label shows whole on more
    than one line, each break at one of its spaces; the tooltip still names the
    event."""
    frame = render(fx.WRAP_ONE_RING)
    wedge = frame.wedge(title_of(fx.DOUBLED_SPACES))
    lines = label_lines(frame, wedge)
    assert len(lines) >= 2, lines
    assert " ".join(lines) == "Fixture Doubled Spaces", lines
    assert all("  " not in line and line == line.strip() for line in lines)
    assert wedge.title is not None
    assert title_of(wedge.title) == "Fixture Doubled Spaces"


def test_arc_lines_spread_apart_when_the_first_word_needs_a_longer_circle() -> (
    None
):
    """ "Schwimmunterricht" is too long for the outer of two arc lines a line
    box apart about the middle radius of its 1-ring, 4-hour wedge on the upper
    half, but the lines need only not overlap and center on the middle radius.
    So the label shows the whole title along the arc, "Schwimmunterricht" /
    "Halle", outermost first, on circles more than a line box apart whose
    middle is the ring's middle radius; lines a line box apart would show only
    the first word cut with "…" on one line."""
    frame = render(fx.WRAP_SPREAD_ARC)
    wedge = frame.wedge(fx.SPREAD_TITLE)
    lines = label_lines(frame, wedge)
    assert orientation(frame, wedge) == "arc", lines
    assert lines == ["Schwimmunterricht", "Halle"]
    placed = lines_by_element(frame, wedge)
    radii = [track_radius(frame, label) for label, _ in placed]
    assert len(radii) == 2 and None not in radii, radii
    outer, inner = (r for r in radii if r is not None)
    lo, hi = ring_radii(frame, 0)
    assert outer - inner > LINE_BOX_PX + 1, radii
    assert abs((outer + inner) / 2 - (lo + hi) / 2) <= 0.5, (radii, lo, hi)
    assert lo <= inner - LINE_BOX_PX / 2 and outer + LINE_BOX_PX / 2 <= hi


def test_a_middle_arc_line_leaves_the_middle_radius_when_its_word_needs_more() -> (
    None
):
    """Only the outermost and innermost arc lines are bound to the middle
    radius, through the radial midpoint, so a line between them may sit
    anywhere they don't overlap. "Weihnachtsstück", the middle word of a 3-word
    title on a 1-ring, 4-hour wedge on the upper half, is too long for the
    ring's middle radius, where evenly spaced lines put it at any spread (the
    label would show "Theaterprobe" / "Weihnachtss…"). So the label shows the
    whole title on three arc lines, outermost first, the middle one on a circle
    further out than the middle radius, every pair of lines at least a line box
    apart, the outermost and innermost centered on the ring's middle radius,
    all inside the ring."""
    frame = render(fx.WRAP_PACKED_ARC)
    wedge = frame.wedge(fx.PACKED_TITLE)
    lines = label_lines(frame, wedge)
    assert orientation(frame, wedge) == "arc", lines
    assert lines == ["Theaterprobe", "Weihnachtsstück", "Aula"]
    placed = lines_by_element(frame, wedge)
    radii = [track_radius(frame, label) for label, _ in placed]
    assert len(radii) == 3 and None not in radii, radii
    outer, middle, inner = (r for r in radii if r is not None)
    lo, hi = ring_radii(frame, 0)
    ring_middle = (lo + hi) / 2
    assert outer - middle >= LINE_BOX_PX - 0.01, radii
    assert middle - inner >= LINE_BOX_PX - 0.01, radii
    assert abs((outer + inner) / 2 - ring_middle) <= 0.5, (radii, lo, hi)
    assert middle > ring_middle + 1, (radii, ring_middle)
    assert lo <= inner - LINE_BOX_PX / 2 and outer + LINE_BOX_PX / 2 <= hi


def test_an_arc_line_between_the_outer_ones_moves_clear_of_a_continuation_arrow() -> (
    None
):
    """Beside something a label avoids: a continuation arrow at the end of a
    wedge whose event runs past the day sits about the ring's middle radius and
    cuts short the circles crossing it. The third of four arc lines, "Badesee",
    fits on no such circle, but a line between the outermost and innermost may
    sit anywhere they don't overlap, so it moves inward, clear of the arrow,
    and the label shows the whole title (lines packed a line box apart below
    the outermost would show "Nachtangeln" / "Fischerhof" / "Bade…"). Offline
    only: the fixture is built on the offline width estimate."""
    frame = render(fx.WRAP_ARC_BESIDE_ARROW)
    wedge = frame.wedge(fx.ARROW_TITLE)
    lines = label_lines(frame, wedge)
    assert orientation(frame, wedge) == "arc", lines
    assert lines == ["Nachtangeln", "Fischerhof", "Badesee", "Nord"]
    placed = lines_by_element(frame, wedge)
    radii = [track_radius(frame, label) for label, _ in placed]
    assert len(radii) == 4 and None not in radii, radii
    found = [r for r in radii if r is not None]
    lo, hi = ring_radii(frame, 0)
    ring_middle = (lo + hi) / 2
    assert all(
        a - b >= LINE_BOX_PX - 0.01 for a, b in itertools.pairwise(found)
    )
    assert abs((found[0] + found[-1]) / 2 - ring_middle) <= 0.5, (found, lo, hi)
    # The third line sits more than a line box below the second.
    assert found[1] - found[2] > LINE_BOX_PX + 1, found
    assert (
        lo <= found[-1] - LINE_BOX_PX / 2 and found[0] + LINE_BOX_PX / 2 <= hi
    )


RADIAL_WRAPPED = [
    (f, s) for f, s in WRAPPED_AT_380 if dict(f.orientations)[s] == "radial"
]


@pytest.mark.parametrize(
    ("fixture", "summary"),
    RADIAL_WRAPPED,
    ids=[f"{f.id}-{title_of(s)[:30]}" for f, s in RADIAL_WRAPPED],
)
def test_each_line_of_a_wrapped_radial_label_runs_along_its_angle(
    fixture: fx.Fixture, summary: str
) -> None:
    """For a label of more than one line: each line's axis is within 1 degree
    of parallel to the radius through the label's angle (taken from the whole
    block's midpoint, not per line), and reads center to rim below 180 degrees,
    rim to center otherwise."""
    frame = render(fixture)
    wedge = frame.wedge(title_of(summary))
    lines = label_lines(frame, wedge)
    assert len(lines) >= 2, lines
    carriers = shown_labels(frame, wedge)
    svg = geo.owning_svg(carriers[0])
    assert svg is not None
    center = geo.view_center(svg)
    point = block_point(wedge)
    for carrier in carriers:
        angle, deviation, outward = axis_reading(
            run_direction(frame, carrier), point, center
        )
        assert deviation <= AXIS_TOLERANCE_DEG, (summary, angle, deviation)
        assert reads_as_required(angle, outward), (summary, angle, outward)


@pytest.mark.parametrize(
    ("fixture", "summary"),
    WRAPPED_AT_380,
    ids=[f"{f.id}-{title_of(s)[:30]}" for f, s in WRAPPED_AT_380],
)
def test_the_lines_run_from_the_side_the_glyph_tops_point_to(
    fixture: fx.Fixture, summary: str
) -> None:
    """Read in order, a wrapped label's lines run from the side its glyph tops
    point to toward the other side: for arc lines on ``<textPath>`` tracks,
    outermost first where the tops point away from the center (an angle of 270
    or more, or below 90) and innermost first otherwise; for radial lines
    placed one per label element, each line's placing point lies further along
    the tops' direction (the left of the text's direction, y down) than the
    next one's. A label laid out some other way is read by the browser render
    only."""
    frame = render(fixture)
    wedge = frame.wedge(title_of(summary))
    lines = label_lines(frame, wedge)
    assert len(lines) >= 2, lines
    placed = lines_by_element(frame, wedge)
    if len(placed) != len(lines):
        pytest.skip("lines not one per label element; read in the browser")
    svg = geo.owning_svg(wedge.element)
    assert svg is not None
    center = geo.view_center(svg)
    found = [track_radius(frame, label) for label, _ in placed]
    radii = [r for r in found if r is not None]
    if len(radii) == len(found):
        # The block's angle: that of the mean of every track's points (each
        # track's points sit evenly around its middle).
        tracks = [track_points(frame, label) or [] for label, _ in placed]
        mids = [
            (sum(p[0] for p in t) / len(t), sum(p[1] for p in t) / len(t))
            for t in tracks
        ]
        mid = (
            sum(p[0] for p in mids) / len(mids),
            sum(p[1] for p in mids) / len(mids),
        )
        angle = geo.dial_angle(center, mid)
        lower = 90 <= angle < 270
        pairs = list(itertools.pairwise(radii))
        if lower:
            assert all(a < b for a, b in pairs), (summary, angle, radii)
        else:
            assert all(a > b for a, b in pairs), (summary, angle, radii)
        return
    points = [placing_point(label) for label, _ in placed]
    carrier = shown_labels(frame, wedge)[0]
    dx, dy = run_direction(frame, carrier)
    tops = (dy, -dx)
    reach = [p[0] * tops[0] + p[1] * tops[1] for p in points]
    assert all(a > b for a, b in itertools.pairwise(reach)), (summary, reach)
