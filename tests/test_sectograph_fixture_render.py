"""The browser fixture render (``tests/sectograph_fixture_render.mjs``), offline.

The module checks the card's layout in a real browser. Nothing here starts a
browser or runs the module there: these parse the module (``node --check``)
and the page script of ``sectograph_fixture_render``, start its local page
server, and check the fixture list the module is handed against
``sectograph_card_terms``.

The module's pure parts run here in node against geometry worked out by
hand or in closed form: the layout simulator that merges and moves the
travel icons (``travelLayout``), the one that also knows the alarm icon
(``edgeLayout``), the box-reach helper of the gutter checks, the fake
connection and the readers of the weather marks. The judge of the names runs
on every fixture in ``test_sectograph_card_labels.py``.

The module names its checks in lists (``RING_CHECKS`` and so on); ``CHECKS``
pins them.
"""

from __future__ import annotations

import dataclasses
import json
import math
import re
import subprocess
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from tests import node_runtime
from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_marks as weather_marks
from tests import sectograph_card_mdi as mdi
from tests import sectograph_card_names as names
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_terms as terms
from tests import sectograph_card_trips as card_trips
from tests import sectograph_fixture_render as fr
from tests.repo import REPO_ROOT

# The module's lists of checks by the group it reports them in.
CHECKS = {
    "rings": [
        "midnight_arrows",
        "overlaps",
        "overflow_marks",
        "ring_band",
        "wedges",
        "sun_markers",
    ],
    "sun_rim": ["sun_icons"],
    "look": ["ink", "center", "numerals"],
    "travel": [
        "cover",
        "icons",
        "in_wedge",
        "merges_and_moves",
        "details",
        "excluded",
    ],
    "labels": ["names", "late_font", "scaled", "whole_px"],
    "gutter": ["edge_icons", "gutter", "upright"],
    "alarm": ["icon", "no_icon", "moves"],
    "marks": ["marks", "left_out", "read_out"],
}


