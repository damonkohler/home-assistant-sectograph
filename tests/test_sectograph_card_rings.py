"""Concentric rings of the sectograph card (``custom:sectograph-card``).

These check the rings as far as the rendered DOM and CSS show them, and the
colour rules under the full *neighbors* rule and the ring layout. Layout
(cover, ring and numeral geometry, label fit) is checked by the browser
fixture render (``tests/sectograph_fixture_render.mjs``) on the same
fixtures.

Every test renders a fixture from ``sectograph_card_fixtures`` through
``sectograph_card_runtime`` and compares the card with the placement that
``sectograph_card_terms`` works out. What the card must expose:

* each event wedge (``.event`` without ``.transit``) names its ring in
  ``data-ring``, ``0`` for the outermost ring and ``3`` for the innermost;
* each wedge's tooltip (``title``, or an SVG ``<title>`` child) is the
  event's full summary;
* each overflow stretch renders one ``.overflow-mark`` element (not an
  ``.event``) in ring 3, whose text is ``+N`` and whose tooltip lists the
  stretch's summaries;
* a zero-duration event that is not overflow renders an ``.event`` mark.
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Sequence
from datetime import datetime

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_terms as terms

at, ev = fx.at, fx.ev
HUE_TOLERANCE_DEG = 10.0
HUE_DEFINED_SATURATION = 0.1
MIN_SATURATION = 0.35
MARKER_MAX_CONTRAST = 1.25
TRANSIT_FILL = "#d68f3a"


def render(
    fixture: fx.Fixture,
    frames: Sequence[str] | None = None,
    order: Sequence[str] | None = None,
) -> rt.Rendered:
    scenario = fixture.scenario(frames)
    if order is not None:
        scenario = rt.Scenario(
            scenario.calendars,
            scenario.frames,
            tuple(order),
            scenario.states,
            scenario.config_json,
        )
    rendered = rt.render(scenario)
    assert rendered.errors() == [], rendered.errors()
    return rendered


def day_frames(fixture: fx.Fixture) -> tuple[str, ...]:
    """The fixture's own instant, the middle of every wedge-rendering event
    that lies on the dial day, and late evening."""
    day_end = datetime.fromisoformat(at(0, day=1))
    mids = []
    for t in fixture.placement.wedges:
        mid = t.start + (t.end - t.start) / 2
        if fx.DAY <= mid < day_end and mid.isoformat() != fixture.now:
            mids.append(mid.isoformat())
    return (fixture.now, *dict.fromkeys(mids), at(23, 58))


def rings_shown(frame: rt.Frame, fixture: fx.Fixture) -> dict[str, int | None]:
    """The ring each wedge-rendering event's wedge names."""
    return {
        t.summary: frame.wedge(t.summary).ring for t in fixture.placement.wedges
    }


def rings_expected(fixture: fx.Fixture) -> dict[str, int | None]:
    placement = fixture.placement
    return {t.summary: placement.ring_of(t) for t in placement.wedges}


def pair_report(a: rt.Wedge, b: rt.Wedge) -> str:
    return (
        f"{a.label} {rt.describe_color(a.rendered)} vs "
        f"{b.label} {rt.describe_color(b.rendered)}"
    )


def neighbor_failures(frame: rt.Frame, fixture: fx.Fixture) -> list[str]:
    failures = []
    for left, right in fixture.placement.neighbor_pairs():
        a, b = frame.wedge(left.summary), frame.wedge(right.summary)
        if not rt.distinct(a.rendered, b.rendered):
            failures.append(f"{frame.now}: {pair_report(a, b)}")
    return failures


def hue_drift(reference: rt.Color, later: rt.Color) -> str | None:
    if rt.hsl(later)[1] < HUE_DEFINED_SATURATION:
        return f"hue lost: {rt.describe_color(later)}"
    if rt.hue_distance(reference, later) > HUE_TOLERANCE_DEG:
        return (
            f"hue moved {rt.hue_distance(reference, later):.1f} deg: "
            f"{rt.describe_color(reference)} -> {rt.describe_color(later)}"
        )
    return None


def console_errors(rendered: rt.Rendered) -> list[str]:
    return [c["text"] for c in rendered.console if c["level"] == "error"]


def ids(fixtures: Sequence[fx.Fixture]) -> list[str]:
    return [f.id for f in fixtures]


OVERLAPPING = [
    f
    for f in fx.ALL_FIXTURES
    if any(
        terms.overlaps(a, b)
        for a, b in itertools.combinations(f.placement.wedges, 2)
    )
]
WITH_OVERFLOW = [f for f in fx.ALL_FIXTURES if f.placement.overflow]


