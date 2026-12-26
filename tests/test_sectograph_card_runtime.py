"""The sectograph card harness itself (``sectograph_card_runtime``).

These pin what ``test_sectograph_card_colors.py`` relies on: the card's Lit
import never reaches a Lit build (the jsDelivr URL and a vendored relative
``lit-core-3.3.3.min.js`` both resolve to the test stub), other imports are
refused, ``node`` runs contained, the frozen clock and the card's interval
drive time, the calendar fake answers as Home Assistant does, and the
colour definitions hold.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests import sectograph_card_runtime as rt

CDN = "https://cdn.jsdelivr.net/gh/lit/dist@3/core/lit-core.min.js"
NOON = "2031-02-12T12:00:00+01:00"


def stand_in(directory: Path, body: str, imports: str | None = None) -> Path:
    """A stand-in card module in *directory* whose ``render()`` returns
    ``html`` of *body* (a JS template-literal body)."""
    header = imports or f'import {{ LitElement, html, css }} from "{CDN}";'
    card = directory / "card.js"
    card.write_text(
        header
        + "\n"
        + "class StandIn extends LitElement {\n"
        + "  static get styles() { return css`.event { color: white; }`; }\n"
        + "  setConfig(config) { this._config = config; }\n"
        + "  set hass(hass) { this._hass = hass; }\n"
        + "  render() { return html`"
        + body
        + "`; }\n"
        + "}\n"
        + 'customElements.define("sectograph-card", StandIn);\n',
        encoding="utf-8",
    )
    return card


def one_frame(card: Path, now: str = NOON) -> rt.Rendered:
    return rt.render(
        rt.Scenario((rt.Calendar("calendar.fixture_x"),), (now,)), card
    )


def test_cdn_and_vendored_lit_specifiers_resolve_to_the_stub(
    tmp_path: Path,
) -> None:
    poisoned = tmp_path / "lit-core-3.3.3.min.js"
    poisoned.write_text(
        'throw new Error("a Lit build was executed");\n', encoding="utf-8"
    )
    card = stand_in(
        tmp_path,
        '<div class="event" style="background: red">ok</div>',
        imports=(
            f'import {{ LitElement, html, css }} from "{CDN}";\n'
            'import { nothing } from "./lit-core-3.3.3.min.js";\n'
            'import * as bare from "lit";\n'
            "void nothing; void bare;"
        ),
    )
    rendered = one_frame(card)
    assert rendered.errors() == []
    assert [w.label for w in rendered.frames[0].event_wedges] == ["ok"]


@pytest.mark.parametrize(
    "specifier",
    ["https://example.invalid/mod.js", "node:fs", "../outside.js"],
)
def test_other_imports_are_refused(tmp_path: Path, specifier: str) -> None:
    (tmp_path / "outside.js").write_text("export const x = 1;\n")
    inner = tmp_path / "card"
    inner.mkdir()
    card = stand_in(
        inner,
        "<div></div>",
        imports=(
            f'import {{ LitElement, html, css }} from "{CDN}";\n'
            f'import * as other from "{specifier}";\nvoid other;'
        ),
    )
    with pytest.raises(rt.HarnessError, match="importing the card failed"):
        one_frame(card)


POISONED_LIT = 'throw new Error("a Lit build was executed");\n'


@pytest.mark.parametrize(
    "importer",
    [
        'import { nothing } from "./lit-core-3.3.3.min.js?x=1";\nvoid nothing;',
        'import { nothing } from "./lit-core-3.3.3.min.js#fragment";\nvoid nothing;',
        'import "./lit-core-3.3.3.min.js?side-effect";',
        'await import("./lit-core-3.3.3.min.js?x=1");',
        "await import(`./lit-core-3.3.3.min.js#${1}`);",
    ],
    ids=["query", "fragment", "side-effect", "dynamic-query", "dynamic-frag"],
)
def test_lit_with_a_query_or_fragment_never_runs_the_vendored_build(
    tmp_path: Path, importer: str
) -> None:
    """A ``?query`` or ``#fragment`` on the vendored Lit specifier, static,
    side-effect or dynamic, still resolves to the stub: the poisoned
    sibling never runs."""
    (tmp_path / "lit-core-3.3.3.min.js").write_text(
        POISONED_LIT, encoding="utf-8"
    )
    card = stand_in(
        tmp_path,
        '<div class="event" style="background: red">ok</div>',
        imports=f'import {{ LitElement, html, css }} from "{CDN}";\n{importer}',
    )
    rendered = one_frame(card)
    assert rendered.errors() == []
    assert [w.label for w in rendered.frames[0].event_wedges] == ["ok"]


def test_a_sibling_module_cannot_be_read(tmp_path: Path) -> None:
    """A relative import of another file beside the card passes the hook
    but is denied by the permission model."""
    (tmp_path / "helper.js").write_text("export const x = 1;\n")
    card = stand_in(
        tmp_path,
        "<div></div>",
        imports=(
            f'import {{ LitElement, html, css }} from "{CDN}";\n'
            'import { x } from "./helper.js";\nvoid x;'
        ),
    )
    with pytest.raises(rt.HarnessError, match="importing the card failed"):
        one_frame(card)


def test_card_code_reads_only_its_own_file_and_cannot_write(
    tmp_path: Path,
) -> None:
    """The card file is all ``node`` may read: a sibling in its directory
    (where the vendored Lit build lives) is denied like a file outside."""
    outside = tmp_path / "secret.txt"
    outside.write_text("not for the card\n", encoding="utf-8")
    inner = tmp_path / "card"
    inner.mkdir()
    (inner / "sibling.txt").write_text("sibling\n", encoding="utf-8")
    probe = (
        "const fs = process.getBuiltinModule('node:fs');\n"
        "const out = {};\n"
        "const attempt = (k, f) => { try { f(); out[k] = 'ok'; }"
        " catch (e) { out[k] = String(e.code || e); } };\n"
        f"attempt('sibling', () => fs.readFileSync({json.dumps(str(inner / 'sibling.txt'))}));\n"
        f"attempt('outside', () => fs.readFileSync({json.dumps(str(outside))}));\n"
        f"attempt('write', () => fs.writeFileSync({json.dumps(str(inner / 'w.txt'))}, 'x'));\n"
        "attempt('spawn', () => process.getBuiltinModule('node:child_process')"
        ".execFileSync(process.execPath, ['--version']));\n"
        "out.env = Object.keys(process.env).sort().join(',');\n"
        "const PROBE = JSON.stringify(out);"
    )
    card = stand_in(
        inner,
        '<div class="probe">${PROBE}</div>',
        imports=f'import {{ LitElement, html, css }} from "{CDN}";\n{probe}',
    )
    rendered = one_frame(card)
    assert rendered.errors() == []
    assert json.loads(rendered.frames[0].root.text()) == {
        "sibling": "ERR_ACCESS_DENIED",
        "outside": "ERR_ACCESS_DENIED",
        "write": "ERR_ACCESS_DENIED",
        "spawn": "ERR_ACCESS_DENIED",
        "env": "TZ",
    }
    assert not (inner / "w.txt").exists()


def test_run_payload_bounds_and_contains_each_node_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without an explicit timeout the process is killed only after 60 s, and
    it runs under the permission model with the card as its one readable path,
    only ``TZ`` in its environment and ``/`` as its working directory."""
    spawned: list[tuple[list[str], dict[str, Any]]] = []
    timeouts: list[float | None] = []

    class RecordingPopen(subprocess.Popen[str]):
        def __init__(self, args: list[str], **kwargs: Any) -> None:
            spawned.append((args, kwargs))
            super().__init__(args, **kwargs)

        def communicate(
            self, input: str | None = None, timeout: float | None = None
        ) -> tuple[str, str]:
            timeouts.append(timeout)
            return super().communicate(input, timeout)

    monkeypatch.setattr(subprocess, "Popen", RecordingPopen)
    card = stand_in(tmp_path, "<div></div>")

    result = rt.run_payload(card, [])

    assert result["defined"], result["import_error"]
    ((argv, kwargs),) = spawned
    assert "--permission" in argv
    assert [a for a in argv if a.startswith("--allow")] == [
        f"--allow-fs-read={card.resolve()}"
    ]
    assert kwargs["env"] == {"TZ": rt.TIME_ZONE}
    assert kwargs["cwd"] == "/"
    assert timeouts == [60]


