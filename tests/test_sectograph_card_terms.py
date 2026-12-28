"""The event placement of ``sectograph_card_terms``, on hand-worked cases.

The ring and colour tests trust this reference for which ring each event
belongs in, which events overflow, how overflow stretches merge, and which
pairs are neighbors.
"""

from __future__ import annotations

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_terms as terms

at, ev = fx.at, fx.ev


def rings(*events: rt.Event) -> dict[str, int | None]:
    placement = terms.place((rt.Calendar("calendar.fixture_terms", events),))
    return {
        t.summary: r
        for t, r in zip(placement.ordered, placement.rings, strict=True)
    }


def test_back_to_back_events_do_not_overlap_and_share_the_outer_ring() -> None:
    assert rings(ev("A", at(9), at(10)), ev("B", at(10), at(11))) == {
        "A": 0,
        "B": 0,
    }


def test_the_chain_returns_to_the_outer_ring() -> None:
    """A 09-10 / B 09:30-10:30 / C 10-11: C overlaps only B."""
    assert rings(*fx.CHAIN.calendars[0].events) == {
        "Fixture Chain A": 0,
        "Fixture Chain B": 1,
        "Fixture Chain C": 0,
    }


def test_a_zero_duration_event_overlaps_only_events_strictly_around_it() -> (
    None
):
    """A zero-duration event at 10:00 overlaps 09:00-11:00 but not an event
    starting or ending at 10:00, nor another zero-duration event at 10:00."""
    assert rings(
        ev("Around", at(9), at(11)),
        ev("Ends", at(9, 30), at(10)),
        ev("Pin", at(10)),
        ev("Pin twin", at(10)),
        ev("Starts", at(10), at(10, 30)),
    ) == {"Around": 0, "Ends": 1, "Pin": 1, "Pin twin": 1, "Starts": 1}


def test_the_fifth_mutually_overlapping_event_overflows() -> None:
    placement = fx.FIVE_AND_PAIR.placement
    assert [t.summary for t in placement.overflow] == ["Fixture Stack 5"]
    assert placement.ring_of(placement.ordered[3]) == terms.INNERMOST_RING


def test_touching_overflow_intervals_form_one_stretch() -> None:
    stretches = fx.TWO_STRETCHES.placement.stretches()
    assert [[t.summary for t in s] for s in stretches] == [
        ["Fixture Spill X", "Fixture Spill Y"],
        ["Fixture Spill Z"],
    ]


def test_neighbors_are_chronological_same_ring_or_overlapping() -> None:
    """Same-ring-far: Anchor and Follow are consecutive in ring 0 with five
    ring-1 events between them in time; overflow events are skipped."""
    pairs = {
        (a.summary, b.summary)
        for a, b in fx.SAME_RING_FAR.placement.neighbor_pairs()
    }
    assert ("Fixture Anchor", "Fixture Follow") in pairs
    assert ("Fixture Inlay 5", "Fixture Follow") in pairs
    assert ("Fixture Inlay 1", "Fixture Follow") not in pairs
    five = {
        (a.summary, b.summary)
        for a, b in fx.FIVE_AND_PAIR.placement.neighbor_pairs()
    }
    assert ("Fixture Stack 4", "Fixture Pair A") in five
    assert not any("Stack 5" in a + b for a, b in five)


def test_every_plan_fixture_is_listed_once() -> None:
    assert [f.about for f in fx.RING_FIXTURES] == [
        "back-to-back events",
        "nested overlap",
        "a chain A 09-10 / B 09:30-10:30 / C 10-11",
        "one long event containing three short ones",
        "5 mutually overlapping events alongside a separate 2-way overlap",
        "a 15-minute inner-ring event",
        "zero-duration events, one of them at 00:00",
        "a zero-duration overflow event",
        "a transit window overlapping an event",
        "a 23:00-01:00 event overlapping a 22:30-23:59 event, next to a "
        "00:00-01:00 event",
        "an overflow event crossing midnight",
    ]
    ids = [f.id for f in fx.ALL_FIXTURES]
    assert len(ids) == len(set(ids))
