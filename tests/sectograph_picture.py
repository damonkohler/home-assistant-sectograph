"""Takes the README's picture of the card, docs/sectograph.png.

It loads the card in a headless Chromium as a dashboard does, on a page served
from 127.0.0.1, with an invented day: events, trips, an alarm, sun times and a
forecast. It fails when the card shows an error or prints a warning.

    uv run --group render python -m tests.sectograph_picture --roboto <folder>

The page gets the ``.js`` files of ``--folder`` (the repo's root unless given)
and nothing else, so a folder with only the installed files shows whether they
are enough. ``--roboto`` and ``--browser`` are those of
``tests.sectograph_fixture_render``.
"""

from __future__ import annotations

import argparse
import struct
import sys
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from tests.repo import CARD_FILE, REPO_ROOT
from tests.sectograph_card_page import CARD_TAG
from tests.sectograph_card_runtime import TIME_ZONE
from tests.sectograph_fixture_render import page_server

PICTURE = REPO_ROOT / "docs" / "sectograph.png"
CARD_WIDTH_PX = 412
# Pixels of the picture per CSS pixel, so it stays sharp on a phone.
SCALE = 2

DAY = datetime(2031, 5, 14, tzinfo=ZoneInfo(TIME_ZONE))


def at(hour: int, minute: int = 0) -> str:
    return (DAY + timedelta(hours=hour, minutes=minute)).isoformat()


NOW = at(9, 20)

EVENTS: dict[str, list[tuple[str, str, str]]] = {
    "calendar.home": [
        ("Morning run", at(6, 30), at(8)),
        ("Dentist", at(13, 15), at(14, 15)),
        ("Football practice", at(17, 15), at(19, 15)),
        ("Dinner with friends", at(19, 45), at(22)),
    ],
    "calendar.work": [
        ("Team meeting", at(9), at(11, 30)),
        ("Project review", at(14, 45), at(16, 15)),
    ],
}

CONFIG: dict[str, Any] = {
    "type": f"custom:{CARD_TAG}",
    "entities": list(EVENTS),
    "transit_entities": [
        {"entity": "sensor.dentist_leave_time", "name": "Ada"},
        {"entity": "sensor.football_leave_time", "name": "Bram"},
    ],
    "alarm_time_entity": "input_datetime.alarm",
    "alarm_switch_entity": "input_boolean.alarm",
    "weather_entity": "weather.home",
}


def _trip(leave: str, start: str, mode: str, duration: str) -> dict[str, Any]:
    return {
        "state": leave,
        "attributes": {
            "event_start_time": start,
            "travel_mode": mode,
            "travel_duration": duration,
        },
    }


STATES: dict[str, dict[str, Any]] = {
    "sun.sun": {
        "state": "above_horizon",
        "attributes": {
            "next_dawn": at(4, 45),
            "next_rising": at(5, 30),
            "next_setting": at(20, 15),
            "next_dusk": at(21),
        },
    },
    "sensor.dentist_leave_time": _trip(
        at(12, 45), at(13, 15), "drive", "30 min"
    ),
    "sensor.football_leave_time": _trip(
        at(16, 40), at(17, 15), "bicycle", "35 min"
    ),
    "input_datetime.alarm": {"state": "06:15:00", "attributes": {}},
    "input_boolean.alarm": {"state": "on", "attributes": {}},
    "weather.home": {
        "state": "sunny",
        "attributes": {"temperature_unit": "°C"},
    },
}

# Each hour's temperature, chance of rain and condition, from 9:00 on.
FORECAST = [
    (14, 0, "sunny"),
    (15, 0, "sunny"),
    (17, 0, "sunny"),
    (18, 5, "sunny"),
    (20, 10, "partlycloudy"),
    (21, 20, "partlycloudy"),
    (21, 45, "cloudy"),
    (19, 75, "rainy"),
    (17, 90, "rainy"),
    (16, 80, "rainy"),
    (15, 40, "cloudy"),
    (14, 20, "partlycloudy"),
    (13, 10, "clear-night"),
    (12, 5, "clear-night"),
    (11, 0, "clear-night"),
]

