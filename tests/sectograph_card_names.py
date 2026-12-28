"""The names the sectograph card writes in its wedges, read offline.

``read`` takes each wedge of a frame with the lines it shows, and ``judge``
runs ``sectograph_card_names.mjs`` on them in node, which finds what is wrong
with a name by geometry. Offline the card estimates text widths, so ``judge``
does too: 0.55 em a character, whatever its weight.
"""

from __future__ import annotations

import json
import math
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from tests import node_runtime
from tests import sectograph_card_geometry as geo
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_trips as trips
from tests import test_sectograph_card_sun as sun

MODULE_PATH = Path(__file__).with_name("sectograph_card_names.mjs")
WEIGHTS = {"normal": 400, "bold": 700}
_JUDGE_JS = """
const { graphemes, judge } = await import(process.argv[1]);
let input = "";
for await (const chunk of process.stdin) input += chunk;
const width = (text, size) => graphemes(text).length * size * 0.55;
const out = JSON.parse(input).map((w) =>
  judge(w, w.lines.map((l) => ({ ...l, width: width(l.text, l.size) })), width));
// No process.exit(): node 24 now and then never returns from it.
process.stdout.write(JSON.stringify(out));
"""


def _style(frame: rt.Frame, el: rt.Element, name: str) -> str:
    """The value *el* has or inherits."""
    values = (frame.cascade.computed(e).value(name) for e in el.chain())
    return next((v.strip() for v in values if v), "")


def _line(frame: rt.Frame, el: rt.Element, center: geo.Point) -> dict[str, Any]:
    """One line of a name: a level or slanted ``.label``, or a ``.label-arc``
    on its track."""
    curved = "label-arc" in el.classes
    weight = _style(frame, el, "font-weight") or "normal"
    color = rt.parse_color(_style(frame, el, "fill" if curved else "color"))
    line = {
        "text": el.text(),
        "size": float(_style(frame, el, "font-size").removesuffix("px")),
        "weight": WEIGHTS.get(weight) or int(weight),
        "white": color == rt.WHITE,
    }
    if curved:
        (ref,) = (e.attrs["href"] for e in el.iter() if e.tag == "textpath")
        track = next(
            e for e in frame.root.iter() if e.attrs.get("id") == ref[1:]
        )
        [points] = geo.path_subpaths(track.attrs["d"])
        start, then, *_, end = (geo.dial_angle(center, p) for p in points)
        way = 1 if (then - start) % 360 < 180 else -1
        return {
            **line,
            "radius": math.dist(points[0], center),
            "from": start,
            "to": start + way * ((way * (end - start)) % 360),
        }
    box = el.chain()[1]
    pitch = float(_style(frame, el, "line-height").removesuffix("px"))
    m = geo.to_svg(box)
    # The box is as wide as its text, but for a px or so.
    left, top, wide = (float(box.attrs[k]) for k in ("x", "y", "width"))
    x, y = geo.apply(m, (left + wide / 2, top + pitch / 2))
    return {
        **line,
        "pitch": pitch,
        "x": x - center[0],
        "y": y - center[1],
        "angle": math.degrees(math.atan2(m[1], m[0])),
    }


def read(frame: rt.Frame) -> list[dict[str, Any]]:
    """Each event with a wedge, as the judge takes it, with the lines its
    wedge shows."""
    events = [w.element for w in frame.event_wedges]
    if not events:
        return []
    svg = geo.owning_svg(events[0])
    assert svg is not None
    cx, cy = center = geo.view_center(svg)

    def outline(path: rt.Element) -> list[geo.Point]:
        [points] = geo.path_subpaths(path.attrs["d"])
        return [(x - cx, y - cy) for x, y in points]

    drawn = [outline(geo.painted_paths(el)[0]) for el in events]
    cuts = [d for d, el in zip(drawn, events, strict=True) if _is_bar(el)]
    for el in events:
        cuts += [outline(e) for e in el.iter() if rt.MARKER_CLASS in e.classes]
    for icon in trips.travel_icons(frame):
        if "in-wedge" in icon.classes:
            x, y = trips.wedge_icon_middle(cx, sun.placed_angle(frame, icon))
            e = trips.WEDGE_ICON_PX / 2
            corners = ((-e, -e), (e, -e), (e, e), (-e, e))
            cuts.append([(x + dx, y + dy) for dx, dy in corners])
    for mark in frame.overflow_marks:
        (disc,) = (e for e in mark.iter() if e.tag == "circle")
        x, y, r = (float(disc.attrs[k]) for k in ("cx", "cy", "r"))
        turns = [math.radians(10 * k) for k in range(36)]
        cuts.append(
            [
                (x - cx + r * math.cos(t), y - cy + r * math.sin(t))
                for t in turns
            ]
        )
    return [
        {
            "title": rt.tooltip_of(el) or "",
            "active": "active" in el.classes,
            "polygon": polygon,
            "cuts": cuts,
            "lines": [
                _line(frame, e, center)
                for e in el.iter()
                if e.classes & {"label", "label-arc"}
            ],
        }
        for el, polygon in zip(events, drawn, strict=True)
        if not _is_bar(el)
    ]


def _is_bar(event: rt.Element) -> bool:
    return "bar" in event.classes


def judge(wedges: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """For each of *wedges*, how its name shows and what is wrong with it (see
    the module)."""
    node = [node_runtime.node_binary(), "--input-type=module", "-e"]
    proc = subprocess.run(
        [*node, _JUDGE_JS, MODULE_PATH.as_uri()],
        input=json.dumps(wedges),
        capture_output=True,
        text=True,
        timeout=node_runtime.SPAWN_TIMEOUT_S,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    found: list[dict[str, Any]] = json.loads(proc.stdout)
    return found
