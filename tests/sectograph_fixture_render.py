"""Runs the browser fixture render of the sectograph card.

``tests/sectograph_fixture_render.mjs`` measures the card's layout in a real
browser page, which the offline tests cannot do. This command serves a blank
page and the vendored Lit from this repo on a free port of 127.0.0.1, opens
the page in a headless Chromium in the Europe/Berlin time zone, hands the
module the card and the fixtures (``sectograph_card_fixtures``) and prints
every check that failed. Server and browser stop when the command ends.

    uv run --group render python -m tests.sectograph_fixture_render \\
        --roboto <folder>

It uses the Chromium that Playwright has installed (``playwright install
chromium``), or the one ``--browser`` names. The fixtures are tuned to
Roboto, the font Home Assistant draws the card in, which is not in this repo:
``--roboto`` names a folder holding ``Roboto-Regular.woff2`` (and
``-Medium``, ``-Bold``), such as ``hass_frontend/static/fonts/roboto`` of the
``home-assistant-frontend`` Python package. Without it the page falls back to
another font, and the label checks of the closely tuned fixtures fail.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_runtime as rt
from tests.repo import REPO_ROOT

MODULE_PATH = Path(__file__).with_name("sectograph_fixture_render.mjs")
LIT_PATH = REPO_ROOT / "lit-core-3.3.3.min.js"
ROBOTO_WEIGHTS = {"Regular": 400, "Medium": 500, "Bold": 700}

_LABELS = fx.RADIAL_FIXTURES + fx.ARC_FIXTURES + fx.WRAP_FIXTURES
_WEATHER = fx.WEATHER_FIXTURES + fx.MARK_FIXTURES
_SUN = fx.RIM_FIXTURES + fx.GUTTER_FIXTURES
_TRAVEL = fx.TRAVEL_FIXTURES + fx.ALARM_FIXTURES
_RINGS = tuple(
    f for f in fx.ALL_FIXTURES if f not in _SUN + _TRAVEL + _LABELS + _WEATHER
)

# The render in parts, each on a page of its own. The module takes the font
# of a hidden label from the first label the page shows, so the same card
# leads every group. The weather cards stay together: some of their checks
# need one card of several to exercise them.
GROUPS: dict[str, tuple[fx.Fixture, ...]] = {
    "rings": _RINGS,
    "sun": (_RINGS[0], *_SUN),
    "travel": (_RINGS[0], *_TRAVEL),
    "labels": (_RINGS[0], *_LABELS),
    "weather": (_RINGS[0], *_WEATHER),
}

# Runs in the page, with ``render_options()`` as its argument.
PAGE_SCRIPT = """async (o) => {
  await Promise.all([400, 700].map((w) => document.fonts.load(`${w} 12px Roboto`)));
  const url = URL.createObjectURL(
    new Blob([o.moduleSource], { type: 'text/javascript' }));
  try {
    const mod = await import(url);
    return await mod.run({
      cardSource: o.cardSource, fixtures: o.fixtures, litUrl: o.litUrl });
  } finally {
    URL.revokeObjectURL(url);
  }
}"""


def render_options(
    fixtures: Sequence[fx.Fixture] = fx.ALL_FIXTURES,
    card: Path = rt.CARD_PATH,
) -> dict[str, Any]:
    """What the page is handed: the module, the card and the fixtures."""
    return {
        "moduleSource": MODULE_PATH.read_text(encoding="utf-8"),
        "cardSource": card.read_text(encoding="utf-8"),
        "fixtures": [f.render_payload() for f in fixtures],
        "litUrl": f"/{LIT_PATH.name}",
    }


def _page(fonts: Sequence[str]) -> str:
    faces = "".join(
        f"@font-face {{ font-family: Roboto; font-weight: {weight}; "
        f"src: url(/Roboto-{name}.woff2) format('woff2'); }}\n"
        for name, weight in ROBOTO_WEIGHTS.items()
        if f"Roboto-{name}.woff2" in fonts
    )
    return (
        '<!doctype html>\n<meta charset="utf-8">\n'
        "<title>Sectograph fixtures</title>\n"
        f"<style>\n{faces}"
        "body { font-family: Roboto, sans-serif; }\n</style>\n"
    )


@contextmanager
def page_server(
    roboto: Path | None = None, scripts: Sequence[Path] = (LIT_PATH,)
) -> Iterator[str]:
    """Serves the page, *scripts* (Lit unless given) and the Roboto files of
    *roboto*, and nothing else, on a free port of 127.0.0.1; yields the base
    URL."""
    files = {
        f"/{script.name}": ("text/javascript", script.read_bytes())
        for script in scripts
    }
    if roboto is not None:
        for name in ROBOTO_WEIGHTS:
            font = roboto / f"Roboto-{name}.woff2"
            if font.is_file():
                files[f"/{font.name}"] = ("font/woff2", font.read_bytes())
    page = _page([path[1:] for path in files])
    files["/"] = ("text/html", page.encode())

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            kind, body = files.get(self.path, ("text/plain", b"not found"))
            self.send_response(200 if self.path in files else 404)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def failures(results: dict[str, Any]) -> list[str]:
    """One line for each thing that kept the module's *results* from ok."""
    lines = [f"inconclusive: {text}" for text in results["inconclusive"]]
    for fixture in results["fixtures"]:
        for area, checks in fixture.items():
            if not isinstance(checks, dict):
                continue
            for name, check in checks.items():
                if isinstance(check, dict) and check.get("status") == "fail":
                    detail = "; ".join(str(d) for d in check["detail"])
                    lines.append(f"{fixture['id']}: {area}.{name}: {detail}")
    return lines


def render(
    base: str, options: dict[str, Any], browser: Path | None = None
) -> dict[str, Any]:
    """The module's results for *options*, from a headless Chromium."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        # Unhinted text has fractional glyph widths, as on a screen of a
        # high resolution; hinted text rounds each glyph to whole pixels.
        chromium = p.chromium.launch(
            executable_path=None if browser is None else str(browser),
            args=["--font-render-hinting=none"],
        )
        try:
            page = chromium.new_context(timezone_id=rt.TIME_ZONE).new_page()
            page.goto(f"{base}/")
            results: dict[str, Any] = page.evaluate(PAGE_SCRIPT, options)
            return results
        finally:
            chromium.close()


def main(argv: Sequence[str] | None = None) -> int:
    assert __doc__ is not None
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--group",
        choices=GROUPS,
        action="append",
        help="render only this group of fixtures (may repeat; default all)",
    )
    parser.add_argument("--roboto", type=Path, help="folder of Roboto files")
    parser.add_argument("--browser", type=Path, help="Chromium executable")
    parser.add_argument("--card", type=Path, default=rt.CARD_PATH)
    parser.add_argument("--json", type=Path, help="write the results here")
    args = parser.parse_args(argv)
    if args.roboto and not (args.roboto / "Roboto-Regular.woff2").is_file():
        parser.error(f"{args.roboto} holds no Roboto-Regular.woff2")
    out: dict[str, Any] = {}
    ok = True
    with page_server(args.roboto) as base:
        for name in args.group or GROUPS:
            results = render(
                base, render_options(GROUPS[name], args.card), args.browser
            )
            out[name] = results
            ok = ok and results["ok"]
            print(
                f"{name}: {len(results['fixtures'])} fixtures, "
                f"{'ok' if results['ok'] else 'FAILED'}"
            )
            for line in failures(results):
                print(f"  {line}")
    if args.json:
        args.json.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
