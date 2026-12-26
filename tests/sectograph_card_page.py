"""A page that loads the card the way a dashboard does.

``sectograph_card_runtime`` renders the card with a stand-in for Lit. This
module loads the card's file with the modules it really imports, Lit included,
and does what Home Assistant's frontend does with it. A *step* is one of:

* ``load(folder)``: a ``<script type="module">`` for the card in *folder*;
* ``pick(states, unused, used)``: the card picker asks the card for a first
  configuration;
* ``configure(config)``: a new card gets *config*. The dashboard shows the
  message of an error it throws in the card's place.

``node`` runs the steps in one page. It may read the loaded folders and nothing
else.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from tests import node_runtime
from tests.repo import CARD_FILE, REPO_ROOT

CARD_TAG = "sectograph-card"

Step = dict[str, Any]

_PAGE_JS = r"""
'use strict';
const fs = require('node:fs');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));

let shown = [];
for (const level of ['log', 'info', 'warn', 'error', 'debug']) {
  console[level] = (...args) => shown.push(args.map(String).join(' '));
}

let modules = [];
require('node:module').registerHooks({
  load(url, context, next) {
    modules.push(url);
    return next(url, context);
  },
});

const registry = new Map();
globalThis.window = globalThis;
globalThis.customElements = {
  // A browser refuses a name that is taken.
  define(name, cls) {
    if (registry.has(name)) throw new Error(`"${name}" is already defined`);
    registry.set(name, cls);
  },
  get(name) { return registry.get(name); },
};
// What Lit needs while it loads.
globalThis.HTMLElement = class HTMLElement {};
globalThis.Document = class Document {};
globalThis.CSSStyleSheet = class CSSStyleSheet { replaceSync() {} };
globalThis.document = { createTreeWalker() {}, createComment() {} };
if (input.cards) globalThis.customCards = input.cards;

const actions = {
  async load({ url }) {
    modules = [];
    await import(url);
    return { modules };
  },
  async pick({ states, unused, used }) {
    const config = await registry.get(input.tag).getStubConfig(
      { states }, unused, used);
    return { config: { type: 'custom:' + input.tag, ...config } };
  },
  async configure({ config }) {
    const card = new (registry.get(input.tag))();
    try { card.setConfig(config); }
    catch (e) { return { error: String(e.message) }; }
    return { error: null };
  },
};

(async () => {
  const results = [];
  for (const step of input.steps) {
    shown = [];
    const result = await actions[step.do](step);
    const cards = structuredClone(globalThis.customCards || []);
    results.push({ ...result, console: shown, cards });
  }
  process.stdout.write(JSON.stringify(results));
})();
"""


def load(folder: Path = REPO_ROOT) -> Step:
    return {"do": "load", "url": (folder / CARD_FILE).resolve().as_uri()}


def pick(
    states: Sequence[str], unused: Sequence[str], used: Sequence[str]
) -> Step:
    """The picker hands the card all *states*, the entities the dashboard does
    not use yet and those it uses."""
    return {
        "do": "pick",
        "states": {entity: {"entity_id": entity} for entity in states},
        "unused": unused,
        "used": used,
    }


def configure(config: Mapping[str, Any]) -> Step:
    return {"do": "configure", "config": config}


def visit(
    *steps: Step, cards: Sequence[Mapping[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """Run *steps* in one page whose ``window.customCards`` is *cards* at first
    (``None``: not set). Each result holds ``console`` (the lines the step
    printed) and ``cards`` (``window.customCards`` after it). A load adds
    ``modules`` (the addresses it loaded), a pick ``config`` and a configure
    ``error`` (``None``: the card takes it)."""
    folders = {
        Path.from_uri(s["url"]).parent for s in steps if s["do"] == "load"
    }
    done = subprocess.run(
        [
            node_runtime.node_binary(),
            "--permission",
            *(f"--allow-fs-read={folder}/*" for folder in folders),
            "-e",
            _PAGE_JS,
        ],
        input=json.dumps({"tag": CARD_TAG, "cards": cards, "steps": steps}),
        capture_output=True,
        text=True,
        timeout=node_runtime.SPAWN_TIMEOUT_S,
        check=False,
        env={},
        cwd="/",
    )
    assert done.returncode == 0, done.stderr
    results: list[dict[str, Any]] = json.loads(done.stdout)
    return results


def error_of(config: Mapping[str, Any]) -> str | None:
    """What the dashboard shows in the card's place for *config*, or ``None``
    when the card takes it."""
    _, configured = visit(load(), configure(config))
    error: str | None = configured["error"]
    return error