# ---------------------------------------------------------------------------
# Placement into rings
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fixture", fx.ALL_FIXTURES, ids=ids(fx.ALL_FIXTURES))
def test_each_event_renders_in_the_ring_placement_gives_it(
    fixture: fx.Fixture,
) -> None:
    """Every event that renders a wedge names, in ``data-ring``, the ring its
    placement gives it: events in chronological order, each in the outermost
    ring not holding an overlapping event (0 outermost, at most 4 rings)."""
    frame = render(fixture).frames[0]
    assert rings_shown(frame, fixture) == rings_expected(fixture)


@pytest.mark.parametrize("fixture", OVERLAPPING, ids=ids(OVERLAPPING))
def test_overlapping_events_render_in_different_rings(
    fixture: fx.Fixture,
) -> None:
    """Every pair of overlapping events that both render a wedge renders in two
    different rings."""
    frame = render(fixture).frames[0]
    clashes = []
    for a, b in itertools.combinations(fixture.placement.wedges, 2):
        if not terms.overlaps(a, b):
            continue
        ra, rb = frame.wedge(a.summary).ring, frame.wedge(b.summary).ring
        if ra is None or rb is None or ra == rb:
            clashes.append(f"{a.summary} ring {ra} / {b.summary} ring {rb}")
    assert clashes == []


def test_events_overlapping_nothing_render_in_the_outermost_ring() -> None:
    """Across every fixture, each event that overlaps no other timed event
    renders in ring 0, so back-to-back events share it."""
    misplaced = []
    for fixture in fx.ALL_FIXTURES:
        alone = [
            t
            for t in fixture.placement.ordered
            if not any(
                terms.overlaps(t, other)
                for other in fixture.placement.ordered
                if other is not t
            )
        ]
        if not alone:
            continue
        frame = render(fixture).frames[0]
        for t in alone:
            ring = frame.wedge(t.summary).ring
            if ring != 0:
                misplaced.append(f"{fixture.id}: {t.summary} ring {ring}")
    assert misplaced == []


def test_back_to_back_events_share_the_outermost_ring() -> None:
    """Boundary: events touching end to start do not overlap, so all three
    render in ring 0."""
    frame = render(fx.BACK_TO_BACK).frames[0]
    assert rings_shown(frame, fx.BACK_TO_BACK) == {
        "Fixture Oak": 0,
        "Fixture Pine": 0,
        "Fixture Yew": 0,
    }


def test_a_transit_window_takes_no_ring() -> None:
    """A transit wedge overlapping an event is exempt, so the event,
    overlapping no other event, stays in ring 0."""
    frame = render(fx.TRANSIT_OVERLAP).frames[0]
    assert len(frame.transit_wedges) == 1
    assert frame.wedge("Fixture Dentist").ring == 0


def test_four_mutually_overlapping_events_fill_four_rings_without_a_mark() -> (
    None
):
    """Boundary: four mutually overlapping events (the ring cap) render in
    rings 0-3 and no "+N" mark appears."""
    frame = render(fx.FOUR_MUTUAL).frames[0]
    assert rings_shown(frame, fx.FOUR_MUTUAL) == {
        f"Fixture Quad {i + 1}": i for i in range(4)
    }
    assert frame.overflow_marks == []


# ---------------------------------------------------------------------------
# Hue and ring hold as time passes
# ---------------------------------------------------------------------------

STABILITY = [
    fx.NESTED,
    fx.CHAIN,
    fx.FIVE_AND_PAIR,
    fx.MIDNIGHT_SEAM,
    fx.CROSS_CALENDAR,
    fx.ZERO_DURATION,
]


@pytest.mark.parametrize("fixture", STABILITY, ids=ids(STABILITY))
def test_hue_and_ring_hold_as_the_clock_moves_through_the_day(
    fixture: fx.Fixture,
) -> None:
    """One card rendered before its events, in the middle of each and late in
    the evening; every event keeps the ring placement gives it and its hue
    (within 10 degrees) in every frame."""
    rendered = render(fixture, day_frames(fixture))
    expected = rings_expected(fixture)
    reference = rendered.frames[0]
    drifts = []
    for frame in rendered.frames:
        shown = rings_shown(frame, fixture)
        if shown != expected:
            drifts.append(f"{frame.now}: rings {shown} != {expected}")
        for t in fixture.placement.wedges:
            drift = hue_drift(
                reference.wedge(t.summary).rendered,
                frame.wedge(t.summary).rendered,
            )
            if drift:
                drifts.append(f"{frame.now} {t.summary}: {drift}")
    assert drifts == []


