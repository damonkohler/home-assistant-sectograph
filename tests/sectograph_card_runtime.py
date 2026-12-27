"""Offline runtime for the sectograph card (``custom:sectograph-card``).

``tests/test_sectograph_card_colors.py`` checks what colours the card paints
for its event wedges, and ``tests/test_sectograph_card_lifecycle.py`` how it
fetches and keeps time. This module runs the card's own module in ``node``
the way Home Assistant's frontend drives it, captures each rendered template,
turns it into an element tree, resolves the card's stylesheet over that tree,
and measures colours: a wedge's *rendered color* is its fill composited at
its opacity over the dial; two colours are *distinct* when their HSL hues
are at least 30 degrees apart and each has a saturation of at least 0.35;
contrast is WCAG's.

What runs for real
------------------
The repo's ``sectograph-card.js``, imported as an ES module. Per scenario the runtime builds one card element and runs the
scenario's ``setup`` steps, by default Home Assistant's order:
``setConfig(config)``, the ``hass`` setter, then ``connectedCallback()``. A
scenario may repeat or add steps (``disconnectedCallback`` included); each
``hass`` step sets a fresh copy of the fake ``hass``, as Home Assistant sets
a new object on every state change. It reports ``getCardSize()`` after
setup. It answers the card's ``callWS`` calls (see the fake
below), then renders one *frame* per requested instant: it moves the frozen
clock, fires any interval or timeout the card registered that is due, lets
promises settle, and runs Lit's update cycle (``shouldUpdate``,
``willUpdate``, ``render``, ``firstUpdated``, ``updated``, with the changed
reactive properties). After the last frame it calls
``disconnectedCallback()`` and reports how many timers are still live.

How the card is contained
-------------------------
* The card imports the Lit build vendored beside it
  (``./lit-core-3.3.3.min.js``). ``node`` never executes it: a module resolve
  hook maps any specifier naming ``lit-core.min.js``, with or without a
  version (relative, absolute or a jsDelivr URL, with any ``?query`` or
  ``#fragment``) and the bare ``lit`` to a test-owned stub, and the load hook
  refuses any other URL whose path ends in such a name. Node refuses
  ``https:`` imports outright, so
  an unmapped URL fails rather than loading. Any other import is refused,
  except relative files inside the card's own directory, which the
  permission model below then cannot read.
* ``node`` runs under its permission model: it may read the card file and
  stdin only, and may not write, spawn processes or workers, or load addons.
  It gets an environment holding only ``TZ`` and ``cwd="/"``, and is killed
  after ``node_runtime.SPAWN_TIMEOUT_S``.

The Lit stub
------------
``html``/``svg`` return ``{strings, values}``; ``css`` returns an object with
``cssText`` (only CSS results and numbers may be interpolated, as in Lit);
``LitElement`` is a plain class with reactive-property accessors for the
keys of ``static properties`` (recording changes for the update cycle),
``requestUpdate``, ``updateComplete`` and no-op lifecycle callbacks. It also
exports ``ReactiveElement``, ``unsafeCSS``, ``nothing`` and ``noChange``.
Directives (``styleMap``, ``classMap``) are not provided.

The fake ``hass``
-----------------
``callWS`` records every message. A ``call_service`` to
``calendar.get_events`` is answered per entity (``target.entity_id``, a
string or a list) with the fixture events overlapping the requested window
(an event overlaps when it ends after the window start and starts before
the window end; a date-only bound is local midnight), shaped as Home
Assistant answers: ``{"context": ..., "response": {<entity>: {"events":
[...]}}}``. A failing calendar rejects with ``{code, message}``, as Home
Assistant's websocket does. Pending calls are answered one at a time in the
scenario's ``answer_order`` (calls for other entities after them, in call
order), with a macrotask between answers. A calendar with an
``answer_json`` is answered with that JSON as its ``response`` entry, in
place of its events. A zero-duration event (start equal to end) is in the
window when its instant lies in it, the window start included. A
calendar's ``later`` answers change what it answers over time or by
request count; each request's answer is fixed when the request is made,
and a hanging or held answer stays pending (see ``Answer``). ``states``
holds the scenario's states. Any other message rejects with
``unknown_command``.

The fake connection
-------------------
``hass.connection`` is one fake connection object with
``subscribeMessage(callback, message, options)``, a ``socket`` and
(unless ``Weather.events`` is false) ``addEventListener`` and
``removeEventListener``, as home-assistant-js-websocket 9.4.0 has them:
``subscribeMessage`` returns a promise of an unsubscribe function, or
rejects with ``{code, message}``. A ``weather/subscribe_forecast``
subscribe for the scenario's ``Weather`` entity (or one of its ``also``
entities; ``forecast_type: hourly``), made while ``hass`` holds a state
for that entity, resolves as its ``Subscribe`` answers say (at once by
default; ``fails``, ``lost``, ``hangs``, ``held_until``); any other
rejects (``unknown_command``, ``invalid_entity_id``,
``forecast_not_supported``). Once open it is sent ``{type: "hourly",
forecast}`` with the entity's current forecast, then each later forecast
at the first frame at or after its ``since``, while it is open on the
current connection (at most ``Subscribe.messages`` messages). Calling its
unsubscribe closes it (a second call is counted, not an error; with
``close_fails`` it closes but rejects).

A frame step ``reconnect`` replaces ``hass.connection`` with a new object
(the next ``hass`` step hands it to the card); the old object's
subscriptions are sent nothing more, except a ``Stray``, which reaches
every closed subscription and every one on a replaced connection.

The steps ``drop`` and ``restore`` reconnect the same object, as the Home
Assistant frontend does: ``drop`` closes its socket (``socket`` becomes
undefined, ``hass.connected`` false) and Home Assistant drops every
subscription on it (state ``dropped``); ``restore`` opens a new socket
(``hass.connected`` true), re-subscribes each dropped subscription made without
``resubscribe: false`` (a ``resubscribed`` subscription, with the same
callback, which the old unsubscribe now closes) and fires ``ready``. Command
ids count per socket, from 3 on the first and from 2 on each later one, as the
library numbers them, and an unsubscribe keeps its subscription's id: called
after its socket closed, it sends ``unsubscribe_events`` for that id on the new
socket, which is counted (``Rendered.unsubscribe_stale``) and cancels whichever
subscription holds that id there. Each frame records every subscription's state
after it (``Frame.subscriptions``, ``Frame.held()``).

Later frames
------------
The ``hass`` setter runs only in the setup steps unless a ``FrameStep``
re-runs it: Home Assistant sets a new ``hass`` on every state change, so a
card left open sees it many times a minute, but the harness does not. A
scenario that judges what an open card does over time adds a
``FrameStep`` per frame (``("hass",)``, optionally with new states), so a
card may refresh from ``set hass`` or from its own timers alike. Frame
steps may also disconnect and reconnect the card.

The harness lays nothing out, so a card draws its dial at the 380 px it
assumes until it is measured. In a scenario with a ``width`` the card's
``ResizeObserver`` reports that width after the first render, and the frame is
what the card renders next.

What is modelled after rendering
--------------------------------
* The template is serialised to HTML (text values escaped, attribute values
  quoted; ``.prop``/``@event`` bindings dropped and ``?attr`` kept only when
  truthy) and parsed into an element tree under a ``:host`` root.
* The cascade: the card's ``styles`` text (``@``-rule blocks are skipped),
  then inline styles; ``!important``; specificity; ``var()`` with fallbacks;
  custom properties inherit; ``calc()`` on numbers, angles and percentages;
  ``background`` expands to ``background-color`` and ``background-image``.
  Selectors: type, class, id, attribute, ``:host``, ``:not``/``:is``/
  ``:where``, structural ``:*-child``/``:*-of-type``, ``::before``/
  ``::after``, and the four combinators. Other pseudo-classes (``:hover``)
  never match.
* A wedge's *fill* is the first non-transparent colour stop of its top
  background-image layer, else its background-color; for an element that
  paints neither (an SVG shape, a border-drawn mark), its ``fill``
  property or attribute, else its border colour, else the same read of its
  ``::before`` and then its ``::after``. Its *opacity* is the
  product of ``opacity`` over the element and its ancestors, and its
  ``filter`` functions (brightness, contrast, grayscale, saturate, sepia,
  invert, hue-rotate, opacity; blur and drop-shadow leave the fill alone)
  apply innermost first. The *dial background* is the nearest ancestor's
  non-transparent background-color (the dial's ``var(--dark)``).
* Colours: hex, ``rgb()``/``rgba()``, ``hsl()``/``hsla()`` and a small
  named-colour table. Anything else fails loudly, naming the value.
* Rings: an event wedge (``.event`` without ``.transit``) names its ring
  in ``data-ring`` (``0`` is the outermost). An overflow stretch's "+N"
  mark is an ``.overflow-mark`` element, not an ``.event``, with its own
  ``data-ring``. A wedge's or mark's tooltip is its ``title`` attribute,
  else the text of a ``<title>`` child (SVG); label text leaves out
  ``<title>`` children and the ``.continues`` marker.
* Sun markers: a sunrise or sunset marker is a ``.sun-marker`` element
  (not an ``.event``) naming its kind in ``data-kind`` (``rise`` or
  ``set``); ``Frame.sun_markers`` lists the visible ones.
* Not modelled: layout, ``mix-blend-mode``, ``@media``/``@supports``
  rules, animations' keyframes (an ``animation`` declaration is still seen).
  Ring geometry, label fit and cover are checked by the browser fixture render
  (``tests/sectograph_fixture_render.mjs``).
"""

from __future__ import annotations

import colorsys
import json
import math
import re
import subprocess
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from tests import node_runtime
from tests.repo import REPO_ROOT

CARD_PATH = REPO_ROOT / "sectograph-card.js"
CARD_TAG = "sectograph-card"
TIME_ZONE = "Europe/Berlin"


class HarnessError(AssertionError):
    """The harness could not measure what a test asked for."""


# ---------------------------------------------------------------------------
# Scenario description (Python side)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Event:
    """One calendar event as ``calendar.get_events`` returns it. ``start``
    and ``end`` are ISO datetimes with an offset, or ISO dates for an
    all-day event."""

    summary: str
    start: str
    end: str


@dataclass(frozen=True)
class Answer:
    """How a calendar answers the requests made from some point on: at or after
    the instant ``since`` and (or) from its ``since_call``-th request on (1 is
    its first request). ``events``, ``fails`` and ``answer_json`` mean what
    they mean on ``Calendar``. A request answered under ``hangs`` is never
    answered (it stays in flight); one under ``held_until`` is answered at the
    first frame at or after that instant."""

    since: str | None = None
    since_call: int | None = None
    events: tuple[Event, ...] = ()
    fails: bool = False
    answer_json: str | None = None
    hangs: bool = False
    held_until: str | None = None


@dataclass(frozen=True)
class Calendar:
    """A calendar entity. ``fails`` makes its request reject;
    ``answer_json``, when set, is the JSON answered for it in place of its
    events (a malformed answer, say). ``later`` changes the answer over
    time: each request takes the last ``Answer`` whose ``since`` and
    ``since_call`` both hold when it is made, else the calendar's own
    fields."""

    entity_id: str
    events: tuple[Event, ...] = ()
    fails: bool = False
    answer_json: str | None = None
    later: tuple[Answer, ...] = ()


@dataclass(frozen=True)
class State:
    entity_id: str
    state: str
    attributes_json: str = "{}"
    # Home Assistant's ``last_updated`` (an ISO 8601 instant), when set.
    last_updated: str | None = None


def transit_state(entity_id: str, leave: str, start: str) -> State:
    """A leave-time sensor: its state is the leave time and its
    ``event_start_time`` attribute the destination event's start."""
    return State(entity_id, leave, json.dumps({"event_start_time": start}))