def test_run_payload_kills_a_card_that_never_returns(tmp_path: Path) -> None:
    """A card that hangs is killed at the timeout, and the helper raises."""
    card = tmp_path / "card.js"
    card.write_text("for (;;) {}\n", encoding="utf-8")

    with pytest.raises(subprocess.TimeoutExpired):
        rt.run_payload(card, [], timeout=1)


def test_frozen_clock_and_interval_drive_time(tmp_path: Path) -> None:
    card = tmp_path / "card.js"
    card.write_text(
        f'import {{ LitElement, html, css }} from "{CDN}";\n'
        "class Clock extends LitElement {\n"
        "  static get properties() { return { now: {} }; }\n"
        "  setConfig() { this.now = new Date();"
        " this.t = window.setInterval(() => { this.now = new Date(); }, 10000); }\n"
        "  set hass(h) {}\n"
        "  willUpdate(changed) { this.seen = [...changed.keys()].join(','); }\n"
        "  render() { return html`<p>${this.now.getHours()}:"
        "${this.now.getMinutes()} ${this.seen}</p>`; }\n"
        "}\n"
        'customElements.define("sectograph-card", Clock);\n',
        encoding="utf-8",
    )
    rendered = rt.render(
        rt.Scenario(
            (rt.Calendar("calendar.fixture_x"),),
            ("2031-02-12T08:05:00+01:00", "2031-02-12T13:40:00+01:00"),
        ),
        card,
    )
    assert [f.root.text() for f in rendered.frames] == ["8:5 now", "13:40 now"]