# ---------------------------------------------------------------------------
# Every pair of neighbors is distinct
# ---------------------------------------------------------------------------

MULTI = [f for f in fx.ALL_FIXTURES if len(f.placement.wedges) >= 2]


@pytest.mark.parametrize("fixture", MULTI, ids=ids(MULTI))
def test_neighbors_render_distinct_colors(fixture: fx.Fixture) -> None:
    """Every pair of *neighbors* (chronological among the wedge-rendering
    events, consecutive within a ring, or overlapping) renders distinct colours
    before, during and after the day."""
    rendered = render(fixture, day_frames(fixture))
    failures = [
        f
        for frame in rendered.frames
        for f in neighbor_failures(frame, fixture)
    ]
    assert failures == []


SPLIT_SPAN = fx.Fixture(
    "split_span",
    (
        rt.Calendar(
            "calendar.fixture_north", (ev("Fixture Span", at(8), at(20)),)
        ),
        rt.Calendar(
            "calendar.fixture_south",
            tuple(
                ev(f"Fixture Slot {i + 1}", at(9 + 2 * i), at(10 + 2 * i))
                for i in range(6)
            ),
        ),
    ),
    at(7),
)


@pytest.mark.parametrize(
    "order",
    [
        ("calendar.fixture_north", "calendar.fixture_south"),
        ("calendar.fixture_south", "calendar.fixture_north"),
    ],
    ids=["north-first", "south-first"],
)
def test_overlapping_neighbors_from_two_calendars_are_distinct_in_any_order(
    order: tuple[str, str],
) -> None:
    """A long event in one calendar overlapping six short ones in another
    renders distinct from each, whichever calendar answers first."""
    rendered = render(SPLIT_SPAN, (at(7), at(12, 30)), order=order)
    failures = [
        f
        for frame in rendered.frames
        for f in neighbor_failures(frame, SPLIT_SPAN)
    ]
    assert failures == []


# ---------------------------------------------------------------------------
# The first event and the events reaching midnight, with rings
# ---------------------------------------------------------------------------

MIDNIGHT = [fx.MIDNIGHT_SEAM, fx.ZERO_DURATION, fx.OVERFLOW_MIDNIGHT]


@pytest.mark.parametrize("fixture", MIDNIGHT, ids=ids(MIDNIGHT))
def test_first_event_distinct_from_wedges_reaching_midnight_with_rings(
    fixture: fx.Fixture,
) -> None:
    """The first timed event starts at 00:00; every other wedge-rendering event
    ending at or after 24:00, in any ring, renders distinct from it, and every
    wedge sits in its placed ring."""
    rendered = render(fixture, (fixture.now, at(23, 30)))
    first = fixture.placement.ordered[0]
    day_end = datetime.fromisoformat(at(0, day=1))
    late = [
        t
        for t in fixture.placement.wedges
        if t is not first and t.end >= day_end
    ]
    assert late, "the fixture has no wedge reaching midnight"
    failures = []
    for frame in rendered.frames:
        if rings_shown(frame, fixture) != rings_expected(fixture):
            failures.append(f"{frame.now}: rings {rings_shown(frame, fixture)}")
        a = frame.wedge(first.summary)
        for t in late:
            b = frame.wedge(t.summary)
            if not rt.distinct(a.rendered, b.rendered):
                failures.append(f"{frame.now}: {pair_report(a, b)}")
    assert failures == []


# ---------------------------------------------------------------------------
# Past is darker, past neighbors stay distinct
# ---------------------------------------------------------------------------

PAST = [fx.NESTED, fx.LONG_FIVE_SHORT, fx.SAME_RING_FAR, fx.CHAIN]


@pytest.mark.parametrize("fixture", PAST, ids=ids(PAST))
def test_past_wedges_in_every_ring_are_darker_and_neighbors_stay_distinct(
    fixture: fx.Fixture,
) -> None:
    """Each event, in whatever ring placement gives it, renders with lower
    relative luminance once past than when upcoming, and once every event is
    past all neighbors stay distinct."""
    rendered = render(fixture, (fixture.now, at(23, 30)))
    upcoming, past = rendered.frames
    failures = []
    if rings_shown(past, fixture) != rings_expected(fixture):
        failures.append(f"rings {rings_shown(past, fixture)}")
    for t in fixture.placement.wedges:
        before = upcoming.wedge(t.summary).rendered
        after = past.wedge(t.summary).rendered
        if not rt.relative_luminance(after) < rt.relative_luminance(before):
            failures.append(
                f"{t.summary}: past {rt.describe_color(after)} is not darker "
                f"than upcoming {rt.describe_color(before)}"
            )
    failures += neighbor_failures(past, fixture)
    assert failures == []