@dataclass(frozen=True)
class Forecast:
    """The weather entity's hourly forecast from the instant ``since`` on
    (``None``: from setup). ``forecast_json`` is the JSON of the message's
    ``forecast`` (a list of forecast entries as Home Assistant sends them,
    or ``null``). Each one whose ``since`` is set is pushed, at the first
    frame at or after that instant, to every open subscription on the
    current connection."""

    since: str | None
    forecast_json: str


@dataclass(frozen=True)
class Subscribe:
    """How the forecast subscriptions made from some point on resolve: at or
    after the instant ``since`` and (or) from the ``since_call``-th subscribe
    on (1 is the first). ``fails`` rejects it (as Home Assistant rejects a
    failed subscribe, ``{code, message}``, with ``code``); ``lost`` rejects it
    with the library's bare ``ERR_CONNECTION_LOST`` (3), as for a dropped
    connection; ``hangs`` never resolves it; ``held_until`` resolves it at the
    first frame at or after that instant. ``messages`` caps the messages it is
    sent (0: none, 1: the first only). ``close_fails``: its unsubscribe closes
    it but rejects, as Home Assistant answers a close of one it no longer
    holds."""

    since: str | None = None
    since_call: int | None = None
    fails: bool = False
    code: str = "home_assistant_error"
    lost: bool = False
    hangs: bool = False
    held_until: str | None = None
    messages: int | None = None
    close_fails: bool = False


@dataclass(frozen=True)
class Stray:
    """A late message (``forecast_json`` as on ``Forecast``) delivered, at
    the first frame at or after ``at``, to the callback of every closed
    subscription and of every subscription on a replaced connection: a
    message from a closed or replaced subscription."""

    at: str
    forecast_json: str


@dataclass(frozen=True)
class Weather:
    """The fake ``hass.connection``'s ``weather/subscribe_forecast`` for one
    weather entity (and the ``also`` entities, which share its forecasts): its
    forecasts over time, how subscribes resolve (``subscribe``: the last
    ``Subscribe`` whose ``since`` and ``since_call`` both hold, else they
    resolve at once) and any stray messages. A subscribe for another entity, or
    made while ``hass`` holds no state for the entity, rejects with
    ``invalid_entity_id``, as Home Assistant does for an entity it does not
    know. ``events``: the connection offers ``addEventListener`` (its ``ready``
    event)."""

    entity_id: str
    forecasts: tuple[Forecast, ...] = ()
    subscribe: tuple[Subscribe, ...] = ()
    strays: tuple[Stray, ...] = ()
    also: tuple[str, ...] = ()
    events: bool = True

    def payload(self) -> dict[str, Any]:
        return {
            "entity": self.entity_id,
            "also": list(self.also),
            "events": self.events,
            "forecasts": [
                {"since": f.since, "forecast": json.loads(f.forecast_json)}
                for f in self.forecasts
            ],
            "subscribe": [
                {
                    "since": s.since,
                    "since_call": s.since_call,
                    "fails": s.fails,
                    "code": s.code,
                    "lost": s.lost,
                    "hangs": s.hangs,
                    "held_until": s.held_until,
                    "messages": s.messages,
                    "close_fails": s.close_fails,
                }
                for s in self.subscribe
            ],
            "strays": [
                {"at": s.at, "forecast": json.loads(s.forecast_json)}
                for s in self.strays
            ],
        }


SETUP_STEPS = frozenset(
    [
        "setConfig",
        "hass",
        "connectedCallback",
        "disconnectedCallback",
        "reconnect",
        "drop",
        "restore",
    ]
)
DEFAULT_SETUP = ("setConfig", "hass", "connectedCallback")


@dataclass(frozen=True)
class FrameStep:
    """Lifecycle steps (``SETUP_STEPS``) run at the frame instant ``at``, after
    the clock moves there and before its timers fire. ``states``, when given,
    are the ``hass`` states from this frame on (each later ``hass`` step sets
    them). ``config_json``, when given, is the extra card config from this
    frame on (each later ``setConfig`` step sets it, as
    ``Scenario.config_json`` does). Home Assistant sets a new ``hass`` on every
    state change, so a card left open sees ``hass`` set many times a minute; a
    frame step ``("hass",)`` models that."""

    at: str
    steps: tuple[str, ...] = ("hass",)
    states: tuple[State, ...] | None = None
    config_json: str | None = None


@dataclass(frozen=True)
class Scenario:
    """One card: its calendars, the instants to render (the first is when
    the card is set up), the order the calendars answer in (entity ids;
    default: ``entities`` order), extra states, extra card config, the
    lifecycle steps run before the calendars answer (``SETUP_STEPS``), and
    any steps run at later frames (``FrameStep``)."""

    calendars: tuple[Calendar, ...]
    frames: tuple[str, ...]
    answer_order: tuple[str, ...] | None = None
    states: tuple[State, ...] = ()
    config_json: str = "{}"
    setup: tuple[str, ...] = DEFAULT_SETUP
    frame_steps: tuple[FrameStep, ...] = ()
    # The fake forecast subscription (``hass.connection``); without it the
    # connection rejects every subscribe with ``unknown_command``.
    weather: Weather | None = None
    # The width in px the dial is measured at (``None``: never measured).
    width: int | None = None

    def __post_init__(self) -> None:
        steps = [*self.setup, *(s for f in self.frame_steps for s in f.steps)]
        unknown = [s for s in steps if s not in SETUP_STEPS]
        if unknown:
            raise HarnessError(f"unknown setup steps {unknown}")
        stray = [f.at for f in self.frame_steps if f.at not in self.frames]
        if stray:
            raise HarnessError(f"frame steps at no frame: {stray}")
        if len({f.at for f in self.frame_steps}) != len(self.frame_steps):
            raise HarnessError("two frame steps at one frame")

    def config(self, config_json: str | None = None) -> dict[str, Any]:
        config: dict[str, Any] = {
            "type": f"custom:{CARD_TAG}",
            "entities": [c.entity_id for c in self.calendars],
        }
        config.update(
            json.loads(self.config_json if config_json is None else config_json)
        )
        return config

    def payload(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "config": self.config(),
            "calendars": {
                c.entity_id: {
                    **_answer_payload(c.events, c.fails, c.answer_json),
                    **(
                        {"later": [_later_payload(a) for a in c.later]}
                        if c.later
                        else {}
                    ),
                }
                for c in self.calendars
            },
            "order": list(
                self.answer_order
                if self.answer_order is not None
                else [c.entity_id for c in self.calendars]
            ),
            "states": _states_payload(self.states),
            "frames": list(self.frames),
            "setup": list(self.setup),
            "weather": None if self.weather is None else self.weather.payload(),
        }
        if self.width is not None:
            out["width"] = self.width
        if self.frame_steps:
            out["frame_steps"] = {
                f.at: {
                    "steps": list(f.steps),
                    "states": (
                        None if f.states is None else _states_payload(f.states)
                    ),
                    "config": (
                        None
                        if f.config_json is None
                        else self.config(f.config_json)
                    ),
                }
                for f in self.frame_steps
            }
        return out


def _answer_payload(
    events: Sequence[Event], fails: bool, answer_json: str | None
) -> dict[str, Any]:
    return {
        "fails": fails,
        "events": [
            {"summary": e.summary, "start": e.start, "end": e.end}
            for e in events
        ],
        **({} if answer_json is None else {"answer": json.loads(answer_json)}),
    }


def _later_payload(answer: Answer) -> dict[str, Any]:
    return {
        **_answer_payload(answer.events, answer.fails, answer.answer_json),
        "since": answer.since,
        "since_call": answer.since_call,
        "hangs": answer.hangs,
        "held_until": answer.held_until,
    }


def _states_payload(states: Sequence[State]) -> dict[str, Any]:
    return {
        s.entity_id: {
            "entity_id": s.entity_id,
            "state": s.state,
            "attributes": json.loads(s.attributes_json),
            **(
                {}
                if s.last_updated is None
                else {"last_updated": s.last_updated}
            ),
        }
        for s in states
    }


# ---------------------------------------------------------------------------
# The node runtime
# ---------------------------------------------------------------------------