def test_setup_steps_run_in_order_and_the_lifecycle_is_reported(
    tmp_path: Path,
) -> None:
    card = tmp_path / "card.js"
    card.write_text(
        f'import {{ LitElement, html, css }} from "{CDN}";\n'
        "class Steps extends LitElement {\n"
        "  constructor() { super(); this.log = []; this.seen = new Set(); }\n"
        "  setConfig() { this.log.push('config'); }\n"
        "  set hass(h) { this.log.push(this.seen.has(h) ? 'same-hass' : 'hass');"
        " this.seen.add(h); }\n"
        "  connectedCallback() { this.log.push('connect');"
        " window.setInterval(() => {}, 1000); }\n"
        "  disconnectedCallback() { this.log.push('disconnect'); }\n"
        "  getCardSize() { return 5; }\n"
        "  render() { return html`<p>${this.log.join(' ')}</p>`; }\n"
        "}\n"
        'customElements.define("sectograph-card", Steps);\n',
        encoding="utf-8",
    )
    steps = (
        "setConfig",
        "hass",
        "hass",
        "connectedCallback",
        "disconnectedCallback",
        "connectedCallback",
    )
    rendered = rt.render(
        rt.Scenario((rt.Calendar("calendar.fixture_x"),), (NOON,), setup=steps),
        card,
    )
    assert rendered.errors() == []
    assert rendered.frames[0].root.text() == (
        "config hass hass connect disconnect connect"
    )
    assert rendered.card_size == 5
    # Two intervals were started and nothing cleared them.
    assert rendered.timers_after_disconnect == 2


def test_unknown_setup_steps_are_refused() -> None:
    with pytest.raises(rt.HarnessError, match="unknown setup steps"):
        rt.Scenario((), (NOON,), setup=("setConfig", "attach"))


