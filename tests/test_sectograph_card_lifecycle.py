"""How the sectograph card (``custom:sectograph-card``) loads and keeps time.

Each test drives the card through ``sectograph_card_runtime`` with Home
Assistant's lifecycle calls: repeated ``hass`` updates before the calendars
answer, a card moved off and back onto the page, a card configured twice,
and a calendar whose request fails. The last test pins the vendored Lit build
the card imports instead of a floating CDN URL.
"""

from __future__ import annotations

import hashlib
import re

import pytest

from tests import sectograph_card_runtime as rt

CARD_DIR = rt.CARD_PATH.parent
VENDORED_LIT = CARD_DIR / "lit-core-3.3.3.min.js"
# Lit 3.3.3 core, from https://cdn.jsdelivr.net/gh/lit/dist@3.3.3/core/lit-core.min.js
VENDORED_LIT_SHA256 = (
    "f607f470475d8ab790754cb70f72cdbe2390c4a57ab59df6cdb360eeb72bd87c"
)

MORNING = "2031-02-12T08:00:00+01:00"
AFTERNOON = "2031-02-12T13:40:00+01:00"
CALENDARS = (
    rt.Calendar(
        "calendar.fixture_one",
        (
            rt.Event(
                "Fixture One",
                "2031-02-12T09:00:00+01:00",
                "2031-02-12T10:00:00+01:00",
            ),
        ),
    ),
    rt.Calendar(
        "calendar.fixture_two",
        (
            rt.Event(
                "Fixture Two",
                "2031-02-12T11:00:00+01:00",
                "2031-02-12T12:00:00+01:00",
            ),
        ),
    ),
)


def run(
    setup: tuple[str, ...],
    frames: tuple[str, ...] = (MORNING,),
    calendars: tuple[rt.Calendar, ...] = CALENDARS,
) -> rt.Rendered:
    rendered = rt.render(rt.Scenario(calendars, frames, setup=setup))
    assert rendered.errors() == [], rendered.errors()
    return rendered


def shown_time(frame: rt.Frame) -> str:
    hits = [e for e in frame.root.iter() if "time" in e.classes]
    assert len(hits) == 1, f"at {frame.now}: {len(hits)} time displays"
    return hits[0].text()


def test_hass_updates_before_the_answers_fetch_each_calendar_once() -> None:
    """Home Assistant sets ``hass`` on every state change; updates that
    arrive while the first fetch is pending start no second fetch."""
    rendered = run(("setConfig", "hass", "hass", "hass", "connectedCallback"))
    targets = sorted(call["target"]["entity_id"] for call in rendered.calls)
    assert targets == ["calendar.fixture_one", "calendar.fixture_two"]
    labels = sorted(w.summary for w in rendered.frames[0].event_wedges)
    assert labels == ["Fixture One", "Fixture Two"]


def test_a_reattached_card_keeps_its_clock_running() -> None:
    """A card moved off the page and back (a dashboard view switch) keeps
    showing the current time."""
    rendered = run(
        (
            "setConfig",
            "hass",
            "connectedCallback",
            "disconnectedCallback",
            "connectedCallback",
        ),
        (MORNING, AFTERNOON),
    )
    assert [shown_time(f) for f in rendered.frames] == ["8:00", "13:40"]


def test_a_reconfigured_card_leaves_no_timer_running_once_removed() -> None:
    """``setConfig`` runs again whenever the dashboard config changes; once
    the card is removed no timer of it is left running."""
    rendered = run(("setConfig", "setConfig", "hass", "connectedCallback"))
    assert rendered.timers_after_disconnect == 0


def test_a_failed_calendar_is_named_on_the_card() -> None:
    """A calendar whose request fails is named in a notice on the card, and the
    other calendar's events still render."""
    failing = rt.Calendar(
        CALENDARS[1].entity_id, CALENDARS[1].events, fails=True
    )
    rendered = run(rt.DEFAULT_SETUP, calendars=(CALENDARS[0], failing))
    frame = rendered.frames[0]
    notices = [e for e in frame.root.iter() if "calendar-error" in e.classes]
    assert [n.text() for n in notices] == [
        "Could not load calendar.fixture_two"
    ]
    assert [w.summary for w in frame.event_wedges] == ["Fixture One"]