# Runs in the page with ``scene()``: loads the card, gives it the invented
# Home Assistant and waits until it has drawn the events.
PAGE_SCRIPT = """async (scene) => {
  await Promise.all([400, 500, 700].map(
    (w) => document.fonts.load(`${w} 12px Roboto`)));
  await import(scene.card);
  const card = document.createElement(scene.tag);
  card.setConfig(scene.config);
  card.hass = {
    connected: true,
    states: scene.states,
    callWS: async (message) => {
      const entity = message.target.entity_id;
      const events = scene.events[entity].map(
        ([summary, start, end]) => ({ summary, start, end }));
      return { response: { [entity]: { events } } };
    },
    connection: {
      subscribeMessage: async (callback) => {
        callback({ type: 'hourly', forecast: scene.forecast });
        return () => {};
      },
    },
  };
  document.body.replaceChildren(card);
  while (!card.renderRoot?.querySelector('.event')) {
    await new Promise((next) => setTimeout(next, 20));
  }
  await new Promise((next) => setTimeout(next, 300));
  const error = card.renderRoot.querySelector('.calendar-error');
  return error && error.textContent.trim();
}"""

STYLE = f"""
body {{ margin: 0; }}
{CARD_TAG} {{ display: block; width: {CARD_WIDTH_PX}px; }}
ha-card {{
  display: block;
  border-radius: 12px;
  background: #1c1c1c;
  color: #e1e1e1;
}}
.card-content {{ padding: 16px; }}
"""


def scene() -> dict[str, Any]:
    """What the page is handed."""
    return {
        "card": f"/{CARD_FILE}",
        "tag": CARD_TAG,
        "config": CONFIG,
        "states": {
            entity: {"entity_id": entity, **state}
            for entity, state in STATES.items()
        },
        "events": EVENTS,
        "forecast": [
            {
                "datetime": at(9 + hour),
                "temperature": temperature,
                "precipitation_probability": chance,
                "condition": condition,
            }
            for hour, (temperature, chance, condition) in enumerate(FORECAST)
        ],
    }


def without_metadata(png: bytes) -> bytes:
    """*png* with only the chunks that draw the image."""
    out, position = png[:8], 8
    while position < len(png):
        (length,) = struct.unpack(">I", png[position : position + 4])
        end = position + 12 + length
        if png[position + 4 : position + 8] in (
            b"IHDR",
            b"PLTE",
            b"tRNS",
            b"IDAT",
            b"IEND",
        ):
            out += png[position:end]
        position = end
    return out


def take(base: str, browser: Path | None = None) -> bytes:
    """The picture as PNG, of the card that the server at *base* serves."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        chromium = p.chromium.launch(
            executable_path=None if browser is None else str(browser),
            args=["--font-render-hinting=none"],
        )
        try:
            page = chromium.new_context(
                timezone_id=TIME_ZONE, device_scale_factor=SCALE
            ).new_page()
            problems: list[str] = []
            page.on(
                "console",
                lambda m: (
                    problems.append(m.text)
                    if m.type in ("error", "warning")
                    else None
                ),
            )
            page.clock.set_fixed_time(datetime.fromisoformat(NOW))
            page.goto(f"{base}/")
            error = page.evaluate(PAGE_SCRIPT, scene())
            if error or problems:
                raise RuntimeError(f"the card shows {error}; {problems}")
            # The card's own style sheet leaves these to Home Assistant.
            page.evaluate(
                """([tag, css]) => {
                  for (const root of [document.head,
                                      document.querySelector(tag).renderRoot]) {
                    const style = document.createElement('style');
                    style.textContent = css;
                    root.append(style);
                  }
                }""",
                [CARD_TAG, STYLE],
            )
            # The card draws its rings again for the dial's new width.
            page.wait_for_timeout(500)
            return without_metadata(
                page.locator("ha-card").screenshot(omit_background=True)
            )
        finally:
            chromium.close()


def main(argv: Sequence[str] | None = None) -> int:
    assert __doc__ is not None
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--roboto", type=Path, help="folder of Roboto files")
    parser.add_argument("--browser", type=Path, help="Chromium executable")
    parser.add_argument("--folder", type=Path, default=REPO_ROOT)
    parser.add_argument("--out", type=Path, default=PICTURE)
    args = parser.parse_args(argv)
    scripts = sorted(args.folder.glob("*.js"))
    with page_server(args.roboto, scripts) as base:
        picture = take(base, args.browser)
    args.out.write_bytes(picture)
    print(f"{args.out}: {len(picture) // 1000} kB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
