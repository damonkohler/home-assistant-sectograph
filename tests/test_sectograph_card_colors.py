"""Event colours of the sectograph card (``custom:sectograph-card``).

The fixtures' events mostly do not overlap. *Neighbors*
(``sectograph_card_terms``) are next to each other in chronological order
among the events that render a wedge, consecutive within the same ring, or
overlapping. ``test_sectograph_card_rings.py`` covers overlapping events
and rings.

Every test drives the card through ``sectograph_card_runtime``: the card's own
module runs in ``node`` with a fake ``hass`` (calendar answers in a chosen
order, or a rejection) and a frozen clock, and the colours are measured: a
wedge's *rendered color* is its fill composited at its opacity over the dial
background, and two colours are *distinct* when their HSL hues are at least 30
degrees apart and each has an HSL saturation of at least 0.35.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from tests import sectograph_card_runtime as rt
from tests import sectograph_card_terms as terms
from tests import test_sectograph_card_travel_icons as travel_icons

_ZONE = ZoneInfo(rt.TIME_ZONE)
_DAY = datetime(2031, 2, 12, tzinfo=_ZONE)


def at(hour: int, minute: int = 0, day: int = 0) -> str:
    """An instant on the dial day (or *day* days after it), ISO with offset."""
    return (_DAY + timedelta(days=day, hours=hour, minutes=minute)).isoformat()


def ev(summary: str, start: str, end: str) -> rt.Event:
    return rt.Event(summary, start, end)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

# Nine events over three calendars, interleaved, with back-to-back runs.
CAL_A = rt.Calendar(
    "calendar.fixture_alpha",
    (
        ev("Fixture Alder", at(7), at(7, 45)),
        ev("Fixture Dahlia", at(10), at(11)),
        ev("Fixture Gorse", at(15), at(16)),
    ),
)
CAL_B = rt.Calendar(
    "calendar.fixture_bravo",
    (
        ev("Fixture Birch", at(8), at(9)),
        ev("Fixture Elm", at(11), at(12, 30)),
        ev("Fixture Hazel", at(17), at(18)),
    ),
)
CAL_C = rt.Calendar(
    "calendar.fixture_charlie",
    (
        ev("Fixture Cedar", at(9), at(10)),
        ev("Fixture Fern", at(13), at(14)),
        ev("Fixture Ivy", at(19), at(20, 30)),
    ),
)
NINE = (CAL_A, CAL_B, CAL_C)

# Sixteen back-to-back hourly events in one calendar, 06:00-22:00.
SIXTEEN_HOURS = tuple(range(6, 22))
SIXTEEN = (
    rt.Calendar(
        "calendar.fixture_hours",
        tuple(ev(f"Fixture H{h:02d}", at(h), at(h + 1)) for h in SIXTEEN_HOURS),
    ),
)
SIXTEEN_MIDS = tuple(at(h, 30) for h in SIXTEEN_HOURS)

TRANSIT_ENTITY = "sensor.fixture_leave_time"
TRANSIT_CONFIG = '{"transit_entities": ["' + TRANSIT_ENTITY + '"]}'
TRANSIT_LEAVE, TRANSIT_START = at(22, 15), at(22, 45)


chronological = terms.chronological


def run(
    calendars: Sequence[rt.Calendar],
    frames: Sequence[str],
    *,
    order: Sequence[str] | None = None,
    states: Sequence[rt.State] = (),
    config_json: str = "{}",
) -> rt.Rendered:
    rendered = rt.render(
        rt.Scenario(
            tuple(calendars),
            tuple(frames),
            None if order is None else tuple(order),
            tuple(states),
            config_json,
        )
    )
    assert rendered.errors() == [], rendered.errors()
    return rendered


def pair_report(a: rt.Wedge, b: rt.Wedge) -> str:
    return (
        f"{a.label} {rt.describe_color(a.rendered)} vs "
        f"{b.label} {rt.describe_color(b.rendered)}"
    )


def neighbor_failures(
    frame: rt.Frame, calendars: Sequence[rt.Calendar]
) -> list[str]:
    """Pairs of *neighbors* whose rendered colours are not distinct (summaries
    must be unique)."""
    failures = []
    for left, right in terms.place(calendars).neighbor_pairs():
        a = frame.wedge(left.event.summary)
        b = frame.wedge(right.event.summary)
        if not rt.distinct(a.rendered, b.rendered):
            failures.append(f"{frame.now}: {pair_report(a, b)}")
    return failures


def assert_dial_without_console_error(rendered: rt.Rendered) -> None:
    """Every frame draws the dial, and the card logged no error: a card
    whose loading throws (caught and logged) draws no dial at all."""
    errors = [c["text"] for c in rendered.console if c["level"] == "error"]
    assert errors == [], errors
    for frame in rendered.frames:
        assert len(frame.dials) == 1, f"{frame.now}: no dial rendered"


# ---------------------------------------------------------------------------
# Chronological neighbors are distinct
# ---------------------------------------------------------------------------

NINE_FRAMES = (at(6), at(10, 30), at(21))


@pytest.mark.parametrize(
    "order",
    list(itertools.permutations([c.entity_id for c in NINE])),
    ids=lambda o: ">".join(e.rsplit("_", 1)[-1] for e in o),
)
def test_chronological_neighbors_distinct_whatever_the_answer_order(
    order: tuple[str, ...],
) -> None:
    """Nine interleaved events from three calendars, answered in every order;
    at a frame before, during and after the day, every pair of chronological
    neighbors renders distinct colours."""
    rendered = run(NINE, NINE_FRAMES, order=order)
    failures = [
        f for frame in rendered.frames for f in neighbor_failures(frame, NINE)
    ]
    assert failures == []


def test_chronological_neighbors_distinct_across_sixteen_back_to_back_events() -> (
    None
):
    """Sixteen back-to-back events, more than any small palette, keep every
    chronological neighbor pair distinct."""
    rendered = run(SIXTEEN, (at(5), at(13, 30), at(23)))
    failures = [
        f
        for frame in rendered.frames
        for f in neighbor_failures(frame, SIXTEEN)
    ]
    assert failures == []


def test_two_events_are_distinct_neighbors() -> None:
    """Boundary: exactly two wedges (the fewest that can differ) render
    distinct colours."""
    calendars = (
        rt.Calendar(
            "calendar.fixture_pair",
            (
                ev("Fixture Pair One", at(9), at(10)),
                ev("Fixture Pair Two", at(10), at(11)),
            ),
        ),
    )
    rendered = run(calendars, (at(8),))
    assert neighbor_failures(rendered.frames[0], calendars) == []


def test_identical_time_duplicates_render_distinct_neighbors() -> None:
    """The same event in two calendars (identical start, end and summary) and
    two same-time events in one calendar are neighbors, so each pair renders
    distinct colours, as do their other neighbors."""
    shared = ev("Fixture Shared", at(12), at(13))
    calendars = (
        rt.Calendar(
            "calendar.fixture_dup_one",
            (ev("Fixture Before", at(11), at(12)), shared),
        ),
        rt.Calendar(
            "calendar.fixture_dup_two",
            (
                shared,
                ev("Fixture After", at(13), at(14)),
                ev("Fixture Twin Two", at(15), at(16)),
                ev("Fixture Twin One", at(15), at(16)),
            ),
        ),
    )
    rendered = run(
        calendars,
        (at(10),),
        order=("calendar.fixture_dup_two", "calendar.fixture_dup_one"),
    )
    frame = rendered.frames[0]
    shared_wedges = frame.wedges_for("Fixture Shared")
    assert len(shared_wedges) == 2
    first, second = shared_wedges
    before = frame.wedge("Fixture Before")
    after = frame.wedge("Fixture After")
    failures = []
    if not rt.distinct(first.rendered, second.rendered):
        failures.append(pair_report(first, second))
    # Chronological order: Before, Shared, Shared, After. Either duplicate
    # may be the one next to Before; one of the two assignments must hold.
    assignments = [(first, second), (second, first)]
    if not any(
        rt.distinct(before.rendered, x.rendered)
        and rt.distinct(y.rendered, after.rendered)
        for x, y in assignments
    ):
        failures.append(
            f"no assignment of the duplicates is distinct from both "
            f"neighbors: {pair_report(before, first)}; "
            f"{pair_report(second, after)}"
        )
    twin_one = frame.wedge("Fixture Twin One")
    twin_two = frame.wedge("Fixture Twin Two")
    for a, b in ((after, twin_one), (twin_one, twin_two)):
        if not rt.distinct(a.rendered, b.rendered):
            failures.append(pair_report(a, b))
    assert failures == []


# ---------------------------------------------------------------------------
# The first event and the events that reach midnight
# ---------------------------------------------------------------------------

MIDNIGHT_VARIANTS = {
    "at-midnight": ((at(0), at(1)), (at(23), at(0, day=1))),
    "across-midnight": ((at(23, day=-1), at(1)), (at(23), at(1, day=1))),
}


def midnight_calendar(count: int, variant: str) -> rt.Calendar:
    (first_start, first_end), (last_start, last_end) = MIDNIGHT_VARIANTS[
        variant
    ]
    middle = tuple(
        ev(f"Fixture M{i:02d}", at(2 + i), at(2 + i, 30))
        for i in range(count - 2)
    )
    return rt.Calendar(
        "calendar.fixture_midnight",
        (
            ev("Fixture First", first_start, first_end),
            *middle,
            ev("Fixture Last", last_start, last_end),
        ),
    )


@pytest.mark.parametrize("variant", list(MIDNIGHT_VARIANTS))
@pytest.mark.parametrize("count", range(2, 15))
def test_first_wedge_distinct_from_wedges_reaching_midnight(
    count: int, variant: str
) -> None:
    """The first timed event starts at (or before) 00:00 and the last ends at
    (or after) 24:00, with 2-14 events in all so that any fixed palette cycle
    lands the last event on the first event's colour for some count; the two
    render distinct colours at 00:30, 12:00 and 23:30."""
    calendar = midnight_calendar(count, variant)
    rendered = run((calendar,), (at(0, 30), at(12), at(23, 30)))
    failures = []
    for frame in rendered.frames:
        first = frame.wedge("Fixture First")
        last = frame.wedge("Fixture Last")
        if not rt.distinct(first.rendered, last.rendered):
            failures.append(f"{frame.now}: {pair_report(first, last)}")
    assert failures == []


# Six events before the late ones, so a palette cycle that ignores the
# midnight rule lands "Fixture To Midnight" (ending exactly at 24:00) on
# the first event's colour.
SEVERAL_AT_MIDNIGHT = (
    rt.Calendar(
        "calendar.fixture_midnight_one",
        (
            ev("Fixture Opener", at(0), at(1)),
            *(
                ev(f"Fixture Morning {h}", at(h), at(h + 1))
                for h in range(2, 6)
            ),
            ev("Fixture Evening", at(19), at(20)),
        ),
    ),
    rt.Calendar(
        "calendar.fixture_midnight_two",
        (
            ev("Fixture To Midnight", at(21), at(0, day=1)),
            ev("Fixture Past Midnight", at(22), at(1, day=1)),
            ev("Fixture Overnight", at(23), at(2, day=1)),
        ),
    ),
)


def test_first_wedge_distinct_from_every_wedge_reaching_midnight() -> None:
    """Three events reach midnight (one ends exactly at 24:00, two continue
    past it, each in its own ring) in another calendar than the first event
    (starting at 00:00); the first event renders distinct from each of the
    three, before, during and after them."""
    first = "Fixture Opener"
    late = ["Fixture To Midnight", "Fixture Past Midnight", "Fixture Overnight"]
    rendered = run(SEVERAL_AT_MIDNIGHT, (at(0, 30), at(23, 45), at(12)))
    day_end = datetime.fromisoformat(at(0, day=1))
    reaching = sorted(
        t.event.summary
        for t in chronological(SEVERAL_AT_MIDNIGHT)
        if t.end >= day_end
    )
    assert reaching == sorted(late)
    failures = []
    for frame in rendered.frames:
        a = frame.wedge(first)
        for summary in late:
            b = frame.wedge(summary)
            if not rt.distinct(a.rendered, b.rendered):
                failures.append(f"{frame.now}: {pair_report(a, b)}")
    assert failures == []


# ---------------------------------------------------------------------------
# Hue stays as time passes
# ---------------------------------------------------------------------------

HUE_TOLERANCE_DEG = 10.0
# Below this saturation a rendered colour has no meaningful hue.
HUE_DEFINED_SATURATION = 0.1


def hue_drift(reference: rt.Color, later: rt.Color) -> str | None:
    if rt.hsl(later)[1] < HUE_DEFINED_SATURATION:
        return f"hue lost: {rt.describe_color(later)}"
    if rt.hue_distance(reference, later) > HUE_TOLERANCE_DEG:
        return (
            f"hue moved {rt.hue_distance(reference, later):.1f} deg: "
            f"{rt.describe_color(reference)} -> {rt.describe_color(later)}"
        )
    return None


def test_hue_holds_as_the_clock_crosses_one_event() -> None:
    """One event, the frozen clock moved from before it, through it, to after
    it; its hue stays (within 10 degrees) while only the in-progress and past
    treatment changes."""
    calendars = (
        rt.Calendar(
            "calendar.fixture_single",
            (ev("Fixture Solo", at(9), at(10)),),
        ),
    )
    rendered = run(calendars, (at(8), at(8, 59), at(9, 30), at(10, 1), at(14)))
    reference = rendered.frames[0].wedge("Fixture Solo").rendered
    drifts = []
    for frame in rendered.frames[1:]:
        drift = hue_drift(reference, frame.wedge("Fixture Solo").rendered)
        if drift:
            drifts.append(f"{frame.now}: {drift}")
    assert drifts == []


def test_hues_hold_through_the_day() -> None:
    """Nine events from three calendars, rendered before the day, inside each
    event and after the day by one card; every event keeps its hue (within 10
    degrees) in every frame."""
    ordered = chronological(NINE)
    mids = tuple((t.start + (t.end - t.start) / 2).isoformat() for t in ordered)
    rendered = run(
        NINE,
        (at(6), *mids, at(22)),
        order=("calendar.fixture_charlie", "calendar.fixture_alpha"),
    )
    reference = rendered.frames[0]
    drifts = []
    for frame in rendered.frames[1:]:
        for t in ordered:
            drift = hue_drift(
                reference.wedge(t.event.summary).rendered,
                frame.wedge(t.event.summary).rendered,
            )
            if drift:
                drifts.append(f"{frame.now} {t.event.summary}: {drift}")
    assert drifts == []


# ---------------------------------------------------------------------------
# Past is darker and stays distinct
# ---------------------------------------------------------------------------


def test_past_rendering_is_darker_than_upcoming_for_every_hue() -> None:
    """Each of sixteen events (every hue the palette reaches in a day) renders
    with lower relative luminance once past than when upcoming."""
    rendered = run(SIXTEEN, (at(5), at(23)))
    upcoming, past = rendered.frames
    failures = []
    for t in chronological(SIXTEEN):
        before = upcoming.wedge(t.event.summary).rendered
        after = past.wedge(t.event.summary).rendered
        if not rt.relative_luminance(after) < rt.relative_luminance(before):
            failures.append(
                f"{t.event.summary}: past {rt.describe_color(after)} "
                f"L={rt.relative_luminance(after):.4f} is not darker than "
                f"upcoming {rt.describe_color(before)} "
                f"L={rt.relative_luminance(before):.4f}"
            )
    assert failures == []


def test_past_neighbors_stay_distinct() -> None:
    """Once every event is past, chronological neighbors still render distinct
    colours."""
    rendered = run(NINE, (at(23),), order=("calendar.fixture_bravo",))
    assert neighbor_failures(rendered.frames[0], NINE) == []


# ---------------------------------------------------------------------------
# In-progress emphasis on the wedge, the same for every hue
# ---------------------------------------------------------------------------


def test_in_progress_emphasis_is_on_the_wedge_and_the_same_for_every_hue() -> (
    None
):
    """Each of sixteen events is in progress in turn. The in-progress wedges
    keep their own (different) hues, and the wedge element itself (or its
    ``::before``/``::after``), not only its label text, carries a visual
    declaration (a filter, shadow, outline, border, animation or stroke, or an
    opacity at least 0.1 from every other wedge's) that every in-progress wedge
    shares, by value or by shape with colours and numbers abstracted, and that
    no upcoming or past wedge carries."""
    rendered = run(SIXTEEN, (at(5), *SIXTEEN_MIDS, at(23)))
    ordered = chronological(SIXTEEN)
    in_progress: list[rt.Wedge] = []
    others: list[rt.Wedge] = []
    for frame in rendered.frames:
        for t in ordered:
            wedge = frame.wedge(t.event.summary)
            if t.state_at(frame.now) == "in_progress":
                in_progress.append(wedge)
            else:
                others.append(wedge)
    assert len(in_progress) == len(ordered)

    spread = max(
        rt.hue_distance(a.rendered, b.rendered)
        for a, b in itertools.combinations(in_progress, 2)
    )
    assert spread >= 30, (
        "every in-progress wedge renders one colour family, so the "
        "in-progress fill replaces the event's hue: "
        f"{sorted({rt.describe_color(w.rendered) for w in in_progress})}"
    )

    progress_sigs = [w.signature() for w in in_progress]
    other_sigs = [w.signature() for w in others]
    emphasis = terms.emphasis_declarations(progress_sigs, other_sigs)
    assert emphasis, (
        "no wedge declaration is shared by every in-progress wedge and "
        f"absent from upcoming and past ones: in progress "
        f"{progress_sigs[0]}, other {other_sigs[0]}"
    )


# ---------------------------------------------------------------------------
# Distinct from the transit wedge
# ---------------------------------------------------------------------------


def _transit_run() -> rt.Rendered:
    return run(
        SIXTEEN,
        (at(5), *SIXTEEN_MIDS, at(23, 30)),
        states=(
            rt.transit_state(TRANSIT_ENTITY, TRANSIT_LEAVE, TRANSIT_START),
        ),
        config_json=TRANSIT_CONFIG,
    )


@pytest.mark.parametrize("state", ["upcoming", "in_progress", "past"])
def test_event_wedges_distinct_from_the_transit_wedge(state: str) -> None:
    """A leave-time sensor (state 22:15, destination start 22:45) renders a
    transit wedge beside sixteen events. Every upcoming or in-progress event is
    distinct from the non-past transit wedge, and every past event from the
    past transit wedge."""
    rendered = _transit_run()
    failures = []
    checked = 0
    for frame in rendered.frames:
        transit_past = datetime.fromisoformat(
            frame.now
        ) > datetime.fromisoformat(TRANSIT_START)
        if transit_past != (state == "past"):
            continue
        transit = frame.transit_wedges
        assert len(transit) == 1, f"{frame.now}: transit wedges {transit}"
        for t in chronological(SIXTEEN):
            if t.state_at(frame.now) != state:
                continue
            wedge = frame.wedge(t.event.summary)
            checked += 1
            if not rt.distinct(wedge.rendered, transit[0].rendered):
                failures.append(
                    f"{frame.now}: {wedge.label} "
                    f"{rt.describe_color(wedge.rendered)} vs transit "
                    f"{rt.describe_color(transit[0].rendered)}"
                )
    assert checked >= len(SIXTEEN_HOURS)
    assert failures == []


def test_a_travel_icon_reads_on_its_wedge_and_every_event_color_over_it() -> (
    None
):
    """Sectograph Icons and Weather Graphs, criterion 3: the icon in the wedge
    of a trip that isn't past has a WCAG contrast of at least 3:1 against that
    wedge alone and against each hue sixteen events reach, painted over that
    wedge as an upcoming, a current and a past event (a bar has an event's
    paint). The white glow of a current event has no floor."""
    ratios: dict[str, list[float]] = {}
    for frame in _transit_run().frames[:-1]:
        (icon,) = travel_icons.read_icons(frame)
        assert icon.angle * 4 == pytest.approx(1350), "not in its wedge"
        (drawn,) = (
            paint.rendered
            for e in icon.element.iter()
            if e.tag in ("svg", "path") and (paint := frame.paint(e))
        )
        (wedge,) = frame.transit_wedges
        ratios.setdefault("wedge", []).append(
            rt.contrast(drawn, wedge.rendered)
        )
        for t in chronological(SIXTEEN):
            paint = replace(
                frame.wedge(t.event.summary).paint, backdrop=wedge.rendered
            )
            ratios.setdefault(t.state_at(frame.now), []).append(
                rt.contrast(drawn, paint.rendered)
            )
    lowest = {over: min(found) for over, found in ratios.items()}
    assert set(lowest) == {"wedge", "upcoming", "in_progress", "past"}
    assert {k: v for k, v in lowest.items() if v < 3} == {}, lowest


# ---------------------------------------------------------------------------
# White label contrast
# ---------------------------------------------------------------------------

MIN_LABEL_CONTRAST = 4.5


@pytest.mark.parametrize("state", ["upcoming", "in_progress"])
def test_white_label_contrast_on_every_palette_hue(state: str) -> None:
    """For every hue sixteen events reach, white label text at the wedge's
    opacity has a WCAG contrast of at least 4.5:1 against the wedge's rendered
    colour, upcoming and in progress."""
    rendered = run(SIXTEEN, (at(5), *SIXTEEN_MIDS))
    failures = []
    checked = 0
    for frame in rendered.frames:
        for t in chronological(SIXTEEN):
            if t.state_at(frame.now) != state:
                continue
            wedge = frame.wedge(t.event.summary)
            checked += 1
            ratio = wedge.label_contrast()
            if ratio < MIN_LABEL_CONTRAST:
                failures.append(
                    f"{frame.now}: {wedge.label} "
                    f"{rt.describe_color(wedge.rendered)} contrast {ratio:.2f}"
                )
    assert checked >= len(SIXTEEN_HOURS)
    assert failures == []


# ---------------------------------------------------------------------------
# The continuation marker
# ---------------------------------------------------------------------------

MARKER_MAX_CONTRAST = 1.25


@pytest.mark.parametrize(
    ("state", "now"), [("upcoming", at(12)), ("in_progress", at(22, 30))]
)
def test_continuation_marker_uses_the_event_hue_and_treatment(
    state: str, now: str
) -> None:
    """Hue and treatment: an event 22:00-01:00 continues past midnight; its
    continuation marker is painted, and its rendered colour has the wedge's hue
    (within 10 degrees) and treatment (contrast to the wedge's rendered colour
    at most 1.25:1)."""
    calendars = (
        rt.Calendar(
            "calendar.fixture_late",
            (
                ev("Fixture Supper", at(18), at(19)),
                ev("Fixture Late Show", at(22), at(1, day=1)),
            ),
        ),
    )
    rendered = run(calendars, (now,))
    wedge = rendered.frames[0].wedge("Fixture Late Show")
    assert chronological(calendars)[1].state_at(now) == state
    marker = wedge.marker_paint()
    assert marker is not None, (
        f"the {state} continuation marker of {wedge.label} is not painted "
        f"(wedge {rt.describe_color(wedge.rendered)})"
    )
    assert (
        rt.hue_distance(marker.rendered, wedge.rendered) <= HUE_TOLERANCE_DEG
    ), (
        f"marker {rt.describe_color(marker.rendered)} vs wedge "
        f"{rt.describe_color(wedge.rendered)}"
    )
    assert (
        rt.contrast(marker.rendered, wedge.rendered) <= MARKER_MAX_CONTRAST
    ), (
        f"marker {rt.describe_color(marker.rendered)} vs wedge "
        f"{rt.describe_color(wedge.rendered)}"
    )


# ---------------------------------------------------------------------------
# Unchanged behaviour
# ---------------------------------------------------------------------------

ALL_DAY_BACKGROUND = "#58afe4"


def assert_badge_unchanged(frame: rt.Frame, summaries: Sequence[str]) -> None:
    badges = frame.all_day_badges
    assert [b.text() for b in badges] == list(summaries)
    for badge in badges:
        computed = frame.cascade.computed(badge)
        _, background = rt.background_of(computed)
        assert background is not None
        assert rt.parse_color(background) == rt.parse_color(ALL_DAY_BACKGROUND)
        assert computed.value("border") == "1px solid white"
        assert computed.value("color") == "white"


CRASHING_CARD = (
    'import { LitElement, html, css } from "./lit-core-3.3.3.min.js";\n'
    "class Crashing extends LitElement {\n"
    "  static get properties() { return { data: { state: true } }; }\n"
    "  setConfig(c) { this.c = c; }\n"
    "  set hass(h) {\n"
    "    if (this.started) return; this.started = true;\n"
    "    Promise.resolve().then(() => { const timed = []; return timed[0].start; })\n"
    "      .then((d) => { this.data = d; })\n"
    "      .catch((e) => console.error('sectograph-card: loading failed', String(e)));\n"
    "  }\n"
    "  render() {\n"
    "    if (!this.data) return html``;\n"
    '    return html`<div class="outer-clock"></div>`;\n'
    "  }\n"
    "}\n"
    'customElements.define("sectograph-card", Crashing);\n'
)


def test_the_dial_check_catches_a_card_whose_loading_throws(
    tmp_path: Path,
) -> None:
    """Negative control: a card whose loading throws (caught and logged, as the
    card does) renders no error frame and no wedge, but fails the
    dial-and-console check the failing-calendar tests use."""
    card = tmp_path / "sectograph-card.js"
    card.write_text(CRASHING_CARD, encoding="utf-8")
    rendered = rt.render(
        rt.Scenario((rt.Calendar("calendar.fixture_empty_one"),), (at(8),)),
        card,
    )
    assert rendered.errors() == []
    assert rendered.frames[0].event_wedges == []
    with pytest.raises(AssertionError, match="loading failed"):
        assert_dial_without_console_error(rendered)


def test_no_events_renders_without_error() -> None:
    """Calendars that return no events render without error and without event
    wedges."""
    calendars = (
        rt.Calendar("calendar.fixture_empty_one"),
        rt.Calendar("calendar.fixture_empty_two"),
    )
    rendered = run(calendars, (at(8), at(20)))
    assert_dial_without_console_error(rendered)
    for frame in rendered.frames:
        assert frame.event_wedges == []
        assert frame.all_day_badges == []


def test_all_day_only_renders_badges_as_before() -> None:
    """Only all-day events render without error, without event wedges, and with
    their badges unchanged (label, background, white border and text)."""
    calendars = (
        rt.Calendar(
            "calendar.fixture_all_day",
            (
                ev("Fixture Holiday", "2031-02-12", "2031-02-13"),
                ev("Fixture Trip", "2031-02-11", "2031-02-14"),
            ),
        ),
    )
    rendered = run(calendars, (at(9),))
    assert_dial_without_console_error(rendered)
    frame = rendered.frames[0]
    assert frame.event_wedges == []
    assert_badge_unchanged(frame, ["Fixture Holiday", "Fixture Trip"])


def test_hidden_all_day_events_still_render_nothing() -> None:
    """With ``hide_full_day_events: true`` all-day events render no badge and
    no wedge."""
    calendars = (
        rt.Calendar(
            "calendar.fixture_all_day",
            (ev("Fixture Holiday", "2031-02-12", "2031-02-13"),),
        ),
    )
    rendered = run(
        calendars, (at(9),), config_json='{"hide_full_day_events": true}'
    )
    assert_dial_without_console_error(rendered)
    frame = rendered.frames[0]
    assert frame.event_wedges == []
    assert frame.all_day_badges == []


def test_all_day_badges_keep_their_rendering_beside_timed_events() -> None:
    """An all-day event beside timed ones keeps its badge."""
    calendars = (
        rt.Calendar(
            CAL_A.entity_id,
            (*CAL_A.events, ev("Fixture Holiday", "2031-02-12", "2031-02-13")),
        ),
        CAL_B,
    )
    rendered = run(calendars, (at(12),))
    assert_badge_unchanged(rendered.frames[0], ["Fixture Holiday"])


def test_timed_events_beside_all_day_events_keep_the_color_rules() -> None:
    """The timed events beside an all-day event keep the colour rules:
    chronological neighbors are distinct, and white labels on upcoming and
    in-progress wedges reach 4.5:1."""
    calendars = (
        rt.Calendar(
            CAL_A.entity_id,
            (*CAL_A.events, ev("Fixture Holiday", "2031-02-12", "2031-02-13")),
        ),
        CAL_B,
    )
    rendered = run(calendars, (at(11, 30),))
    frame = rendered.frames[0]
    ordered = chronological(calendars)
    failures = neighbor_failures(frame, calendars)
    for t in ordered:
        if t.state_at(frame.now) == "past":
            continue
        wedge = frame.wedge(t.event.summary)
        if wedge.label_contrast() < MIN_LABEL_CONTRAST:
            failures.append(
                f"{wedge.label} contrast {wedge.label_contrast():.2f}"
            )
    assert failures == []


FAILING = rt.Calendar(CAL_B.entity_id, CAL_B.events, fails=True)


def test_failing_calendar_does_not_stop_rendering() -> None:
    """One of three calendars rejects its request; the card renders without
    error and draws the other calendars' events."""
    rendered = run((CAL_A, FAILING, CAL_C), (at(12),))
    assert [c for c in rendered.console if c["level"] == "error"] == []
    assert len(rendered.frames[0].dials) == 1
    labels = sorted(w.summary for w in rendered.frames[0].event_wedges)
    assert labels == sorted(
        t.event.summary for t in chronological((CAL_A, FAILING, CAL_C))
    )


def test_remaining_events_keep_the_color_rules_when_a_calendar_fails() -> None:
    """With one calendar rejecting, the remaining timed events keep distinct
    chronological neighbors (upcoming, in progress and past) and readable white
    labels."""
    calendars = (CAL_A, FAILING, CAL_C)
    rendered = run(calendars, (at(6), at(13, 30), at(22)))
    ordered = chronological(calendars)
    failures = []
    for frame in rendered.frames:
        failures += neighbor_failures(frame, calendars)
        for t in ordered:
            if t.state_at(frame.now) == "past":
                continue
            wedge = frame.wedge(t.event.summary)
            if wedge.label_contrast() < MIN_LABEL_CONTRAST:
                failures.append(
                    f"{frame.now}: {wedge.label} contrast "
                    f"{wedge.label_contrast():.2f}"
                )
    assert failures == []


def test_one_event_renders_one_readable_wedge() -> None:
    """A single event renders exactly one labelled wedge without error, with a
    readable white label. The summary is short enough to show whole in an
    hour's wedge with or without the icon gutter (Sectograph Icon Gutter
    Weather Stripes and Alarm Icon), whose rings end 20 px further in."""
    calendars = (
        rt.Calendar(
            "calendar.fixture_single",
            (ev("Fixture 1", at(9), at(10)),),
        ),
    )
    rendered = run(calendars, (at(8),))
    wedges = rendered.frames[0].event_wedges
    assert [w.summary for w in wedges] == ["Fixture 1"]
    assert [w.label for w in wedges] == ["Fixture 1"]
    assert wedges[0].label_contrast() >= MIN_LABEL_CONTRAST