# ---------------------------------------------------------------------------
# In-progress emphasis, the same in every ring
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fixture", "during"),
    [(fx.NESTED, at(11)), (fx.INNER_SHORT, at(10, 40))],
    ids=["nested", "inner_ring_short"],
)
def test_in_progress_emphasis_is_the_same_in_every_ring(
    fixture: fx.Fixture, during: str
) -> None:
    """With events in progress in several rings at once, each in-progress wedge
    carries the same visual emphasis (see ``terms.emphasis_declarations``)
    whatever its hue and ring, and no upcoming or past wedge carries it."""
    rendered = render(fixture, (fixture.now, during, at(23, 30)))
    in_progress: list[rt.Wedge] = []
    others: list[rt.Wedge] = []
    for frame in rendered.frames:
        for t in fixture.placement.wedges:
            wedge = frame.wedge(t.summary)
            if t.state_at(frame.now) == "in_progress":
                in_progress.append(wedge)
            else:
                others.append(wedge)
    assert len(in_progress) == len(fixture.placement.wedges)
    in_rings = {w.ring for w in in_progress}
    assert None not in in_rings and len(in_rings) >= 3, (
        f"in-progress wedges are not in several rings: {in_rings}"
    )
    emphasis = terms.emphasis_declarations(
        [w.signature() for w in in_progress], [w.signature() for w in others]
    )
    assert emphasis, (
        "no visual declaration is shared by every in-progress wedge and "
        f"absent from upcoming and past ones: {in_progress[0].signature()}"
    )


# ---------------------------------------------------------------------------
# The continuation marker in a ring
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "now"),
    [("upcoming", at(21)), ("in_progress", at(23, 30))],
)
def test_continuation_marker_of_an_inner_ring_event_uses_its_hue_and_treatment(
    state: str, now: str
) -> None:
    """Night Owl (23:00-01:00) overlaps Late Film, so it renders in ring 1; its
    continuation marker sits inside its wedge and has its hue (within 10
    degrees) and treatment (contrast to the wedge's rendered colour at most
    1.25:1)."""
    rendered = render(fx.MIDNIGHT_SEAM, (now,))
    wedge = rendered.frames[0].wedge("Fixture Night Owl")
    night_owl = fx.MIDNIGHT_SEAM.placement.ordered[2]
    assert night_owl.state_at(now) == state
    assert wedge.ring == 1
    marker = wedge.marker_paint()
    assert marker is not None, "the continuation marker is not painted"
    assert rt.hue_distance(marker.rendered, wedge.rendered) <= HUE_TOLERANCE_DEG
    assert rt.contrast(marker.rendered, wedge.rendered) <= MARKER_MAX_CONTRAST


def test_an_overflow_event_crossing_midnight_renders_no_continuation_marker() -> (
    None
):
    """In the overflow-midnight fixture only the four wedge-rendering events
    past midnight carry a continuation marker; the overflow event Encore
    renders neither wedge nor marker."""
    frame = render(fx.OVERFLOW_MIDNIGHT).frames[0]
    markers = [e for e in frame.root.iter() if rt.MARKER_CLASS in e.classes]
    assert frame.wedges_for("Fixture Encore") == []
    owners = sorted(
        w.summary for w in frame.event_wedges if w.marker() is not None
    )
    assert owners == [f"Fixture Gala {i}" for i in range(1, 5)]
    assert len(markers) == 4


# ---------------------------------------------------------------------------
# Overflow renders no wedge, one "+N" mark per stretch
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fixture", WITH_OVERFLOW, ids=ids(WITH_OVERFLOW))
def test_overflow_events_render_no_wedge(fixture: fx.Fixture) -> None:
    """An event with no free ring among the four renders no wedge (by label or
    tooltip, or as an extra unnamed wedge), and every other event still renders
    its wedge in its placed ring."""
    frame = render(fixture).frames[0]
    drawn = {
        t.summary: len(frame.wedges_for(t.summary))
        for t in fixture.placement.overflow
    }
    assert drawn == {t.summary: 0 for t in fixture.placement.overflow}
    assert len(frame.event_wedges) == len(fixture.placement.wedges)
    assert rings_shown(frame, fixture) == rings_expected(fixture)