def node_check(path: Path) -> subprocess.CompletedProcess[str]:
    """``node --check``: parse *path* as a module or script, run nothing."""
    return subprocess.run(
        [node_runtime.node_binary(), "--check", str(path)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={"TZ": rt.TIME_ZONE},
        cwd="/",
    )


@pytest.fixture(scope="module")
def options() -> dict[str, Any]:
    return fr.render_options()


def test_the_module_parses_as_an_es_module(tmp_path: Path) -> None:
    """The module parses; a copy with a syntax error does not (so the check
    can fail)."""
    assert node_check(fr.MODULE_PATH).returncode == 0
    broken = tmp_path / "broken.mjs"
    broken.write_text(
        fr.MODULE_PATH.read_text(encoding="utf-8") + "\nexport const = ;\n",
        encoding="utf-8",
    )
    assert node_check(broken).returncode != 0


def test_the_module_is_self_contained_and_exports_run() -> None:
    """No static import and no URL: it runs from a Blob URL in the page. It
    exports ``run``."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    assert not re.search(r"^\s*import[\s{*'\"]", source, flags=re.M)
    assert not re.search(r"\bfrom\s*[\"']", source)
    # The SVG and XHTML namespace names are identifiers, never fetched.
    urls = set(re.findall(r"https?://[^\s\"'`]+", source))
    assert urls <= {
        "http://www.w3.org/2000/svg",
        "http://www.w3.org/1999/xhtml",
    }
    assert re.search(r"^export async function run\(", source, flags=re.M)


def test_the_page_script_parses(tmp_path: Path) -> None:
    script = tmp_path / "page.js"
    script.write_text(f"({fr.PAGE_SCRIPT});\n", encoding="utf-8")
    assert node_check(script).returncode == 0


def test_the_options_hold_the_module_and_the_repo_card(
    options: dict[str, Any],
) -> None:
    assert options["moduleSource"] == fr.MODULE_PATH.read_text(encoding="utf-8")
    assert options["cardSource"] == rt.CARD_PATH.read_text(encoding="utf-8")
    assert options["namesSource"] == names.MODULE_PATH.read_text(
        encoding="utf-8"
    )
    assert options["litUrl"] == f"/{fr.LIT_PATH.name}"
    assert json.loads(json.dumps(options)) == options


def _get(url: str) -> tuple[int, str, bytes]:
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            url, timeout=10
        ) as r:
            return r.status, r.headers.get_content_type(), r.read()
    except urllib.error.HTTPError as e:
        with e:
            return e.code, e.headers.get_content_type(), e.read()


def test_the_page_server_serves_the_page_lit_and_the_fonts_only(
    tmp_path: Path,
) -> None:
    """It holds a blank page, the vendored Lit and the Roboto files it was
    given, nothing else of the repo or the disk, and is gone after use."""
    (tmp_path / "Roboto-Regular.woff2").write_bytes(b"regular")
    (tmp_path / "Other.woff2").write_bytes(b"other")
    with fr.page_server(roboto=tmp_path) as base:
        status, kind, body = _get(f"{base}/")
        assert (status, kind) == (200, "text/html")
        assert b"Roboto-Regular.woff2" in body
        assert b"Roboto-Bold.woff2" not in body
        assert _get(f"{base}/{fr.LIT_PATH.name}") == (
            200,
            "text/javascript",
            fr.LIT_PATH.read_bytes(),
        )
        assert _get(f"{base}/Roboto-Regular.woff2") == (
            200,
            "font/woff2",
            b"regular",
        )
        for path in (
            "sectograph-card.js",
            "Other.woff2",
            "tests/../pyproject.toml",
            "../pyproject.toml",
        ):
            assert _get(f"{base}/{path}")[0] == 404, path
    with pytest.raises(urllib.error.URLError):
        _get(f"{base}/")


def test_the_render_groups_hold_every_fixture_once() -> None:
    ids = [f.id for group in fr.GROUPS.values() for f in group]
    assert sorted(ids) == sorted(f.id for f in fx.ALL_FIXTURES)


@pytest.mark.parametrize(
    ("results", "want"),
    [
        ({"ok": True, "inconclusive": [], "fixtures": []}, []),
        (
            {
                "ok": False,
                "inconclusive": ["no font"],
                "fixtures": [
                    {
                        "id": "a_card",
                        "rings": {
                            "wedges": {"status": "fail", "detail": ["x", "y"]},
                            "overlaps": {"status": "pass", "detail": []},
                        },
                        "labels": {
                            "names": {"status": "not exercised", "detail": []}
                        },
                    }
                ],
            },
            ["inconclusive: no font", "a_card: rings.wedges: x; y"],
        ),
    ],
    ids=["clean", "one_failed_check"],
)
def test_the_report_names_what_failed(
    results: dict[str, Any], want: list[str]
) -> None:
    assert fr.failures(results) == want


def test_the_fixture_list_holds_every_ring_fixture(
    options: dict[str, Any],
) -> None:
    """Every ring fixture is in the list, once, with the fields the module
    reads."""
    fixtures = options["fixtures"]
    ids = [f["id"] for f in fixtures]
    assert len(ids) == len(set(ids))
    assert {f.id for f in fx.RING_FIXTURES} <= set(ids)
    assert {f["about"] for f in fixtures} >= {f.about for f in fx.RING_FIXTURES}
    for f in fixtures:
        assert {"config", "calendars", "states", "frames", "expect"} <= set(f)
        assert set(f["expect"]) == {
            "events",
            "stretches",
            "transit",
            "sun",
            "travel",
            "alarm",
            "marks",
        }
        assert f["config"]["entities"] == list(f["calendars"])


def _calendars(payload: dict[str, Any]) -> tuple[rt.Calendar, ...]:
    return tuple(
        rt.Calendar(
            entity,
            tuple(
                rt.Event(e["summary"], e["start"], e["end"])
                for e in cal["events"]
            ),
            fails=cal["fails"],
        )
        for entity, cal in payload["calendars"].items()
    )


def test_every_fixture_time_is_a_berlin_instant_on_the_dial_day(
    options: dict[str, Any],
) -> None:
    """Each event and frame is an ISO datetime with Europe/Berlin's offset
    at that instant; each frame lies on 2031-02-12, but those of the two
    weather fixtures built for the daylight-saving change days, which lie
    on those days."""
    change_days = {
        fx.WEATHER_FALL_BACK.id: fx.FALL_DAY_ISO,
        fx.WEATHER_SPRING_FORWARD.id: fx.SPRING_DAY_ISO,
    }
    bad = []
    for f in options["fixtures"]:
        times = [
            t
            for cal in f["calendars"].values()
            for e in cal["events"]
            for t in (e["start"], e["end"])
        ] + f["frames"]
        for text in times:
            instant = datetime.fromisoformat(text)
            if instant.utcoffset() != instant.astimezone(fx.ZONE).utcoffset():
                bad.append(f"{f['id']}: {text}")
        day = change_days.get(f["id"], "2031-02-12")
        if any(not t.startswith(f"{day}T") for t in f["frames"]):
            bad.append(f"{f['id']}: frames {f['frames']}")
    assert bad == []


def test_every_expectation_follows_the_placement(
    options: dict[str, Any],
) -> None:
    """The ring, overflow flag and stretches each fixture expects are the
    placement of the fixture's own calendars, recomputed here."""
    wrong = []
    for f in options["fixtures"]:
        placement = terms.place(_calendars(f))
        expected = [
            {"summary": t.summary, "ring": r, "overflow": r is None}
            for t, r in zip(placement.ordered, placement.rings, strict=True)
        ]
        got = [
            {k: e[k] for k in ("summary", "ring", "overflow")}
            for e in f["expect"]["events"]
        ]
        if got != expected:
            wrong.append(f"{f['id']}: {got} != {expected}")
        stretches = [[t.summary for t in s] for s in placement.stretches()]
        if f["expect"]["stretches"] != stretches:
            wrong.append(f"{f['id']}: stretches {f['expect']['stretches']}")
    assert wrong == []


def test_the_fixture_list_holds_the_sun_and_pin_edge_fixtures(
    options: dict[str, Any],
) -> None:
    """The sun fixtures (a 4-ring stack spanning sunrise and sunset among them)
    and the pin-edge fixtures reach the browser render. Each sun fixture holds
    a valid ``sun.sun`` and expects the dial day's sunrise and sunset; no other
    fixture expects sun markers."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    assert {f.id for f in fx.PIN_EDGE_FIXTURES} <= set(fixtures)
    sun_ids = {f.id for f in fx.SUN_FIXTURES}
    assert sun_ids <= set(fixtures)
    assert "a 4-ring stack spanning sunrise and sunset" in {
        fixtures[i]["about"] for i in sun_ids
    }
    for fid, f in fixtures.items():
        if fid not in sun_ids:
            assert f["expect"]["sun"] is None, fid
            continue
        sun = f["states"][fx.SUN_ENTITY]["attributes"]
        assert {"next_rising", "next_setting"} <= set(sun)
        expect = f["expect"]["sun"]
        for kind, attr in (("rise", "next_rising"), ("set", "next_setting")):
            truth = datetime.fromisoformat(expect[kind])
            shown = datetime.fromisoformat(sun[attr])
            assert truth.date() == datetime.fromisoformat(f["frames"][0]).date()
            gap = (shown - truth).total_seconds()
            # The attribute is today's time, or tomorrow's once it passed.
            assert abs(gap) < 60 or abs(gap - 86400) < 300, (fid, kind)


def test_the_module_is_tracked_by_git() -> None:
    """``tests/*.mjs`` is outside the allowlist ``.gitignore``; the module
    is re-included."""
    result = subprocess.run(
        [
            "git",
            "-C",
            str(REPO_ROOT),
            "check-ignore",
            "-q",
            "tests/sectograph_fixture_render.mjs",
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 1, "the fixture-render module is ignored"


# ---------------------------------------------------------------------------
# The sun icons and the day/night rim
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("group", CHECKS)
def test_the_module_reports_its_checks(group: str) -> None:
    """The module exports each list, reports its checks per fixture under its
    group and counts a failed one against ``ok``."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    lists = {
        tuple(json.loads(m))
        for m in re.findall(
            r"^export const [A-Z_]+_CHECKS = (\[.*?\]);", source, flags=re.M
        )
    }
    assert lists == {tuple(checks) for checks in CHECKS.values()}
    assert re.search(rf"^\s*{group}: \w+\.checks,$", source, flags=re.M)
    counted = re.search(r"\[(r\.rings, [^\]]*)\]", source)
    assert counted and f"r.{group}" in counted.group(1).split(", ")


def test_the_module_looks_for_the_same_icons_as_the_offline_tests() -> None:
    """The module's ``SUN_ICONS`` gives each marker kind the icon name and
    ``@mdi/js`` path ``tests/sectograph_card_mdi.py`` gives it, byte for byte,
    so a swapped or cross-paired entry fails."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    block = re.search(r"\nconst SUN_ICONS = \{\n(.*?)\n\};\n", source, re.S)
    assert block, "the module has no SUN_ICONS object"
    entries = re.findall(
        r'^  (\w+): \{\n    name: "([^"]*)",\n    label: "[^"]*",\n'
        r'    path: "([^"]*)",\n  \},$',
        block.group(1),
        re.M,
    )
    assert {kind: (name, path) for kind, name, path in entries} == (
        mdi.SUN_ICONS
    )
    assert len(entries) == len(mdi.SUN_ICONS)


RIM_ABOUT = {
    "before dawn",
    "within dawn twilight",
    "day",
    "within dusk twilight",
    "night",
    "missing dawn/dusk",
    "invalid rising",
    "`show_sun: false`",
}
_SKY_ATTRIBUTES = (
    ("dawn", "next_dawn"),
    ("rise", "next_rising"),
    ("set", "next_setting"),
    ("dusk", "next_dusk"),
)


def test_the_fixture_list_holds_the_rim_fixtures(
    options: dict[str, Any],
) -> None:
    """The rim fixtures and a 280 px dial, each naming what its rim must show,
    each with a wedge, a label and a transit wedge for the rim to stay clear
    of. A gradient fixture's times are in order on the dial day, and
    ``sun.sun`` reads as at the fixture's instant: a time already passed names
    tomorrow's."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    # The travel fixtures carry a coloured rim too, for the travel icons'
    # cover and contrast.
    rims = {f.id: f.rim for f in fx.ALL_FIXTURES if f.rim is not None}
    assert {f.id for f in fx.RIM_FIXTURES} <= set(rims)
    rim = {fid: fixtures[fid] for fid in rims}
    assert {f["about"] for f in rim.values()} >= RIM_ABOUT
    assert {r.mode for r in rims.values()} == set(fx.RIM_MODES)
    assert any(f.get("width") == 280 for f in rim.values())
    for fid, f in rim.items():
        expect = dataclasses.asdict(rims[fid])
        assert f["expect"]["transit"], fid
        assert any(e["summary"] for e in f["expect"]["events"]), fid
        if expect["mode"] == "none":
            assert f["expect"]["sun"] is None, fid
        if expect["mode"] != "gradient":
            continue
        now = datetime.fromisoformat(f["frames"][0])
        times = [datetime.fromisoformat(expect[k]) for k, _ in _SKY_ATTRIBUTES]
        assert times == sorted(times), fid
        attrs = f["states"][fx.SUN_ENTITY]["attributes"]
        for (key, attr), truth in zip(_SKY_ATTRIBUTES, times, strict=True):
            assert truth.date() == now.date(), (fid, key)
            shown = (
                datetime.fromisoformat(attrs[attr]) - truth
            ).total_seconds()
            if truth < now:
                assert abs(shown - 86400) < 300, (fid, key)
            else:
                assert abs(shown) < 60, (fid, key)


# ---------------------------------------------------------------------------
# The travel icons
# ---------------------------------------------------------------------------


def test_the_module_looks_for_the_same_travel_icons_as_the_offline_tests() -> (
    None
):
    """The module's ``TRAVEL_ICONS`` holds the icon names and ``@mdi/js`` paths
    ``tests/sectograph_card_mdi.py`` holds, byte for byte, and its generic icon
    is the same."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    block = re.search(r"\nconst TRAVEL_ICONS = \{\n(.*?)\n\};\n", source, re.S)
    assert block, "the module has no TRAVEL_ICONS object"
    entries = re.findall(r'^  "([^"]+)": "([^"]*)",$', block.group(1), re.M)
    assert dict(entries) == mdi.TRAVEL_ICON_PATHS
    assert len(entries) == len(mdi.TRAVEL_ICON_PATHS)
    assert f'const TRAVEL_GENERIC = "{mdi.GENERIC_TRAVEL}";' in source


def test_the_rim_render_hides_the_travel_icons() -> None:
    """The rim's colours and footprint are read with every other dial painter
    hidden, the travel icons included, so an icon on the rim never reads as rim
    colour."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    block = re.search(r"\nconst RIM_HIDE = \[\n(.*?)\n\];\n", source, re.S)
    assert block
    hidden = re.findall(r'^  "([^"]+)",$', block.group(1), re.M)
    assert ".travel-icon" in hidden
    assert {".sun-marker", ".event", ".hour"} <= set(hidden)


def test_the_fixture_list_holds_the_travel_fixtures(
    options: dict[str, Any],
) -> None:
    """Every travel fixture (a 280 px dial among them) is in the list with a
    coloured rim, both sun icons and its trips; every card with
    ``transit_entities`` names its trips (in configuration order) and the
    sensors that add none, and its transit windows are its trips'; a card
    without them expects none."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    assert {f.id for f in fx.TRAVEL_FIXTURES} <= set(fixtures)
    assert any(fixtures[f.id].get("width") == 280 for f in fx.TRAVEL_FIXTURES)
    by_id = {f.id: f for f in fx.ALL_FIXTURES}
    for fid, f in fixtures.items():
        fixture = by_id[fid]
        travel = f["expect"]["travel"]
        if not fixture.transit_entities:
            assert travel is None, fid
            continue
        for got, trip in zip(travel["trips"], fixture.shown_trips, strict=True):
            assert got.items() >= trip.payload().items()
        assert [t["leave"] for t in f["expect"]["transit"]] == [
            t.leave_raw for t in fixture.shown_trips
        ]
        shown = {t.entity_id for t in fixture.shown_trips}
        assert [e["entity"] for e in travel["excluded"]] == [
            e for e in fixture.transit_entities if e not in shown
        ]
    for fixture in fx.TRAVEL_FIXTURES:
        f = fixtures[fixture.id]
        assert fixture.rim is not None, fixture.id
        assert fixture.rim.mode == "gradient", fixture.id
        assert f["expect"]["sun"] is not None, fixture.id
        assert f["expect"]["travel"]["trips"], fixture.id
    excluded = fixtures[fx.TRAVEL_EXCLUDED.id]["expect"]["travel"]["excluded"]
    assert [e["leave_clock"] for e in excluded] == ["11:11", "13:13", None]


# The layout simulator (``travelLayout``) and box separation, run in node on
# boxes as a 380 px dial lays out a 14 px icon at the rim (its center 181
# px from the dial's), with a sun icon of the same box.
_LAYOUT_JS = r"""
const mod = await import(process.argv[1]);
let input = "";
for await (const chunk of process.stdin) input += chunk;
const { cases, side, radius } = JSON.parse(input);
const half = side / 2;
const box = (deg) => {
  const r = (deg * Math.PI) / 180;
  const c = Math.cos(r), s = Math.sin(r);
  return [[-half, -(radius + half)], [half, -(radius + half)],
          [half, -(radius - half)], [-half, -(radius - half)]]
    .map(([x, y]) => [x * c - y * s, x * s + y * c]);
};
const out = cases.map(({ trips, suns }) => {
  const layout = mod.travelLayout(
    trips,
    suns.map((a) => ({ kind: "sun", angle: a, box: box(a) })),
    { box: box(0), at: 0 },
  );
  return layout.map((g) => ({
    keys: g.trips.map((t) => t.key).sort(),
    angle: g.angle,
    dir: g.moved ? g.moved.dir : 0,
    gaps: suns.map((a) => mod.separation(box(g.angle), box(a))),
  }));
});
const pairs = [[0, 0], [0, 4], [0, 4.5], [0, 10]].map(([a, b]) =>
  mod.separation(box(a), box(b)));
process.stdout.write(JSON.stringify({ out, pairs }), () => process.exit(0));
"""

SUNRISE_DEG = 112.7415
_ICON_PX = 14.0
_RIM_RADIUS_PX = 181.0


def _trip(
    key: str, anchor: float, leave: float | None = None
) -> dict[str, Any]:
    return {
        "key": key,
        "anchor": anchor,
        "leave": anchor if leave is None else leave,
    }


_LAYOUT_CASES: list[tuple[str, list[dict[str, Any]], list[float], list[dict[str, Any]]]] = [
    (
        "chain_merges_at_first_anchor",
        [_trip("a", 150.0), _trip("b", 153.0), _trip("c", 156.0)],
        [],
        [{"keys": ["a", "b", "c"], "angle": 150.0, "dir": 0}],
    ),
    (
        "apart_stay_apart",
        [_trip("a", 150.0), _trip("b", 160.0)],
        [],
        [{"keys": ["a"], "angle": 150.0, "dir": 0}, {"keys": ["b"], "angle": 160.0, "dir": 0}],
    ),
    (
        "tie_moves_later",
        [_trip("a", 318.5)],
        [318.5],
        [{"keys": ["a"], "dir": 1}],
    ),
    (
        "before_moves_earlier",
        [_trip("a", 110.25)],
        [SUNRISE_DEG],
        [{"keys": ["a"], "dir": -1}],
    ),
    (
        "moved_lands_on_another_and_merges",
        [_trip("a", 113.0), _trip("b", 119.5)],
        [SUNRISE_DEG],
        [{"keys": ["a", "b"], "dir": 1}],
    ),
    (
        "close_either_side_merge_then_move_earlier",
        [_trip("a", 112.0), _trip("b", 113.5)],
        [SUNRISE_DEG],
        [{"keys": ["a", "b"], "dir": -1}],
    ),
    (
        "apart_either_side_move_apart",
        [_trip("a", 109.75), _trip("b", 115.75)],
        [SUNRISE_DEG],
        [{"keys": ["a"], "dir": -1}, {"keys": ["b"], "dir": 1}],
    ),
    (
        "earliest_leave_sets_the_anchor",
        [_trip("q", 0.75, leave=0.75), _trip("p", 0.0, leave=-2.5)],
        [],
        [{"keys": ["p", "q"], "angle": 0.0, "dir": 0}],
    ),
]  # fmt: skip


def _run_layout() -> dict[str, Any]:
    payload = {
        "cases": [{"trips": t, "suns": s} for _, t, s, _ in _LAYOUT_CASES],
        "side": _ICON_PX,
        "radius": _RIM_RADIUS_PX,
    }
    result = subprocess.run(
        [
            node_runtime.node_binary(),
            "--input-type=module",
            "-e",
            _LAYOUT_JS,
            fr.MODULE_PATH.as_uri(),
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={"TZ": rt.TIME_ZONE},
        cwd="/",
    )
    assert result.returncode == 0, result.stderr
    loaded: dict[str, Any] = json.loads(result.stdout)
    return loaded


@pytest.fixture(scope="module")
def layout_run() -> dict[str, Any]:
    return _run_layout()


def test_box_separation_reads_overlap_and_distance(
    layout_run: dict[str, Any],
) -> None:
    """The instrument: two 14 px boxes at the same place overlap by their
    width; 4 and 4.5 degrees apart they still overlap (at 4.5 degrees the
    centers are 14.2 px apart, but the turned boxes' inner corners meet);
    10 degrees apart they are 16.38 px apart. The figures were checked by
    dense boundary sampling and point-in-polygon tests, sharing no code
    with the module."""
    same, four, four_half, ten = layout_run["pairs"]
    assert same == pytest.approx(-_ICON_PX, abs=0.01)
    assert four < 0
    assert four_half < 0
    assert ten == pytest.approx(16.383, abs=0.01)


@pytest.mark.parametrize(
    "index", range(len(_LAYOUT_CASES)), ids=[c[0] for c in _LAYOUT_CASES]
)
def test_the_layout_simulator_merges_and_moves_icons(
    layout_run: dict[str, Any], index: int
) -> None:
    """The rules, as the browser render's simulator applies them: merge groups
    form at the anchors before any move, through chains, at the earliest trip's
    anchor (by leave time, so a trip from the day before at 00:00 leads); an
    icon on a sun icon moves away from it, later on a tie, until the boxes part
    by at most a hair (here 0.01 px, within the 1 px allowed); a moved icon
    that lands on another merges with it, and the merged icon moves again."""
    _, _, _, expected = _LAYOUT_CASES[index]
    got = layout_run["out"][index]
    assert [g["keys"] for g in got] == [e["keys"] for e in expected]
    for g, e in zip(got, expected, strict=True):
        assert g["dir"] == e["dir"]
        if "angle" in e:
            assert g["angle"] == pytest.approx(e["angle"], abs=1e-6)
        if g["dir"]:
            assert all(0 < gap <= 0.01 for gap in g["gaps"] if gap > -1), g
            assert min(g["gaps"]) > 0, g


# ---------------------------------------------------------------------------
# The gutter
# ---------------------------------------------------------------------------

_GUTTER_ABOUT = {
    "a sun icon at 00:00, travel icons merged and moved beside it, on a "
    "380 px dial",
    "a sun icon at 00:00, travel icons merged and moved beside it, on a "
    "280 px dial",
    "a sun icon at 23:59, travel icons merged and moved beside it, on a "
    "380 px dial",
    "a sun icon at 23:59, travel icons merged and moved beside it, on a "
    "280 px dial",
    "`show_sun: false` on a 380 px dial",
    "`show_sun: false` on a 280 px dial",
}


def test_the_fixture_list_holds_the_gutter_fixtures(
    options: dict[str, Any],
) -> None:
    """380 and 280 px dials with a sun icon at 00:00 and one at 23:59 (the
    other sun time Berlin's, ``sun.sun`` true to both, a rim that switches at
    them), the same card with `show_sun: false` (no sun icons, an uncoloured
    dial), each with two trips and a ring-0 wedge under every numeral but 0."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    gutter = {f.id: fixtures[f.id] for f in fx.GUTTER_FIXTURES}
    rims = {f.id: f.rim for f in fx.GUTTER_FIXTURES}
    assert {f["about"] for f in gutter.values()} == _GUTTER_ABOUT
    seams = {
        (f.get("width"), f["expect"]["sun"] and f["expect"]["sun"]["rise"])
        for f in gutter.values()
    }
    assert seams == {
        (None, fx.GUTTER_SUNRISE),
        (280, fx.GUTTER_SUNRISE),
        (None, fx.SUNRISE),
        (280, fx.SUNRISE),
        (None, None),
        (280, None),
    }
    for fid, f in gutter.items():
        assert len(f["expect"]["travel"]["trips"]) == 2, fid
        assert len(f["expect"]["transit"]) == 2, fid
        long_day = [
            e
            for e in f["expect"]["events"]
            if e["summary"] == "Fixture Long Day"
        ]
        assert [e["ring"] for e in long_day] == [0], fid
        start = datetime.fromisoformat(long_day[0]["start"])
        end = datetime.fromisoformat(long_day[0]["end"])
        assert (start.hour, start.minute) < (1, 0), fid
        assert (end.hour, end.minute) > (23, 0), fid
        sun = f["expect"]["sun"]
        rim = rims[fid]
        assert rim is not None, fid
        if sun is None:
            assert f["config"]["show_sun"] is False, fid
            assert rim.mode == "none", fid
            continue
        assert {sun["rise"], sun["set"]} & {
            fx.GUTTER_SUNRISE,
            fx.GUTTER_SUNSET,
        }, fid
        assert (rim.mode, rim.rise, rim.set) == (
            "switch",
            sun["rise"],
            sun["set"],
        ), fid
    rise = datetime.fromisoformat(fx.GUTTER_SUNRISE)
    sunset = datetime.fromisoformat(fx.GUTTER_SUNSET)
    assert (rise.hour, rise.minute) == (0, 0)
    assert (sunset.hour, sunset.minute) == (23, 59)


def _gutter_layout(fixture: fx.Fixture, radius: float) -> list[dict[str, Any]]:
    """The browser render's travel simulator on *fixture*'s trips and sun
    icons, with 14 px boxes centered *radius* from the center."""
    assert fixture.sun is not None
    trips = [_trip(t.leave_clock, t.anchor) for t in fixture.shown_trips]
    suns = [
        card_trips.wall_angle(datetime.fromisoformat(s)) for s in fixture.sun
    ]
    payload = {
        "cases": [{"trips": trips, "suns": suns}],
        "side": _ICON_PX,
        "radius": radius,
    }
    result = subprocess.run(
        [
            node_runtime.node_binary(),
            "--input-type=module",
            "-e",
            _LAYOUT_JS,
            fr.MODULE_PATH.as_uri(),
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={"TZ": rt.TIME_ZONE},
        cwd="/",
    )
    assert result.returncode == 0, result.stderr
    out: list[dict[str, Any]] = json.loads(result.stdout)["out"][0]
    return out


@pytest.mark.parametrize(
    ("fixture", "direction", "radius"),
    [
        # A 14 px icon box centered in the gutter of a 380 px and a 280 px
        # dial (3 px in from the edge), and at today's rim place (2 px in).
        (f, d, r)
        for f, d in (
            (fx.GUTTER_SUNRISE_SEAM, 1),
            (fx.GUTTER_SUNSET_SEAM, -1),
        )
        for r in (180.0, 130.0, 181.0, 131.0)
    ],
    ids=lambda v: v.id if isinstance(v, fx.Fixture) else str(v),
)
def test_the_gutter_fixtures_merge_and_move_their_travel_icons(
    fixture: fx.Fixture, direction: int, radius: float
) -> None:
    """The seam fixtures do what they are built for, wherever in the outer
    band the icons sit: their two trips merge into one icon, which moves
    away from the seam's sun icon (later from 00:00, earlier from 23:59)
    until it is clear of both sun icons."""
    layout = _gutter_layout(fixture, radius)
    keys = sorted(t.leave_clock for t in fixture.shown_trips)
    assert [g["keys"] for g in layout] == [keys]
    assert layout[0]["dir"] == direction
    assert all(gap > 0 for gap in layout[0]["gaps"])


_BOX_RADII_JS = r"""
const mod = await import(process.argv[1]);
let input = "";
for await (const chunk of process.stdin) input += chunk;
const boxes = JSON.parse(input);
process.stdout.write(JSON.stringify(boxes.map((b) => mod.boxRadii(b))),
  () => process.exit(0));
"""


def _turned(box: list[list[float]], degrees: float) -> list[list[float]]:
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return [[x * c - y * s, x * s + y * c] for x, y in box]


def _icon_box(inner: float, side: float = _ICON_PX) -> list[list[float]]:
    """A *side* px icon box at 00:00 whose inner edge is *inner* px from
    the center (y up the dial is negative)."""
    h = side / 2
    return [
        [-h, -(inner + side)],
        [h, -(inner + side)],
        [h, -inner],
        [-h, -inner],
    ]


_BOX_RADII_CASES: list[tuple[str, list[list[float]], float, float]] = [
    # The inner edge's midpoint is the nearest point; the outer corners the
    # farthest: hypot(187, 7) for a 14 px box with its inner edge 173 px out.
    ("icon_at_top", _icon_box(173.0), 173.0, math.hypot(187.0, 7.0)),
    ("icon_turned_30", _turned(_icon_box(173.0), 30.0), 173.0, math.hypot(187.0, 7.0)),
    ("icon_turned_200", _turned(_icon_box(123.0), 200.0), 123.0, math.hypot(137.0, 7.0)),
    # Nearest at a corner, off every edge's foot.
    ("corner_nearest", [[10.0, 10.0], [20.0, 10.0], [20.0, 20.0], [10.0, 20.0]],
     math.hypot(10.0, 10.0), math.hypot(20.0, 20.0)),
    # A box holding the center reaches it.
    ("holds_center", [[-3.0, -4.0], [5.0, -4.0], [5.0, 6.0], [-3.0, 6.0]],
     0.0, math.hypot(5.0, 6.0)),
]  # fmt: skip


def test_box_radii_reads_how_far_a_box_reaches() -> None:
    """The instrument: an icon box lies in the gutter when its nearest point is
    no nearer the center than the sky band's outer radius and its farthest
    corner no farther than the dial's edge. The nearest point of a turned icon
    box is its inner edge's midpoint, not a corner; off-axis it can be a
    corner; a box around the center reaches it. Figures are closed form."""
    result = subprocess.run(
        [
            node_runtime.node_binary(),
            "--input-type=module",
            "-e",
            _BOX_RADII_JS,
            fr.MODULE_PATH.as_uri(),
        ],
        input=json.dumps([box for _, box, _, _ in _BOX_RADII_CASES]),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={"TZ": rt.TIME_ZONE},
        cwd="/",
    )
    assert result.returncode == 0, result.stderr
    got = json.loads(result.stdout)
    for (name, _, inner, outer), reach in zip(
        _BOX_RADII_CASES, got, strict=True
    ):
        assert reach["inner"] == pytest.approx(inner, abs=1e-9), name
        assert reach["outer"] == pytest.approx(outer, abs=1e-9), name


def test_the_fixtures_anchor_each_edge_icon_on_both_halves(
    options: dict[str, Any],
) -> None:
    """Each kind of icon is anchored after 06:00 and before 18:00, where it is
    turned, on a 380 and on a 280 px dial, and outside that on a 380 px one
    (an icon in its wedge by the wedge's middle)."""
    seen = set()
    for fixture in options["fixtures"]:
        expect, width = fixture["expect"], fixture.get("width")
        at = [("sun", t) for t in (expect["sun"] or {}).values()]
        if expect["alarm"] and expect["alarm"]["shown"]:
            at.append(("alarm", expect["alarm"]["at"]))
        seen |= {(k, "06:00" < t[11:16] < "18:00", width) for k, t in at}
        for trip in (expect["travel"] or {"trips": []})["trips"]:
            wedge = trip["wedge"]
            kind = "travel" if wedge is None else "in its wedge"
            angle = trip["anchor"] if wedge is None else wedge
            seen.add((kind, 90 < angle < 270, width))
    halves = ((True, None), (True, 280), (False, None))
    assert seen >= {
        (kind, *half)
        for kind in ("sun", "alarm", "travel", "in its wedge")
        for half in halves
    }


# ---------------------------------------------------------------------------
# The alarm icon
# ---------------------------------------------------------------------------


def test_the_module_looks_for_the_same_alarm_icon_as_the_offline_tests() -> (
    None
):
    """The module's ``ALARM_ICON`` has the icon name and the ``@mdi/js`` path
    ``tests/sectograph_card_mdi.py`` has, byte for byte, and the read-out's
    "Wake-up alarm"."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    block = re.search(
        r'\nconst ALARM_ICON = \{\n  name: "([^"]*)",\n  label: "([^"]*)",\n'
        r'  path: "([^"]*)",\n\};\n',
        source,
    )
    assert block, "the module has no ALARM_ICON object"
    assert block.groups() == (mdi.ALARM, "Wake-up alarm", mdi.ALARM_PATH)


def test_the_rim_render_hides_the_alarm_icon() -> None:
    """The rim renders hide the alarm icons with the other RIM_HIDE painters
    (they carry no class of their own, so the module finds them by icon), and
    every rim render goes through that list."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    block = re.search(r"\nconst RIM_HIDE = \[\n(.*?)\n\];\n", source, re.S)
    assert block
    assert "  ALARM_PAINTER," in block.group(1).split("\n")
    assert source.count("RIM_HIDE.filter(") == 1
    assert "RIM_HIDE.flatMap(" not in source


def test_the_fixture_list_holds_the_alarm_fixtures(
    options: dict[str, Any],
) -> None:
    """Every alarm fixture is in the list naming its synthetic alarm entities,
    with its alarm expectation; every other fixture expects no alarm and names
    no alarm entity (but a weather-mark fixture built beside the alarm icon,
    which expects its alarm too)."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    assert {f.id for f in fx.ALARM_FIXTURES} <= set(fixtures)
    with_alarm = [
        *fx.ALARM_FIXTURES,
        *(f for f in fx.MARK_FIXTURES if f.alarm is not None),
    ]
    alarm_ids = {f.id for f in with_alarm}
    by_id = {f.id: f for f in with_alarm}
    for fid, f in fixtures.items():
        if fid not in alarm_ids:
            assert f["expect"]["alarm"] is None, fid
            assert "alarm_time_entity" not in f["config"], fid
            continue
        expect = by_id[fid].alarm
        assert expect is not None
        assert f["expect"]["alarm"] == expect.payload()
        assert f["config"]["alarm_time_entity"] == fx.ALARM_TIME_ENTITY
        assert f["config"]["alarm_switch_entity"] == fx.ALARM_SWITCH_ENTITY
        assert fx.ALARM_TIME_ENTITY in f["states"], fid
    assert any(fixtures[i].get("width") == 280 for i in alarm_ids)
    assert any(
        a is not None and not a.shown for a in (f.alarm for f in by_id.values())
    )


# The obstacle layout (``edgeLayout``) beside ``travelLayout``, run in node
# on the same hand-laid boxes as _LAYOUT_JS (a 14 px box centered 181 px
# out). An alarm icon has the same box.
_EDGE_JS = r"""
const mod = await import(process.argv[1]);
let input = "";
for await (const chunk of process.stdin) input += chunk;
const { plain, cases, side, radius, probes } = JSON.parse(input);
const half = side / 2;
const box = (deg) => {
  const r = (deg * Math.PI) / 180;
  const c = Math.cos(r), s = Math.sin(r);
  return [[-half, -(radius + half)], [half, -(radius + half)],
          [half, -(radius - half)], [-half, -(radius - half)]]
    .map(([x, y]) => [x * c - y * s, x * s + y * c]);
};
const read = (layout, fixed) => layout.map((g) => ({
  keys: g.trips.map((t) => t.key).sort(),
  angle: g.angle,
  dir: g.moved ? g.moved.dir : 0,
  kind: g.moved ? g.moved.sun.kind : null,
  gaps: fixed.map((f) => mod.separation(box(g.angle), f.box)),
}));
const template = { box: box(0), at: 0 };
const sunsOf = (angles) => angles.map((a) => ({ kind: "sun", angle: a, box: box(a) }));
const same = plain.map(({ trips, suns }) => ({
  travel: read(mod.travelLayout(trips, sunsOf(suns), template), sunsOf(suns)),
  edge: read(mod.edgeLayout(trips, sunsOf(suns), template), sunsOf(suns)),
}));
const out = cases.map(({ trips, fixed }) => {
  const placed = fixed.map(({ kind, angle }) => ({ kind, angle, box: box(angle) }));
  return read(mod.edgeLayout(trips, placed, template), placed);
});
const gaps = probes.map(([a, b]) => mod.separation(box(a), box(b)));
const named = [
  mod.namesAlarm("Wake-up alarm 6:30", "06:30"),
  mod.namesAlarm("wake-up alarm 06:30", "06:30"),
  mod.namesAlarm("Wake-up alarm 6:31", "06:30"),
  mod.namesAlarm("Alarm 6:30", "06:30"),
  mod.namesAlarm(null, "06:30"),
];
process.stdout.write(JSON.stringify({ same, out, gaps, named }), () => process.exit(0));
"""

_S = SUNRISE_DEG
_ALARM_NEAR = _S + 5.0  # its box clears the sun icon's, well under 16 px
# Anchors inside the gap of a sun and alarm pair 9.5 degrees apart (one
# obstacle) and 10.25 apart (two), each clear of both boxes.
_IN_ONE_GAP_SUN_SIDE = _S + 4.7
_IN_ONE_GAP_MIDDLE = _S + 4.75
_IN_TWO_GAP = _S + 5.125


def _fixed(*items: tuple[str, float]) -> list[dict[str, Any]]:
    return [{"kind": k, "angle": a} for k, a in items]


_EDGE_CASES: list[tuple[str, list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]] = [
    (
        "between_nearer_the_sun_end_crosses_the_sun",
        [_trip("a", _S + 0.25)],
        _fixed(("sun", _S), ("alarm", _ALARM_NEAR)),
        [{"keys": ["a"], "dir": -1, "kind": "sun"}],
    ),
    (
        "between_nearer_the_alarm_end_crosses_the_alarm",
        [_trip("a", _ALARM_NEAR - 0.25)],
        _fixed(("sun", _S), ("alarm", _ALARM_NEAR)),
        [{"keys": ["a"], "dir": 1, "kind": "alarm"}],
    ),
    (
        "tie_mid_obstacle_moves_later",
        [_trip("a", (_S + _ALARM_NEAR) / 2)],
        _fixed(("sun", _S), ("alarm", _ALARM_NEAR)),
        [{"keys": ["a"], "dir": 1, "kind": "alarm"}],
    ),
    (
        "gap_under_width_plus_2_is_one_obstacle",
        [_trip("a", _S + 2.0)],
        _fixed(("sun", _S), ("alarm", _S + 9.5)),
        [{"keys": ["a"], "dir": -1, "kind": "sun"}],
    ),
    (
        "gap_over_width_plus_2_is_two_obstacles",
        [_trip("a", _S + 2.0)],
        _fixed(("sun", _S), ("alarm", _S + 10.25)),
        [{"keys": ["a"], "dir": 1, "kind": "sun"}],
    ),
    (
        "in_the_gap_of_one_obstacle_nearer_the_sun_end_leaves_it",
        [_trip("a", _IN_ONE_GAP_SUN_SIDE)],
        _fixed(("sun", _S), ("alarm", _S + 9.5)),
        [{"keys": ["a"], "dir": -1, "kind": "sun"}],
    ),
    (
        "in_the_middle_of_the_gap_of_one_obstacle_leaves_it_later",
        [_trip("a", _IN_ONE_GAP_MIDDLE)],
        _fixed(("sun", _S), ("alarm", _S + 9.5)),
        [{"keys": ["a"], "dir": 1, "kind": "alarm"}],
    ),
    (
        "in_the_gap_of_two_obstacles_stays",
        [_trip("a", _IN_TWO_GAP)],
        _fixed(("sun", _S), ("alarm", _S + 10.25)),
        [{"keys": ["a"], "dir": 0, "angle": _IN_TWO_GAP}],
    ),
    (
        "far_alarm_leaves_the_sun_rule",
        [_trip("a", _S + 2.0)],
        _fixed(("sun", _S), ("alarm", _S + 30.0)),
        [{"keys": ["a"], "dir": 1, "kind": "sun"}],
    ),
    (
        "moved_to_the_end_merges_with_an_icon_there",
        [_trip("a", _S + 0.25), _trip("b", _S - 4.9)],
        _fixed(("sun", _S), ("alarm", _ALARM_NEAR)),
        [{"keys": ["a", "b"], "dir": 0, "angle": _S - 4.9}],
    ),
    (
        "a_lone_alarm_icon_is_an_obstacle",
        [_trip("a", 300.0)],
        _fixed(("alarm", 300.0)),
        [{"keys": ["a"], "dir": 1, "kind": "alarm"}],
    ),
]  # fmt: skip


@pytest.fixture(scope="module")
def edge_run() -> dict[str, Any]:
    payload = {
        "plain": [{"trips": t, "suns": s} for _, t, s, _ in _LAYOUT_CASES],
        "cases": [{"trips": t, "fixed": f} for _, t, f, _ in _EDGE_CASES],
        "side": _ICON_PX,
        "radius": _RIM_RADIUS_PX,
        "probes": [
            [_S, _ALARM_NEAR],
            [_S, _S + 9.5],
            [_S, _S + 10.25],
            *(
                [anchor, icon]
                for anchor, pair in (
                    (_IN_ONE_GAP_SUN_SIDE, 9.5),
                    (_IN_ONE_GAP_MIDDLE, 9.5),
                    (_IN_TWO_GAP, 10.25),
                )
                for icon in (_S, _S + pair)
            ),
        ],
    }
    result = subprocess.run(
        [
            node_runtime.node_binary(),
            "--input-type=module",
            "-e",
            _EDGE_JS,
            fr.MODULE_PATH.as_uri(),
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={"TZ": rt.TIME_ZONE},
        cwd="/",
    )
    assert result.returncode == 0, result.stderr
    loaded: dict[str, Any] = json.loads(result.stdout)
    return loaded


def test_the_edge_layout_is_the_travel_layout_beside_lone_sun_icons(
    edge_run: dict[str, Any],
) -> None:
    """Beside lone sun icons the obstacle layout gives every hand laid case of
    ``travelLayout`` the same groups, moves and places."""
    for (name, *_), pair in zip(_LAYOUT_CASES, edge_run["same"], strict=True):
        travel, edge = pair["travel"], pair["edge"]
        assert [g["keys"] for g in edge] == [g["keys"] for g in travel], name
        for e, t in zip(edge, travel, strict=True):
            assert e["dir"] == t["dir"], name
            assert e["angle"] == pytest.approx(t["angle"], abs=1e-3), name


def test_the_probe_boxes_sit_where_the_obstacle_cases_need_them(
    edge_run: dict[str, Any],
) -> None:
    """The instrument: the near alarm's box clears the sun icon's (so it
    would not move) by less than a travel icon's 14 px plus 2; at 9.5
    degrees the gap is under 16 px (one obstacle) and at 10.25 over it
    (two). Each in-gap anchor's box clears both icons of its pair, so only
    the obstacle's span, not a box of it, can move it."""
    near, under, over, *in_gap = edge_run["gaps"]
    assert 0 < near < _ICON_PX + 2
    assert _ICON_PX < under < _ICON_PX + 2
    assert over > _ICON_PX + 2
    assert len(in_gap) == 6
    assert all(gap > 0 for gap in in_gap), in_gap


@pytest.mark.parametrize(
    "index", range(len(_EDGE_CASES)), ids=[c[0] for c in _EDGE_CASES]
)
def test_the_edge_layout_joins_close_icons_into_one_obstacle(
    edge_run: dict[str, Any], index: int
) -> None:
    """The rules, as the browser render's simulator applies them: sun and alarm
    icons less than a travel icon's width plus 2 px apart are one obstacle (a
    9.5-degree gap is, a 10.25-degree gap is not); a travel icon on it, a box
    of it or the gap between its ends alike, moves to the end nearer its
    anchor, crossing the sun or the alarm icon if need be (later on a tie),
    until its box is clear of every box of the obstacle by at most a hair,
    while one in the gap between two obstacles stays; a lone alarm icon is an
    obstacle like a sun icon; and a moved icon that lands on another merges
    with it at the earlier anchor."""
    _, _, _, expected = _EDGE_CASES[index]
    got = edge_run["out"][index]
    assert [g["keys"] for g in got] == [e["keys"] for e in expected]
    for g, e in zip(got, expected, strict=True):
        assert g["dir"] == e["dir"], g
        if "kind" in e:
            assert g["kind"] == e["kind"], g
        if "angle" in e:
            assert g["angle"] == pytest.approx(e["angle"], abs=1e-6)
        assert min(g["gaps"]) > 0, g
        if g["dir"]:
            assert min(g["gaps"]) <= 0.01, g


def test_the_alarm_read_out_needs_the_name_and_the_time(
    edge_run: dict[str, Any],
) -> None:
    """The read-out reading: "Wake-up alarm" (any case) and the alarm's time as
    ``H:MM`` or ``HH:MM``; another minute, a bare "Alarm" or no text does not
    count."""
    assert edge_run["named"] == [True, True, False, False, False]


# ---------------------------------------------------------------------------
# The weather graphs
# ---------------------------------------------------------------------------

_WEATHER_ABOUT = {
    "a day of forecast hours across both clamps, on a 380 px dial",
    "a day of forecast hours across both clamps, on a 280 px dial",
    "ended hours, hours beyond the forecast, and missing or non-numeric values",
    "a day of forecast hours in °F",
    "`show_sun: false` with a forecast (no day and night line)",
    "a subscription that yields `forecast: null`",
    "a subscription that fails",
    "an unavailable weather entity whose subscription still sends hours",
    "the fall-back day's repeated hour",
    "the spring-forward day's missing hour",
}


def test_the_fixture_list_holds_the_weather_fixtures(
    options: dict[str, Any],
) -> None:
    """Every weather fixture is in the list, naming the synthetic weather
    entity, with the fake subscription's forecast; every other fixture names no
    weather entity."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    abouts = {fixtures[f.id]["about"] for f in fx.WEATHER_FIXTURES}
    assert abouts == _WEATHER_ABOUT
    # The weather-mark fixtures name the weather entity too.
    by_id = {f.id: f for f in (*fx.WEATHER_FIXTURES, *fx.MARK_FIXTURES)}
    assert set(by_id) <= set(fixtures)
    for fid, f in fixtures.items():
        if fid not in by_id:
            assert "weather_entity" not in f["config"], fid
            continue
        card = by_id[fid].weather
        assert card is not None
        assert f["config"]["weather_entity"] == fx.WEATHER_ENTITY, fid
        assert f["weather"]["entity"] == fx.WEATHER_ENTITY, fid
        assert f["weather"]["forecasts"] == [
            {"since": None, "forecast": json.loads(card.forecast_json)}
        ]
    modes = {card.mode for f in by_id.values() if (card := f.weather)}
    assert modes == set(fx.GRAPH_MODES)
    assert fixtures[fx.WEATHER_DAY_NARROW.id]["width"] == 280


_CONNECTION_JS = r"""
const mod = await import(process.argv[1]);
const fake = [];
const fixture = {
  weather: { entity: "weather.fixture_forecast", forecasts: [{ since: null, forecast: [{ temperature: 3 }] }], subscribe: [] },
  states: { "weather.fixture_forecast": { state: "cloudy" } },
};
const good = { type: "weather/subscribe_forecast", forecast_type: "hourly", entity_id: "weather.fixture_forecast" };
const tries = [
  ["ok", fixture, good],
  ["other_type", fixture, { ...good, type: "weather/get_forecasts" }],
  ["other_entity", fixture, { ...good, entity_id: "weather.other" }],
  ["daily", fixture, { ...good, forecast_type: "daily" }],
  ["no_state", { ...fixture, states: {} }, good],
  ["fails", { ...fixture, weather: { ...fixture.weather, subscribe: [{ fails: true }] } }, good],
];
for (const [name, fx, msg] of tries) {
  const log = [];
  const conn = mod.fakeConnection(fx, log);
  const seen = [];
  let unsub = null, error = null;
  try { unsub = await conn.subscribeMessage((m) => seen.push(m), msg); } catch (e) { error = e.code; }
  await new Promise((r) => setTimeout(r, 5));
  if (unsub) await unsub();
  await new Promise((r) => setTimeout(r, 5));
  fake.push({ name, error, seen, states: log.map((e) => e.state) });
}
process.stdout.write(JSON.stringify(fake));
"""


def test_the_fake_connection_answers_only_the_hourly_forecast_subscribe() -> (
    None
):
    """The browser render's fake ``hass.connection``: an hourly
    ``weather/subscribe_forecast`` for the fixture's entity, while it has a
    state, resolves, is sent the fixture's forecast once and closes on
    unsubscribe; another message type, entity or forecast type, a missing
    state or a failing subscribe rejects with Home Assistant's codes."""
    result = subprocess.run(
        [
            node_runtime.node_binary(),
            "--input-type=module",
            "-e",
            _CONNECTION_JS,
            fr.MODULE_PATH.as_uri(),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    got = {f["name"]: f for f in json.loads(result.stdout)}
    assert got["ok"]["error"] is None
    assert got["ok"]["seen"] == [
        {"type": "hourly", "forecast": [{"temperature": 3}]}
    ]
    assert got["ok"]["states"] == ["closed"]
    assert {
        n: (f["error"], f["seen"]) for n, f in got.items() if n != "ok"
    } == {
        "other_type": ("unknown_command", []),
        "other_entity": ("invalid_entity_id", []),
        "daily": ("forecast_not_supported", []),
        "no_state": ("invalid_entity_id", []),
        "fails": ("home_assistant_error", []),
    }


# ---------------------------------------------------------------------------
# The weather marks
# ---------------------------------------------------------------------------


def test_the_module_presses_the_weather_marks() -> None:
    """The module presses the marks and needs a fixture exercising the travel
    icon on a temperature only."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    assert "await pressMarks(tag, fixture, width, mv," in source
    assert "r.marks_temperature_only" in source


def test_the_module_looks_for_the_same_weather_icons_and_names() -> None:
    """The module's ``WEATHER_ICONS`` has the icon names and ``@mdi/js`` paths
    ``tests/sectograph_card_mdi.py`` has, byte for byte, and its ``MARK_NAMES``
    the read-out names ``tests/sectograph_card_marks.py`` lists."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    block = re.search(r"\nconst WEATHER_ICONS = \{\n(.*?)\n\};\n", source, re.S)
    assert block, "the module has no WEATHER_ICONS object"
    icons = dict(
        re.findall(r'^  "([^"]+)": "([^"]+)",$', block.group(1), flags=re.M)
    )
    assert icons == mdi.WEATHER_ICON_PATHS
    names = re.search(r"\nconst MARK_NAMES = \[\n(.*?)\n\];\n", source, re.S)
    assert names, "the module has no MARK_NAMES list"
    assert re.findall(r'"([^"]+)"', names.group(1)) == list(weather_marks.NAMES)


def test_the_rim_render_hides_the_weather_marks() -> None:
    """The rim renders hide the weather marks with the other RIM_HIDE painters,
    and the alarm icon's painter stops below a mark."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    block = re.search(r"\nconst RIM_HIDE = \[\n(.*?)\n\];\n", source, re.S)
    assert block
    assert "  MARK_PAINTER," in block.group(1).split("\n")
    assert re.search(r'^const MARK_PAINTER = "\.weather-mark";$', source, re.M)
    painters = re.search(r"\nconst DIAL_PAINTERS =\n(.*?);\n", source, re.S)
    assert painters and "MARK_PAINTER" in painters.group(1)


def test_the_fixture_list_holds_the_weather_mark_fixtures(
    options: dict[str, Any],
) -> None:
    """Every card with a weather entity expects the marks its forecast gives
    (recomputed here), the mark fixtures with what each is built for; every
    other card expects none. The mark fixtures cover every listed condition, an
    unknown and a missing one, a missing temperature, a mark beside a sun, an
    alarm and a travel icon, travel icons either side of a mark's temperature,
    and a 280 px dial."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    by_id = {f.id: f for f in fx.ALL_FIXTURES}
    for fid, f in fixtures.items():
        fixture = by_id[fid]
        assert f["expect"]["marks"] == fixture.marks_payload(), fid
        if fixture.weather is None:
            assert f["expect"]["marks"] is None, fid
    assert {f.id for f in fx.MARK_FIXTURES} <= set(fixtures)
    hours: list[dict[str, Any]] = [
        h
        for f in fx.MARK_FIXTURES
        for h in fixtures[f.id]["expect"]["marks"]["hours"]
    ]
    conditions = {h["condition"] for h in hours}
    assert {c.value for c in weather_marks.CONDITIONS} <= conditions
    assert None in conditions and "exceptional" in conditions
    assert any(h["text"] is None for h in hours)
    assert {"0°", "2°"} <= {h["text"] for h in hours}
    plans = [fixtures[f.id]["expect"]["marks"] for f in fx.MARK_FIXTURES]
    assert {
        p["temperature_only"]["side"] for p in plans if p["temperature_only"]
    } == {
        "later",
        "earlier",
    }
    assert [9] in [p["left_out"] for p in plans]
    assert 9 in [p["moved_onto"] for p in plans]
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    assert "r.marks_moved_onto" in source
    assert any(fixtures[f.id].get("width") == 280 for f in fx.MARK_FIXTURES)
    beside = fixtures[fx.MARKS_BESIDE_ALARM.id]
    assert beside["expect"]["alarm"]["clock"] == "12:02"
    assert fixtures[fx.MARKS_BESIDE_TRAVEL.id]["expect"]["travel"]["trips"]


# The weather marks' pure parts, run in node: the text and read-out rules
# on rows the offline rules also judge, and the layout on hand-laid boxes.
_MARKS_JS = r"""
const mod = await import(process.argv[1]);
let input = "";
for await (const chunk of process.stdin) input += chunk;
const { texts, readouts, layouts, byHour, boxes } = JSON.parse(input);
const box = ([deg, radius, along, across]) => {
  const r = (deg * Math.PI) / 180;
  const c = Math.cos(r), s = Math.sin(r);
  const [h, w] = [along / 2, across / 2];
  return [[-h, -(radius + w)], [h, -(radius + w)], [h, -(radius - w)], [-h, -(radius - w)]]
    .map(([x, y]) => [x * c - y * s, x * s + y * c]);
};
const out = {
  texts: texts.map(([text, mark]) => mod.markTextFailures(text, mark).length === 0),
  readouts: readouts.map(([text, mark]) => mod.markReadoutFailures(text, mark).length === 0),
  layouts: layouts.map(({ marks, fixed, slack }) =>
    mod.marksShown(
      marks.map(([hour, b]) => ({ hour, box: box(b) })),
      fixed.map(([kind, b]) => ({ kind, box: box(b) })),
      slack
    ).map((r) => ({ hour: r.hour, shown: r.shown, on: r.on, borderline: r.borderline }))
  ),
  byHour: byHour.map(({ angles, hours }) => {
    const { byHour: got, stray } = mod.marksByHour(angles.map((angle) => ({ angle })), hours);
    return { hours: [...got.keys()].sort((a, b) => a - b), stray: stray.length };
  }),
  boxes: boxes.map(([points, deg, pad]) => mod.orientedBox(points, deg, pad)),
  degrees: [-1, 0, 12].map(mod.degreesText),
  mean: mod.circularMean([350, 10]),
};
process.stdout.write(JSON.stringify(out), () => process.exit(0));
"""

_M = weather_marks.MarkHour
_MINUS = weather_marks.MINUS
_TEXT_ROWS: list[tuple[str, weather_marks.MarkHour]] = [
    ("0°", _M(0, "", "cloudy", -0.4, None)),
    (f"{_MINUS}0°", _M(0, "", "cloudy", -0.4, None)),
    ("-0°", _M(0, "", "cloudy", -0.5, None)),
    ("2°", _M(0, "", "cloudy", 1.5, None)),
    ("1°", _M(0, "", "cloudy", 1.5, None)),
    ("1.5°", _M(0, "", "cloudy", 1.5, None)),
    (f"{_MINUS}1°", _M(0, "", "cloudy", -1.2, None)),
    ("-1°", _M(0, "", "cloudy", -1.2, None)),
    ("", _M(0, "", "cloudy", None, None)),
    ("10°", _M(0, "", "cloudy", None, None)),
    ("", _M(0, "", "cloudy", 3.0, None)),
    ("3° 3°", _M(0, "", "cloudy", 3.0, None)),
]
_EXAMPLE = _M(15, "", "snowy", -1.2, 83.0)
_READOUT_ROWS: list[tuple[str | None, weather_marks.MarkHour]] = [
    (f"15:00 · Snowy · {_MINUS}1 °C · 83 % precipitation", _EXAMPLE),
    ("15:00 · Snowy · -1 °C · 83 % precipitation", _EXAMPLE),
    ("15:00 Snowy −1°C 83% precipitation", _EXAMPLE),
    ("Snowy · −1 °C · 83 % precipitation", _EXAMPLE),
    ("15:00 · −1 °C · 83 % precipitation", _EXAMPLE),
    ("15:00 · Snow and rain · −1 °C · 83 % precipitation", _EXAMPLE),
    ("15:00 · Snowy · −1.2 °C · 83 % precipitation", _EXAMPLE),
    ("15:00 · Snowy · 83 % precipitation", _EXAMPLE),
    ("15:00 · Snowy · −1 °C", _EXAMPLE),
    ("15:00 · Snowy · −1 °C · · 83 % precipitation", _EXAMPLE),
    ("15:00 · Snowy · −1 °C · undefined · 83 % precipitation", _EXAMPLE),
    (None, _EXAMPLE),
    ("3:00 · Clear night", _M(3, "", "clear-night", None, None)),
    ("3:00 · Clear night · 0 °C", _M(3, "", "clear-night", -0.5, None)),
    ("3:00 · Clear night · −0 °C", _M(3, "", "clear-night", -0.5, None)),
    ("21:00 · 21 °C · 65 % precipitation", _M(21, "", None, 21.0, 65.0)),
    ("18:00 · exceptional · 8 °C · 35 %", _M(18, "", "exceptional", 7.5, 35.0)),
    (
        "12:00 · Windy and cloudy · 19 °C · 55 % precipitation",
        _M(12, "", "windy", 18.6, 55.0),
    ),
    (
        "12:00 · Windy and cloudy · 19 °C · 55 % precipitation",
        _M(12, "", "windy-variant", 18.6, 55.0),
    ),
    # The chance as a whole percent, halves up.
    ("6:00 · Fog · 2 °C · 33 % precipitation", _M(6, "", "fog", 2.0, 100 / 3)),
    (
        f"6:00 · Fog · 2 °C · {100 / 3} % precipitation",
        _M(6, "", "fog", 2.0, 100 / 3),
    ),
    ("6:00 · Fog · 2 °C · 84 % precipitation", _M(6, "", "fog", 2.0, 83.5)),
    ("6:00 · Fog · 2 °C · 83.5 % precipitation", _M(6, "", "fog", 2.0, 83.5)),
]
# A 14 px icon box and a mark box 34 px along the gutter and 14 across, 180 px
# out on a 380 px dial (the gutter's middle): (angle, radius, along, across).
_R = 180.0


def _icon(deg: float) -> list[float]:
    return [deg, _R, 14.0, 14.0]


def _mark(deg: float) -> list[float]:
    return [deg, _R, 34.0, 14.0]


def _deg(px: float) -> float:
    return math.degrees(px / _R)


_LAYOUT_ROWS: list[tuple[str, dict[str, Any], list[dict[str, Any]]]] = [
    (
        "a mark on a sun icon is left out",
        {
            "marks": [[9, _mark(135)]],
            "fixed": [["sun", _icon(135.5)]],
            "slack": 0,
        },
        [{"hour": 9, "shown": False, "on": ["sun"], "borderline": False}],
    ),
    (
        "a mark clear of a sun icon shows",
        {
            "marks": [[9, _mark(135)]],
            "fixed": [["sun", _icon(147.5)]],
            "slack": 0,
        },
        [{"hour": 9, "shown": True, "on": [], "borderline": False}],
    ),
    (
        "a mark on a travel icon's corner only is left out",
        {
            "marks": [[15, _mark(225)]],
            "fixed": [["travel", _icon(225 + _deg(17 + 7 - 1))]],
            "slack": 0,
        },
        [{"hour": 15, "shown": False, "on": ["travel"], "borderline": False}],
    ),
    (
        "the later of two marks that overlap is left out",
        {"marks": [[3, _mark(46)], [0, _mark(45)]], "fixed": [], "slack": 0},
        [
            {"hour": 0, "shown": True, "on": [], "borderline": False},
            {
                "hour": 3,
                "shown": False,
                "on": ["the 00:00 mark"],
                "borderline": False,
            },
        ],
    ),
    (
        "boxes within the slack either way are borderline",
        {
            "marks": [[15, _mark(225)]],
            "fixed": [["alarm", _icon(225 + _deg(17 + 7 + 1))]],
            "slack": 2,
        },
        [{"hour": 15, "shown": True, "on": [], "borderline": True}],
    ),
]


@pytest.fixture(scope="module")
def marks_run() -> dict[str, Any]:
    payload = {
        "texts": [[t, m.payload()] for t, m in _TEXT_ROWS],
        "readouts": [[t, m.payload()] for t, m in _READOUT_ROWS],
        "layouts": [case for _, case, _ in _LAYOUT_ROWS],
        "byHour": [
            {
                "angles": [45.5, 50.0, 0.4, 359.9],
                "hours": [
                    {"hour": 3, "angle": 45.0},
                    {"hour": 0, "angle": 0.0},
                ],
            }
        ],
        "boxes": [[[[-1, -181], [1, -181], [1, -179], [-1, -179]], 0, 0.5]],
    }
    result = subprocess.run(
        [
            node_runtime.node_binary(),
            "--input-type=module",
            "-e",
            _MARKS_JS,
            fr.MODULE_PATH.as_uri(),
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={"TZ": rt.TIME_ZONE},
        cwd="/",
    )
    assert result.returncode == 0, result.stderr
    loaded: dict[str, Any] = json.loads(result.stdout)
    return loaded


def test_the_mark_text_rule_is_the_offline_one(
    marks_run: dict[str, Any],
) -> None:
    """The text, as the module judges it: the same verdict as
    ``sectograph_card_marks.text_failures`` on every row (halves up, "0°"
    never "−0°", nothing for a missing temperature), some rows each way."""
    want = [weather_marks.text_failures(t, m) == [] for t, m in _TEXT_ROWS]
    assert marks_run["texts"] == want
    assert True in want and False in want


def test_the_read_out_rule_is_the_offline_one(
    marks_run: dict[str, Any],
) -> None:
    """The read-out, as the module judges it: the same verdict as
    ``sectograph_card_marks.readout_failures`` on every row, some rows each
    way."""
    want = [
        weather_marks.readout_failures(t, m) == [] for t, m in _READOUT_ROWS
    ]
    assert marks_run["readouts"] == want
    assert want.count(True) >= 5 and want.count(False) >= 8


@pytest.mark.parametrize(
    ("index", "want"),
    [(k, w) for k, (_, _, w) in enumerate(_LAYOUT_ROWS)],
    ids=[name.replace(" ", "_") for name, _, _ in _LAYOUT_ROWS],
)
def test_the_mark_layout_leaves_out_covered_marks(
    marks_run: dict[str, Any], index: int, want: list[dict[str, Any]]
) -> None:
    """On hand-laid boxes: a mark whose box overlaps another edge icon's (a
    corner is enough), or an earlier mark's, is left out (the later of two
    marks); one clear of them shows; boxes within the slack either way are
    borderline."""
    assert marks_run["layouts"][index] == want


def test_the_marks_are_read_by_hour_and_box(marks_run: dict[str, Any]) -> None:
    """The instrument: a mark stands for the one mark hour it lies within 5
    minutes of (across 00:00 too), a second one for the same hour or one off
    every hour is stray; an oriented box holds its points, grown by its pad;
    the temperature text of -1, 0 and 12; the mean of 350 and 10 degrees is
    0."""
    assert marks_run["byHour"] == [{"hours": [0, 3], "stray": 2}]
    (got,) = marks_run["boxes"]
    xs = sorted(x for x, _ in got)
    ys = sorted(y for _, y in got)
    assert xs[0] == pytest.approx(-1.5) and xs[-1] == pytest.approx(1.5)
    assert ys[0] == pytest.approx(-181.5) and ys[-1] == pytest.approx(-178.5)
    assert marks_run["degrees"] == [f"{_MINUS}1°", "0°", "12°"]
    assert min(marks_run["mean"], 360 - marks_run["mean"]) == pytest.approx(
        0, abs=1e-9
    )