_RUNTIME_JS = r"""
'use strict';
const fs = require('node:fs');
const { registerHooks } = require('node:module');
const RealDate = Date;
const realSetImmediate = setImmediate;
const stdout = process.stdout;
const input = JSON.parse(fs.readFileSync(0, 'utf8'));

// ---- console capture (the card's console output must not reach stdout)
let consoleLog = [];
for (const level of ['log', 'info', 'warn', 'error', 'debug']) {
  console[level] = (...args) => {
    consoleLog.push({ level, text: args.map((a) => {
      try { return typeof a === 'string' ? a : JSON.stringify(a); }
      catch (e) { return String(a); }
    }).join(' ') });
  };
}
let pendingErrors = [];
process.on('unhandledRejection', (e) => {
  pendingErrors.push('unhandled rejection: ' + describe(e));
});
function describe(e) {
  if (e && e.stack) return String(e.stack);
  try { return JSON.stringify(e); } catch (x) { return String(e); }
}

// ---- frozen clock
let frozen = 0;
class FakeDate extends RealDate {
  constructor(...args) {
    if (args.length === 0) super(frozen); else super(...args);
  }
  static now() { return frozen; }
}
FakeDate.UTC = RealDate.UTC;
FakeDate.parse = RealDate.parse;
globalThis.Date = FakeDate;

// ---- timers driven by the frozen clock
let timers = [];
let nextTimer = 1;
function addTimer(fn, ms, args, repeat) {
  const id = nextTimer++;
  const period = Math.max(1, Number(ms) || 0);
  timers.push({ id, fn, args, period, due: frozen + period, repeat });
  return id;
}
function clearTimer(id) { timers = timers.filter((t) => t.id !== id); }
globalThis.setInterval = (fn, ms, ...args) => addTimer(fn, ms, args, true);
globalThis.setTimeout = (fn, ms, ...args) => addTimer(fn, ms, args, false);
globalThis.clearInterval = clearTimer;
globalThis.clearTimeout = clearTimer;
let frameCallbacks = [];
globalThis.requestAnimationFrame = (fn) => { frameCallbacks.push(fn); return frameCallbacks.length; };
globalThis.cancelAnimationFrame = () => {};
function fireDue() {
  for (const t of [...timers]) {
    if (!timers.includes(t) || t.due > frozen) continue;
    if (t.repeat) t.due = frozen + t.period; else clearTimer(t.id);
    if (typeof t.fn === 'function') t.fn(...t.args);
  }
}
async function flush() {
  for (let i = 0; i < 6; i++) {
    await new Promise((r) => realSetImmediate(r));
    const callbacks = frameCallbacks; frameCallbacks = [];
    for (const fn of callbacks) fn(frozen);
  }
}

// ---- browser globals the card touches
const registry = new Map();
globalThis.window = globalThis;
globalThis.customElements = {
  define(name, cls) { registry.set(name, cls); },
  get(name) { return registry.get(name); },
  whenDefined() { return Promise.resolve(); },
};
globalThis.HTMLElement = class HTMLElement {};
globalThis.customCards = globalThis.customCards || [];

// ---- the Lit stub
const nothing = Symbol.for('sectograph-stub-nothing');
const noChange = Symbol.for('sectograph-stub-noChange');
class CSSResult {
  constructor(text) { this.cssText = text; }
  toString() { return this.cssText; }
}
function cssPart(v) {
  if (v instanceof CSSResult) return v.cssText;
  if (typeof v === 'number') return String(v);
  throw new Error('css: only css results and numbers may be interpolated');
}
const css = (strings, ...values) => new CSSResult(
  strings.reduce((acc, s, i) => acc + s + (i < values.length ? cssPart(values[i]) : ''), ''));
const unsafeCSS = (v) => new CSSResult(String(v));
const html = (strings, ...values) => ({ _$litType$: 1, strings: Array.from(strings), values });
const svg = (strings, ...values) => ({ _$litType$: 2, strings: Array.from(strings), values });
class LitElement {
  constructor() {
    this.__values = new Map();
    this.__changed = new Map();
    const props = this.constructor.properties || {};
    for (const key of Object.keys(props)) {
      if (hasAccessor(Object.getPrototypeOf(this), key)) continue;
      Object.defineProperty(this, key, {
        configurable: true,
        enumerable: true,
        get() { return this.__values.get(key); },
        set(v) {
          const old = this.__values.get(key);
          this.__values.set(key, v);
          this.__changed.set(key, old);
        },
      });
    }
  }
  requestUpdate(name, old) { if (name !== undefined) this.__changed.set(name, old); }
  get updateComplete() { return Promise.resolve(true); }
  get renderRoot() { return null; }
  get shadowRoot() { return null; }
  connectedCallback() {}
  disconnectedCallback() {}
  attributeChangedCallback() {}
}
function hasAccessor(proto, key) {
  while (proto && proto !== LitElement.prototype) {
    if (Object.getOwnPropertyDescriptor(proto, key)) return true;
    proto = Object.getPrototypeOf(proto);
  }
  return false;
}
globalThis.__sectographLit = {
  LitElement, ReactiveElement: LitElement, html, svg, css, unsafeCSS, nothing, noChange,
};
const STUB_URL = 'sectograph-lit-stub:lit-core';
const STUB_SOURCE = 'const l = globalThis.__sectographLit;\n' +
  'export const LitElement = l.LitElement, ReactiveElement = l.ReactiveElement, ' +
  'html = l.html, svg = l.svg, css = l.css, unsafeCSS = l.unsafeCSS, ' +
  'nothing = l.nothing, noChange = l.noChange;\n';
const CARD_URL = input.card_url;
const CARD_DIR = input.card_dir_url;
function bare(spec) { return String(spec).replace(/[?#].*$/, ''); }
function isLit(spec) {
  const b = bare(spec);
  return b === 'lit' || /(^|\/)lit-core(-[\d.]+)?\.min\.js$/.test(b);
}
registerHooks({
  resolve(spec, ctx, next) {
    if (isLit(spec)) return { url: STUB_URL, format: 'module', shortCircuit: true };
    if (spec === CARD_URL) return next(spec, ctx);
    const parent = ctx.parentURL || '';
    if ((spec.startsWith('./') || spec.startsWith('../')) && parent.startsWith(CARD_DIR)) {
      const r = next(spec, ctx);
      if (r.url.startsWith(CARD_DIR)) return r;
    }
    throw new Error('sectograph harness refused import ' + JSON.stringify(spec));
  },
  load(url, ctx, next) {
    if (url === STUB_URL) return { format: 'module', source: STUB_SOURCE, shortCircuit: true };
    if (isLit(url)) throw new Error('sectograph harness refused Lit load ' + JSON.stringify(url));
    if (url.startsWith(CARD_DIR)) return next(url, ctx);
    throw new Error('sectograph harness refused load ' + JSON.stringify(url));
  },
});

// ---- template serialisation
function escText(s) { return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
function escAttr(s) { return escText(s).replace(/"/g, '&quot;').replace(/'/g, '&#39;'); }
function isTemplate(v) { return v !== null && typeof v === 'object' && '_$litType$' in v; }
function attrString(v) {
  if (v === null || v === undefined || v === nothing || v === noChange) return '';
  if (typeof v === 'function' || typeof v === 'symbol') return '';
  if (Array.isArray(v)) return v.map(attrString).join(' ');
  return String(v);
}
function serValue(v) {
  if (v === null || v === undefined || v === false || v === nothing || v === noChange) return '';
  if (isTemplate(v)) return serTemplate(v);
  if (typeof v === 'function' || typeof v === 'symbol') return '';
  if (typeof v === 'object' && typeof v[Symbol.iterator] === 'function' && typeof v !== 'string') {
    return Array.from(v).map(serValue).join('');
  }
  return escText(String(v));
}
function serTemplate(t) {
  let out = '';
  let state = 'text';
  for (let i = 0; i < t.strings.length; i++) {
    const s = t.strings[i];
    for (let j = 0; j < s.length; j++) {
      const c = s[j];
      out += c;
      if (state === 'text') {
        if (c === '<' && /[a-zA-Z\/!]/.test(s[j + 1] || '')) state = 'tag';
      } else if (state === 'tag') {
        if (c === '"') state = 'dq';
        else if (c === "'") state = 'sq';
        else if (c === '>') state = 'text';
      } else if (state === 'dq') {
        if (c === '"') state = 'tag';
      } else if (c === "'") {
        state = 'tag';
      }
    }
    if (i < t.values.length) {
      const v = t.values[i];
      if (state === 'text') out += serValue(v);
      else if (state === 'tag') out += '"' + escAttr(attrString(v)) + '"';
      else out += escAttr(attrString(v));
    }
  }
  return out;
}
function stylesText(cls) {
  const flat = [];
  const walk = (s) => {
    if (!s) return;
    if (Array.isArray(s)) s.forEach(walk);
    else flat.push(s instanceof CSSResult ? s.cssText : String(s.cssText ?? s));
  };
  walk(cls.styles);
  return flat.join('\n');
}

// ---- the fake hass
function parseBound(text) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(text));
  if (m) return new RealDate(Number(m[1]), Number(m[2]) - 1, Number(m[3])).getTime();
  return new RealDate(String(text)).getTime();
}
function targetsOf(msg) {
  const target = (msg && msg.target && msg.target.entity_id) || (msg && msg.service_data && msg.service_data.entity_id);
  return [].concat(target || []);
}
// The answer a calendar gives a request made at instant `at` as its
// `index`-th request (1-based): the last `later` entry whose `since` and
// `since_call` both hold, else the calendar itself.
function answerFor(cal, at, index) {
  let chosen = cal;
  for (const a of cal.later || []) {
    if (a.since !== null && at < new RealDate(a.since).getTime()) continue;
    if (a.since_call !== null && index < a.since_call) continue;
    chosen = a;
  }
  return chosen;
}
// Whether a pending call may be answered now: not while its answer hangs
// or is held until a later instant.
function answerable(call, sc) {
  for (const entity of targetsOf(call.msg)) {
    const cal = sc.calendars[entity];
    const chosen = cal && call.answers[entity];
    if (!chosen) continue;
    if (chosen.hangs) return false;
    if (chosen.held_until && frozen < new RealDate(chosen.held_until).getTime()) return false;
  }
  return true;
}
function answer(call, sc) {
  const msg = call.msg;
  if (!(msg && msg.type === 'call_service' && msg.domain === 'calendar' && msg.service === 'get_events')) {
    call.reject({ code: 'unknown_command', message: 'Unknown command.' });
    return;
  }
  const entities = targetsOf(msg);
  const data = msg.service_data || {};
  const winStart = parseBound(data.start_date_time);
  let winEnd = parseBound(data.end_date_time);
  if (data.duration && isNaN(winEnd)) {
    const d = data.duration;
    winEnd = winStart + (((d.days || 0) * 24 + (d.hours || 0)) * 60 + (d.minutes || 0)) * 60000;
  }
  const response = {};
  for (const entity of entities) {
    const known = sc.calendars[entity];
    if (!known) { call.reject({ code: 'not_found', message: 'Entity ' + entity + ' not found' }); return; }
    const cal = call.answers[entity] || known;
    if (cal.fails) { call.reject({ code: 'home_assistant_error', message: 'Calendar ' + entity + ' failed' }); return; }
    if ('answer' in cal) { response[entity] = cal.answer; continue; }
    const events = cal.events.filter((e) => {
      const s = parseBound(e.start);
      const en = parseBound(e.end);
      if (en === s) return s >= winStart && s < winEnd;
      return en > winStart && s < winEnd;
    }).map((e) => ({ start: e.start, end: e.end, summary: e.summary, description: null, location: null }));
    response[entity] = { events };
  }
  call.resolve({ context: { id: 'fixture', parent_id: null, user_id: null }, response });
}
async function answerPending(pending, sc) {
  const rank = (call) => {
    const target = (call.msg && call.msg.target && call.msg.target.entity_id) || '';
    const first = [].concat(target)[0];
    const idx = sc.order.indexOf(first);
    return idx === -1 ? sc.order.length : idx;
  };
  for (;;) {
    const ready = pending.filter((c) => answerable(c, sc));
    if (!ready.length) break;
    const ordered = ready.map((c, i) => [rank(c), i, c]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const call = ordered[0][2];
    pending.splice(pending.indexOf(call), 1);
    answer(call, sc);
    await flush();
  }
}

// ---- the fake forecast subscription (hass.connection.subscribeMessage)
// One per scenario, modelled on home-assistant-js-websocket 9.4.0. Each
// subscription is recorded with the connection and socket it was made on
// and its command id there; it resolves (to an unsubscribe function) or
// rejects in settleSubs, respecting `hangs` and `held_until`; once open it
// is sent the entity's current forecast, then each later forecast as its
// `since` passes, while it is open on the current connection. drop and
// restore reconnect the current connection object: ids restart on the new
// socket, Home Assistant dropped every subscription of the old one, and
// the library re-subscribes those made without `resubscribe: false`.
function makeWeather(sc, hassRef) {
  const w = sc.weather;
  const subs = [];
  const connections = new Map();
  const log = {
    subscribe_calls: [], unsubscribe_calls: 0, unsubscribe_after_close: 0,
    unsubscribe_stale: 0,
  };
  let connId = 0;
  let socketId = 0;
  let current = null;
  const delivered = new Set();
  const strayed = new Set();
  const entities = w ? [w.entity, ...(w.also || [])] : [];
  const PLAIN = {
    fails: false, code: 'home_assistant_error', lost: false, hangs: false,
    held_until: null, messages: null, close_fails: false,
  };
  const NOT_FOUND = { code: 'not_found', message: 'Subscription not found.' };
  const forecastAt = (at) => {
    if (!w) return null;
    let chosen = null;
    for (const f of w.forecasts) {
      if (f.since === null || new RealDate(f.since).getTime() <= at) chosen = f;
    }
    return chosen ? chosen.forecast : null;
  };
  const answerFor = (at, index) => {
    let chosen = PLAIN;
    for (const s of (w && w.subscribe) || []) {
      if (s.since !== null && at < new RealDate(s.since).getTime()) continue;
      if (s.since_call !== null && index < s.since_call) continue;
      chosen = s;
    }
    return chosen;
  };
  const send = (sub, forecast) => {
    if (sub.answer.messages !== null && sub.messages >= sub.answer.messages) return;
    sub.messages += 1;
    try { sub.cb({ type: 'hourly', forecast: JSON.parse(JSON.stringify(forecast)) }); }
    catch (e) { pendingErrors.push('forecast callback threw: ' + describe(e)); }
  };
  // A socket: its command ids and the subscriptions Home Assistant holds
  // on it, by id.
  function makeSocket(first) {
    socketId += 1;
    return { id: socketId, next: first, live: new Map() };
  }
  function close(sub) {
    sub.state = 'closed';
    sub.closed_at = frozen;
    if (sub.sock) sub.sock.live.delete(sub.cmd);
  }
  // The unsubscribe the library hands out: it keeps its subscription's
  // command id (following a re-subscription to the newest one) and sends
  // unsubscribe_events for it on whatever socket is current.
  function unsubscribe(entry, owner) {
    log.unsubscribe_calls += 1;
    let target = owner;
    while (target.forward) target = target.forward;
    const sock = entry.conn.socket;
    if (!sock) return Promise.resolve();
    sock.next += 1;
    if (target.sock !== sock) {
      log.unsubscribe_stale += 1;
      const victim = sock.live.get(target.cmd);
      if (!victim) return Promise.reject(NOT_FOUND);
      close(victim);
      return Promise.resolve();
    }
    if (target.state === 'open') close(target);
    else log.unsubscribe_after_close += 1;
    return target.answer.close_fails ? Promise.reject(NOT_FOUND) : Promise.resolve();
  }
  function open(entry, cb, msg, resubscribe, answer, previous) {
    const sock = entry.conn.socket;
    const sub = {
      id: subs.length + 1, connection: entry.id, sock: sock || null,
      cmd: sock ? sock.next++ : null, cb, msg: msg || {}, state: 'pending',
      resubscribe, previous, forward: null, was_pending: false,
      opened_at: null, closed_at: null, answer, made_at: frozen,
      resolve: null, reject: null, messages: 0,
    };
    subs.push(sub);
    const promise = new Promise((resolve, reject) => { sub.resolve = resolve; sub.reject = reject; });
    if (previous) {
      promise.then(() => {
        previous.forward = sub;
        if (previous.was_pending) previous.resolve(() => unsubscribe(entry, previous));
      }, () => {});
      sub.resolve_with = () => sub.resolve();
    } else {
      sub.resolve_with = () => sub.resolve(() => unsubscribe(entry, sub));
    }
    return promise;
  }
  function makeConnection() {
    connId += 1;
    const id = connId;
    const listeners = [];
    const entry = { id, conn: null, listeners, dropped: [] };
    const conn = {
      socket: makeSocket(3),
      subscribeMessage(cb, msg, options) {
        log.subscribe_calls.push({ connection: id, at: frozen, msg: JSON.parse(JSON.stringify(msg === undefined ? null : msg)) });
        const index = log.subscribe_calls.length;
        const resubscribe = !options || options.resubscribe !== false;
        return open(entry, cb, msg, resubscribe, answerFor(frozen, index), null);
      },
    };
    if (!w || w.events !== false) {
      conn.addEventListener = (type, fn) => { listeners.push({ type, fn }); };
      conn.removeEventListener = (type, fn) => {
        const k = listeners.findIndex((l) => l.type === type && l.fn === fn);
        if (k >= 0) listeners.splice(k, 1);
      };
    }
    entry.conn = conn;
    connections.set(id, entry);
    return entry;
  }
  function reconnect() {
    current = makeConnection();
    hassRef.connection = current.conn;
  }
  function drop() {
    const sock = current.conn.socket;
    if (!sock) return;
    current.conn.socket = undefined;
    hassRef.connected = false;
    for (const sub of subs) {
      if (sub.sock !== sock || (sub.state !== 'open' && sub.state !== 'pending')) continue;
      sub.was_pending = sub.state === 'pending';
      sub.state = 'dropped';
      sub.closed_at = frozen;
      if (sub.resubscribe) current.dropped.push(sub);
    }
    sock.live.clear();
  }
  function restore() {
    if (current.conn.socket) return;
    current.conn.socket = makeSocket(2);
    hassRef.connected = true;
    const dropped = current.dropped;
    current.dropped = [];
    for (const prev of dropped) open(current, prev.cb, prev.msg, true, PLAIN, prev);
    for (const l of [...current.listeners]) if (l.type === 'ready') l.fn();
  }
  function rejection(sub) {
    const msg = sub.msg;
    if (!msg || msg.type !== 'weather/subscribe_forecast') {
      return { code: 'unknown_command', message: 'Unknown command.' };
    }
    if (!entities.includes(msg.entity_id) || !hassRef.states[msg.entity_id]) {
      return { code: 'invalid_entity_id', message: 'Weather entity not found: ' + msg.entity_id };
    }
    if (msg.forecast_type !== 'hourly') {
      return { code: 'forecast_not_supported', message: 'Only the hourly forecast is faked' };
    }
    if (sub.answer.lost) return 3;
    if (sub.answer.fails) return { code: sub.answer.code, message: 'Subscribing failed' };
    return null;
  }
  async function settle() {
    for (const sub of subs) {
      if (sub.state !== 'pending' || sub.answer.hangs) continue;
      // A subscribe on a socket that has closed is never answered.
      if (!sub.sock || sub.sock !== connections.get(sub.connection).conn.socket) continue;
      if (sub.answer.held_until && frozen < new RealDate(sub.answer.held_until).getTime()) continue;
      const error = rejection(sub);
      if (error !== null) {
        sub.state = 'failed';
        sub.reject(error);
        await flush();
        continue;
      }
      sub.state = 'open';
      sub.opened_at = frozen;
      sub.sock.live.set(sub.cmd, sub);
      sub.resolve_with();
      await flush();
      if (sub.state === 'open') {
        send(sub, forecastAt(frozen));
        await flush();
      }
    }
  }
  async function deliver() {
    if (!w) return;
    w.forecasts.forEach((f, k) => {
      if (f.since === null || delivered.has(k)) return;
      if (new RealDate(f.since).getTime() > frozen) return;
      delivered.add(k);
      for (const sub of subs) {
        if (sub.state !== 'open' || sub.connection !== current.id) continue;
        if (sub.opened_at > new RealDate(f.since).getTime()) continue;
        send(sub, f.forecast);
      }
    });
    await flush();
    w.strays.forEach((s, k) => {
      if (strayed.has(k) || new RealDate(s.at).getTime() > frozen) return;
      strayed.add(k);
      for (const sub of subs) {
        const replaced = sub.connection !== current.id;
        if (sub.state === 'closed' || (sub.state === 'open' && replaced)) send(sub, s.forecast);
      }
    });
    await flush();
  }
  // What is held at this instant: each subscription not closed, dropped
  // or failed.
  function snapshot() {
    return subs.map((s) => ({
      id: s.id,
      connection: s.connection,
      current: s.connection === current.id,
      socket: s.sock ? s.sock.id : null,
      resubscribed: Boolean(s.previous),
      msg: JSON.parse(JSON.stringify(s.msg)),
      state: s.state,
      opened_at: s.opened_at === null ? null : new RealDate(s.opened_at).toISOString(),
      closed_at: s.closed_at === null ? null : new RealDate(s.closed_at).toISOString(),
      messages: s.messages,
    }));
  }
  return { reconnect, drop, restore, settle, deliver, snapshot, log };
}

// ---- one scenario
function performUpdate(el, st) {
  const changed = el.__changed || new Map();
  el.__changed = new Map();
  if (typeof el.shouldUpdate === 'function' && !el.shouldUpdate(changed)) return st.last;
  if (typeof el.willUpdate === 'function') el.willUpdate(changed);
  const tpl = el.render();
  if (!st.first) { st.first = true; if (typeof el.firstUpdated === 'function') el.firstUpdated(changed); }
  if (typeof el.updated === 'function') el.updated(changed);
  st.last = tpl;
  return tpl;
}
// Gives *el* a dial to observe; returns what reports it to be *width* px.
function measureDial(el, width) {
  let report = () => {};
  globalThis.ResizeObserver = class {
    constructor(callback) { this.callback = callback; }
    observe() { report = () => this.callback([{ contentRect: { width } }]); }
    disconnect() {}
  };
  Object.defineProperty(el, 'renderRoot', { value: { querySelector: () => el } });
  return () => report();
}
async function runScenario(Cls, sc) {
  consoleLog = [];
  pendingErrors = [];
  timers = [];
  frameCallbacks = [];
  const calls = [];
  const pending = [];
  const result = {
    setup_error: null, frames: [], console: consoleLog, calls,
    card_size: null, timers_after_disconnect: null,
    subscriptions: [], subscribe_calls: [], unsubscribe_calls: 0,
    unsubscribe_after_close: 0, unsubscribe_stale: 0,
    subscriptions_after_disconnect: null,
  };
  frozen = new RealDate(sc.frames[0]).getTime();
  const requests = {};
  const hass = {
    states: sc.states,
    language: 'en',
    locale: { language: 'en', number_format: 'language', time_format: '24' },
    config: { time_zone: 'Europe/Berlin' },
    themes: { darkMode: true },
    callWS(msg) {
      calls.push(JSON.parse(JSON.stringify(msg)));
      // Each calendar's answer is fixed when the request is made.
      const answers = {};
      for (const entity of targetsOf(msg)) {
        const cal = sc.calendars[entity];
        if (!cal) continue;
        requests[entity] = (requests[entity] || 0) + 1;
        answers[entity] = answerFor(cal, frozen, requests[entity]);
      }
      return new Promise((resolve, reject) => pending.push({ msg, resolve, reject, answers }));
    },
    callService() { return Promise.resolve({}); },
  };
  const weather = makeWeather(sc, hass);
  weather.reconnect();
  let el;
  let report = null;
  const st = { first: false, last: undefined };
  let config = sc.config;
  const runStep = (step) => {
    if (step === 'setConfig') el.setConfig(JSON.parse(JSON.stringify(config)));
    else if (step === 'hass') el.hass = { ...hass };
    else if (step === 'connectedCallback') el.connectedCallback();
    else if (step === 'disconnectedCallback') el.disconnectedCallback();
    else if (step === 'reconnect') weather.reconnect();
    else if (step === 'drop') weather.drop();
    else if (step === 'restore') weather.restore();
    else throw new Error('unknown setup step ' + JSON.stringify(step));
  };
  const frameSteps = sc.frame_steps || {};
  try {
    el = new Cls();
    if (sc.width !== undefined) report = measureDial(el, sc.width);
    for (const step of sc.setup) runStep(step);
    if (typeof el.getCardSize === 'function') result.card_size = el.getCardSize();
    await flush();
    await answerPending(pending, sc);
    await flush();
    await weather.settle();
    await weather.deliver();
  } catch (e) {
    result.setup_error = describe(e);
    return result;
  }
  for (const instant of sc.frames) {
    const frame = { now: instant, html: '', error: null, subscriptions: [] };
    try {
      frozen = new RealDate(instant).getTime();
      const act = Object.prototype.hasOwnProperty.call(frameSteps, instant) ? frameSteps[instant] : null;
      if (act) {
        if (act.states) hass.states = act.states;
        if (act.config) config = act.config;
        for (const step of act.steps) runStep(step);
      }
      fireDue();
      await flush();
      await answerPending(pending, sc);
      await weather.settle();
      await weather.deliver();
      if (report) {
        performUpdate(el, st);
        report();
      }
      frame.html = serValue(performUpdate(el, st));
      frame.subscriptions = weather.snapshot();
    } catch (e) {
      frame.error = describe(e);
    }
    if (pendingErrors.length) {
      frame.error = [frame.error, ...pendingErrors].filter(Boolean).join('\n');
      pendingErrors = [];
    }
    result.frames.push(frame);
  }
  try { el.disconnectedCallback(); } catch (e) { result.setup_error = 'disconnectedCallback: ' + describe(e); }
  result.timers_after_disconnect = timers.length;
  try {
    await flush();
    await weather.settle();
    await flush();
  } catch (e) { result.setup_error = 'after disconnect: ' + describe(e); }
  result.subscriptions = weather.snapshot();
  result.subscriptions_after_disconnect = result.subscriptions.filter(
    (s) => s.state === 'open' || s.state === 'pending').length;
  result.subscribe_calls = weather.log.subscribe_calls.map((c) => ({
    connection: c.connection, at: new RealDate(c.at).toISOString(), msg: c.msg }));
  result.unsubscribe_calls = weather.log.unsubscribe_calls;
  result.unsubscribe_after_close = weather.log.unsubscribe_after_close;
  result.unsubscribe_stale = weather.log.unsubscribe_stale;
  return result;
}

(async () => {
  const output = { import_error: null, defined: false, styles: '', scenarios: [] };
  let Cls;
  try {
    frozen = new RealDate(input.import_instant).getTime();
    await import(CARD_URL);
    Cls = registry.get(input.tag);
    output.defined = Boolean(Cls);
    if (Cls) output.styles = stylesText(Cls);
  } catch (e) {
    output.import_error = describe(e);
  }
  if (Cls) {
    for (const sc of input.scenarios) output.scenarios.push(await runScenario(Cls, sc));
  }
  // A pipe write is asynchronous: exit only once it has drained.
  stdout.write(JSON.stringify(output), () => process.exit(0));
})();
"""