def test_calendar_fake_answers_in_order_filters_the_window_and_rejects(
    tmp_path: Path,
) -> None:
    card = tmp_path / "card.js"
    card.write_text(
        f'import {{ LitElement, html, css }} from "{CDN}";\n'
        "class Cal extends LitElement {\n"
        "  setConfig(c) { this.c = c; this.log = []; }\n"
        "  set hass(h) {\n"
        "    if (this.started) return; this.started = true;\n"
        "    for (const e of this.c.entities) h.callWS({ type: 'call_service',"
        " domain: 'calendar', service: 'get_events', target: { entity_id: e },"
        " service_data: { start_date_time: '2031-02-12',"
        " end_date_time: '2031-02-13' }, return_response: true })"
        ".then((r) => this.log.push(e + '=' + r.response[e].events"
        ".map((x) => x.summary).join('+')),"
        " (err) => this.log.push(e + '!' + err.code));\n"
        "  }\n"
        "  render() { return html`<p>${this.log.join(' ')}</p>`; }\n"
        "}\n"
        'customElements.define("sectograph-card", Cal);\n',
        encoding="utf-8",
    )
    calendars = (
        rt.Calendar(
            "calendar.fixture_a",
            (
                rt.Event(
                    "A-in",
                    "2031-02-12T09:00:00+01:00",
                    "2031-02-12T10:00:00+01:00",
                ),
                rt.Event(
                    "A-before",
                    "2031-02-11T09:00:00+01:00",
                    "2031-02-11T10:00:00+01:00",
                ),
                rt.Event(
                    "A-ends-at-start",
                    "2031-02-11T23:00:00+01:00",
                    "2031-02-12T00:00:00+01:00",
                ),
                rt.Event(
                    "A-spans",
                    "2031-02-11T23:00:00+01:00",
                    "2031-02-12T01:00:00+01:00",
                ),
            ),
        ),
        rt.Calendar("calendar.fixture_b", fails=True),
        rt.Calendar(
            "calendar.fixture_c",
            (rt.Event("C-day", "2031-02-12", "2031-02-13"),),
        ),
    )
    rendered = rt.render(
        rt.Scenario(
            calendars,
            (NOON,),
            answer_order=(
                "calendar.fixture_c",
                "calendar.fixture_b",
                "calendar.fixture_a",
            ),
        ),
        card,
    )
    assert rendered.frames[0].root.text() == (
        "calendar.fixture_c=C-day calendar.fixture_b!home_assistant_error "
        "calendar.fixture_a=A-in+A-spans"
    )


def test_a_raw_answer_replaces_the_calendar_events(tmp_path: Path) -> None:
    """A calendar with ``answer_json`` is answered with exactly that JSON
    as its ``response`` entry, in place of its events."""
    card = tmp_path / "card.js"
    card.write_text(
        f'import {{ LitElement, html, css }} from "{CDN}";\n'
        "class Raw extends LitElement {\n"
        "  setConfig(c) { this.c = c; this.log = []; }\n"
        "  set hass(h) {\n"
        "    if (this.started) return; this.started = true;\n"
        "    const e = this.c.entities[0];\n"
        "    h.callWS({ type: 'call_service', domain: 'calendar',"
        " service: 'get_events', target: { entity_id: e },"
        " service_data: { start_date_time: '2031-02-12',"
        " end_date_time: '2031-02-13' }, return_response: true })"
        ".then((r) => this.log.push(JSON.stringify(r.response)));\n"
        "  }\n"
        "  render() { return html`<p>${this.log.join(' ')}</p>`; }\n"
        "}\n"
        'customElements.define("sectograph-card", Raw);\n',
        encoding="utf-8",
    )
    calendar = rt.Calendar(
        "calendar.fixture_raw",
        (rt.Event("Ignored", NOON, NOON),),
        answer_json='{"events": [null]}',
    )
    rendered = rt.render(rt.Scenario((calendar,), (NOON,)), card)
    assert json.loads(rendered.frames[0].root.text()) == {
        "calendar.fixture_raw": {"events": [None]}
    }


BACKDROP_CARD = (
    f'import {{ LitElement, html, css }} from "{CDN}";\n'
    "class Backdrops extends LitElement {\n"
    "  static get styles() { return css`\n"
    "    :host { --dark: #252526; }\n"
    "    .dial { background: hsl(30 40% 50%); }\n"
    "    .event { opacity: 0.5; background: hsl(200 70% 30%); }\n"
    "  `; }\n"
    "  setConfig() {}\n"
    "  set hass(h) {}\n"
    '  render() { return html`<div class="dial">\n'
    '    <div class="event" title="Over the dial"></div>\n'
    '  </div><div class="event" title="Off the dial"></div>`; }\n'
    "}\n"
    'customElements.define("sectograph-card", Backdrops);\n'
)


