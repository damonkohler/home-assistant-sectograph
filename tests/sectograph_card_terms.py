"""How the sectograph card orders and places events, to test against.

This module states, independently of the card, which events are *timed*, their
*chronological order*, when two *overlap*, how *placement* puts them into at
most four *rings* (and which are *overflow*), how overflow intervals form
*overflow stretches*, and which pairs are *neighbors*. The ring and colour
tests compare what the card renders with these.

Ring numbers count inward: ring 0 is the outermost, ring 3 the innermost.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from tests import sectograph_card_runtime as rt

RING_CAP = 4
INNERMOST_RING = RING_CAP - 1
ALL_DAY = timedelta(hours=24)


@dataclass(frozen=True)
class Timed:
    """A timed event and its calendar's position in ``entities``."""

    event: rt.Event
    calendar_index: int

    @property
    def summary(self) -> str:
        return self.event.summary

    @property
    def start(self) -> datetime:
        return datetime.fromisoformat(self.event.start)

    @property
    def end(self) -> datetime:
        return datetime.fromisoformat(self.event.end)

    @property
    def zero_duration(self) -> bool:
        return self.start == self.end

    def state_at(self, now: str) -> str:
        instant = datetime.fromisoformat(now)
        if self.end <= instant:
            return "past"
        if self.start < instant:
            return "in_progress"
        return "upcoming"


def chronological(calendars: Sequence[rt.Calendar]) -> list[Timed]:
    """Timed events (shorter than 24 h, from calendars that answer) in
    chronological order: start, end, summary, then the calendar's position in
    ``entities``."""
    timed = [
        Timed(e, i)
        for i, cal in enumerate(calendars)
        if not cal.fails
        for e in cal.events
        if "T" in e.start
        and datetime.fromisoformat(e.end) - datetime.fromisoformat(e.start)
        < ALL_DAY
    ]
    return sorted(
        timed,
        key=lambda t: (t.start, t.end, t.event.summary, t.calendar_index),
    )


def overlaps(a: Timed, b: Timed) -> bool:
    """Each starts strictly before the other ends."""
    return a.start < b.end and b.start < a.end


@dataclass(frozen=True)
class Placement:
    """Placement of timed events (chronological order) into rings."""

    ordered: tuple[Timed, ...]
    # Ring per position in ``ordered``; ``None`` for an overflow event.
    rings: tuple[int | None, ...]

    def ring_of(self, timed: Timed) -> int | None:
        return self.rings[self.ordered.index(timed)]

    @property
    def wedges(self) -> list[Timed]:
        """The events that render a wedge, in chronological order."""
        return [
            t
            for t, r in zip(self.ordered, self.rings, strict=True)
            if r is not None
        ]

    @property
    def overflow(self) -> list[Timed]:
        return [
            t
            for t, r in zip(self.ordered, self.rings, strict=True)
            if r is None
        ]

    def ring(self, ring: int) -> list[Timed]:
        """The events of *ring*, in chronological order."""
        return [
            t
            for t, r in zip(self.ordered, self.rings, strict=True)
            if r == ring
        ]

    def stretches(self) -> list[list[Timed]]:
        """Overflow stretches: overflow intervals that touch or overlap
        merge into one, in time order."""
        out: list[list[Timed]] = []
        end: datetime | None = None
        for t in sorted(self.overflow, key=lambda t: (t.start, t.end)):
            if out and end is not None and t.start <= end:
                out[-1].append(t)
                end = max(end, t.end)
            else:
                out.append([t])
                end = t.end
        return out

    def neighbor_pairs(self) -> list[tuple[Timed, Timed]]:
        """Pairs of wedge-rendering events that are *neighbors*: next to
        each other in chronological order among those events, consecutive
        within the same ring, or overlapping. Each pair once, in
        chronological order of its first member."""
        wedges = self.wedges
        pairs: list[tuple[Timed, Timed]] = list(itertools.pairwise(wedges))
        for ring in range(RING_CAP):
            pairs += itertools.pairwise(self.ring(ring))
        pairs += [
            (a, b)
            for a, b in itertools.combinations(wedges, 2)
            if overlaps(a, b)
        ]
        seen: set[tuple[int, int]] = set()
        out: list[tuple[Timed, Timed]] = []
        for a, b in pairs:
            ia, ib = sorted((self.ordered.index(a), self.ordered.index(b)))
            if (ia, ib) in seen:
                continue
            seen.add((ia, ib))
            out.append((self.ordered[ia], self.ordered[ib]))
        return sorted(
            out,
            key=lambda p: (self.ordered.index(p[0]), self.ordered.index(p[1])),
        )


def place(calendars: Sequence[rt.Calendar]) -> Placement:
    """The placement: events in chronological order, each into the
    outermost ring not holding an overlapping event, among at most
    ``RING_CAP`` rings; an event with no free ring is overflow."""
    ordered = chronological(calendars)
    held: list[list[Timed]] = [[] for _ in range(RING_CAP)]
    rings: list[int | None] = []
    for t in ordered:
        ring = next(
            (
                i
                for i, events in enumerate(held)
                if not any(overlaps(t, other) for other in events)
            ),
            None,
        )
        if ring is not None:
            held[ring].append(t)
        rings.append(ring)
    return Placement(tuple(ordered), tuple(rings))