def node_argv(node: str, card: Path) -> list[str]:
    """*node* running the runtime under its permission model, allowed to read
    the card file (resolved) and nothing else on disk."""
    return [
        node,
        "--permission",
        f"--allow-fs-read={card.resolve()}",
        "-e",
        _RUNTIME_JS,
    ]


def run_payload(
    card: Path,
    scenarios: Sequence[Scenario],
    *,
    import_instant: str = "2031-02-12T12:00:00+01:00",
    timeout: float = node_runtime.SPAWN_TIMEOUT_S,
) -> dict[str, Any]:
    """Run *scenarios* against the card module at *card*; the raw JSON."""
    resolved = card.resolve()
    payload = {
        "card_url": resolved.as_uri(),
        "card_dir_url": resolved.parent.as_uri() + "/",
        "tag": CARD_TAG,
        "import_instant": import_instant,
        "scenarios": [s.payload() for s in scenarios],
    }
    proc = subprocess.run(
        node_argv(node_runtime.node_binary(), resolved),
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        env={"TZ": TIME_ZONE},
        cwd="/",
    )
    if proc.returncode != 0:
        raise HarnessError(f"sectograph runtime failed: {proc.stderr}")
    result: dict[str, Any] = json.loads(proc.stdout)
    return result


@cache
def _run_cached(card: str, scenario: Scenario) -> str:
    return json.dumps(run_payload(Path(card), [scenario]))