def test_rendered_colour_composites_over_the_nearest_painted_ancestor(
    tmp_path: Path,
) -> None:
    """A wedge's rendered colour is its fill at its opacity over the
    nearest ancestor's background colour, else over ``--dark``; never over
    black or white."""
    card = tmp_path / "card.js"
    card.write_text(BACKDROP_CARD, encoding="utf-8")
    frame = one_frame(card).frames[0]
    fill = rt.parse_color("hsl(200 70% 30%)")
    dial = rt.parse_color("hsl(30 40% 50%)")
    dark = rt.parse_color("#252526")
    black = rt.parse_color("black")
    assert fill is not None and dial is not None
    assert dark is not None and black is not None
    over_dial = frame.wedge("Over the dial").rendered
    off_dial = frame.wedge("Off the dial").rendered
    assert over_dial.hex() == rt.composite(fill, 0.5, dial).hex()
    assert off_dial.hex() == rt.composite(fill, 0.5, dark).hex()
    assert off_dial.hex() != rt.composite(fill, 0.5, black).hex()


def test_label_contrast_is_white_at_the_wedge_opacity_over_the_dial(
    tmp_path: Path,
) -> None:
    """``label_contrast`` compares white text composited at the wedge's
    opacity over the dial with the wedge's rendered colour, not full white:
    at opacity 0.5 the two differ by more than 1:1."""
    card = tmp_path / "card.js"
    card.write_text(BACKDROP_CARD, encoding="utf-8")
    wedge = one_frame(card).frames[0].wedge("Off the dial")
    dark = rt.parse_color("#252526")
    assert dark is not None
    expected = rt.contrast(rt.composite(rt.WHITE, 0.5, dark), wedge.rendered)
    full_white = rt.contrast(rt.WHITE, wedge.rendered)
    assert wedge.label_contrast() == pytest.approx(expected)
    assert full_white - expected > 1.0


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("#16597a", "#0b4f70", False),  # the baseline's two blues
        ("hsl(0 50% 40%)", "hsl(30 50% 40%)", True),  # exactly 30 degrees
        ("hsl(0 50% 40%)", "hsl(29.5 50% 40%)", False),
        ("hsl(350 50% 40%)", "hsl(20 50% 40%)", True),  # across 0 degrees
        ("hsl(0 35% 40%)", "hsl(90 35% 40%)", True),  # saturation at 0.35
        ("hsl(0 34% 40%)", "hsl(90 50% 40%)", False),
        ("#888", "#d68f3a", False),  # an achromatic colour
    ],
)
def test_distinct_follows_the_plan_definition(
    a: str, b: str, expected: bool
) -> None:
    ca, cb = rt.parse_color(a), rt.parse_color(b)
    assert ca is not None and cb is not None
    assert rt.distinct(ca, cb) is expected


def test_contrast_and_compositing_follow_wcag_and_alpha_blending() -> None:
    white, black = rt.parse_color("white"), rt.parse_color("black")
    assert white is not None and black is not None
    assert rt.contrast(white, black) == pytest.approx(21.0)
    half = rt.composite(white, 0.5, black)
    assert (half.r, half.g, half.b) == (127.5, 127.5, 127.5)
    paint = rt.Paint(rt.Color(200, 100, 0), 0.8, ("brightness(0.5)",), black)
    assert paint.rendered.hex() == rt.Color(80, 40, 0).hex()


def test_real_card_renders_its_wedges_labelled() -> None:
    """The harness reads the tracked card: every timed event renders a
    labelled wedge, a transit sensor renders a transit wedge, and an
    all-day event a badge."""
    scenario = rt.Scenario(
        (
            rt.Calendar(
                "calendar.fixture_a",
                (
                    rt.Event(
                        "Fixture 1",
                        "2031-02-12T09:00:00+01:00",
                        "2031-02-12T10:00:00+01:00",
                    ),
                    rt.Event("Fixture Day", "2031-02-12", "2031-02-13"),
                ),
            ),
            rt.Calendar(
                "calendar.fixture_b",
                (
                    rt.Event(
                        "Fixture 2",
                        "2031-02-12T11:00:00+01:00",
                        "2031-02-12T12:00:00+01:00",
                    ),
                ),
            ),
        ),
        ("2031-02-12T08:00:00+01:00",),
        states=(
            rt.transit_state(
                "sensor.fixture_leave",
                "2031-02-12T10:20:00+01:00",
                "2031-02-12T11:00:00+01:00",
            ),
        ),
        config_json='{"transit_entities": ["sensor.fixture_leave"]}',
    )
    rendered = rt.render(scenario)
    frame = rendered.frames[0]
    assert rendered.errors() == []
    assert sorted(w.summary for w in frame.event_wedges) == [
        "Fixture 1",
        "Fixture 2",
    ]
    assert all(w.label == w.summary for w in frame.event_wedges)
    assert len(frame.transit_wedges) == 1
    assert [b.text() for b in frame.all_day_badges] == ["Fixture Day"]
    assert rendered.calls[0]["service_data"] == {
        "start_date_time": "2031-02-12",
        "end_date_time": "2031-02-13",
    }