@pytest.mark.parametrize("fixture", WITH_OVERFLOW, ids=ids(WITH_OVERFLOW))
def test_one_plus_n_mark_per_overflow_stretch(fixture: fx.Fixture) -> None:
    """The innermost ring (``data-ring`` 3) shows one ``.overflow-mark`` per
    overflow stretch; its text is ``+N`` for the N overflow events in the
    stretch, and its tooltip lists their summaries and no other event's."""
    frame = render(fixture).frames[0]
    marks = frame.overflow_marks
    stretches = fixture.placement.stretches()
    assert len(marks) == len(stretches), (
        f"{len(marks)} marks for {len(stretches)} stretches"
    )
    everyone = [t.summary for t in fixture.placement.ordered]
    unmatched = []
    for stretch in stretches:
        names = {t.summary for t in stretch}
        hits = [
            m
            for m in marks
            if names == {s for s in everyone if s in (rt.tooltip_of(m) or "")}
        ]
        if len(hits) != 1:
            unmatched.append(f"no single mark lists exactly {sorted(names)}")
            continue
        mark = hits[0]
        shown = mark.text(skip=lambda e: e.tag == "title")
        if shown != f"+{len(stretch)}":
            unmatched.append(f"mark text {shown!r} for {sorted(names)}")
        if rt.ring_of(mark) != terms.INNERMOST_RING:
            unmatched.append(
                f"mark for {sorted(names)} in ring {rt.ring_of(mark)}"
            )
    assert unmatched == []


SEVERAL_STRETCHES = [
    f for f in fx.ALL_FIXTURES if len(f.placement.stretches()) >= 2
]


def mark_disc(mark: rt.Element) -> tuple[float, float, float]:
    """The disc a "+N" mark paints: its one ``<circle>``'s center and
    radius."""
    circles = [e for e in mark.iter() if e.tag == "circle"]
    if len(circles) != 1:
        raise rt.HarnessError(f"a mark paints {len(circles)} circles, not 1")
    (circle,) = circles
    return (
        float(circle.attrs["cx"]),
        float(circle.attrs["cy"]),
        float(circle.attrs["r"]),
    )


@pytest.mark.parametrize(
    "fixture", SEVERAL_STRETCHES, ids=ids(SEVERAL_STRETCHES)
)
def test_plus_n_marks_never_lie_on_each_other(fixture: fx.Fixture) -> None:
    """Each stretch's "+N" mark stays readable and hoverable, so no two marks'
    discs intersect, however close their stretches are (10 minutes apart, or on
    either side of 00:00)."""
    frame = render(fixture).frames[0]
    discs = [mark_disc(m) for m in frame.overflow_marks]
    assert len(discs) == len(fixture.placement.stretches())
    clashes = [
        f"discs at ({ax}, {ay}) and ({bx}, {by}) are "
        f"{math.hypot(ax - bx, ay - by):.2f} px apart"
        for (ax, ay, ar), (bx, by, br) in itertools.combinations(discs, 2)
        if math.hypot(ax - bx, ay - by) < ar + br
    ]
    assert clashes == []


@pytest.mark.parametrize("fixture", WITH_OVERFLOW, ids=ids(WITH_OVERFLOW))
def test_a_card_with_overflow_renders_without_error(
    fixture: fx.Fixture,
) -> None:
    """The card renders without error: no failed frame, no console error, and
    the dial drawn."""
    rendered = render(fixture, day_frames(fixture))
    assert console_errors(rendered) == []
    assert all(len(frame.dials) == 1 for frame in rendered.frames)


# ---------------------------------------------------------------------------
# Transit wedges keep their colour and opacity
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("now", "opacity"), [(at(8), 0.7), (at(11), 0.35)], ids=["upcoming", "past"]
)
def test_transit_wedges_keep_their_color_and_opacity_beside_rings(
    now: str, opacity: float
) -> None:
    """A transit wedge overlapping an event keeps the orange fill and its
    opacity (0.7, or 0.35 once its window has passed)."""
    frame = render(fx.TRANSIT_OVERLAP, (now,)).frames[0]
    (transit,) = frame.transit_wedges
    assert transit.paint.fill == rt.parse_color(TRANSIT_FILL)
    assert transit.paint.opacity == pytest.approx(opacity)


# ---------------------------------------------------------------------------
# Full summaries, zero-duration marks
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("fixture", fx.ALL_FIXTURES, ids=ids(fx.ALL_FIXTURES))
def test_every_wedge_tooltip_is_the_full_summary(fixture: fx.Fixture) -> None:
    """Hovering a wedge shows the event's full summary: each
    wedge-rendering event's wedge (a zero-duration mark included) has a
    tooltip that is exactly its summary, however short its span. The
    harness reads an SVG ``<title>`` with whitespace collapsed, so a
    summary with doubled spaces is compared that way (the browser render
    reads the raw tooltip)."""
    frame = render(fixture).frames[0]
    tooltips = {
        t.summary: frame.wedge(t.summary).title
        for t in fixture.placement.wedges
    }

    def read(wedge: rt.Wedge, summary: str) -> str:
        if "title" in wedge.element.attrs:
            return summary
        return " ".join(summary.split())

    assert tooltips == {
        t.summary: read(frame.wedge(t.summary), t.summary)
        for t in fixture.placement.wedges
    }