@pytest.mark.parametrize(
    "answer_json",
    [
        "{}",
        '{"events": null}',
        '{"events": [null]}',
        '{"events": [{"start": "2031-02-12T11:00:00+01:00",'
        ' "end": "2031-02-12T12:00:00+01:00"}]}',
        '{"events": [{"summary": "Fixture Bad", "start": "not a time",'
        ' "end": "2031-02-12T12:00:00+01:00"}]}',
        '{"events": [{"summary": "Fixture Backwards",'
        ' "start": "2031-02-12T12:00:00+01:00",'
        ' "end": "2031-02-12T11:00:00+01:00"}]}',
    ],
    ids=[
        "no-event-list",
        "null-event-list",
        "null-event",
        "no-summary",
        "bad-start",
        "end-before-start",
    ],
)
def test_a_malformed_calendar_answer_counts_as_a_failed_calendar(
    answer_json: str,
) -> None:
    """A calendar whose answer is not shaped as Home Assistant's
    ``calendar.get_events`` response is named in the notice like a failed
    request; the other calendar's events still render and nothing is logged as
    an error."""
    malformed = rt.Calendar(CALENDARS[1].entity_id, answer_json=answer_json)
    rendered = run(rt.DEFAULT_SETUP, calendars=(CALENDARS[0], malformed))
    frame = rendered.frames[0]
    assert [c for c in rendered.console if c["level"] == "error"] == []
    notices = [e for e in frame.root.iter() if "calendar-error" in e.classes]
    assert [n.text() for n in notices] == [
        "Could not load calendar.fixture_two"
    ]
    assert [w.summary for w in frame.event_wedges] == ["Fixture One"]


def test_no_notice_when_every_calendar_loads() -> None:
    frame = run(rt.DEFAULT_SETUP).frames[0]
    assert not [e for e in frame.root.iter() if "calendar-error" in e.classes]


def test_the_card_reports_its_size_to_the_dashboard_layout() -> None:
    """Home Assistant's masonry layout asks ``getCardSize()`` for the card's
    height in rows of about 50 px; the dial is at most 380 px tall."""
    assert run(rt.DEFAULT_SETUP).card_size == 8


_QUOTED = r"""(?:"([^"]*)"|'([^']*)'|`([^`]*)`)"""
# ``... from "x"`` (import and re-export), a side-effect ``import "x"``,
# and a dynamic ``import(...)`` with any argument.
_FROM = re.compile(r"\bfrom\s*" + _QUOTED)
_SIDE_EFFECT = re.compile(r"(?<![.\w$])import\s*" + _QUOTED)
_DYNAMIC = re.compile(r"(?<![.\w$])import\s*\(")


def module_imports(source: str) -> list[str]:
    """Every module the *source* can load: static and re-export ``from``
    specifiers, side-effect imports, and one ``import(`` entry per dynamic
    import (its argument may be computed)."""
    found: list[str] = []
    for pattern in (_FROM, _SIDE_EFFECT):
        for m in pattern.finditer(source):
            found.append(next(g for g in m.groups() if g is not None))
    found += ["import("] * len(_DYNAMIC.findall(source))
    return found


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            'import { html } from "./lit-core-3.3.3.min.js";',
            ["./lit-core-3.3.3.min.js"],
        ),
        (
            'import "https://cdn.example.invalid/x.js";',
            ["https://cdn.example.invalid/x.js"],
        ),
        (
            "import'https://cdn.example.invalid/x.js';",
            ["https://cdn.example.invalid/x.js"],
        ),
        (
            'const m = await import("https://cdn.example.invalid/x.js");',
            ["import("],
        ),
        ("const m = import(url);", ["import("]),
        (
            'export { html } from "https://cdn.example.invalid/x.js";',
            ["https://cdn.example.invalid/x.js"],
        ),
        ("const important = this.imports; // import nothing", []),
    ],
    ids=[
        "static",
        "side-effect",
        "side-effect-tight",
        "dynamic",
        "dynamic-computed",
        "re-export",
        "control",
    ],
)
def test_the_import_scan_sees_every_way_to_load_a_module(
    line: str, expected: list[str]
) -> None:
    """The scan the Lit pin relies on catches side-effect, dynamic and
    re-export imports, and nothing else."""
    assert module_imports(line) == expected


def test_the_card_imports_only_the_vendored_lit_build() -> None:
    """The card imports Lit from the pinned copy beside it, never from a
    URL, by no side-effect, dynamic or re-export import, and that copy's
    bytes are the reviewed Lit 3.3.3 build."""
    source = rt.CARD_PATH.read_text(encoding="utf-8")
    assert module_imports(source) == ["./lit-core-3.3.3.min.js"]
    digest = hashlib.sha256(VENDORED_LIT.read_bytes()).hexdigest()
    assert digest == VENDORED_LIT_SHA256