def test_zero_duration_events_are_answered_when_their_instant_is_in_the_window(
    tmp_path: Path,
) -> None:
    """A zero-duration event is in the window when its instant lies in it,
    the window start included and the window end excluded."""
    card = tmp_path / "card.js"
    card.write_text(
        f'import {{ LitElement, html, css }} from "{CDN}";\n'
        "class Cal extends LitElement {\n"
        "  setConfig(c) { this.c = c; this.log = []; }\n"
        "  set hass(h) {\n"
        "    if (this.started) return; this.started = true;\n"
        "    h.callWS({ type: 'call_service', domain: 'calendar',"
        " service: 'get_events', target: { entity_id: this.c.entities[0] },"
        " service_data: { start_date_time: '2031-02-12',"
        " end_date_time: '2031-02-13' }, return_response: true })"
        ".then((r) => this.log.push(r.response[this.c.entities[0]].events"
        ".map((x) => x.summary).join('+')));\n"
        "  }\n"
        "  render() { return html`<p>${this.log.join(' ')}</p>`; }\n"
        "}\n"
        'customElements.define("sectograph-card", Cal);\n',
        encoding="utf-8",
    )
    pins = (
        ("Pin-start", "2031-02-12T00:00:00+01:00"),
        ("Pin-noon", "2031-02-12T12:00:00+01:00"),
        ("Pin-end", "2031-02-13T00:00:00+01:00"),
        ("Pin-before", "2031-02-11T23:59:00+01:00"),
    )
    calendars = (
        rt.Calendar(
            "calendar.fixture_pins",
            tuple(rt.Event(name, when, when) for name, when in pins),
        ),
    )
    rendered = rt.render(rt.Scenario(calendars, (NOON,)), card)
    assert rendered.frames[0].root.text() == "Pin-start+Pin-noon"


PAINT_CARD = (
    f'import {{ LitElement, html, css }} from "{CDN}";\n'
    "class Paints extends LitElement {\n"
    "  static get styles() { return css`\n"
    "    :host { --dark: #252526; }\n"
    "    .dial { background: var(--dark); }\n"
    "    .event { color: white; }\n"
    "    .pin::before { content: ''; background: hsl(300 60% 40%);"
    " opacity: 0.5; }\n"
    "  `; }\n"
    "  setConfig() {}\n"
    "  set hass(h) {}\n"
    '  render() { return html`<div class="dial">\n'
    '    <div class="event" title="Border" data-ring="2"'
    ' style="border: 2px solid hsl(120 60% 40%)"></div>\n'
    '    <div class="event pin" title="Pseudo" data-ring="1"></div>\n'
    '    <svg><path class="event" data-ring="3" fill="hsl(200 70% 30%)"'
    ' fill-opacity="0.5"><title>Shape</title></path></svg>\n'
    '    <div class="overflow-mark" data-ring="3" title="A, B">+2</div>\n'
    "  </div>`; }\n"
    "}\n"
    'customElements.define("sectograph-card", Paints);\n'
)


def test_paint_falls_back_to_svg_fill_borders_and_pseudo_elements(
    tmp_path: Path,
) -> None:
    """An element without a background paints with its SVG ``fill`` (times
    ``fill-opacity``), else its border colour, else its ``::before``
    background at the pseudo-element's opacity."""
    card = tmp_path / "card.js"
    card.write_text(PAINT_CARD, encoding="utf-8")
    frame = one_frame(card).frames[0]
    dark = rt.parse_color("#252526")
    assert dark is not None
    border = frame.wedge("Border").paint
    assert border.fill == rt.parse_color("hsl(120 60% 40%)")
    assert border.opacity == 1.0
    pseudo = frame.wedge("Pseudo").paint
    assert pseudo.fill == rt.parse_color("hsl(300 60% 40%)")
    assert pseudo.opacity == pytest.approx(0.5)
    shape = frame.wedge("Shape").paint
    expected = rt.parse_color("hsl(200 70% 30%)")
    assert expected is not None
    assert shape.fill == rt.Color(expected.r, expected.g, expected.b, 0.5)
    assert shape.rendered.hex() == rt.composite(expected, 0.5, dark).hex()