@pytest.mark.parametrize(
    "summary", ["Fixture Noon Pin", "Fixture Tea Pin", "Fixture Midnight Pin"]
)
def test_zero_duration_events_render_a_mark_in_their_hue_and_treatment(
    summary: str,
) -> None:
    """A zero-duration event that is not overflow renders a mark that counts as
    its wedge: an ``.event`` in its placed ring, painted in a saturated hue
    that holds over the day, darker once past than upcoming, and distinct from
    its neighbors."""
    frames = (at(0, 1), at(11, 59), at(15, 59), at(23, 30))
    rendered = render(fx.ZERO_DURATION, frames)
    placement = fx.ZERO_DURATION.placement
    pin = next(t for t in placement.wedges if t.summary == summary)
    failures = []
    paints = []
    for frame in rendered.frames:
        wedges = frame.wedges_for(summary)
        if len(wedges) != 1:
            failures.append(f"{frame.now}: {len(wedges)} marks")
            continue
        mark = wedges[0]
        if mark.ring != placement.ring_of(pin):
            failures.append(f"{frame.now}: ring {mark.ring}")
        color = mark.rendered
        if rt.hsl(color)[1] < MIN_SATURATION:
            failures.append(
                f"{frame.now}: unsaturated {rt.describe_color(color)}"
            )
        paints.append((pin.state_at(frame.now), color))
        failures += neighbor_failures(frame, fx.ZERO_DURATION)
    for (_, a), (_, b) in itertools.pairwise(paints):
        drift = hue_drift(a, b)
        if drift:
            failures.append(drift)
    upcoming = [c for s, c in paints if s == "upcoming"]
    past = [c for s, c in paints if s == "past"]
    if (
        upcoming
        and past
        and not (
            rt.relative_luminance(past[-1]) < rt.relative_luminance(upcoming[0])
        )
    ):
        failures.append("the past mark is not darker than the upcoming one")
    assert failures == []


Point = tuple[float, float]


def polygon_of(path: str) -> list[Point]:
    """The corners of a path drawn with straight lines only (``M``, ``L``,
    ``Z``)."""
    tokens = re.findall(r"[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)", path)
    if {t for t in tokens if t.isalpha()} - {"M", "L", "Z"}:
        raise rt.HarnessError(f"not a straight-line path: {path!r}")
    numbers = [float(t) for t in tokens if not t.isalpha()]
    return list(zip(numbers[0::2], numbers[1::2], strict=True))


def polygons_apart(a: Sequence[Point], b: Sequence[Point]) -> bool:
    """Whether two convex polygons share no area (separating axis)."""
    for poly in (a, b):
        for (x1, y1), (x2, y2) in zip(poly, [*poly[1:], poly[0]], strict=True):
            nx, ny = y2 - y1, x1 - x2
            pa = [nx * x + ny * y for x, y in a]
            pb = [nx * x + ny * y for x, y in b]
            if max(pa) <= min(pb) or max(pb) <= min(pa):
                return True
    return False


def zero_duration_bar(wedge: rt.Wedge) -> list[Point]:
    paths = [e for e in wedge.element.elements() if e.tag == "path"]
    if len(paths) != 1:
        raise rt.HarnessError(f"a mark draws {len(paths)} paths, not 1")
    return polygon_of(paths[0].attrs["d"])


ZERO_DURATION_PAIRS = [fx.PINS_TOGETHER, fx.ZERO_DURATION, fx.SHORT_NEIGHBORS]


@pytest.mark.parametrize(
    "fixture", ZERO_DURATION_PAIRS, ids=ids(ZERO_DURATION_PAIRS)
)
def test_zero_duration_marks_in_one_ring_never_lie_on_each_other(
    fixture: fx.Fixture,
) -> None:
    """Zero-duration events at one instant, or minutes apart, share a ring
    (none overlaps another), yet each mark stays visible and hovers as its own
    event, so no two marks in a ring share any area."""
    frame = render(fixture).frames[0]
    pins = [t for t in fixture.placement.wedges if t.zero_duration]
    bars = {t.summary: zero_duration_bar(frame.wedge(t.summary)) for t in pins}
    clashes = [
        f"{a.summary} / {b.summary}"
        for a, b in itertools.combinations(pins, 2)
        if fixture.placement.ring_of(a) == fixture.placement.ring_of(b)
        and not polygons_apart(bars[a.summary], bars[b.summary])
    ]
    assert clashes == []


