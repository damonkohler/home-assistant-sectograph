"""The look of the sectograph card's dial, center, events and trips.

The criteria are those of the plan "Sectograph Bold Look". ``Ink``
(``sectograph_card_ink``) reads what the card draws in SVG at a place of the
dial; the browser fixture render (``tests/sectograph_fixture_render.mjs``)
checks that reading and the places of the text. The day and night line is in
``test_sectograph_card_rim.py`` and the weather graphs are in
``test_sectograph_card_weather.py``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Sequence

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_runtime as rt
from tests.sectograph_card_ink import (
    Ink,
    across,
    along,
    drawn,
    same,
    sizes,
    stretches,
)

CENTER, EDGE = (0x23, 0x25, 0x2C), (0x14, 0x15, 0x19)
TEXT, GRAPHIC = 4.5, 3.0
# The rings lie between these places, px in from the dial's edge and px out
# from its center, 2 px apart. The day/night line's circle lies LINE_PX in.
RINGS_IN_PX, RINGS_FROM_PX, RING_GAP_PX = 64, 50, 2
GUTTER_PX, LINE_PX = 20, 23
DIALS = [380, 280]

Event = tuple[str, str, str]
Trips = Sequence[tuple[str, str]]
SKY = fx.sky_state(fx.DAWN_UTC, fx.SUNRISE_UTC, fx.SUNSET_UTC, fx.DUSK_UTC)


def card(
    events: Sequence[Event],
    now: str = fx.at(9),
    trips: Trips = (),
    width: int = 380,
    config: dict[str, object] | None = None,
    states: tuple[rt.State, ...] = (),
) -> rt.Frame:
    """A dial of *events* (summary, start, end) and *trips* (leave time, start
    of the trip's event)."""
    sensors = [
        rt.transit_state(f"sensor.fixture_trip_{k}", *trip)
        for k, trip in enumerate(trips)
    ]
    names = [sensor.entity_id for sensor in sensors]
    own = tuple(rt.Event(*e) for e in events)
    rendered = rt.render(
        rt.Scenario(
            (rt.Calendar("calendar.fixture", own),),
            (now,),
            states=(*sensors, *states),
            config_json=json.dumps(
                {"transit_entities": names, **(config or {})}
            ),
            width=width,
        )
    )
    assert rendered.errors() == [], rendered.errors()
    return rendered.frames[0]


def band(
    width: int = 380, ring: int = 0, rings: int = 1
) -> tuple[float, float]:
    """The inner and outer radius of a ring."""
    outer = width / 2 - RINGS_IN_PX
    step = (outer - RINGS_FROM_PX + RING_GAP_PX) / rings
    return outer - ring * step - step + RING_GAP_PX, outer - ring * step


def angle(instant: str) -> float:
    h, m, s = (int(v) for v in instant[11:19].split(":"))
    return (h + m / 60 + s / 3600) * 15


def coral(color: rt.Color) -> bool:
    hue, saturation, _ = rt.hsl(color)
    return (hue <= 20 or hue >= 350) and saturation >= 0.6


def darker(limit: float) -> Callable[[rt.Color], bool]:
    return lambda color: rt.relative_luminance(color) < limit


def light(color: rt.Color) -> bool:
    return rt.relative_luminance(color) > 0.5


# ---------------------------------------------------------------------------
# The dial, its center and its numbers
# ---------------------------------------------------------------------------


def test_the_dial_is_a_dark_radial_gradient_without_marks() -> None:
    """Criteria 1 and 5: from #23252c at the center to #141519 at the edge,
    with no tick marks and no dots, but the day and night line's."""
    ink = Ink(card([]))
    for share in (0, 0.25, 0.5, 0.75, 1):
        want = rt.Color(
            *(a + (b - a) * share for a, b in zip(CENTER, EDGE, strict=True))
        )
        got = ink.surface(share * ink.half)
        assert same(got, want), f"{got.hex()}, want {want.hex()} at {share}"
    lit = Ink(card([], states=(SKY,)))
    for dial, reach in ((ink, 190), (lit, 162)):
        places = ((k / 2, r) for k in range(720) for r in range(47, reach, 2))
        assert [place for place in places if not dial.bare(*place)] == []


def _px(frame: rt.Frame, el: rt.Element) -> str | None:
    return frame.cascade.computed(el).value("font-size")


def _of_class(frame: rt.Frame, name: str) -> list[rt.Element]:
    return [e for e in frame.root.iter() if name in e.classes]


def _text_color(frame: rt.Frame, el: rt.Element) -> rt.Color:
    """The color *el*'s HTML text takes, its own or its nearest ancestor's."""
    values = (frame.cascade.computed(e).value("color") for e in el.chain())
    color = rt.parse_color(next(v for v in values if v))
    assert color is not None
    return color


def test_the_center_shows_the_time_and_the_day_on_a_near_black_disc() -> None:
    """Criterion 2."""
    frame = card([], fx.at(9, 20))
    ((time,), (day,)) = (_of_class(frame, name) for name in ("time", "day"))
    weight = frame.cascade.computed(time).value("font-weight")
    assert (time.text(), _px(frame, time), weight) == ("9:20", "26px", "500")
    assert (day.text(), _px(frame, day)) == ("Wed 12", "12px")
    ink = Ink(frame)
    disc = ink.at(200, 30)
    assert rt.relative_luminance(disc) < 0.006, f"the disc is {disc.hex()}"
    assert rt.contrast(_text_color(frame, day), disc) >= TEXT
    reach = stretches(lambda r: not ink.bare(200, r), 0, 60)
    assert reach == [pytest.approx((0, 45), abs=0.5)]


CLOCKS = [
    (fx.at(0), 0.0),
    (fx.at(9, 20), 140.0),
    (fx.at(23, 59), 359.75),
    # The days with 23 and with 25 hours.
    ("2031-03-30T09:20:00+02:00", 140.0),
    ("2031-10-26T09:20:00+01:00", 140.0),
]


@pytest.mark.parametrize(("now", "at"), CLOCKS, ids=[c[0][:16] for c in CLOCKS])
def test_the_ring_round_the_center_fills_with_the_day(
    now: str, at: float
) -> None:
    """Criterion 3: 3 px wide, coral from the top to now and gray after it; at
    00:00 gray but one round coral dot at the top."""
    ink = Ink(card([], now))
    disc = ink.at(200, 30)
    (ring,) = stretches(lambda r: not same(ink.at(200, r), disc), 30, 45)
    assert ring == pytest.approx((42, 45), abs=0.5)
    angles = [k / 2 + 0.2 for k in range(720)]
    done = [a for a in angles if coral(ink.at(a, 43.5))]
    if at:
        assert done == [a for a in angles if a < at]
    else:
        dot, side = (sizes(across(ink, 0, r, coral)) for r in (43.5, 44.7))
        assert dot == [pytest.approx(3, abs=0.5)]
        assert side < dot, "the dot is not round"
        assert all(a < 4 or a > 356 for a in done)
    if at < 340:
        gray = ink.at(at + 10, 43.5)
        assert rt.hsl(gray)[1] < 0.25, gray.hex()


@pytest.mark.parametrize("width", DIALS)
@pytest.mark.parametrize("sun", [True, False], ids=["sun", "no_sun"])
def test_the_hand_ends_in_a_dot_on_the_day_and_night_lines_circle(
    sun: bool, width: int
) -> None:
    """Criterion 4, with and without a line there: 2 px of coral with a dark
    edge from the ring to the circle's middle, over an event in progress, and
    nothing in the gutter."""
    under = ("Fixture Under", fx.at(8), fx.at(11))
    ink = Ink(
        card([under], fx.at(9, 20), (), width, {"show_sun": sun}, (SKY,)),
        skip=(),
    )
    for radius in (55, 70, ink.half - 40):
        line = across(ink, 140, radius, coral)
        assert line == [pytest.approx((-1, 1), abs=0.3)]
        dark = darker(rt.relative_luminance(ink.surface(radius)))
        assert all(dark(ink.at(140, radius, x)) for x in (-1.5, 1.5))
    ((low, high),) = along(ink, 140, coral, 45, ink.half)
    assert low <= 46, "the hand starts clear of the ring"
    circle = ink.half - LINE_PX
    (dot,) = sizes(across(ink, 140, circle, coral))
    assert 4 <= dot <= 6.5, f"the dot is {dot} px wide"
    assert high - circle == pytest.approx(dot / 2, abs=0.5)
    gutter = range(1, GUTTER_PX)
    assert all(ink.bare(140, ink.half - k) for k in gutter)


def test_every_hour_shows_its_number_in_one_of_three_steps() -> None:
    """Criterion 5: their sizes and contrasts. The browser render reads their
    places."""
    frame = card([])
    surface = Ink(frame).surface(140)
    numbers = _of_class(frame, "hour")
    assert [n.text() for n in numbers] == [str(h) for h in range(24)]
    for hour, number in enumerate(numbers):
        size, floor = (
            ("16px", 15.0) if hour % 6 == 0
            else ("13px", 7.0) if hour % 3 == 0
            else ("10px", TEXT)
        )  # fmt: skip
        color = _text_color(frame, number)
        assert _px(frame, number) == size, hour
        assert rt.contrast(color, surface) >= floor, f"{hour}: {color.hex()}"
        assert rt.hsl(color)[1] <= 0.25, f"{hour} is {color.hex()}, not gray"


# ---------------------------------------------------------------------------
# The wedges' shape
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("trip", [False, True], ids=["event", "trip"])
@pytest.mark.parametrize("width", DIALS)
def test_a_wedge_with_room_has_corners_of_8_px(width: int, trip: bool) -> None:
    """Criterion 9: on both diagonals of each corner, 2 px from its two sides
    is outside a rounding of 8 px, and 3 px is inside."""
    window = (fx.at(13), fx.at(18))
    events = [] if trip else [("Fixture Roomy", *window)]
    ink = Ink(card(events, trips=[window] if trip else [], width=width))
    inner, outer = band(width)
    for start, side in ((195.0, 1), (270.0, -1)):
        for radius, way in ((outer, -1), (inner, 1)):
            got = [
                ink.bare(start, radius + way * d, side * d) for d in (2.0, 3.0)
            ]
            assert got == [True, False], (start, radius)


def test_a_small_wedge_has_smaller_corners() -> None:
    """Criterion 9: a wedge 11 px wide at its outer edge is round there and
    keeps its full width further in."""
    ink = Ink(card([("Fixture Small", fx.at(14), fx.at(14, 20))]))
    _, outer = band()
    ((tip,), (wide,)) = (
        sizes(drawn(ink, 212.5, r, 12)) for r in (outer - 0.3, outer - 6)
    )
    full = math.radians(5) * (outer - 6)
    assert wide == pytest.approx(full, abs=0.5)
    assert tip < 0.8 * full


# Two wedges that meet at 14:00, on dials of one ring or four.
_BEFORE = ("Fixture Before", fx.at(12), fx.at(14))
_NEXT = ("Fixture Next", fx.at(14), fx.at(16))
_STACK = [(f"Fixture Stack {k}", fx.at(12, k), fx.at(14)) for k in range(4)]
MEETING: list[tuple[str, list[Event], Trips, int]] = [
    ("two_events", [_BEFORE, _NEXT], [], 1),
    ("four_rings", [*_STACK, _NEXT], [], 4),
    ("trip_to_its_event", [_NEXT], [(fx.at(13), fx.at(14))], 1),
    ("event_to_the_next_trip", [_BEFORE], [(fx.at(14), fx.at(15))], 1),
]


@pytest.mark.parametrize("width", DIALS)
@pytest.mark.parametrize("row", MEETING, ids=[m[0] for m in MEETING])
def test_wedges_that_meet_have_a_gap_of_2_px(
    row: tuple[str, list[Event], Trips, int], width: int
) -> None:
    """Criterion 9: halfway along the edge where they meet, and over it."""
    _, events, trips, rings = row
    ink = Ink(card(events, fx.at(20), trips, width))
    parts = drawn(ink, 210, sum(band(width, 0, rings)) / 2, 8)
    assert len(parts) == 2, "no gap between them"
    (_, before), (after, _) = parts
    assert after - before == pytest.approx(2, abs=0.5)
    assert before < 0.1 and after > -0.1, "the gap is beside their edge"


@pytest.mark.parametrize(("minutes", "least"), [(5, 1.66), (7, 2.0), (30, 7.9)])
def test_the_gap_yields_to_a_very_short_wedge(
    minutes: int, least: float
) -> None:
    """Criterion 9: an event between two neighbors on a dial of 280 px keeps 2
    px at its outer edge (before its rounding), and one narrower than that all
    of its width (1.66 px for 5 minutes)."""
    end = fx.at(14, minutes)
    short = ("Fixture Short", fx.at(14), end)
    after = ("Fixture After", end, fx.at(16))
    ink = Ink(card([_BEFORE, short, after], fx.at(6), width=280))
    _, outer = band(280)
    middle = 210 + minutes / 8
    # Clear of the rounding, which takes at most half of the wedge's width.
    radius = outer - min(8, 1 + minutes / 8)
    own = ink.at(middle, radius)
    ((low, high),) = across(ink, middle, radius, lambda c: same(c, own, 6), 8)
    assert high - low >= least * radius / outer - 0.15, high - low


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

# Sixteen events in a row take all six of the palette's colors, and four at a
# time show in all four rings.
_ROW = [(f"Fixture {h}", fx.at(h), fx.at(h + 1)) for h in range(6, 22)]
_FOUR_LONG = [(f"Fixture {k}", fx.at(12, k), fx.at(22)) for k in range(4)]
PALETTES = [
    ("row", _ROW, [(0, 1, h + 0.5) for h in range(6, 22)], 6),
    ("four_rings", _FOUR_LONG, [(k, 4, 17.0) for k in range(4)], 4),
]


@pytest.mark.parametrize("width", DIALS)
@pytest.mark.parametrize("row", PALETTES, ids=[p[0] for p in PALETTES])
def test_the_palettes_colors(
    row: tuple[str, list[Event], list[tuple[int, int, float]], int], width: int
) -> None:
    """Criterion 10: six colors, each a little darker toward the center, at
    least 3:1 against the dial at its outer edge, at least 4.5:1 under a white
    label everywhere, and at least 40 degrees of hue from the trips'
    orange-brown."""
    _, events, places, count = row
    ink = Ink(card(events, fx.at(3), [(fx.at(4), fx.at(5))], width))
    brown = ink.at(4.5 * 15, band(width)[1] - 5)
    seen: list[rt.Color] = []
    for ring, rings, hour in places:
        inner, outer = band(width, ring, rings)
        radii = (inner + 1, (inner + outer) / 2, outer - 1)
        colors = [ink.at(hour * 15, r) for r in radii]
        low, middle, high = (rt.relative_luminance(c) for c in colors)
        what = f"{hour}: {[c.hex() for c in colors]}"
        assert low < middle < high < 2 * low, f"{what} is not a little darker"
        assert min(rt.contrast(c, rt.WHITE) for c in colors) >= TEXT, what
        assert rt.contrast(colors[-1], ink.surface(outer)) >= GRAPHIC, what
        assert min(rt.hue_distance(c, brown) for c in colors) >= 40, what
        if not any(rt.hue_distance(colors[-1], s) < 5 for s in seen):
            seen.append(colors[-1])
    assert len(seen) == count, [c.hex() for c in seen]


TRIP = (fx.at(12), fx.at(16))
PAST = fx.at(20)
OVER_TRIP = ("Fixture Event", fx.at(13), fx.at(15))
BAR = ("Fixture Bar", fx.at(14), fx.at(14))


@pytest.mark.parametrize("trips", [[], [TRIP]], ids=["alone", "over_a_trip"])
@pytest.mark.parametrize("event", [OVER_TRIP, BAR], ids=["event", "bar"])
@pytest.mark.parametrize(
    ("now", "opacity"),
    [(fx.at(9), 1.0), (fx.at(15, 30), 0.42), (PAST, 0.42)],
    ids=["upcoming", "past_in_a_live_trip", "past"],
)
def test_an_event_is_solid_and_a_past_one_faint(
    now: str, opacity: float, event: Event, trips: Trips
) -> None:
    """Criteria 10 and 11: a past event is at 42 % opacity over the dial, and
    an event hides the trip under it."""
    solid, ink = Ink(card([event])), Ink(card([event], now, trips))
    inner, outer = band()
    for radius in (inner + 5, (inner + outer) / 2, outer - 5):
        want = rt.composite(solid.at(210, radius), opacity, ink.surface(radius))
        got = ink.at(210, radius)
        assert same(got, want, 4), f"{got.hex()}, want {want.hex()}"


@pytest.mark.parametrize("trips", [[], [TRIP]], ids=["alone", "over_a_trip"])
def test_the_event_in_progress_has_a_white_outline_and_a_bold_label(
    trips: Trips,
) -> None:
    """Criterion 10: in each of two rings, 1.5 px of white along its edges, its
    color inside them, and no glow. No white before or after it."""
    events = [OVER_TRIP, ("Fixture Inner", fx.at(13, 10), fx.at(14, 50))]
    for now in (fx.at(9), fx.at(14), PAST):
        frame = card(events, now, trips)
        ink = Ink(frame)
        want = [pytest.approx(1.5, abs=0.5)] if now == fx.at(14) else []
        for ring, (_, start, end) in enumerate(events):
            inner, outer = band(ring=ring, rings=2)
            middle = (inner + outer) / 2
            for at, side in ((angle(start), 1), (angle(end), -1)):
                white = across(ink, at, middle, light)
                assert sizes(white) == want, f"outline at {at}"
                assert all(min(abs(x) for x in w) < 0.5 for w in white)
                rim, own = (ink.at(at, middle, side * x) for x in (0.8, 3))
                assert same(rim, own, 12) == (not want), rim.hex()
            for low, high in ((inner - 1, inner + 3), (outer - 3, outer + 1)):
                assert sizes(along(ink, 210, light, low, high)) == want
        if not want:
            continue
        wedge = frame.wedge(OVER_TRIP[0]).element
        label = next(
            e for e in wedge.iter() if e.classes & {"label", "label-arc"}
        )
        values = [frame.cascade.computed(e).value for e in label.chain()]
        weight = next(w for value in values if (w := value("font-weight")))
        assert weight in ("bold", "600", "700")
        glow = {v(name) for v in values for name in ("filter", "box-shadow")}
        assert glow <= {None, "none"}


@pytest.mark.parametrize("ring", [0, 1])
def test_a_thin_event_in_progress_keeps_its_color_inside_its_outline(
    ring: int,
) -> None:
    """Criterion 10: the outline lies outside the color of a wedge under 6 px,
    between two neighbors too."""
    end = fx.at(14, 8)
    thin, after = ("Fixture Thin", fx.at(14), end), ("After", end, fx.at(16))
    long = ("Fixture Long", fx.at(11), fx.at(17))
    events = [_BEFORE, thin, after, *[long] * ring]
    ink = Ink(card(events, fx.at(14, 3)))
    white = across(ink, 211, band(380, ring, ring + 1)[1] - 3, light)
    assert sizes(white) == [pytest.approx(1.5, abs=0.5)] * 2
    own = white[1][0] - white[0][1]
    assert own >= 1.8, f"{own:.2f} px of color"


# ---------------------------------------------------------------------------
# Trips
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("now", [fx.at(9), PAST], ids=["upcoming", "past"])
def test_a_trip_is_orange_brown_and_a_past_one_faint(now: str) -> None:
    """Criterion 11: solid, and at 35 % opacity once it is past; two trips with
    the same window look like one."""
    radius = band()[1] - 20
    solid = Ink(card([], trips=[TRIP])).at(210, radius)
    hue, saturation, _ = rt.hsl(solid)
    assert 15 <= hue <= 40 and saturation >= 0.5, rt.describe_color(solid)
    for trips in ([TRIP], [TRIP, TRIP]):
        ink = Ink(card([], now, trips))
        share = 0.35 if now == PAST else 1
        want = rt.composite(solid, share, ink.surface(radius))
        got = ink.at(210, radius)
        assert same(got, want, 4), f"{got.hex()}, want {want.hex()}"


_INNER = (fx.at(13), fx.at(15))
OVERLAPS = [
    # (trips, now, from, to, where dark edges cross): the shorter lies on
    # top, so both of its ends show, whatever the order.
    ("inside", [TRIP, _INNER], fx.at(9), 183, 237, [195, 225]),
    ("both_past", [TRIP, _INNER], PAST, 183, 237, [195, 225]),
    ("past_in_a_live_one", [TRIP, (fx.at(13), fx.at(14))], fx.at(14, 30),
     183, 237, [195, 210]),
    ("across", [(fx.at(12), fx.at(15)), (fx.at(14), fx.at(16))], fx.at(9),
     183, 237, [210]),
    # Seven hours, of which one is on the dial, over 1:50.
    ("on_the_dial", [(fx.at(18, day=-1), fx.at(1)), (fx.at(0, 10), fx.at(2))],
     fx.at(0), 1, 28, [15]),
]  # fmt: skip


@pytest.mark.parametrize("turned", [False, True], ids=["listed", "turned"])
@pytest.mark.parametrize("row", OVERLAPS, ids=[o[0] for o in OVERLAPS])
def test_overlapping_trips_stay_apart_by_dark_edges(
    row: tuple[str, list[tuple[str, str]], str, float, float, list[float]],
    turned: bool,
) -> None:
    """Criterion 11: never by a brighter color, and the longer one lies under
    the shorter, by their parts on the dial."""
    _, trips, now, low, high, want = row
    ink = Ink(card([], now, trips[::-1] if turned else trips))
    radius = band()[1] - 20

    def edge(at: float) -> bool:
        return darker(0.02)(ink.at(at, radius))

    edges = [(a + b) / 2 for a, b in stretches(edge, low, high)]
    assert edges == pytest.approx(want, abs=1)
    single = rt.relative_luminance(ink.at(low, radius))
    brighter = [
        at
        for k in range(round((high - low) * 4))
        if not darker(single + 0.005)(ink.at(at := low + k / 4, radius))
    ]
    assert brighter == []


@pytest.mark.parametrize("now", [fx.at(9), PAST], ids=["upcoming", "past"])
def test_an_event_keeps_a_dark_edge_on_a_trip(now: str) -> None:
    """Criterion 11: about 1 px along its sides."""
    ink = Ink(card([OVER_TRIP], now, [TRIP]))
    radius = sum(band()) / 2
    for at in (195, 225):
        beside = [rt.relative_luminance(ink.at(at, radius, x)) for x in (-6, 6)]
        dark = across(ink, at, radius, darker(0.8 * min(beside)), 4)
        assert sizes(dark) == [pytest.approx(1, abs=0.5)]


# ---------------------------------------------------------------------------
# Bars, arrows and "+N" marks
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("trips", [[], [TRIP]], ids=["alone", "over_a_trip"])
def test_a_bar_is_in_its_events_color_with_a_light_edge(trips: Trips) -> None:
    """Criterion 12: at least 3:1 against what it lies on, its edge
    counted."""
    ink = Ink(card([BAR], trips=trips))
    radius = sum(band()) / 2
    under, own = ink.at(210, radius, 8), ink.at(210, radius)
    assert rt.hsl(own)[1] >= 0.35, own.hex()
    edges = across(
        ink, 210, radius,
        lambda c: light(c) and rt.contrast(c, under) >= GRAPHIC, 5,
    )  # fmt: skip
    assert len(edges) == 2, "no light edge on both sides"
    assert max(sizes(edges)) <= 1.5


def test_an_arrow_is_in_its_events_color_with_a_thin_light_edge() -> None:
    """Criterion 12: at least 3:1 at the edge."""
    late = ("Fixture Late", fx.at(20), fx.at(1, day=1))
    ink = Ink(card([late]))
    inner, outer = band()
    rows = [
        (edges[1][1] - edges[0][0], r, edges)
        for r in range(round(inner), round(outer))
        if len(edges := across(ink, 356, r, light, 14)) == 2
    ]
    assert rows, "no light edge on both sides"
    _, radius, ((low, left), (right, _)) = max(rows)
    assert left - low <= 2.5
    own, event = ink.at(356, radius, (left + right) / 2), ink.at(330, radius)
    assert rt.hue_distance(own, event) <= 10, own.hex()
    assert rt.contrast(ink.at(356, radius, low + 0.3), event) >= GRAPHIC


def test_plus_marks_and_badges_are_dark_with_a_thin_light_edge() -> None:
    """Criterion 12: at least 3:1 at the edge and 4.5:1 for the text."""
    events = [
        (f"Fixture Stack {k}", fx.at(12, k), fx.at(16)) for k in range(6)
    ] + [("Fixture Holiday", "2031-02-12", "2031-02-13")]
    frame = card(events, trips=[(fx.at(11), fx.at(17))])
    ((badge,), (mark,)) = (frame.all_day_badges, frame.overflow_marks)
    style = frame.cascade.computed(badge)
    fill, edge = rt.fill_of(style), rt.border_color_of(style)
    assert fill is not None and edge is not None
    (text,) = [e for e in mark.iter() if e.tag == "text"]
    ink = Ink(frame)
    x, y = (float(text.attrs[k]) - ink.half for k in "xy")
    at, radius = math.degrees(math.atan2(x, -y)) % 360, math.hypot(x, y)
    disc = ink.at(at, radius)
    for color in (fill, disc):
        assert rt.relative_luminance(color) < 0.03, f"{color.hex()} is not dark"
    assert rt.contrast(_text_color(frame, badge), fill) >= TEXT
    (ring,) = sizes(stretches(lambda x: light(ink.at(at, radius, x)), 0, 12))
    assert ring <= 1.5
    assert rt.contrast(edge, ink.surface(ink.half * 0.4)) >= GRAPHIC
    paint = rt.parse_color(frame.cascade.computed(text).value("fill") or "")
    assert paint is not None and rt.contrast(paint, disc) >= TEXT