def test_rings_marks_and_svg_tooltips_are_read(tmp_path: Path) -> None:
    """``data-ring`` gives a wedge's ring, an SVG ``<title>`` child its
    tooltip (left out of its label), and ``.overflow-mark`` elements are
    marks, not wedges."""
    card = tmp_path / "card.js"
    card.write_text(PAINT_CARD, encoding="utf-8")
    frame = one_frame(card).frames[0]
    assert {w.title: w.ring for w in frame.event_wedges} == {
        "Border": 2,
        "Pseudo": 1,
        "Shape": 3,
    }
    assert frame.wedge("Shape").label == ""
    marks = frame.overflow_marks
    assert [(m.text(), rt.tooltip_of(m), rt.ring_of(m)) for m in marks] == [
        ("+2", "A, B", 3)
    ]


def test_a_non_numeric_ring_fails_loudly(tmp_path: Path) -> None:
    card = stand_in(
        tmp_path, '<div class="event" data-ring="outer" title="X"></div>'
    )
    with pytest.raises(rt.HarnessError, match="not a ring number"):
        _ = one_frame(card).frames[0].wedge("X").ring


# A card that requests its one calendar on every ``hass`` set and logs, per
# set, the clock, the ``sun.sun`` state it was given, whether the ``hass``
# object is new, and each answer (or rejection) as it arrives.
REQUEST_EVERY_HASS_CARD = (
    f'import {{ LitElement, html, css }} from "{CDN}";\n'
    "class Every extends LitElement {\n"
    "  constructor() { super(); this.log = []; this.seen = new Set(); }\n"
    "  setConfig(c) { this.c = c; }\n"
    "  connectedCallback() { this.log.push('connect'); }\n"
    "  disconnectedCallback() { this.log.push('disconnect'); }\n"
    "  set hass(h) {\n"
    "    const t = new Date();\n"
    "    const hm = t.getHours() + ':' + String(t.getMinutes()).padStart(2, '0');\n"
    "    const sun = h.states['sun.sun'] ? h.states['sun.sun'].state : '-';\n"
    "    this.log.push('hass@' + hm + (this.seen.has(h) ? '(same)' : '') + '/' + sun);\n"
    "    this.seen.add(h);\n"
    "    const e = this.c.entities[0];\n"
    "    h.callWS({ type: 'call_service', domain: 'calendar',"
    " service: 'get_events', target: { entity_id: e },"
    " service_data: { start_date_time: '2031-02-12',"
    " end_date_time: '2031-02-13' }, return_response: true })"
    ".then((r) => this.log.push(hm + '=' + r.response[e].events"
    ".map((x) => x.summary).join('+')),"
    " (err) => this.log.push(hm + '!' + err.code));\n"
    "  }\n"
    "  render() { return html`<p>${this.log.join(' ')}</p>`; }\n"
    "}\n"
    'customElements.define("sectograph-card", Every);\n'
)


def _at(hm: str) -> str:
    return f"2031-02-12T{hm}:00+01:00"


def _event(summary: str) -> rt.Event:
    return rt.Event(summary, _at("14:00"), _at("15:00"))


def _every_hass(
    tmp_path: Path,
    calendar: rt.Calendar,
    frames: tuple[str, ...],
    steps: tuple[rt.FrameStep, ...] | None = None,
    states: tuple[rt.State, ...] = (),
) -> list[str]:
    card = tmp_path / "card.js"
    card.write_text(REQUEST_EVERY_HASS_CARD, encoding="utf-8")
    if steps is None:
        steps = tuple(rt.FrameStep(at) for at in frames[1:])
    rendered = rt.render(
        rt.Scenario((calendar,), frames, states=states, frame_steps=steps),
        card,
    )
    assert rendered.errors() == [], rendered.errors()
    return [f.root.text() for f in rendered.frames]