def test_a_zero_duration_overflow_event_renders_no_mark() -> None:
    """A zero-duration event with no free ring renders no mark of its own; it
    is listed by the "+1" mark instead."""
    frame = render(fx.ZERO_OVERFLOW).frames[0]
    assert frame.wedges_for("Fixture Ghost Pin") == []
    assert [rt.tooltip_of(m) or "" for m in frame.overflow_marks] != []
    assert all(
        "Fixture Ghost Pin" in (rt.tooltip_of(m) or "")
        for m in frame.overflow_marks
    )


# ---------------------------------------------------------------------------
# Unchanged behaviour, with rings
# ---------------------------------------------------------------------------

PHANTOM = rt.Calendar(
    "calendar.fixture_phantom",
    (ev("Fixture Phantom", at(8, 30), at(12)),),
    fails=True,
)
CHAIN_WITH_FAILING = fx.Fixture(
    "chain_with_failing",
    (PHANTOM, *fx.CHAIN.calendars),
    at(8),
)


def test_a_failing_calendar_leaves_the_others_placed_without_it() -> None:
    """A calendar whose request fails (its event would take ring 0) leaves the
    remaining events placed, and coloured, as if it had no events; the card
    renders without error."""
    rendered = render(CHAIN_WITH_FAILING, (at(8), at(9, 45)))
    assert console_errors(rendered) == []
    failures = []
    for frame in rendered.frames:
        assert len(frame.dials) == 1
        assert frame.wedges_for("Fixture Phantom") == []
        shown = rings_shown(frame, CHAIN_WITH_FAILING)
        if shown != rings_expected(fx.CHAIN):
            failures.append(f"{frame.now}: rings {shown}")
        failures += neighbor_failures(frame, CHAIN_WITH_FAILING)
    assert failures == []


CHAIN_WITH_ALL_DAY = fx.Fixture(
    "chain_with_all_day",
    (
        rt.Calendar(
            fx.CHAIN.calendars[0].entity_id,
            (
                *fx.CHAIN.calendars[0].events,
                ev("Fixture Holiday", "2031-02-12", "2031-02-13"),
            ),
        ),
    ),
    at(8),
)


def test_an_all_day_badge_lets_the_pointer_reach_the_wedges_under_it() -> None:
    """The all-day badge sits over the top of the dial, where wedges near 00:00
    lie; it takes no pointer events, so hovering or pressing a wedge under it
    still reaches the wedge."""
    frame = render(fx.BADGE_AT_MIDNIGHT).frames[0]
    (badge,) = frame.all_day_badges
    assert frame.cascade.computed(badge).value("pointer-events") == "none"


def test_all_day_badges_keep_their_rendering_beside_rings() -> None:
    """An all-day event beside overlapping timed events keeps its badge (label,
    background, white border and text) and takes no ring; the timed events take
    the rings placement gives them."""
    frame = render(CHAIN_WITH_ALL_DAY).frames[0]
    (badge,) = frame.all_day_badges
    computed = frame.cascade.computed(badge)
    _, background = rt.background_of(computed)
    assert badge.text() == "Fixture Holiday"
    assert background is not None
    assert rt.parse_color(background) == rt.parse_color("#58afe4")
    assert computed.value("border") == "1px solid white"
    assert computed.value("color") == "white"
    assert frame.wedges_for("Fixture Holiday") == []
    assert rings_shown(frame, CHAIN_WITH_ALL_DAY) == rings_expected(fx.CHAIN)


# ---------------------------------------------------------------------------
# Short wedges beside zero-duration marks
# ---------------------------------------------------------------------------

SHARED_AREA_MAX_PX2 = 0.5
WEDGE_MIN_AREA_PX2 = 2.0
PIN_MIN_AREA_PX2 = 6.0
PIN_ARC_MAX_PX = 6.0


def painted_outline(wedge: rt.Wedge) -> geo.Outline:
    """What a wedge or zero-duration mark paints: the ``<path>`` elements
    of its subtree, less its continuation marker, any label HTML and any
    path that only carries a label's text (``geo.painted_paths``)."""
    return geo.outline(geo.painted_paths(wedge.element))


def dial_center(frame: rt.Frame) -> geo.Point:
    wedge = frame.event_wedges[0]
    svg_el = geo.owning_svg(wedge.element)
    if svg_el is None:
        raise rt.HarnessError("event wedges are not drawn in an <svg>")
    return geo.view_center(svg_el)


def time_angle(instant: datetime) -> float:
    local = instant.astimezone(fx.ZONE)
    return (local.hour + local.minute / 60 + local.second / 3600) * 15