def render(scenario: Scenario, card: Path = CARD_PATH) -> Rendered:
    """Run one *scenario* against *card* and parse every frame."""
    raw = json.loads(_run_cached(str(card), scenario))
    if raw["import_error"]:
        raise HarnessError(f"importing the card failed: {raw['import_error']}")
    if not raw["defined"]:
        raise HarnessError(f"the card module defines no <{CARD_TAG}>")
    rules = parse_stylesheet(raw["styles"])
    sc = raw["scenarios"][0]
    frames = [
        Frame(f["now"], f["error"], parse_html(f["html"]), rules)
        for f in sc["frames"]
    ]
    for frame, f in zip(frames, sc["frames"], strict=True):
        frame.subscriptions = [Subscription.of(s) for s in f["subscriptions"]]
    return Rendered(
        sc["setup_error"],
        frames,
        sc["console"],
        sc["calls"],
        raw["styles"],
        sc["card_size"],
        sc["timers_after_disconnect"],
        [Subscription.of(s) for s in sc["subscriptions"]],
        sc["subscribe_calls"],
        sc["unsubscribe_calls"],
        sc["subscriptions_after_disconnect"],
        sc["unsubscribe_stale"],
    )


# ---------------------------------------------------------------------------
# Element tree
# ---------------------------------------------------------------------------

_VOID = frozenset(
    [
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "source",
        "track",
        "wbr",
    ]
)
_FALSY = frozenset(["", "false", "null", "undefined", "0"])


@dataclass(eq=False)
class Element:
    tag: str
    attrs: dict[str, str]
    parent: Element | None = None
    children: list[Element | str] = field(default_factory=list)

    @property
    def classes(self) -> frozenset[str]:
        return frozenset(self.attrs.get("class", "").split())

    @property
    def is_host(self) -> bool:
        return self.tag == "#host"

    def elements(self) -> list[Element]:
        return [c for c in self.children if isinstance(c, Element)]

    def iter(self) -> Iterator[Element]:
        yield self
        for child in self.elements():
            yield from child.iter()

    def chain(self) -> list[Element]:
        """This element and its ancestors, innermost first."""
        out: list[Element] = []
        node: Element | None = self
        while node is not None:
            out.append(node)
            node = node.parent
        return out

    def text(self, skip: Callable[[Element], bool] = lambda e: False) -> str:
        parts: list[str] = []

        def walk(node: Element) -> None:
            for child in node.children:
                if isinstance(child, str):
                    parts.append(child)
                elif not skip(child):
                    walk(child)

        walk(self)
        return " ".join("".join(parts).split())


class _TreeBuilder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Element("#host", {})
        self.stack = [self.root]

    def _attrs(self, attrs: list[tuple[str, str | None]]) -> dict[str, str]:
        out: dict[str, str] = {}
        for name, value in attrs:
            text = "" if value is None else value
            if name.startswith((".", "@")):
                continue
            if name.startswith("?"):
                if text.strip().lower() not in _FALSY:
                    out[name[1:]] = ""
                continue
            out[name] = text
        return out

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        el = Element(tag, self._attrs(attrs), self.stack[-1])
        self.stack[-1].children.append(el)
        if tag not in _VOID:
            self.stack.append(el)

    def handle_startendtag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        el = Element(tag, self._attrs(attrs), self.stack[-1])
        self.stack[-1].children.append(el)

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        self.stack[-1].children.append(data)


def parse_html(text: str) -> Element:
    builder = _TreeBuilder()
    builder.feed(text)
    builder.close()
    return builder.root


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def split_top(text: str, sep: str) -> list[str]:
    """Split *text* on *sep* outside parentheses, brackets and quotes."""
    parts: list[str] = []
    depth = 0
    quote = ""
    current = ""
    for ch in text:
        if quote:
            current += ch
            if ch == quote:
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif depth == 0 and (ch == sep or (sep == " " and ch.isspace())):
            parts.append(current)
            current = ""
            continue
        current += ch
    parts.append(current)
    return [p.strip() for p in parts if p.strip()]


@dataclass(frozen=True)
class Declaration:
    prop: str
    value: str
    important: bool


def parse_declarations(body: str) -> list[Declaration]:
    out: list[Declaration] = []
    for part in split_top(body, ";"):
        if ":" not in part:
            continue
        prop, value = part.split(":", 1)
        value = value.strip()
        important = False
        m = re.search(r"!\s*important\s*$", value, flags=re.I)
        if m:
            important = True
            value = value[: m.start()].strip()
        prop = prop.strip()
        if not prop.startswith("--"):
            prop = prop.lower()
        out.append(Declaration(prop, value, important))
    return out


@dataclass(frozen=True)
class Compound:
    tag: str | None
    ids: tuple[str, ...]
    classes: tuple[str, ...]
    attrs: tuple[tuple[str, str | None, str | None], ...]
    pseudos: tuple[tuple[str, str | None], ...]
    pseudo_element: str | None


@dataclass(frozen=True)
class Selector:
    # compounds[0] is the subject; each later one is reached from the one
    # before through combinators[i - 1] (" ", ">", "+", "~").
    compounds: tuple[Compound, ...]
    combinators: tuple[str, ...]
    specificity: tuple[int, int, int]

    @property
    def pseudo_element(self) -> str | None:
        return self.compounds[0].pseudo_element


_TOKEN = re.compile(
    r"""(?P<universal>\*)
    |(?P<tag>[a-zA-Z][\w-]*)
    |\#(?P<id>[\w-]+)
    |\.(?P<cls>[\w-]+)
    |\[\s*(?P<attr>[\w-]+)\s*(?:(?P<op>[~|^$*]?=)\s*(?P<val>"[^"]*"|'[^']*'|[^\]\s]+)\s*)?\]
    |(?P<colons>::?)(?P<pseudo>[\w-]+)""",
    re.X,
)
_PSEUDO_ELEMENTS = frozenset(["before", "after"])


def _paren_arg(text: str, start: int) -> tuple[str, int]:
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i], i + 1
    raise HarnessError(f"unbalanced selector {text!r}")


def parse_compound(text: str) -> Compound:
    tag: str | None = None
    ids: list[str] = []
    classes: list[str] = []
    attrs: list[tuple[str, str | None, str | None]] = []
    pseudos: list[tuple[str, str | None]] = []
    pseudo_element: str | None = None
    pos = 0
    while pos < len(text):
        m = _TOKEN.match(text, pos)
        if not m:
            raise HarnessError(f"unsupported selector part {text[pos:]!r}")
        pos = m.end()
        if m.group("tag"):
            tag = m.group("tag").lower()
        elif m.group("id"):
            ids.append(m.group("id"))
        elif m.group("cls"):
            classes.append(m.group("cls"))
        elif m.group("attr"):
            val = m.group("val")
            if val is not None and val[:1] in "\"'":
                val = val[1:-1]
            attrs.append((m.group("attr").lower(), m.group("op"), val))
        elif m.group("pseudo"):
            name = m.group("pseudo").lower()
            arg: str | None = None
            if pos < len(text) and text[pos] == "(":
                arg, pos = _paren_arg(text, pos)
            if name in _PSEUDO_ELEMENTS or m.group("colons") == "::":
                pseudo_element = name
            else:
                pseudos.append((name, arg))
    return Compound(
        tag,
        tuple(ids),
        tuple(classes),
        tuple(attrs),
        tuple(pseudos),
        pseudo_element,
    )


def _compound_specificity(c: Compound) -> tuple[int, int, int]:
    a = len(c.ids)
    b = len(c.classes) + len(c.attrs)
    t = (1 if c.tag else 0) + (1 if c.pseudo_element else 0)
    for name, arg in c.pseudos:
        if name in ("not", "is") and arg:
            inner = max(
                (parse_selector(s).specificity for s in split_top(arg, ",")),
                default=(0, 0, 0),
            )
            a, b, t = a + inner[0], b + inner[1], t + inner[2]
        elif name == "where":
            continue
        else:
            b += 1
    return (a, b, t)


def parse_selector(text: str) -> Selector:
    text = re.sub(r"\s*([>+~])\s*", r" \1 ", text.strip())
    tokens = split_top(text, " ")
    compounds: list[Compound] = []
    combinators: list[str] = []
    pending = " "
    for token in tokens:
        if token in (">", "+", "~"):
            pending = token
            continue
        if compounds:
            combinators.append(pending)
        compounds.append(parse_compound(token))
        pending = " "
    spec = [0, 0, 0]
    for c in compounds:
        s = _compound_specificity(c)
        spec = [spec[0] + s[0], spec[1] + s[1], spec[2] + s[2]]
    compounds.reverse()
    combinators.reverse()
    return Selector(
        tuple(compounds), tuple(combinators), (spec[0], spec[1], spec[2])
    )


@dataclass(frozen=True)
class Rule:
    selector: Selector
    declarations: tuple[Declaration, ...]
    order: int


def _matching_brace(text: str, start: int) -> int:
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    raise HarnessError("unbalanced braces in the card's styles")


def parse_stylesheet(css: str) -> tuple[Rule, ...]:
    text = _strip_comments(css)
    rules: list[Rule] = []
    pos = 0
    order = 0
    while True:
        brace = text.find("{", pos)
        if brace == -1:
            break
        prelude = text[pos:brace].strip()
        end = _matching_brace(text, brace)
        body = text[brace + 1 : end]
        pos = end + 1
        if prelude.startswith("@"):
            continue
        decls = tuple(parse_declarations(body))
        for sel in split_top(prelude, ","):
            rules.append(Rule(parse_selector(sel), decls, order))
            order += 1
    return tuple(rules)