def test_later_answers_change_by_instant_and_by_request_count(
    tmp_path: Path,
) -> None:
    """Each request takes the last ``Answer`` whose ``since`` (an instant)
    and ``since_call`` (a request count) both hold when it is made, else
    the calendar's own events."""
    calendar = rt.Calendar(
        "calendar.fixture_x",
        (_event("First"),),
        later=(
            rt.Answer(since_call=2, events=(_event("Second"),)),
            rt.Answer(since=_at("11:00"), fails=True),
            rt.Answer(
                since=_at("12:00"), since_call=5, events=(_event("Late"),)
            ),
        ),
    )
    frames = (
        _at("10:00"),
        _at("10:30"),
        _at("11:00"),
        _at("12:00"),
        _at("12:30"),
    )
    texts = _every_hass(tmp_path, calendar, frames)
    assert texts[-1] == (
        "hass@10:00/- connect 10:00=First hass@10:30/- 10:30=Second "
        "hass@11:00/- 11:00!home_assistant_error "
        "hass@12:00/- 12:00!home_assistant_error "
        "hass@12:30/- 12:30=Late"
    )


def test_hanging_and_held_answers_stay_pending(tmp_path: Path) -> None:
    """A hanging answer is never given; a held one is given at the first
    frame at or after its ``held_until``."""
    calendar = rt.Calendar(
        "calendar.fixture_x",
        (_event("First"),),
        later=(
            rt.Answer(since=_at("10:30"), hangs=True),
            rt.Answer(
                since=_at("11:00"),
                held_until=_at("11:45"),
                events=(_event("Held"),),
            ),
        ),
    )
    frames = (
        _at("10:00"),
        _at("10:30"),
        _at("11:00"),
        _at("11:30"),
        _at("12:00"),
    )
    steps = (rt.FrameStep(_at("10:30")), rt.FrameStep(_at("11:00")))
    texts = _every_hass(tmp_path, calendar, frames, steps)
    assert texts[2:] == [
        "hass@10:00/- connect 10:00=First hass@10:30/- hass@11:00/-",
        "hass@10:00/- connect 10:00=First hass@10:30/- hass@11:00/-",
        "hass@10:00/- connect 10:00=First hass@10:30/- hass@11:00/- 11:00=Held",
    ]


def test_frame_steps_set_a_fresh_hass_with_new_states_and_run_lifecycle(
    tmp_path: Path,
) -> None:
    """A frame step runs its lifecycle steps at its frame; each ``hass``
    step sets a new ``hass`` object, carrying the step's ``states`` from
    that frame on."""
    below = rt.State("sun.sun", "below_horizon")
    above = rt.State("sun.sun", "above_horizon")
    frames = (_at("10:00"), _at("10:30"), _at("11:00"), _at("11:30"))
    steps = (
        rt.FrameStep(
            _at("10:30"), ("disconnectedCallback", "connectedCallback")
        ),
        rt.FrameStep(_at("11:00"), ("hass",), (above,)),
        rt.FrameStep(_at("11:30"), ("hass", "hass")),
    )
    calendar = rt.Calendar("calendar.fixture_x", (_event("First"),))
    texts = _every_hass(tmp_path, calendar, frames, steps, (below,))
    assert texts[-1] == (
        "hass@10:00/below_horizon connect 10:00=First disconnect connect "
        "hass@11:00/above_horizon 11:00=First "
        "hass@11:30/above_horizon hass@11:30/above_horizon "
        "11:30=First 11:30=First"
    )


@pytest.mark.parametrize(
    ("steps", "message"),
    [
        ((rt.FrameStep(NOON, ("attach",)),), "unknown setup steps"),
        (
            (rt.FrameStep("2031-02-12T13:00:00+01:00"),),
            "frame steps at no frame",
        ),
        ((rt.FrameStep(NOON), rt.FrameStep(NOON)), "two frame steps"),
    ],
    ids=["unknown-step", "stray-frame", "duplicate-frame"],
)
def test_malformed_frame_steps_are_refused(
    steps: tuple[rt.FrameStep, ...], message: str
) -> None:
    with pytest.raises(rt.HarnessError, match=message):
        rt.Scenario((), (NOON,), frame_steps=steps)