def arc_from(center: geo.Point, p: geo.Point, angle: float) -> float:
    """How far *p* lies from the dial angle *angle*, along its circle."""
    gap = geo.angle_gap(geo.dial_angle(center, p), angle)
    return math.dist(center, p) * math.radians(gap)


# The pin-edge fixtures hold a wedge ending or starting at a bar; the
# others are controls.
SHORT_BESIDE_PINS = [
    *fx.PIN_EDGE_FIXTURES,
    *fx.PIN_SLIVER_FIXTURES,
    *fx.PIN_GROUP_FIXTURES,
    fx.SHORT_NEIGHBORS,
    fx.PINS_TOGETHER,
    fx.ZERO_DURATION,
]


@pytest.mark.parametrize(
    "fixture", SHORT_BESIDE_PINS, ids=ids(SHORT_BESIDE_PINS)
)
def test_short_wedges_and_the_marks_beside_them_share_no_painted_area(
    fixture: fx.Fixture,
) -> None:
    """A wedge too short for the zero-duration marks at both its edges, or for
    one mark and a ring-mate, shares no painted area with them (or the shared
    part would hover as the mark), in one ring or in ring 3 of 4. Each wedge
    still paints, and each mark stays visible at its own time."""
    frame = render(fixture).frames[0]
    center = dial_center(frame)
    shapes = {
        t.summary: painted_outline(frame.wedge(t.summary))
        for t in fixture.placement.wedges
    }
    failures = []
    for t in fixture.placement.wedges:
        area = shapes[t.summary].area
        floor = PIN_MIN_AREA_PX2 if t.zero_duration else WEDGE_MIN_AREA_PX2
        if area < floor:
            failures.append(f"{t.summary} paints {area:.1f} px^2")
        if t.zero_duration:
            far = max(
                arc_from(center, p, time_angle(t.start))
                for p in shapes[t.summary].points()
            )
            if far > PIN_ARC_MAX_PX:
                failures.append(
                    f"{t.summary} reaches {far:.1f} px off its time"
                )
    for a, b in itertools.combinations(fixture.placement.wedges, 2):
        shared = geo.shared_area(shapes[a.summary], shapes[b.summary])
        if shared > SHARED_AREA_MAX_PX2:
            failures.append(
                f"{a.summary} and {b.summary} share {shared:.1f} px^2 "
                f"({shapes[a.summary].area:.0f} / "
                f"{shapes[b.summary].area:.0f} px^2 painted)"
            )
    assert failures == []


MIN_WEDGE_ARC_PX = 2.0
ARC_SAMPLE_DEG = 0.02
ARC_SPAN_DEG = 6.0
RADIUS_STEP_PX = 0.5


def widest_arc(center: geo.Point, shape: geo.Outline, around: float) -> float:
    """The longest arc about the dial *center* inside *shape*, sampled every
    RADIUS_STEP_PX of radius and ARC_SAMPLE_DEG of angle within
    ARC_SPAN_DEG of *around*."""
    radii = [math.dist(center, p) for p in shape.points()]
    steps = round(2 * ARC_SPAN_DEG / ARC_SAMPLE_DEG)
    best = 0.0
    r = min(radii)
    while r <= max(radii):
        inside = 0
        for k in range(steps + 1):
            a = math.radians(around - ARC_SPAN_DEG + k * ARC_SAMPLE_DEG)
            inside += shape.contains(
                center[0] + r * math.sin(a), center[1] - r * math.cos(a)
            )
        best = max(best, r * math.radians(inside * ARC_SAMPLE_DEG))
        r += RADIUS_STEP_PX
    return best


@pytest.mark.parametrize(
    "fixture", fx.PIN_SLIVER_FIXTURES, ids=ids(fx.PIN_SLIVER_FIXTURES)
)
def test_a_wedge_between_bars_is_never_a_sliver(fixture: fx.Fixture) -> None:
    """A short wedge between two zero-duration marks, which cutting along both
    bars would leave under MIN_WEDGE_ARC_PX wide, still reaches that width
    somewhere, so its painted area stays visible and within the pointer's
    reach."""
    frame = render(fixture).frames[0]
    center = dial_center(frame)
    failures = []
    for t in fixture.placement.wedges:
        if t.zero_duration:
            continue
        mid = time_angle(t.start + (t.end - t.start) / 2)
        shape = painted_outline(frame.wedge(t.summary))
        width = widest_arc(center, shape, mid)
        if width < MIN_WEDGE_ARC_PX:
            failures.append(f"{t.summary} is at most {width:.2f} px wide")
    assert failures == []