def _nth(arg: str, index: int) -> bool:
    """Whether 1-based *index* matches the ``an+b`` expression *arg*."""
    expr = arg.replace(" ", "").lower()
    if expr == "odd":
        expr = "2n+1"
    elif expr == "even":
        expr = "2n"
    m = re.fullmatch(r"([+-]?\d*)n([+-]\d+)?", expr)
    if not m:
        return index == int(expr)
    a_text = m.group(1)
    a = -1 if a_text == "-" else 1 if a_text in ("", "+") else int(a_text)
    b = int(m.group(2) or 0)
    if a == 0:
        return index == b
    return (index - b) % a == 0 and (index - b) // a >= 0


def _siblings(el: Element) -> list[Element]:
    return el.parent.elements() if el.parent is not None else [el]


def _compound_matches(c: Compound, el: Element) -> bool:
    if el.is_host:
        return (
            not c.tag
            and not c.ids
            and not c.classes
            and not c.attrs
            and any(name == "host" for name, _ in c.pseudos)
            and all(name in ("host", "where", "is") for name, _ in c.pseudos)
        )
    if c.tag and c.tag != el.tag:
        return False
    if any(el.attrs.get("id") != i for i in c.ids):
        return False
    if not set(c.classes) <= el.classes:
        return False
    for name, op, val in c.attrs:
        if name not in el.attrs:
            return False
        have = el.attrs[name]
        if op == "=" and have != val:
            return False
        if op == "~=" and val not in have.split():
            return False
        if op == "^=" and not have.startswith(val or ""):
            return False
        if op == "$=" and not have.endswith(val or ""):
            return False
        if op == "*=" and (val or "") not in have:
            return False
    sibs = _siblings(el)
    pos = sibs.index(el) + 1
    same = [s for s in sibs if s.tag == el.tag]
    tpos = same.index(el) + 1
    for name, arg in c.pseudos:
        inner = arg or ""
        if name == "host":
            return False
        if name == "not":
            if any(
                selector_matches(parse_selector(s), el)
                for s in split_top(inner, ",")
            ):
                return False
        elif name in ("is", "where"):
            if not any(
                selector_matches(parse_selector(s), el)
                for s in split_top(inner, ",")
            ):
                return False
        elif name == "first-child":
            if pos != 1:
                return False
        elif name == "last-child":
            if pos != len(sibs):
                return False
        elif name == "only-child":
            if len(sibs) != 1:
                return False
        elif name == "nth-child":
            if not _nth(inner, pos):
                return False
        elif name == "nth-last-child":
            if not _nth(inner, len(sibs) - pos + 1):
                return False
        elif name == "first-of-type":
            if tpos != 1:
                return False
        elif name == "last-of-type":
            if tpos != len(same):
                return False
        elif name == "nth-of-type":
            if not _nth(inner, tpos):
                return False
        elif name == "nth-last-of-type":
            if not _nth(inner, len(same) - tpos + 1):
                return False
        else:
            return False
    return True


def selector_matches(sel: Selector, el: Element) -> bool:
    def match(i: int, node: Element) -> bool:
        if not _compound_matches(sel.compounds[i], node):
            return False
        if i == len(sel.compounds) - 1:
            return True
        comb = sel.combinators[i]
        if comb == ">":
            return node.parent is not None and match(i + 1, node.parent)
        if comb == " ":
            anc = node.parent
            while anc is not None:
                if match(i + 1, anc):
                    return True
                anc = anc.parent
            return False
        sibs = _siblings(node)
        before = sibs[: sibs.index(node)]
        if comb == "+":
            return bool(before) and match(i + 1, before[-1])
        return any(match(i + 1, s) for s in before)

    return match(0, el)


_Key = tuple[int, int, int, int, int]


@dataclass
class Computed:
    """The cascaded declarations of one element (or pseudo-element), and its
    custom properties (inherited plus its own, resolved)."""

    declared: dict[str, tuple[_Key, str]]
    custom: dict[str, str]

    def raw(self, prop: str) -> str | None:
        hit = self.declared.get(prop)
        return None if hit is None else hit[1]

    def key(self, prop: str) -> _Key | None:
        hit = self.declared.get(prop)
        return None if hit is None else hit[0]

    def value(self, prop: str) -> str | None:
        raw = self.raw(prop)
        return None if raw is None else resolve_value(raw, self.custom)

    def resolved(self) -> dict[str, str]:
        return {
            p: resolve_value(v, self.custom)
            for p, (_, v) in self.declared.items()
            if not p.startswith("--")
        }


def resolve_value(value: str, custom: Mapping[str, str], depth: int = 0) -> str:
    if depth > 20:
        raise HarnessError(f"var() recursion too deep in {value!r}")
    out = ""
    pos = 0
    while True:
        i = value.find("var(", pos)
        if i == -1:
            out += value[pos:]
            break
        out += value[pos:i]
        inner, end = _paren_arg(value, i + 3)
        name, _, fallback = inner.partition(",")
        name = name.strip()
        if name in custom:
            out += custom[name]
        else:
            out += resolve_value(fallback.strip(), custom, depth + 1)
        pos = end
    return out


class Cascade:
    def __init__(self, rules: Sequence[Rule]) -> None:
        self.rules = rules
        self._cache: dict[tuple[int, str | None], Computed] = {}

    def _declared(
        self, el: Element, pseudo: str | None
    ) -> dict[str, tuple[_Key, str]]:
        winners: dict[str, tuple[_Key, str]] = {}

        def offer(key: _Key, decl: Declaration) -> None:
            if decl.prop not in winners or winners[decl.prop][0] <= key:
                winners[decl.prop] = (key, decl.value)

        for rule in self.rules:
            if rule.selector.pseudo_element != pseudo:
                continue
            if not selector_matches(rule.selector, el):
                continue
            a, b, c = rule.selector.specificity
            for decl in rule.declarations:
                offer(
                    (int(decl.important), 0, a, b * 1000 + c, rule.order), decl
                )
        if pseudo is None and "style" in el.attrs:
            for n, decl in enumerate(parse_declarations(el.attrs["style"])):
                offer((int(decl.important), 1, 0, 0, n), decl)
        return winners

    def computed(self, el: Element, pseudo: str | None = None) -> Computed:
        cache_key = (id(el), pseudo)
        if cache_key in self._cache:
            return self._cache[cache_key]
        if pseudo is not None:
            parent_custom = self.computed(el).custom
        elif el.parent is not None:
            parent_custom = self.computed(el.parent).custom
        else:
            parent_custom = {}
        declared = self._declared(el, pseudo)
        own = {p: v for p, (_, v) in declared.items() if p.startswith("--")}
        custom = dict(parent_custom)
        for prop in own:
            custom.pop(prop, None)
        # Resolve own custom properties against inherited and own values.
        resolving: set[str] = set()

        def get(prop: str) -> str:
            if prop in custom:
                return custom[prop]
            if prop in resolving:
                raise HarnessError(f"custom property cycle at {prop}")
            resolving.add(prop)
            value = resolve_value(own[prop], _Lazy(get, own, custom))
            custom[prop] = value
            return value

        for prop in own:
            get(prop)
        result = Computed(declared, custom)
        self._cache[cache_key] = result
        return result


class _Lazy(Mapping[str, str]):
    def __init__(
        self,
        get: Callable[[str], str],
        own: Mapping[str, str],
        custom: Mapping[str, str],
    ) -> None:
        self._get = get
        self._names = set(own) | set(custom)

    def __getitem__(self, key: str) -> str:
        if key not in self._names:
            raise KeyError(key)
        return self._get(key)

    def __contains__(self, key: object) -> bool:
        return key in self._names

    def __iter__(self) -> Iterator[str]:
        return iter(self._names)

    def __len__(self) -> int:
        return len(self._names)


# ---------------------------------------------------------------------------
# Colours
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Color:
    """sRGB channels 0..255 and alpha 0..1."""

    r: float
    g: float
    b: float
    a: float = 1.0

    def hex(self) -> str:
        return "#" + "".join(
            f"{max(0, min(255, round(v))):02x}"
            for v in (self.r, self.g, self.b)
        )


_NAMED = {
    "transparent": Color(0, 0, 0, 0.0),
    "white": Color(255, 255, 255),
    "black": Color(0, 0, 0),
    "red": Color(255, 0, 0),
    "green": Color(0, 128, 0),
    "blue": Color(0, 0, 255),
    "gray": Color(128, 128, 128),
    "grey": Color(128, 128, 128),
    "orange": Color(255, 165, 0),
    "yellow": Color(255, 255, 0),
    "purple": Color(128, 0, 128),
    "silver": Color(192, 192, 192),
    "navy": Color(0, 0, 128),
    "teal": Color(0, 128, 128),
    "maroon": Color(128, 0, 0),
    "olive": Color(128, 128, 0),
    "lime": Color(0, 255, 0),
    "aqua": Color(0, 255, 255),
    "cyan": Color(0, 255, 255),
    "fuchsia": Color(255, 0, 255),
    "magenta": Color(255, 0, 255),
}
_GRADIENTS = (
    "conic-gradient(",
    "repeating-conic-gradient(",
    "linear-gradient(",
    "repeating-linear-gradient(",
    "radial-gradient(",
    "repeating-radial-gradient(",
)
_GRADIENT_START = re.compile(
    r"(?:repeating-)?(?:conic|linear|radial)-gradient\("
)


def _number(text: str) -> tuple[float, str]:
    m = re.fullmatch(
        r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)([a-z%]*)\s*", text, re.I
    )
    if not m:
        raise HarnessError(f"not a CSS number: {text!r}")
    return float(m.group(1)), m.group(2).lower()


def eval_calc(text: str) -> str:
    """Replace every ``calc(...)`` in *text* by its value (numbers, angles,
    percentages; ``+ - * /`` and parentheses)."""
    while True:
        i = text.find("calc(")
        if i == -1:
            return text
        inner, end = _paren_arg(text, i + 4)
        value, unit = _Calc(eval_calc(inner)).parse()
        text = text[:i] + f"{value:g}{unit}" + text[end:]


class _Calc:
    def __init__(self, text: str) -> None:
        self.tokens = re.findall(
            r"(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?[a-z%]*|[-+*/()]", text, re.I
        )
        self.pos = 0

    def parse(self) -> tuple[float, str]:
        value = self._sum()
        if self.pos != len(self.tokens):
            raise HarnessError(f"cannot evaluate calc tokens {self.tokens}")
        return value

    def _peek(self) -> str | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _sum(self) -> tuple[float, str]:
        v, u = self._product()
        while self._peek() in ("+", "-"):
            op = self.tokens[self.pos]
            self.pos += 1
            w, wu = self._product()
            if u != wu and v != 0 and w != 0:
                raise HarnessError(f"calc mixes units {u!r} and {wu!r}")
            u = u or wu
            v = v + w if op == "+" else v - w
        return v, u

    def _product(self) -> tuple[float, str]:
        v, u = self._atom()
        while self._peek() in ("*", "/"):
            op = self.tokens[self.pos]
            self.pos += 1
            w, wu = self._atom()
            if op == "*":
                v, u = v * w, u or wu
            else:
                v = v / w
        return v, u

    def _atom(self) -> tuple[float, str]:
        tok = self._peek()
        if tok == "(":
            self.pos += 1
            inner = self._sum()
            self.pos += 1
            return inner
        if tok == "-":
            self.pos += 1
            value, unit = self._atom()
            return -value, unit
        if tok is None:
            raise HarnessError("calc ended early")
        self.pos += 1
        return _number(tok)


def _hue_degrees(text: str) -> float:
    value, unit = _number(text)
    factor = {"": 1.0, "deg": 1.0, "turn": 360.0, "grad": 0.9}
    if unit == "rad":
        return math.degrees(value)
    if unit not in factor:
        raise HarnessError(f"unsupported hue unit in {text!r}")
    return value * factor[unit]


def _channel(text: str) -> float:
    value, unit = _number(text)
    return value * 2.55 if unit == "%" else value


def _alpha(text: str) -> float:
    value, unit = _number(text)
    return value / 100 if unit == "%" else value


def _function_args(inner: str) -> tuple[list[str], str | None]:
    if "," in inner:
        args = [a.strip() for a in inner.split(",")]
        alpha = args[3] if len(args) > 3 else None
        return args[:3], alpha
    main, _, alpha_text = inner.partition("/")
    return main.split(), (alpha_text.strip() or None)


def parse_color(text: str) -> Color | None:
    """The colour *text* names, or ``None`` when it is not a colour token.
    Fails loudly on a colour syntax this harness does not model."""
    value = eval_calc(text.strip()).lower()
    if value in _NAMED:
        return _NAMED[value]
    m = re.fullmatch(r"#([0-9a-f]{3,8})", value)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(ch * 2 for ch in h)
        if len(h) not in (6, 8):
            return None
        a = int(h[6:8], 16) / 255 if len(h) == 8 else 1.0
        return Color(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)
    m = re.fullmatch(r"(rgba?|hsla?)\((.*)\)", value, re.S)
    if m:
        args, alpha_text = _function_args(m.group(2))
        if len(args) != 3:
            raise HarnessError(f"cannot read colour {text!r}")
        alpha = 1.0 if alpha_text is None else _alpha(alpha_text)
        if m.group(1).startswith("rgb"):
            r, g, b = (_channel(a) for a in args)
            return Color(r, g, b, alpha)
        hue = _hue_degrees(args[0]) % 360
        sat = _number(args[1])[0] / 100
        light = _number(args[2])[0] / 100
        r, g, b = colorsys.hls_to_rgb(hue / 360, light, sat)
        return Color(r * 255, g * 255, b * 255, alpha)
    if value.startswith(("color-mix(", "oklch(", "oklab(", "lab(", "lch(")):
        raise HarnessError(f"colour syntax not modelled: {text!r}")
    if value in ("currentcolor", "inherit", "initial", "unset"):
        raise HarnessError(f"colour keyword not modelled: {text!r}")
    return None


def gradient_colors(image: str) -> list[Color]:
    """The colour stops of every gradient layer in *image*, top layer
    first."""
    colors: list[Color] = []
    pos = 0
    text = image.strip()
    while pos < len(text):
        m = _GRADIENT_START.search(text, pos)
        if not m:
            break
        inner, end = _paren_arg(text, m.end() - 1)
        for part in split_top(inner, ","):
            for token in split_top(part, " "):
                color = parse_color(token)
                if color is not None:
                    colors.append(color)
                    break
        pos = end
    return colors


def _background_parts(value: str) -> tuple[str, str | None]:
    """Expand a ``background`` shorthand into (image, color)."""
    layers = split_top(value, ",")
    images = [
        tok
        for layer in layers
        for tok in split_top(layer, " ")
        if tok.lower().startswith(_GRADIENTS) or tok.lower().startswith("url(")
    ]
    color: str | None = None
    if layers:
        for tok in split_top(layers[-1], " "):
            if not tok.lower().startswith(_GRADIENTS) and parse_color(tok):
                color = tok
    return (", ".join(images) if images else "none"), color


def background_of(c: Computed) -> tuple[str | None, str | None]:
    """The (background-image, background-color) after shorthand expansion."""
    short_key = c.key("background")
    image = c.value("background-image")
    color = c.value("background-color")
    shorthand = c.value("background")
    if shorthand is not None and short_key is not None:
        s_image, s_color = _background_parts(shorthand)
        image_key = c.key("background-image")
        color_key = c.key("background-color")
        if image_key is None or image_key < short_key:
            image = s_image
        if color_key is None or color_key < short_key:
            color = s_color
    return image, color


def fill_of(c: Computed) -> Color | None:
    image, color = background_of(c)
    if image and image != "none":
        for stop in gradient_colors(image):
            if stop.a > 0:
                return stop
    if color:
        parsed = parse_color(color)
        if parsed is not None and parsed.a > 0:
            return parsed
    return None


_BORDER_COLOR_PROPS = (
    "border-color",
    "border-top-color",
    "border-right-color",
    "border-bottom-color",
    "border-left-color",
    "border",
    "border-top",
    "border-right",
    "border-bottom",
    "border-left",
)


def border_color_of(c: Computed) -> Color | None:
    for prop in _BORDER_COLOR_PROPS:
        value = c.value(prop)
        if not value:
            continue
        for tok in split_top(value, " "):
            parsed = parse_color(tok)
            if parsed is not None and parsed.a > 0:
                return parsed
    return None


def _amount(text: str) -> float:
    value, unit = _number(text)
    return value / 100 if unit == "%" else value


def apply_filters(color: Color, filters: Sequence[str]) -> Color:
    """*color* through each ``filter`` value in *filters*, in order."""
    r, g, b, a = color.r / 255, color.g / 255, color.b / 255, color.a
    for value in filters:
        if not value or value.strip() == "none":
            continue
        for m in re.finditer(
            r"([a-z-]+)\(([^()]*(?:\([^()]*\)[^()]*)*)\)", value
        ):
            name, arg = m.group(1), m.group(2).strip()
            if name in ("blur", "drop-shadow"):
                continue
            if name == "hue-rotate":
                matrix = _hue_rotate(_hue_degrees(arg or "0deg"))
                r, g, b = _apply_matrix(matrix, r, g, b)
                continue
            amount = _amount(arg) if arg else 1.0
            if name == "brightness":
                r, g, b = r * amount, g * amount, b * amount
            elif name == "contrast":
                r, g, b = ((v - 0.5) * amount + 0.5 for v in (r, g, b))
            elif name == "invert":
                r, g, b = (
                    v * (1 - amount) + (1 - v) * amount for v in (r, g, b)
                )
            elif name == "opacity":
                a *= amount
            elif name == "saturate":
                r, g, b = _apply_matrix(_saturate(amount), r, g, b)
            elif name == "grayscale":
                r, g, b = _apply_matrix(_grayscale(min(1.0, amount)), r, g, b)
            elif name == "sepia":
                r, g, b = _apply_matrix(_sepia(min(1.0, amount)), r, g, b)
            else:
                raise HarnessError(f"filter not modelled: {name}()")
            r, g, b = (min(1.0, max(0.0, v)) for v in (r, g, b))
    return Color(r * 255, g * 255, b * 255, a)


_Matrix = tuple[tuple[float, float, float], ...]


def _apply_matrix(
    m: _Matrix, r: float, g: float, b: float
) -> tuple[float, float, float]:
    return (
        m[0][0] * r + m[0][1] * g + m[0][2] * b,
        m[1][0] * r + m[1][1] * g + m[1][2] * b,
        m[2][0] * r + m[2][1] * g + m[2][2] * b,
    )


def _saturate(s: float) -> _Matrix:
    return (
        (0.213 + 0.787 * s, 0.715 - 0.715 * s, 0.072 - 0.072 * s),
        (0.213 - 0.213 * s, 0.715 + 0.285 * s, 0.072 - 0.072 * s),
        (0.213 - 0.213 * s, 0.715 - 0.715 * s, 0.072 + 0.928 * s),
    )


def _grayscale(g: float) -> _Matrix:
    s = 1 - g
    return (
        (0.2126 + 0.7874 * s, 0.7152 - 0.7152 * s, 0.0722 - 0.0722 * s),
        (0.2126 - 0.2126 * s, 0.7152 + 0.2848 * s, 0.0722 - 0.0722 * s),
        (0.2126 - 0.2126 * s, 0.7152 - 0.7152 * s, 0.0722 + 0.9278 * s),
    )


def _sepia(p: float) -> _Matrix:
    s = 1 - p
    return (
        (0.393 + 0.607 * s, 0.769 - 0.769 * s, 0.189 - 0.189 * s),
        (0.349 - 0.349 * s, 0.686 + 0.314 * s, 0.168 - 0.168 * s),
        (0.272 - 0.272 * s, 0.534 - 0.534 * s, 0.131 + 0.869 * s),
    )


def _hue_rotate(deg: float) -> _Matrix:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return (
        (
            0.213 + c * 0.787 - s * 0.213,
            0.715 - c * 0.715 - s * 0.715,
            0.072 - c * 0.072 + s * 0.928,
        ),
        (
            0.213 - c * 0.213 + s * 0.143,
            0.715 + c * 0.285 + s * 0.140,
            0.072 - c * 0.072 - s * 0.283,
        ),
        (
            0.213 - c * 0.213 - s * 0.787,
            0.715 - c * 0.715 + s * 0.715,
            0.072 + c * 0.928 + s * 0.072,
        ),
    )


def composite(color: Color, alpha: float, backdrop: Color) -> Color:
    """*color* at *alpha* over the opaque *backdrop*."""
    return Color(
        color.r * alpha + backdrop.r * (1 - alpha),
        color.g * alpha + backdrop.g * (1 - alpha),
        color.b * alpha + backdrop.b * (1 - alpha),
    )


def hsl(color: Color) -> tuple[float, float, float]:
    """(hue in degrees, saturation 0..1, lightness 0..1)."""
    h, light, s = colorsys.rgb_to_hls(
        color.r / 255, color.g / 255, color.b / 255
    )
    return h * 360, s, light


def hue_distance(a: Color, b: Color) -> float:
    d = abs(hsl(a)[0] - hsl(b)[0]) % 360
    return min(d, 360 - d)


def distinct(a: Color, b: Color) -> bool:
    """*Distinct* colours: HSL hues at least 30 degrees apart and each
    saturation at least 0.35."""
    return hue_distance(a, b) >= 30 and hsl(a)[1] >= 0.35 and hsl(b)[1] >= 0.35


def relative_luminance(color: Color) -> float:
    def lin(v: float) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(color.r) + 0.7152 * lin(color.g) + 0.0722 * lin(color.b)


def contrast(a: Color, b: Color) -> float:
    la, lb = relative_luminance(a), relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def describe_color(color: Color) -> str:
    h, s, light = hsl(color)
    return f"{color.hex()} (h={h:.1f} s={s:.2f} l={light:.2f})"


# ---------------------------------------------------------------------------
# Measured things
# ---------------------------------------------------------------------------

WHITE = Color(255, 255, 255)
MARKER_CLASS = "continues"
OVERFLOW_MARK_CLASS = "overflow-mark"
SUN_MARKER_CLASS = "sun-marker"
RING_ATTR = "data-ring"


def tooltip_of(el: Element) -> str | None:
    """*el*'s tooltip: its ``title`` attribute, else the text of its first
    ``<title>`` child (an SVG tooltip)."""
    if "title" in el.attrs:
        return el.attrs["title"]
    for child in el.elements():
        if child.tag == "title":
            return child.text()
    return None


def ring_of(el: Element) -> int | None:
    """The ring *el* names in ``data-ring``, or ``None`` without one."""
    raw = el.attrs.get(RING_ATTR)
    if raw is None:
        return None
    try:
        return int(raw.strip())
    except ValueError as e:
        raise HarnessError(f"{RING_ATTR}={raw!r} is not a ring number") from e


def _skip_in_label(el: Element) -> bool:
    return MARKER_CLASS in el.classes or el.tag == "title"


@dataclass(frozen=True)
class Paint:
    """A painted colour and the group it is painted in: the effective
    opacity and the filters (innermost first) over the dial background."""

    fill: Color
    opacity: float
    filters: tuple[str, ...]
    backdrop: Color

    def render(self, color: Color) -> Color:
        filtered = apply_filters(color, self.filters)
        return composite(filtered, filtered.a * self.opacity, self.backdrop)

    @property
    def rendered(self) -> Color:
        """The *rendered color*: the fill composited at its opacity over the
        dial background."""
        return self.render(self.fill)


def _svg_fill(c: Computed, el: Element) -> Color | None:
    """An SVG shape's ``fill`` (property, else attribute) and its
    ``fill-opacity``, when it names a visible colour."""
    raw = c.value("fill") or el.attrs.get("fill")
    if not raw:
        return None
    color = parse_color(raw)
    if color is None or color.a <= 0:
        return None
    alpha = _opacity(c.value("fill-opacity") or el.attrs.get("fill-opacity"))
    return Color(color.r, color.g, color.b, color.a * alpha)


def _opacity(value: str | None) -> float:
    if value is None:
        return 1.0
    number, unit = _number(eval_calc(value))
    return number / 100 if unit == "%" else number


# Properties that style only text (the label) or carry no visual emphasis
# of the wedge itself; the in-progress emphasis must lie outside them.
_NOT_EMPHASIS = re.compile(
    r"^(color|font(-.*)?|text-.*|letter-spacing|word-spacing|line-height|"
    r"white-space|z-index|cursor|pointer-events|transition(-.*)?|"
    r"will-change|content|position|display|box-sizing|user-select)$"
)
_NORMALISE_COLOR = re.compile(
    r"#[0-9a-fA-F]{3,8}\b|(?:rgba?|hsla?)\([^()]*\)|\b(?:"
    + "|".join(n for n in _NAMED if n != "transparent")
    + r")\b"
)
_NORMALISE_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)")


def normalise(value: str) -> str:
    """*value* with colours replaced by ``C`` and numbers by ``N``."""
    return _NORMALISE_NUMBER.sub("N", _NORMALISE_COLOR.sub("C", value))


@dataclass
class Wedge:
    element: Element
    frame: Frame

    @property
    def classes(self) -> frozenset[str]:
        return self.element.classes

    @property
    def label(self) -> str:
        return self.element.text(skip=_skip_in_label)

    @property
    def title(self) -> str | None:
        return tooltip_of(self.element)

    @property
    def ring(self) -> int | None:
        return ring_of(self.element)

    @property
    def summary(self) -> str:
        """The event the wedge stands for: its tooltip, else its label (a
        label may be truncated, the tooltip is the full summary)."""
        title = self.title
        return title if title is not None else self.label

    @property
    def paint(self) -> Paint:
        paint = self.frame.paint(self.element)
        if paint is None:
            raise HarnessError(f"wedge {self.label!r} paints no fill")
        return paint

    @property
    def rendered(self) -> Color:
        return self.paint.rendered

    def label_contrast(self) -> float:
        """WCAG contrast of white label text at the wedge's opacity against
        the wedge's rendered colour."""
        paint = self.paint
        return contrast(paint.render(WHITE), paint.rendered)

    def signature(self) -> dict[str, str]:
        """The wedge element's own and its ``::before``/``::after``
        declarations (resolved), excluding text-only and non-visual
        properties; ``opacity`` is always present."""
        out: dict[str, str] = {}
        cascade = self.frame.cascade
        for pseudo in (None, "before", "after"):
            prefix = "" if pseudo is None else f"::{pseudo} "
            for prop, value in (
                cascade.computed(self.element, pseudo).resolved().items()
            ):
                if _NOT_EMPHASIS.match(prop):
                    continue
                out[prefix + prop] = " ".join(value.split())
        out["opacity"] = f"{_opacity(out.get('opacity')):g}"
        return out

    def marker(self) -> Element | None:
        hits = [
            e
            for e in self.element.iter()
            if e is not self.element and MARKER_CLASS in e.classes
        ]
        return hits[0] if hits else None

    def marker_paint(self) -> Paint | None:
        """The continuation marker's paint: the first non-transparent
        background, SVG fill (the marker itself) or border colour of the
        marker or its pseudo-elements."""
        marker = self.marker()
        if marker is None:
            raise HarnessError(
                f"wedge {self.label!r} has no .{MARKER_CLASS} marker"
            )
        cascade = self.frame.cascade
        for pseudo in (None, "before", "after"):
            c = cascade.computed(marker, pseudo)
            color = (
                fill_of(c)
                or (_svg_fill(c, marker) if pseudo is None else None)
                or border_color_of(c)
            )
            if color is None:
                continue
            base = self.frame.paint_group(marker)
            extra = _opacity(c.value("opacity")) if pseudo else 1.0
            filters = base.filters
            if pseudo and c.value("filter"):
                filters = (c.value("filter") or "", *filters)
            return Paint(color, base.opacity * extra, filters, base.backdrop)
        return None


class Frame:
    def __init__(
        self,
        now: str,
        error: str | None,
        root: Element,
        rules: Sequence[Rule],
    ) -> None:
        self.now = now
        self.error = error
        self.root = root
        self.cascade = Cascade(rules)
        # The fake connection's forecast subscriptions as they stand after
        # this frame (every subscribe so far, in order).
        self.subscriptions: list[Subscription] = []

    def held(self) -> list[Subscription]:
        """The forecast subscriptions the card holds after this frame: each
        one neither closed nor failed (a pending one included)."""
        return [s for s in self.subscriptions if s.held]

    def visible(self, el: Element) -> bool:
        for node in el.chain():
            if node.is_host:
                continue
            if "hidden" in node.attrs:
                return False
            c = self.cascade.computed(node)
            if (c.value("display") or "").strip() == "none":
                return False
            if (c.value("visibility") or "").strip() == "hidden":
                return False
        return True

    def _find(self, predicate: Callable[[Element], bool]) -> list[Element]:
        return [
            e
            for e in self.root.iter()
            if not e.is_host and predicate(e) and self.visible(e)
        ]

    @property
    def event_wedges(self) -> list[Wedge]:
        return [
            Wedge(e, self)
            for e in self._find(
                lambda e: "event" in e.classes and "transit" not in e.classes
            )
        ]

    @property
    def transit_wedges(self) -> list[Wedge]:
        return [
            Wedge(e, self)
            for e in self._find(
                lambda e: "event" in e.classes and "transit" in e.classes
            )
        ]

    @property
    def all_day_badges(self) -> list[Element]:
        return self._find(lambda e: "full-day-event" in e.classes)

    @property
    def overflow_marks(self) -> list[Element]:
        """The visible "+N" marks of overflow stretches."""
        return self._find(lambda e: OVERFLOW_MARK_CLASS in e.classes)

    @property
    def sun_markers(self) -> list[Element]:
        """The visible sunrise and sunset markers (``.sun-marker``)."""
        return self._find(lambda e: SUN_MARKER_CLASS in e.classes)

    @property
    def dials(self) -> list[Element]:
        """The visible dials (``.outer-clock``)."""
        return self._find(lambda e: "outer-clock" in e.classes)

    def wedges_for(self, summary: str) -> list[Wedge]:
        """The wedges whose label or tooltip reads *summary*. Text is read
        with whitespace collapsed (``Element.text``), so *summary* is too:
        a summary with doubled or leading spaces finds its wedge."""
        name = " ".join(summary.split())
        return [w for w in self.event_wedges if name in (w.label, w.title)]

    def wedge(self, summary: str) -> Wedge:
        hits = self.wedges_for(summary)
        if len(hits) != 1:
            raise HarnessError(
                f"at {self.now}: expected one wedge labelled {summary!r}, "
                f"found {len(hits)} among "
                f"{[w.label for w in self.event_wedges]}"
            )
        return hits[0]

    def backdrop(self, el: Element) -> Color:
        for node in el.chain()[1:]:
            if node.is_host:
                break
            _, color = background_of(self.cascade.computed(node))
            parsed = parse_color(color) if color else None
            if parsed is not None and parsed.a > 0:
                return parsed
        dark = self.cascade.computed(self.root).custom.get("--dark")
        parsed = parse_color(dark) if dark else None
        if parsed is None:
            raise HarnessError("no dial background found")
        return parsed

    def paint_group(self, el: Element) -> Paint:
        """*el*'s compositing group: opacity product and filters over its
        chain, over the dial background (with a placeholder fill)."""
        opacity = 1.0
        filters: list[str] = []
        for node in el.chain():
            if node.is_host:
                continue
            c = self.cascade.computed(node)
            opacity *= _opacity(c.value("opacity"))
            f = c.value("filter")
            if f:
                filters.append(f)
        return Paint(WHITE, opacity, tuple(filters), self.backdrop(el))

    def paint(self, el: Element) -> Paint | None:
        """*el*'s paint: its background fill, else its SVG ``fill``, else
        its border colour, else the same read of ``::before`` and then
        ``::after`` (with the pseudo-element's own opacity and filter)."""
        group = self.paint_group(el)
        own = self.cascade.computed(el)
        fill = fill_of(own) or _svg_fill(own, el) or border_color_of(own)
        if fill is not None:
            return Paint(fill, group.opacity, group.filters, group.backdrop)
        for pseudo in ("before", "after"):
            c = self.cascade.computed(el, pseudo)
            if c.raw("content") is None:
                continue
            fill = fill_of(c) or border_color_of(c)
            if fill is None:
                continue
            filters = group.filters
            if c.value("filter"):
                filters = (c.value("filter") or "", *filters)
            return Paint(
                fill,
                group.opacity * _opacity(c.value("opacity")),
                filters,
                group.backdrop,
            )
        return None


@dataclass(frozen=True)
class Subscription:
    """One subscription on the fake connection: its message, the connection it
    was made on (``current``: the one ``hass`` holds now) and the socket, its
    state (``pending``, ``open``, ``failed``, ``closed``: an unsubscribe closed
    it, or ``dropped``: its socket closed), how many messages it was sent, and
    whether the library made it (``resubscribed``: re-subscribing a dropped one
    on a new socket) rather than the card."""

    id: int
    connection: int
    current: bool
    msg: dict[str, Any]
    state: str
    opened_at: str | None
    closed_at: str | None
    messages: int
    socket: int | None = None
    resubscribed: bool = False

    @property
    def held(self) -> bool:
        return self.state in ("pending", "open")

    @classmethod
    def of(cls, raw: dict[str, Any]) -> Subscription:
        return cls(
            raw["id"],
            raw["connection"],
            raw["current"],
            raw["msg"] if isinstance(raw["msg"], dict) else {},
            raw["state"],
            raw["opened_at"],
            raw["closed_at"],
            raw["messages"],
            raw.get("socket"),
            bool(raw.get("resubscribed", False)),
        )


@dataclass
class Rendered:
    setup_error: str | None
    frames: list[Frame]
    console: list[dict[str, str]]
    calls: list[dict[str, Any]]
    styles: str
    # ``getCardSize()`` after setup (``None`` when the card defines none),
    # and the timers still live after the final ``disconnectedCallback()``
    # (``None`` when setup failed before any frame).
    card_size: Any = None
    timers_after_disconnect: int | None = None
    # The forecast subscriptions after the final ``disconnectedCallback()``
    # (and any held subscribe settling), every ``subscribeMessage`` call
    # the card made, how many times the card called an unsubscribe, how
    # many subscriptions it still held then, and how many unsubscribes it
    # called after their socket closed (each sent on a later socket).
    subscriptions: list[Subscription] = field(default_factory=list)
    subscribe_calls: list[dict[str, Any]] = field(default_factory=list)
    unsubscribe_calls: int = 0
    subscriptions_after_disconnect: int | None = None
    unsubscribe_stale: int = 0

    def frame(self, now: str) -> Frame:
        for f in self.frames:
            if f.now == now:
                return f
        raise HarnessError(f"no frame at {now}")

    def errors(self) -> list[str]:
        out = [self.setup_error] if self.setup_error else []
        out += [f"{f.now}: {f.error}" for f in self.frames if f.error]
        return out
