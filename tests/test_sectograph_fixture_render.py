"""The browser fixture render (``tests/sectograph_fixture_render.mjs``), offline.

The module checks the card's layout in a real browser. Nothing here starts a
browser or runs the module there: these parse the module (``node --check``)
and the page script of ``sectograph_fixture_render``, start its local page
server, and check the fixture list the module is handed against
``sectograph_card_terms``.

The module's pure parts run here in node against geometry worked out by
hand or in closed form: the layout simulator that merges and moves the
travel icons (``travelLayout``), the one that also knows the alarm icon
(``edgeLayout``), the label instrument, the box-reach helper of the gutter
checks, and the readers of the weather stripes and marks.

The module names its checks in lists (``RING_CHECKS``, ``SUN_RIM_CHECKS``,
``TRAVEL_CHECKS``, ``LABEL_CHECKS``, ``GUTTER_CHECKS``, ``ALARM_CHECKS``,
``HAND_CHECKS``, ``WEATHER_CHECKS``, ``MARK_CHECKS``); each is pinned below.
"""

from __future__ import annotations

import colorsys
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
from tests import sectograph_card_runtime as rt
from tests import sectograph_card_terms as terms
from tests import sectograph_card_trips as card_trips
from tests import sectograph_fixture_render as fr
from tests.repo import REPO_ROOT

RING_CHECKS = [
    "midnight_arrows",
    "overlaps",
    "overflow_marks",
    "ring_band",
    "wedges",
    "sun_markers",
]
SUN_RIM_CHECKS = ["sun_icons", "twilight_rim", "plain_rim", "rim_contrast"]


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
    exports ``run`` and exactly the ring checks in ``RING_CHECKS``."""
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
    m = re.search(r"^export const RING_CHECKS = (\[.*?\]);", source, flags=re.M)
    assert m and json.loads(m.group(1)) == RING_CHECKS


def test_the_page_script_parses(tmp_path: Path) -> None:
    script = tmp_path / "page.js"
    script.write_text(f"({fr.PAGE_SCRIPT});\n", encoding="utf-8")
    assert node_check(script).returncode == 0


def test_the_options_hold_the_module_and_the_repo_card(
    options: dict[str, Any],
) -> None:
    assert options["moduleSource"] == fr.MODULE_PATH.read_text(encoding="utf-8")
    assert options["cardSource"] == rt.CARD_PATH.read_text(encoding="utf-8")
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


def test_the_render_groups_hold_every_fixture() -> None:
    """The groups together render every fixture; only the card that leads a
    group (its label font is the group's) may repeat."""
    ids = [f.id for group in fr.GROUPS.values() for f in group]
    assert set(ids) == {f.id for f in fx.ALL_FIXTURES}
    repeated = {i for i in ids if ids.count(i) > 1}
    assert repeated <= {next(iter(fr.GROUPS.values()))[0].id}
    for name, group in fr.GROUPS.items():
        assert len({f.id for f in group}) == len(group), name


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
                            "lines": {"status": "not exercised", "detail": []}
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
            "rim",
            "travel",
            "labels",
            "orientations",
            "lines",
            "alarm",
            "weather",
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


def test_the_module_checks_the_sun_icons_and_the_rim() -> None:
    """The module exports them as ``SUN_RIM_CHECKS`` beside the ring checks."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    m = re.search(
        r"^export const SUN_RIM_CHECKS = (\[.*?\]);", source, flags=re.M
    )
    assert m and json.loads(m.group(1)) == SUN_RIM_CHECKS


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
    rim = {fid: f for fid, f in fixtures.items() if f["expect"]["rim"]}
    # The travel fixtures carry a coloured rim too, for the travel icons'
    # cover and contrast.
    assert {f.id for f in fx.RIM_FIXTURES} <= set(rim)
    assert set(rim) == {f.id for f in fx.ALL_FIXTURES if f.rim is not None}
    assert {f["about"] for f in rim.values()} >= RIM_ABOUT
    modes = {f["expect"]["rim"]["mode"] for f in rim.values()}
    assert modes == set(fx.RIM_MODES)
    assert any(f.get("width") == 280 for f in rim.values())
    for fid, f in rim.items():
        expect = f["expect"]["rim"]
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

TRAVEL_CHECKS = [
    "cover_and_contrast",
    "icons",
    "in_wedge",
    "merges_and_moves",
    "details",
    "excluded",
]


def test_the_module_checks_the_travel_icons() -> None:
    """The module exports them as ``TRAVEL_CHECKS``, reports them per fixture
    under ``travel`` and counts a failed one against ``ok``."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    m = re.search(
        r"^export const TRAVEL_CHECKS = (\[.*?\]);", source, flags=re.M
    )
    assert m and json.loads(m.group(1)) == TRAVEL_CHECKS
    assert re.search(r"\[r\.rings, r\.sun_rim, r\.travel[\],]", source)
    assert re.search(r"^\s*travel: t\.checks,$", source, flags=re.M)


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
    assert {".sun-marker", ".event", ".marking"} <= set(hidden)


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
        assert f["expect"]["rim"]["mode"] == "gradient", fixture.id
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
# The labels
# ---------------------------------------------------------------------------

LABEL_CHECKS = [
    "arc_reading",
    "radial_reading",
    "shown_text",
    "lines",
    "no_label",
    "centered",
]


def test_the_module_checks_the_labels() -> None:
    """The module exports ``LABEL_CHECKS``, reports them per fixture under
    ``labels``, counts their failures in ``ok``, presses label-less wedges,
    reads a label of several lines line by line and needs one such label read
    when a fixture builds one."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    m = re.search(
        r"^export const LABEL_CHECKS = (\[.*?\]);", source, flags=re.M
    )
    assert m and json.loads(m.group(1)) == LABEL_CHECKS
    assert "labels: l.checks," in source
    # The gutter checks follow in the same list.
    assert re.search(
        r"\[r\.rings, r\.sun_rim, r\.travel, r\.labels[\],]", source
    )
    assert (
        "await measureLabels(scene, fixture, l, measured, outcomes);" in source
    )
    assert "await pressLabels(tag, fixture, width, l," in source
    assert "checkLines({" in source
    assert "results.some((r) => r.label_lines_read)" in source


# The everyday events of ``calendar.fixture_home`` and
# ``calendar.fixture_work``, as clock times.
EVERYDAY_EVENTS = {
    "Bakery": ("08:00", "13:00"),
    "Milk": ("13:00", "14:00"),
    "Park hike with Flora": ("14:00", "17:00"),
    "Painting": ("09:00", "10:00"),
    "Walk dog": ("15:00", "15:30"),
}


def _clock(text: str) -> str:
    return datetime.fromisoformat(text).strftime("%H:%M")


def test_the_fixture_list_holds_the_radial_label_fixtures(
    options: dict[str, Any],
) -> None:
    """The radial label cards reach the browser render: both everyday views
    (the home calendar alone, and with the work calendar) at 380, 340 and 280
    px, holding the everyday events; wedges centered at 90, 180 and 270 degrees
    and either side of 180; 00:00-00:30 and 23:30-24:00; 2- and 3-character
    summaries and Yoga; a 4-ring day at the three widths; a split-band wedge
    beside zero-duration bars. On one ring at 380 and 340 px Bakery, Milk and
    Park hike with Flora stay radial (Park hike on lines side by side); Park
    hike with Flora is unpinned on the home-and-work view's two rings at 380 px
    (whole radially only as one short word per line) and at 340 px, and on the
    home view's ring at 280 px, where Home Assistant's font leaves the two
    orientations' measured ranges overlapping; Walk dog is never labelled; at
    280 px the home-and-work view's two 12 px rings, like the 4-ring day's
    rings at 340 and 280 px, hide every label."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    assert {f.id for f in fx.RADIAL_FIXTURES} <= set(fixtures)
    widths = {}
    for view in ("home", "home_and_work"):
        for width in (380, 340, 280):
            f = fixtures[f"radial_everyday_{view}_{width}"]
            widths[(view, width)] = f.get("width", 380)
            events = {
                e["summary"]: (_clock(e["start"]), _clock(e["end"]))
                for cal in f["calendars"].values()
                for e in cal["events"]
            }
            names = ["Bakery", "Milk", "Park hike with Flora"]
            if view == "home_and_work":
                names += ["Painting", "Walk dog"]
            assert events == {n: EVERYDAY_EVENTS[n] for n in names}
            labels = f["expect"]["labels"]
            orientations = f["expect"]["orientations"]
            rings = 1 + max(e["ring"] for e in f["expect"]["events"])
            assert rings == (2 if view == "home_and_work" else 1)
            if view == "home_and_work":
                assert labels["Walk dog"] == "hidden"
                assert "Walk dog" not in orientations
            if width in (380, 340):
                assert labels["Milk"] == "whole"
                assert orientations["Milk"] == "radial"
            if view == "home" and width in (380, 340):
                assert labels["Bakery"] == "whole"
                assert orientations["Bakery"] == "radial"
                assert labels["Park hike with Flora"] == "whole"
                assert orientations["Park hike with Flora"] == "radial"
            if (view, width) in (
                ("home_and_work", 380),
                ("home_and_work", 340),
                ("home", 280),
            ):
                assert "Park hike with Flora" not in labels
                assert "Park hike with Flora" not in orientations
            if (view, width) == ("home_and_work", 280):
                assert set(labels.values()) == {"hidden"}
                assert set(labels) == set(names)
                assert orientations == {}
    assert sorted(set(widths.values())) == [280, 340, 380]
    rings_at = {
        fixtures[f.id].get("width", 380): max(
            e["ring"] for e in fixtures[f.id]["expect"]["events"]
        )
        for f in fx.RADIAL_FOUR_RINGS
    }
    assert rings_at == {380: 3, 340: 3, 280: 3}
    for f in fx.RADIAL_FOUR_RINGS:
        expect = fixtures[f.id]["expect"]
        summaries = {e["summary"] for e in expect["events"]}
        if f.width is None:
            assert expect["labels"]["Fixture Long Meeting"] == "truncated"
            assert expect["orientations"]["Fixture Long Meeting"] == "arc"
            # "Ab" fits whole both ways in a 17.5 px ring: radial.
            assert expect["orientations"]["Ab"] == "radial"
            assert set(expect["orientations"]) == summaries
        else:
            assert expect["labels"] == {s: "hidden" for s in summaries}
            assert expect["orientations"] == {}
    abouts = {f["about"] for f in fixtures.values()}
    assert {
        "wedges centered at 90, 180 and 270 degrees",
        "a wedge centered just before 180 degrees",
        "a wedge centered just after 180 degrees",
        "events 00:00-00:30 and 23:30-24:00",
        "2- and 3-character summaries and Yoga where only the whole fits",
        "a split-band wedge beside zero-duration bars",
    } <= abouts
    short = fixtures[fx.RADIAL_SHORT_SUMMARIES.id]["expect"]
    assert {k: short["labels"][k] for k in ("Ab", "Gym", "Yoga")} == {
        "Ab": "whole",
        "Gym": "whole",
        "Yoga": "whole",
    }
    assert {k: short["orientations"][k] for k in ("Ab", "Gym", "Yoga")} == {
        "Ab": "radial",
        "Gym": "radial",
        "Yoga": "radial",
    }
    bars = fixtures[fx.RADIAL_BESIDE_BARS.id]["expect"]
    assert bars["labels"]["Fixture Split"] == "hidden"
    assert sum(e["zero_duration"] for e in bars["events"]) == 4


def _arc_angles(f: dict[str, Any]) -> dict[str, tuple[float, float]]:
    """Each event's dial angles (start, end), clockwise from 00:00, its end
    past 24:00 cut at 360."""
    out = {}
    for e in f["expect"]["events"]:
        start = datetime.fromisoformat(e["start"])
        end = datetime.fromisoformat(e["end"])
        a0 = (start.hour * 60 + start.minute) / 4
        a1 = (
            360.0
            if end.date() > start.date()
            else (end.hour * 60 + end.minute) / 4
        )
        out[e["summary"]] = (a0, a1)
    return out


def test_the_fixture_list_holds_the_arc_label_fixtures(
    options: dict[str, Any],
) -> None:
    """The arc label cards reach the browser render, each naming what its
    labels are built to do: a title that fits whole both ways (radial on the
    tie); a blank title (hidden); umlauts and an emoji (one grapheme of four
    UTF-16 units) cut along an arc; arc wedges centered at 89, 90, 180, 269 and
    270 degrees and either side of 00:00; a long title on a 13-hour wedge
    (wider than 180 degrees); a label wedge across 90 degrees spanning about 90
    degrees; wedges beside a "+N" mark and one continuing past midnight. Every
    arc card has two or four rings."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    assert {f.id for f in fx.ARC_FIXTURES} <= set(fixtures)
    abouts = {fixtures[f.id]["about"] for f in fx.ARC_FIXTURES}
    assert {
        "a title that fits whole both ways",
        "a blank title",
        "a title with umlauts and an emoji",
        "arc labels at 89, 90, 269 and 270 degrees",
        "an arc label at 180 degrees, either side of 00:00, and a long "
        "title on a 13-hour event",
        "an arc label running across 90 degrees",
        "wedges beside a +N mark and a continuation arrow",
    } == abouts

    tie = fixtures[fx.ARC_TIE.id]["expect"]
    assert tie["labels"] == {"Fixture Tie": "whole"}
    assert tie["orientations"] == {"Fixture Tie": "radial"}

    blank = fixtures[fx.ARC_BLANK_TITLE.id]
    summaries = [e["summary"] for e in blank["expect"]["events"]]
    assert "" in summaries
    assert blank["expect"]["labels"][""] == "hidden"
    assert "" not in blank["expect"]["orientations"]

    emoji = fixtures[fx.ARC_UMLAUT_EMOJI.id]["expect"]
    title = fx.UMLAUT_TITLE
    assert {"ü", "ß", "Ü", "ä", "ö"} <= set(title)
    assert fx.THUMBS_UP in title and len(fx.THUMBS_UP.encode("utf-16-le")) == 8
    assert emoji["labels"][title] == "truncated"
    assert emoji["orientations"][title] == "arc"

    def midpoints(fid: str) -> dict[str, float]:
        return {
            s: (a0 + a1) / 2
            for s, (a0, a1) in _arc_angles(fixtures[fid]).items()
        }

    quarters = midpoints(fx.ARC_QUARTERS.id)
    assert sorted(quarters.values()) == [89.0, 90.0, 269.0, 270.0]
    half = fixtures[fx.ARC_HALF_AND_SEAM.id]
    spans = _arc_angles(half)
    assert (
        midpoints(fx.ARC_HALF_AND_SEAM.id)["Fixture Arc One Eighty Degrees"]
        == 180.0
    )
    assert spans[fx.AFTER_MIDNIGHT_TITLE][0] == 0.0
    assert spans["Fixture Arc Before Midnight"][1] == 360.0
    a0, a1 = spans[fx.THIRTEEN_HOUR_TITLE]
    assert a1 - a0 == 195.0
    across = _arc_angles(fixtures[fx.ARC_ACROSS_NINETY.id])
    b0, b1 = across[fx.ACROSS_NINETY_TITLE]
    assert b0 < 90 < b1 and b1 - b0 == 90.0 and (b0 + b1) / 2 != 90

    marks = fixtures[fx.ARC_BESIDE_MARKS.id]["expect"]
    assert any(e["overflow"] for e in marks["events"])
    assert max(e["ring"] for e in marks["events"] if e["ring"] is not None) == 3
    overnight = next(
        e
        for e in marks["events"]
        if e["summary"] == "Fixture Overnight With A Long Title"
    )
    assert (
        datetime.fromisoformat(overnight["end"]).date()
        > datetime.fromisoformat(overnight["start"]).date()
    )
    # The innermost-ring wedge beside the "+N" mark is labelled along its arc.
    inner = next(e for e in marks["events"] if e["ring"] == 3)
    assert marks["orientations"][inner["summary"]] == "arc"

    for f in fx.ARC_FIXTURES:
        expect = fixtures[f.id]["expect"]
        arcs = [s for s, o in expect["orientations"].items() if o == "arc"]
        if arcs:
            rings = 1 + max(
                e["ring"] for e in expect["events"] if e["ring"] is not None
            )
            assert rings in (2, 4), f.id
        assert fixtures[f.id].get("width", 380) == 380, f.id
        assert set(expect["orientations"]) <= set(expect["labels"]), f.id


# The label instrument's pure parts, run in node. Dial center (0, 0), y
# down, angles clockwise from the top.
_LABEL_JS = r"""
const mod = await import(process.argv[1]);
let input = "";
for await (const chunk of process.stdin) input += chunk;
const { axis, reads, forms, prefixes, ellipsis, sectors } = JSON.parse(input);
const c = [0, 0];
const sector = (s) => (x, y) => {
  const r = Math.hypot(x, y);
  const a = ((Math.atan2(x, -y) * 180) / Math.PI + 360) % 360;
  if (r < s.ring[0] || r > s.ring[1]) return false;
  if (!(a >= s.a0 && a <= s.a1)) return false;
  for (const d of s.discs || []) {
    if (Math.hypot(x - d[0], y - d[1]) <= d[2]) return false;
  }
  return true;
};
const out = {
  axis: axis.map(([dir, mid]) => mod.axisVerdict(dir, mid, c)),
  reads: reads.map(([a, o]) => mod.readsAsRequired(a, o)),
  forms: forms.map(([s, t]) => mod.shownForm(s, t)),
  prefixes: prefixes.map(([s, k]) => mod.prefixText(s, k)),
  ellipsis: ellipsis.map(([t, w]) => mod.ellipsisShown(t, w, (x) => [...x].length * 5)),
  fits: sectors.map((s) =>
    s.widths.map((w) => mod.fitOf(sector(s), c, s.ring, s.a0, s.a1, w, s.line))),
  regimes: [
    mod.labelRegime({ sure: true, any: true }, null),
    mod.labelRegime({ sure: false, any: true }, { sure: true, any: true }),
    mod.labelRegime({ sure: false, any: false }, { sure: false, any: false }),
    mod.labelRegime({ sure: false, any: true }, { sure: false, any: false }),
  ],
};
process.stdout.write(JSON.stringify(out), () => process.exit(0));
"""


def _closed_form_room(
    ring: tuple[float, float], degrees: float, line: float
) -> float:
    """The longest line box, centered on a sector's middle radius and
    angle, that the sector holds: its outer corners within the outer
    radius, its inner corners within the sector's edges."""
    inner, outer = ring
    middle = (inner + outer) / 2
    half = line / 2
    by_ring = 2 * (math.sqrt(outer * outer - half * half) - middle)
    by_angle = 2 * (middle - half / math.tan(math.radians(degrees / 2)))
    return min(by_ring, by_angle)


_SECTORS: list[dict[str, Any]] = [
    # A 1-ring 380 px dial's ring, Bakery's span: limited by the ring.
    {"ring": (50.0, 146.0), "a0": 120.0, "a1": 195.0, "line": 15.0},
    # Milk's 15 degrees in the same ring: limited by the angle.
    {"ring": (50.0, 146.0), "a0": 195.0, "a1": 210.0, "line": 15.0},
    # Walk dog's 7.5 degrees in a 2-ring dial's inner ring: no room.
    {"ring": (50.0, 97.0), "a0": 225.0, "a1": 232.5, "line": 15.0},
]
for _s in _SECTORS:
    _room = _closed_form_room(_s["ring"], _s["a1"] - _s["a0"], _s["line"])
    _s["room"] = _room
    _s["widths"] = [max(0.0, _room - 1), _room, _room + 1]
# A 30-degree sector with a 9 px disc ("+N" mark) on its middle, on the
# middle radius: a 20 px label still fits beside it, a 90 px one does not.
_SECTORS.append(
    {
        "ring": (50.0, 146.0),
        "a0": 75.0,
        "a1": 105.0,
        "line": 15.0,
        "discs": [(98.0, 0.0, 9.0)],
        "widths": [20.0, 90.0],
    }
)


@pytest.fixture(scope="module")
def label_run() -> dict[str, Any]:
    deg = math.radians(0.5)
    payload = {
        "axis": [
            [[1, 0], [98, 0]],
            [[0, -1], [0, 98]],
            [[0, 1], [0, 98]],
            [[math.cos(deg), math.sin(deg)], [98, 0]],
            [[0, 1], [98, 0]],
            [[-1, 0], [-98, 0]],
        ],
        "reads": [
            [90, True],
            [90, False],
            [179.5, True],
            [179.5, False],
            [180, False],
            [180, True],
            [180.5, False],
            [270, False],
            [15, True],
            [345, False],
            [345, True],
        ],
        "forms": [
            ["Park hike with Flora", "Park hike with Flora"],
            ["Park hike with Flora", "Park hike with F…"],
            ["Park hike with Flora", "Park …"],
            ["Walk dog", "W…"],
            ["Walk dog", "Wal…"],
            ["Yoga", "Yoga…"],
            ["Yoga", "Yog"],
            ["Ab", "Ab"],
        ],
        "prefixes": [["Park hike with Flora", 5], ["Painting", 3]],
        "ellipsis": [["Park hike", 100], ["Park hike", 30], ["Park hike", 9]],
        "sectors": [
            {k: v for k, v in s.items() if k != "room"} for s in _SECTORS
        ],
    }
    result = subprocess.run(
        [
            node_runtime.node_binary(),
            "--input-type=module",
            "-e",
            _LABEL_JS,
            fr.MODULE_PATH.as_uri(),
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={"TZ": rt.TIME_ZONE},
        cwd="/",
    )
    assert result.returncode == 0, result.stderr
    loaded: dict[str, Any] = json.loads(result.stdout)
    return loaded


def test_the_axis_reading_keeps_radial_labels_upright(
    label_run: dict[str, Any],
) -> None:
    """The instrument: a label's angle comes from its axis on the side of the
    center its glyphs lie (so exactly 180 reads as 180), its deviation is the
    angle between axis and radius, and the direction rule is center to rim
    below 180, rim to center from 180 (at 180, upward is rim to center),
    flipping at 00:00."""
    a = label_run["axis"]
    assert a[0]["angle"] == pytest.approx(90)
    assert a[0]["deviation"] == pytest.approx(0, abs=1e-9)
    assert a[0]["outward"] is True
    assert a[1]["angle"] == pytest.approx(180)
    assert a[1]["outward"] is False
    assert a[2]["angle"] == pytest.approx(180)
    assert a[2]["outward"] is True
    assert a[3]["deviation"] == pytest.approx(0.5, abs=1e-6)
    assert a[4]["deviation"] == pytest.approx(90)
    assert a[5]["angle"] == pytest.approx(270)
    assert a[5]["outward"] is True
    assert label_run["reads"] == [
        True,
        False,
        True,
        False,
        True,
        False,
        True,
        True,
        True,
        True,
        False,
    ]


def test_the_shown_text_reading_accepts_a_title_or_its_prefix(
    label_run: dict[str, Any],
) -> None:
    """The instrument: a shown string is the whole summary, or a prefix plus
    "…" counted in characters without a trailing space, or neither; a box
    clipped with an ellipsis shows the longest prefix whose width plus "…" fits
    it."""
    assert label_run["forms"] == [
        {"kind": "whole", "chars": 20},
        {"kind": "truncated", "chars": 16},
        {"kind": "truncated", "chars": 4},
        {"kind": "truncated", "chars": 1},
        {"kind": "truncated", "chars": 3},
        {"kind": "other", "chars": 0},
        {"kind": "other", "chars": 0},
        {"kind": "whole", "chars": 2},
    ]
    assert label_run["prefixes"] == ["Park…", "Pai…"]
    # 5 px per character: "Par…" is 20 px, "Park …" 30 px, "P…" 10 px.
    assert label_run["ellipsis"] == ["Park hike", "Park …", "…"]
    assert label_run["regimes"] == ["whole", "truncated", "hidden", "open"]


def test_the_fit_search_matches_the_closed_form_room(
    label_run: dict[str, Any],
) -> None:
    """The instrument: on an annular sector a line box centered on the middle
    radius surely fits 1 px under the room worked out in closed form, fits only
    within the margin at the room itself, and does not fit 1 px over it; Walk
    dog's 7.5 degrees in an inner ring hold no line box at all; a "+N" disc on
    the middle radius pushes a short label aside and blocks a long one."""
    fits = label_run["fits"]
    for sector, got in zip(_SECTORS[:3], fits[:3], strict=True):
        if sector["room"] <= 1:
            assert [g["any"] for g in got] == [False, False, False], sector
            continue
        under, at, over = got
        assert under["sure"] is True, sector
        assert at["sure"] is False and at["any"] is True, sector
        assert over["any"] is False, sector
    assert _SECTORS[2]["room"] < 0
    short, long = fits[3]
    assert short["sure"] is True
    assert abs(short["at"] - 90) > 3
    assert long["any"] is False


# ---------------------------------------------------------------------------
# The pure parts that read arc labels and the choice of orientation, run in
# node. Dial center (0, 0), y down, angles
# clockwise from the top.
# ---------------------------------------------------------------------------

_ARC_JS = r"""
const mod = await import(process.argv[1]);
let input = "";
for await (const chunk of process.stdin) input += chunk;
const p = JSON.parse(input);
const c = [0, 0];
const EPS = 1e-7;
const sector = (s) => (x, y) => {
  const r = Math.hypot(x, y);
  const a = ((Math.atan2(x, -y) * 180) / Math.PI + 360) % 360;
  if (r < s.ring[0] - EPS || r > s.ring[1] + EPS) return false;
  if (!(a >= s.a0 - EPS && a <= s.a1 + EPS)) return false;
  for (const d of s.discs || []) {
    if (Math.hypot(x - d[0], y - d[1]) <= d[2]) return false;
  }
  return true;
};
const fakeFits = ({ sure, any }) => (text) => {
  const w = mod.graphemes(text).length * 5;
  return { sure: w <= sure, any: w <= any };
};
const out = {
  fits: p.sectors.map((s) =>
    s.widths.map((w) => mod.arcFitOf(sector(s), c, s.ring, s.a0, s.a1, w, s.line))),
  bands: p.bands.map((b) =>
    mod.arcBandFits(sector(b.sector), c, b.sector.ring, b.from, b.to, b.clockwise, b.r, b.thick)),
  readings: p.readings.map((g) => mod.arcReading(g, c)),
  reads: p.reads.map(([a, t, cw]) => mod.arcReadsAsRequired(a, t, cw)),
  orientations: p.glyphs.map((g) => mod.glyphOrientation(g, c)),
  choices: p.choices.map(([r, a]) => mod.chooseOrientation(r, a)),
  regimes: p.regimes.map(([counts, n]) => mod.countRegime(counts, n)),
  best: p.best.map(([summary, limits]) => mod.bestCounts(summary, fakeFits(limits))),
  counts: p.counts.map(([s, t]) => mod.shownCount(s, t)),
  titles: p.titles.map((t) => mod.titleOf(t)),
};
process.stdout.write(JSON.stringify(out), () => process.exit(0));
"""

# The browser render's margins (FIT_MARGIN_PX, FIT_THICK_MARGIN_PX), as the
# header states them.
_MARGIN_PX = 0.25
_LINE_PX = 15.0


def _arc_limits(
    ring: tuple[float, float], degrees: float
) -> tuple[float, float]:
    """The longest laid-out width an arc line, about the ring's middle
    radius, surely fits and fits at all in an empty sector `degrees` wide:
    its angle read at the line box's inner edge (sure, the width grown by
    the margins) or outer edge (at all, the width shrunk by them), and at
    most 180 degrees."""
    middle = (ring[0] + ring[1]) / 2
    span = math.radians(min(degrees, 180.0))
    sure = span * (middle - _LINE_PX / 2) - 2 * _MARGIN_PX
    at_all = span * (middle + _LINE_PX / 2) + 2 * _MARGIN_PX
    return sure, at_all


_ONE_RING = (50.0, 126.0)
_ARC_SECTORS: list[dict[str, Any]] = []
# Park hike with Flora's 45 degrees on a 1-ring 380 px dial: limited by its
# edges. A 195-degree wedge (a 13-hour event): limited to 180 degrees.
for _a0, _a1 in ((210.0, 255.0), (90.0, 285.0)):
    _sure, _any = _arc_limits(_ONE_RING, _a1 - _a0)
    _ARC_SECTORS.append(
        {
            "ring": _ONE_RING,
            "a0": _a0,
            "a1": _a1,
            "line": _LINE_PX,
            "limits": (_sure, _any),
            "widths": [_sure - 1, _sure + 1, _any - 1, _any + 1],
        }
    )
# A 4-ring dial at 340 px: a 12.5 px ring holds no 15 px line box.
_ARC_SECTORS.append(
    {
        "ring": (93.5, 106.0),
        "a0": 0.0,
        "a1": 180.0,
        "line": _LINE_PX,
        "widths": [0.5, 20.0],
    }
)
# A 60-degree sector with a 9 px "+N" disc on its middle radius at 90
# degrees: a short line fits to one side of it, a long one nowhere.
_ARC_SECTORS.append(
    {
        "ring": _ONE_RING,
        "a0": 60.0,
        "a1": 120.0,
        "line": _LINE_PX,
        "discs": [(88.0, 0.0, 9.0)],
        "widths": [20.0, 60.0],
    }
)

_ARC_R = 88.0  # the 1-ring dial's middle radius
_BAND_SECTOR = {"ring": _ONE_RING, "a0": 210.0, "a1": 255.0}
_BANDS: list[dict[str, Any]] = [
    # Inside the wedge, either way round.
    {"from": 215.0, "to": 250.0, "clockwise": True},
    {"from": 250.0, "to": 215.0, "clockwise": False},
    # Past the wedge's start edge.
    {"from": 205.0, "to": 250.0, "clockwise": True},
    # Inside the ring's band but too thick for it.
    {"from": 215.0, "to": 250.0, "clockwise": True, "thick": 80.0},
]
for _b in _BANDS:
    _b["sector"] = _BAND_SECTOR
    _b["r"] = _ARC_R
    _b.setdefault("thick", _LINE_PX)
# A band over 180 degrees in a full ring.
_BANDS.append(
    {
        "sector": {"ring": _ONE_RING, "a0": 0.0, "a1": 360.0},
        "from": 10.0,
        "to": 200.0,
        "clockwise": True,
        "r": _ARC_R,
        "thick": _LINE_PX,
    }
)


def _polar(r: float, degrees: float) -> list[float]:
    a = math.radians(degrees)
    return [r * math.sin(a), -r * math.cos(a)]


def _arc_glyphs(
    middle: float,
    span: float,
    clockwise: bool,
    tops_out: bool,
    count: int = 8,
    radius: float = _ARC_R,
    nudge: tuple[int, float] | None = None,
) -> list[dict[str, list[float]]]:
    """Glyphs laid along a circle of *radius*, their cells centered on it,
    their baseline 4 px toward their bottoms, from one end of *span*
    (degrees) about *middle* to the other, the way *clockwise* says. A
    nudge moves one glyph's center outward by its px."""
    step = span / count
    sign = 1 if clockwise else -1
    first = middle - sign * span / 2
    base = radius - 4 if tops_out else radius + 4
    out = []
    for i in range(count):
        a = first + sign * step * i
        b = a + sign * step
        center_r = radius + (nudge[1] if nudge and nudge[0] == i else 0)
        out.append(
            {
                "center": _polar(center_r, (a + b) / 2),
                "start": _polar(base, a),
                "end": _polar(base, b),
            }
        )
    return out


# Arc readings: (middle, clockwise, tops out), as a card would lay them out.
_READINGS = [
    (0.0, True, True),  # straddling 00:00
    (15.0, True, True),
    (75.0, True, True),  # from 30 to 120 degrees, across 90
    (89.0, True, True),
    (90.0, False, False),
    (180.0, False, False),
    (269.0, False, False),
    (270.0, True, True),
    (345.0, True, True),
]
_READING_SPANS = {75.0: 90.0}
_READING_GLYPHS = [
    _arc_glyphs(m, _READING_SPANS.get(m, 30.0), cw, out)
    for m, cw, out in _READINGS
]
# One glyph 1.5 px off the others' circle (0.75 px from the midway circle); one
# 2.5 px off (1.25 px); one glyph turned back.
_READING_GLYPHS.append(_arc_glyphs(120.0, 30.0, False, False, nudge=(3, 1.5)))
_READING_GLYPHS.append(_arc_glyphs(120.0, 30.0, False, False, nudge=(3, 2.5)))
_TURNED = _arc_glyphs(300.0, 30.0, True, True)
_TURNED[2] = {
    "center": _TURNED[2]["center"],
    "start": _TURNED[2]["end"],
    "end": _TURNED[2]["start"],
}
_READING_GLYPHS.append(_TURNED)


def _glyph(
    direction_deg: float, at_deg: float = 90.0
) -> dict[str, list[float]]:
    """A glyph centered at radius 88 at `at_deg`, running `direction_deg`
    away from the outward radius (screen angle, clockwise)."""
    center = _polar(_ARC_R, at_deg)
    d = math.radians(at_deg + direction_deg)
    step = [math.sin(d), -math.cos(d)]
    return {
        "center": center,
        "start": [center[0] - step[0], center[1] - step[1]],
        "end": [center[0] + step[0], center[1] + step[1]],
    }


@pytest.fixture(scope="module")
def arc_run() -> dict[str, Any]:
    payload = {
        "sectors": [
            {k: v for k, v in s.items() if k != "limits"} for s in _ARC_SECTORS
        ],
        "bands": _BANDS,
        "readings": _READING_GLYPHS,
        "reads": [
            [0, True, True],
            [89.98, True, True],
            [89.995, True, True],
            [89.995, False, False],
            [90, False, False],
            [90, True, True],
            [180, False, False],
            [180, True, True],
            [269.98, False, False],
            [269.995, True, True],
            [269.995, False, False],
            [270, True, True],
            [270, False, False],
            [359.9, True, True],
            [45, True, False],
            [45, None, True],
        ],
        "glyphs": [_glyph(0), _glyph(180), _glyph(44), _glyph(46), _glyph(90)],
        "choices": [
            [{"sure": 6, "any": 6}, {"sure": 6, "any": 6}],
            [{"sure": 4, "any": 4}, {"sure": 12, "any": 14}],
            [{"sure": 4, "any": 6}, {"sure": 6, "any": 6}],
            [{"sure": 0, "any": 0}, {"sure": 0, "any": 0}],
            [{"sure": 0, "any": 0}, {"sure": 3, "any": 3}],
            [{"sure": 5, "any": 5}, {"sure": 5, "any": 6}],
            [{"sure": 0, "any": 3}, {"sure": 0, "any": 0}],
            [{"sure": 12, "any": 12}, {"sure": 9, "any": 12}],
        ],
        "regimes": [
            [{"sure": 6, "any": 6}, 6],
            [{"sure": 4, "any": 5}, 20],
            [{"sure": 0, "any": 0}, 20],
            [{"sure": 4, "any": 20}, 20],
            [{"sure": 0, "any": 3}, 20],
        ],
        "best": [
            ["Park hike with Flora", {"sure": 50, "any": 62}],
            ["Park hike with Flora", {"sure": 100, "any": 100}],
            ["Ab cdef", {"sure": 20, "any": 25}],
            [fx.UMLAUT_TITLE, {"sure": 40, "any": 44}],
            ["  Park   hike  ", {"sure": 45, "any": 45}],
            ["   ", {"sure": 100, "any": 100}],
            ["Walk dog", {"sure": 15, "any": 15}],
        ],
        "counts": [
            ["Park hike with Flora", "Park hike with Flora"],
            ["Park hike with Flora", "Park …"],
            [fx.UMLAUT_TITLE, "Grüße " + fx.THUMBS_UP + "…"],
            ["Walk dog", "W…"],
            ["Walk dog", "Wal"],
            ["  Park   hike  ", "Park hike"],
        ],
        "titles": ["  Park   hike  ", "   ", "Bakery"],
    }
    result = subprocess.run(
        [
            node_runtime.node_binary(),
            "--input-type=module",
            "-e",
            _ARC_JS,
            fr.MODULE_PATH.as_uri(),
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={"TZ": rt.TIME_ZONE},
        cwd="/",
    )
    assert result.returncode == 0, result.stderr
    loaded: dict[str, Any] = json.loads(result.stdout)
    return loaded


def test_the_arc_fit_matches_the_closed_form_room(
    arc_run: dict[str, Any],
) -> None:
    """The instrument: in an empty sector an arc line about the ring's middle
    radius surely fits up to the width its angle allows at the line box's inner
    edge, and fits at all up to that at its outer edge, never past 180 degrees
    (the 13-hour wedge's 195 degrees hold no more than 180); a ring thinner
    than the 15 px line box holds none; a "+N" disc on the middle radius pushes
    a short line to one side and blocks a long one."""
    fits = arc_run["fits"]
    for sector, got in zip(_ARC_SECTORS[:2], fits[:2], strict=True):
        under_sure, over_sure, under_any, over_any = got
        assert under_sure["sure"] is True, sector
        assert over_sure["sure"] is False and over_sure["any"] is True, sector
        assert under_any["any"] is True, sector
        assert over_any["any"] is False, sector
    # Without the 180-degree limit the 195-degree wedge would hold more.
    wide = _ARC_SECTORS[1]
    assert wide["limits"][1] < math.radians(195) * 95.5
    assert [g["any"] for g in fits[2]] == [False, False]
    short, long = fits[3]
    assert short["sure"] is True
    assert abs(short["at"] - 90) > 5
    assert long["any"] is False


def test_the_arc_band_reading_finds_what_fits(
    arc_run: dict[str, Any],
) -> None:
    """The instrument: an arc band inside its wedge and ring fits, read either
    way round, with its span; one past the wedge's edge, or thicker than the
    ring, does not; one spanning more than 180 degrees does not, even inside a
    full ring."""
    bands = arc_run["bands"]
    assert [b["fits"] for b in bands] == [True, True, False, False, False]
    assert bands[0]["span"] == pytest.approx(35)
    assert bands[1]["span"] == pytest.approx(35)
    assert bands[4]["span"] == pytest.approx(190)


def test_the_arc_reading_measures_the_circle(arc_run: dict[str, Any]) -> None:
    """The instrument: an arc line's circle is the radius its glyph centers lie
    on and its spread how far the farthest lies from it (1.5 px apart reads
    0.75, 2.5 px reads 1.25); its angle is the middle of its run from first
    glyph to last, straddling 00:00 included; the way it runs and where its
    tops point are read per glyph, a glyph turned back making both mixed."""
    readings = arc_run["readings"]
    for (middle, clockwise, tops_out), got in zip(
        _READINGS, readings, strict=False
    ):
        assert got["radius"] == pytest.approx(_ARC_R), middle
        assert got["spread"] == pytest.approx(0, abs=1e-9), middle
        assert got["clockwise"] is clockwise, middle
        assert got["topsOut"] is tops_out, middle
        off = (got["angle"] - middle) % 360
        assert min(off, 360 - off) == pytest.approx(0, abs=1e-6), middle
        span = _READING_SPANS.get(middle, 30.0)
        assert got["span"] == pytest.approx(span), middle
    nudged, far, turned = readings[len(_READINGS) :]
    assert nudged["spread"] == pytest.approx(0.75)
    assert far["spread"] == pytest.approx(1.25)
    assert turned["clockwise"] is None
    assert turned["topsOut"] is None


def test_the_upright_rule_of_arc_labels(arc_run: dict[str, Any]) -> None:
    """The instrument: from 270 degrees through 00:00 to below 90 an arc
    label's tops point away from the center and it runs clockwise; from 90 to
    below 270 they point toward it and it runs counter-clockwise. Angles within
    0.01 degrees below 90 and 270 read as 90 and 270 (layout noise at the
    turns); a label mixed either way never passes."""
    assert arc_run["reads"] == [
        True,  # 0: out, clockwise
        True,  # 89.98: still below 90
        False,  # 89.995 reads as 90: out is wrong
        True,  # 89.995 reads as 90: in, counter-clockwise
        True,  # 90
        False,
        True,  # 180
        False,
        True,  # 269.98: still below 270
        True,  # 269.995 reads as 270: out, clockwise
        False,
        True,  # 270
        False,
        True,  # 359.9
        False,  # tops out but counter-clockwise
        False,  # tops mixed
    ]


def test_a_glyph_reads_radial_within_45_degrees_of_the_radius(
    arc_run: dict[str, Any],
) -> None:
    """The instrument: a shown label's orientation comes from its first glyph:
    running along the radius (either way, or up to 44 degrees off it) is
    radial; 46 degrees off or across it is arc."""
    assert arc_run["orientations"] == [
        "radial",
        "radial",
        "radial",
        "arc",
        "arc",
    ]


def test_the_choice_shows_more_text_and_is_radial_on_a_tie(
    arc_run: dict[str, Any],
) -> None:
    """The instrument: arc exactly when the arc's best text shows more of the
    title than the radial's, an orientation with no best text counting 0 and a
    tie radial; left open when the margins allow either; hidden when neither
    shows anything. A count of the best text in an orientation names its
    regime."""
    assert arc_run["choices"] == [
        "radial",  # whole both ways: the tie
        "arc",  # Park hike with Flora in the home-and-work view
        "open",  # the radial line might hold "Bakery" whole
        "hidden",
        "arc",  # no radial text: 3 beats 0
        "open",  # the arc might show one more
        "open",  # the radial might show 3 or nothing
        "radial",  # the arc shows no more than the radial surely does
    ]
    assert arc_run["regimes"] == [
        "whole",
        "truncated",
        "hidden",
        "open",
        "open",
    ]


def test_the_best_count_encodes_the_best_text_term(
    arc_run: dict[str, Any],
) -> None:
    """The instrument, the *best text* and its *shown count*: the whole title
    when it fits, else the longest prefix of at least 3 graphemes (a trailing
    space not counted) whose text plus "…" fits, else none (0); an emoji with
    its skin-tone modifier is one grapheme, whitespace runs collapse, and a
    blank title has no best text. Widths here: 5 px per grapheme, "…"
    included."""
    assert arc_run["best"] == [
        # "Park hike…" (10 graphemes, 50 px) and "Park hike w…" (60 px).
        {"sure": 9, "any": 11},
        {"sure": 20, "any": 20},
        # "Ab …" counts 2: no prefix of 3 fits in 20 px; "Ab c…" in 25.
        {"sure": 0, "any": 4},
        # "Grüße 👍🏽…" is 8 graphemes (40 px); "Grüße 👍🏽 Ü…" needs 50.
        {"sure": 7, "any": 7},
        {"sure": 9, "any": 9},
        {"sure": 0, "any": 0},
        # "Wal…" needs 20 px.
        {"sure": 0, "any": 0},
    ]
    assert arc_run["counts"] == [20, 4, 7, 1, 0, 9]
    assert arc_run["titles"] == ["Park hike", "", "Bakery"]


# ---------------------------------------------------------------------------
# Labels of more than one line
# ---------------------------------------------------------------------------


def test_the_fixture_list_holds_the_multi_line_label_fixtures(
    options: dict[str, Any],
) -> None:
    """The cards for labels of several lines reach the browser render, each
    naming the orientation that shows more, the regime of its best text and
    whether that text needs more than one line: "Park hike with Flora" over 3
    hours on a 1-ring day (radial, whole, wrapped); a word wider than any line
    (one line); doubled spaces; wrapped radial labels either side of 180
    degrees and wrapped arc labels on both halves of a 2-ring day, each a
    2-hour wedge with a long title whose text is left over after its last line;
    and a wedge whose orientations truncate to the same count, below the whole
    title (a tie, so radial). Every card is 380 px wide, on 1, 2 or 3 rings."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    assert {f.id for f in fx.WRAP_FIXTURES} <= set(fixtures)
    one = fixtures[fx.WRAP_ONE_RING.id]
    two = fixtures[fx.WRAP_TWO_RINGS.id]
    tie = fixtures[fx.WRAP_TIE_TRUNCATED.id]
    for f, rings in ((one, 1), (two, 2), (tie, 3)):
        assert f.get("width", 380) == 380
        assert 1 + max(e["ring"] for e in f["expect"]["events"]) == rings
    expect = one["expect"]
    angles = _arc_angles(one)
    assert angles[fx.PARK_HIKE] == (210.0, 255.0)
    assert expect["labels"][fx.PARK_HIKE] == "whole"
    assert expect["orientations"][fx.PARK_HIKE] == "radial"
    assert expect["lines"][fx.PARK_HIKE] == "wrapped"
    # Radial wrapped labels either side of 180 degrees.
    assert sum(angles[fx.SWIMMING]) / 2 < 180 < sum(angles[fx.PARK_HIKE]) / 2
    assert expect["lines"][fx.SWIMMING] == "wrapped"
    assert expect["lines"][fx.LONG_WORD_TITLE] == "one"
    assert expect["orientations"][fx.LONG_WORD_TITLE] == "radial"
    assert expect["labels"][fx.DOUBLED_SPACES] == "whole"
    assert "  " in fx.DOUBLED_SPACES
    assert fx.DOUBLED_SPACES.strip() != fx.DOUBLED_SPACES
    assert fx.LEFTOVER_TITLE not in expect["lines"]
    expect = two["expect"]
    halves = {s: sum(a) / 2 for s, a in _arc_angles(two).items()}
    assert halves[fx.WRAP_UPPER] < 90 and 90 <= halves[fx.WRAP_LOWER] < 270
    for title in (fx.WRAP_UPPER, fx.WRAP_LOWER):
        assert _arc_angles(two)[title][1] - _arc_angles(two)[title][0] == 30.0
        assert expect["orientations"][title] == "arc"
        assert expect["labels"][title] == "truncated"
        assert expect["lines"][title] == "wrapped"
    expect = tie["expect"]
    assert expect["labels"][fx.TIE_TITLE] == "truncated"
    assert expect["orientations"][fx.TIE_TITLE] == "radial"
    assert expect["lines"][fx.TIE_TITLE] == "one"


def test_the_fixture_list_holds_the_packed_arc_fixture(
    options: dict[str, Any],
) -> None:
    """An arc line between the outermost and innermost is free: the browser
    render reaches a 3-word title whose middle word is the longest on a 4-hour
    wedge on the upper half (01:00-05:00) of a 1-ring, 380 px day, built so
    that the middle word fits only on a circle further out than the ring's
    middle radius, where evenly spaced lines would put it. The arc shows more:
    its best text is the whole title on more than one line."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    packed = fixtures[fx.WRAP_PACKED_ARC.id]
    assert packed.get("width", 380) == 380
    assert {e["ring"] for e in packed["expect"]["events"]} == {0}
    assert _arc_angles(packed) == {fx.PACKED_TITLE: (15.0, 75.0)}
    words = fx.PACKED_TITLE.split(" ")
    assert len(words) == 3
    assert max(words, key=len) == words[1]
    expect = packed["expect"]
    assert expect["labels"][fx.PACKED_TITLE] == "whole"
    assert expect["orientations"][fx.PACKED_TITLE] == "arc"
    assert expect["lines"][fx.PACKED_TITLE] == "wrapped"


def test_the_fixture_list_holds_the_spread_arc_fixture(
    options: dict[str, Any],
) -> None:
    """Arc lines may lie anywhere they don't overlap and center on the middle
    radius: the browser render reaches a 2-word title with a long first word on
    a 4-hour wedge on the upper half (01:00-05:00) of a 1-ring, 380 px day,
    built so that the first word fits only on an outer circle spread past a
    line box from the next. The arc shows more: its best text is the whole
    title on more than one line."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    spread = fixtures[fx.WRAP_SPREAD_ARC.id]
    assert spread.get("width", 380) == 380
    assert {e["ring"] for e in spread["expect"]["events"]} == {0}
    assert _arc_angles(spread) == {fx.SPREAD_TITLE: (15.0, 75.0)}
    first, second = fx.SPREAD_TITLE.split(" ")
    assert len(first) > 3 * len(second)
    expect = spread["expect"]
    assert expect["labels"][fx.SPREAD_TITLE] == "whole"
    assert expect["orientations"][fx.SPREAD_TITLE] == "arc"
    assert expect["lines"][fx.SPREAD_TITLE] == "wrapped"


_MULTI_JS = r"""
const mod = await import(process.argv[1]);
let input = "";
for await (const chunk of process.stdin) input += chunk;
const p = JSON.parse(input);
const c = [0, 0];
const EPS = 1e-7;
const sector = (s) => (x, y) => {
  const r = Math.hypot(x, y);
  const a = ((Math.atan2(x, -y) * 180) / Math.PI + 360) % 360;
  if (r < s.ring[0] - EPS || r > s.ring[1] + EPS) return false;
  return a >= s.a0 - EPS && a <= s.a1 + EPS;
};
const widthOf = (t) => t.length;
const out = {
  lines: p.lines.map(([items, orientation]) =>
    mod.groupLines(items, c, orientation, 15).map((l) => l.text)),
  breaks: p.breaks.map(([words, caps]) => mod.fitsInLines(words, widthOf, caps)),
  offsets: p.offsets.map(([n, phi, pitch]) => mod.radialSlotOffsets(n, phi, pitch)),
  radii: p.radii.map(([n, rm, pitch, out]) => mod.arcSlotRadii(n, rm, pitch, out)),
  overlaps: p.overlaps.map(([a, b]) => mod.linesOverlap(a, b, 15)),
  radial: p.radial.map(([s, text, only]) =>
    mod.radialMultiFitter(sector(s), c, s.ring, s.a0, s.a1, 15, widthOf)(text, only)),
  arc: p.arc.map(([s, text, topsOut, only = 2]) =>
    mod.arcMultiFitter(sector(s), c, s.ring, s.a0, s.a1, 15, widthOf, topsOut)(text, only)),
};
process.stdout.write(JSON.stringify(out), () => process.exit(0));
"""


def _line_glyphs(
    text: str, r: float, a0: float, step: float
) -> list[dict[str, Any]]:
    """Glyphs of *text* along a circle of radius *r* from *a0* degrees,
    *step* degrees each, clockwise (spaces as space markers)."""
    out: list[dict[str, Any]] = []
    a = a0
    for ch in text:
        if ch == " ":
            out.append({"space": True})
        else:
            out.append(
                {
                    "ch": ch,
                    "center": _polar(r, a + step / 2),
                    "start": _polar(r - 4, a),
                    "end": _polar(r - 4, a + step),
                }
            )
        a += step
    return out


def _radial_glyphs(text: str, t: float, s0: float) -> list[dict[str, Any]]:
    """Glyphs of *text* running rightward (center to rim at 90 degrees) 6 px
    each from *s0*, *t* px below the radius (y down)."""
    out: list[dict[str, Any]] = []
    for i, ch in enumerate(text):
        if ch == " ":
            out.append({"space": True})
            continue
        x = s0 + 6 * i
        out.append(
            {
                "ch": ch,
                "center": [x + 3, t],
                "start": [x, t + 4],
                "end": [x + 6, t + 4],
            }
        )
    return out


_ONE_RING_SECTOR = {"ring": [50.0, 126.0], "a0": 210.0, "a1": 255.0}


@pytest.fixture(scope="module")
def multi_run() -> dict[str, Any]:
    payload = {
        "lines": [
            # Two arc lines, 15 px apart, the outer one first.
            [
                _line_glyphs("Park hike", 95.5, 300.0, 3.0)
                + [{"space": True}]
                + _line_glyphs("with Flora", 80.5, 300.0, 3.0),
                "arc",
            ],
            # One arc line, one glyph 7 px off it (under half a line box).
            [
                _line_glyphs("Ab", 88.0, 300.0, 3.0)
                + _line_glyphs("c", 95.0, 306.0, 3.0),
                "arc",
            ],
            # The same glyph 8 px off: a line of its own.
            [
                _line_glyphs("Ab", 88.0, 300.0, 3.0)
                + _line_glyphs("c", 96.0, 306.0, 3.0),
                "arc",
            ],
            # Three radial lines side by side, doubled spaces in one.
            [
                _radial_glyphs("Fixture", -15.0, 60.0)
                + _radial_glyphs("Doubled  x", 0.0, 60.0)
                + _radial_glyphs("Spaces", 15.0, 60.0),
                "radial",
            ],
        ],
        "breaks": [
            [["Park", "hike", "with", "Flora"], [9, 10]],
            [["Park", "hike", "with", "Flora"], [8, 15]],
            [["Park", "hike", "with", "Flora"], [3, 15]],
            [["Park", "hike"], [20, 20, 20]],
            [["Kindergeburtstagsfeier", "mit"], [21, 21]],
            [["Ab"], [2]],
        ],
        "offsets": [
            [3, 90.0, 15.0],
            [3, 270.0, 15.0],
            [2, 179.9, 15.0],
            [2, 180.0, 15.0],
        ],
        "radii": [
            [2, 88.0, 15.0, True],
            [2, 88.0, 15.0, False],
            [3, 88.0, 15.0, True],
        ],
        "overlaps": [
            [
                {"r": 95.5, "lo": 0, "span": 30},
                {"r": 80.5, "lo": 0, "span": 30},
            ],
            [
                {"r": 95.5, "lo": 0, "span": 30},
                {"r": 81.5, "lo": 0, "span": 30},
            ],
            [
                {"r": 95.5, "lo": 0, "span": 30},
                {"r": 81.5, "lo": 40, "span": 20},
            ],
            [
                {"r": 95.5, "lo": 350, "span": 30},
                {"r": 81.5, "lo": 10, "span": 20},
            ],
            [
                {"s0": 50, "s1": 120, "t0": 0, "t1": 15},
                {"s0": 50, "s1": 120, "t0": 15, "t1": 30},
            ],
            [
                {"s0": 50, "s1": 120, "t0": 0, "t1": 15},
                {"s0": 50, "s1": 120, "t0": 14, "t1": 29},
            ],
            [
                {"s0": 50, "s1": 80, "t0": 0, "t1": 15},
                {"s0": 85, "s1": 120, "t0": 10, "t1": 25},
            ],
        ],
        "radial": [
            [_ONE_RING_SECTOR, "a" * 10 + " " + "b" * 72, 2],
            [_ONE_RING_SECTOR, "a" * 10 + " " + "b" * 74, 2],
            [_ONE_RING_SECTOR, "a" * 10 + " " + "b" * 75, 2],
            [_ONE_RING_SECTOR, "a" * 10 + " " + "b" * 73, 3],
            [_ONE_RING_SECTOR, "a" * 73, None],
        ],
        "arc": [
            [_ONE_RING_SECTOR, "a" * 50 + " " + "b" * 65, False],
            [_ONE_RING_SECTOR, "a" * 65 + " " + "b" * 50, False],
            [_ONE_RING_SECTOR, "a" * 65 + " " + "b" * 50, True],
            [_ONE_RING_SECTOR, "a" * 82 + " " + "b" * 50, True],
            [_ONE_RING_SECTOR, "a" * 75 + " " + "b" * 40, True],
            [_ONE_RING_SECTOR, "a" * 75 + " " + "b" * 40, False],
            [
                _ONE_RING_SECTOR,
                " ".join(["a" * 70, "b" * 70, "c" * 30]),
                True,
                3,
            ],
            [
                _ONE_RING_SECTOR,
                " ".join(["a" * 60, "b" * 80, "c" * 30]),
                True,
                3,
            ],
            [
                _ONE_RING_SECTOR,
                " ".join(["a" * 70, "b" * 70, "c" * 30]),
                False,
                3,
            ],
        ],
    }
    result = subprocess.run(
        [
            node_runtime.node_binary(),
            "--input-type=module",
            "-e",
            _MULTI_JS,
            fr.MODULE_PATH.as_uri(),
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env={"TZ": rt.TIME_ZONE},
        cwd="/",
    )
    assert result.returncode == 0, result.stderr
    loaded: dict[str, Any] = json.loads(result.stdout)
    return loaded


def test_the_line_reading_splits_glyphs_into_lines(
    multi_run: dict[str, Any],
) -> None:
    """The instrument: a label's glyphs, in reading order, start a new line
    where a glyph's center lies more than half the 15 px line box from the line
    so far (in radius for an arc label, across the axis for a radial one); a
    line's text has single spaces where whitespace separates its glyphs, and
    the space at a break belongs to neither line."""
    assert multi_run["lines"] == [
        ["Park hike", "with Flora"],
        ["Abc"],
        ["Ab", "c"],
        ["Fixture", "Doubled x", "Spaces"],
    ]


def test_the_line_breaking_encodes_the_fits_term(
    multi_run: dict[str, Any],
) -> None:
    """The instrument, *fits* for several lines: a text fits on exactly as many
    lines as it has rooms when it breaks at its spaces into that many non-empty
    lines, each no wider than its room (1 px per character here): "Park hike" /
    "with Flora" in rooms of 9 and 10; "Park" / "hike with Flora" in 8 and 15;
    not when the first room holds no word or a word is wider than its line;
    never on more lines than it has words."""
    assert multi_run["breaks"] == [True, True, False, False, False, True]


def test_the_slots_put_the_first_line_on_the_side_the_tops_point_to(
    multi_run: dict[str, Any],
) -> None:
    """The instrument: radial slots run across the radius (along n = (cos phi,
    sin phi)) from the tops' side, -n below 180 degrees (text center to rim)
    and +n from 180 on; arc slots run outermost first when the tops point away
    from the center, innermost first otherwise, a line box apart about the
    ring's middle radius."""
    assert multi_run["offsets"] == [
        [-15.0, 0.0, 15.0],
        [15.0, 0.0, -15.0],
        [-7.5, 7.5],
        [7.5, -7.5],
    ]
    assert multi_run["radii"] == [
        [95.5, 80.5],
        [80.5, 95.5],
        [103.0, 88.0, 73.0],
    ]


def test_the_overlap_reading_measures_shared_text(
    multi_run: dict[str, Any],
) -> None:
    """The instrument: concentric arc lines a full line box apart do not
    overlap, 14 px apart over shared angles they do (also across 00:00), and
    not over disjoint angles; radial lines side by side a line box apart do
    not, 1 px closer they do, and not when their ranges along the axis are
    disjoint."""
    assert multi_run["overlaps"] == [
        False,
        True,
        False,
        True,
        False,
        True,
        False,
    ]


def test_the_multi_line_fit_matches_the_closed_form_room(
    multi_run: dict[str, Any],
) -> None:
    """The instrument, *fits* for several lines, in an empty 45-degree sector
    of a ring from 50 to 126 px (1 px per character): two radial lines side by
    side about the radius, each centered on the middle radius (88), meet the
    rim at their outer corner: surely, with the line box and pitch grown to
    15.5 px, each holds 2 * (h - shift) - 0.5 = 72.6 px, h = sqrt(126^2 -
    15.5^2) - 88 and shift = (hypot(88 + h, 15.5) - (88 + h)) / 2 the move
    inward that centers the line's distances on the middle radius; at all, 2 *
    h' + 0.5 = 74.8 px with h' for 14.5 px; a single line is not their
    business. Two arc lines, about circles 15.5 px apart on the middle radius,
    hold their angle at the band's inner edge less 0.5 px: about 56.6 px
    innermost and 68.8 px outermost (at all, at the outer edge of bands 14.5 px
    apart plus 0.5 px); the first line is the inner one where the tops point
    toward the center. The circles may also lie further apart, 1 px at a time,
    while the bands stay in the ring (the lines need only not overlap and
    center on the middle radius): the outer line grows and the inner one
    shrinks by as much. So 75 px then 40 px fit surely on circles 31.5 px apart
    (outer about 75.1 px, inner 50.3 px), which lines 15.5 px apart cannot
    hold; 82 px then 50 px fit only at all (circles 17.5 px apart: 82.4 and
    68.6 px), as surely the inner line holds under 44 px once the outer holds
    82; and 75 px first on the inner line fits nowhere. A line between the
    outermost and innermost may lie anywhere a line box or more from each (only
    those two are bound, through the radial midpoint), 0.5 px at a time: so 70,
    70 and 30 px fit surely on three lines, the outermost and innermost 30 px
    either side of the middle radius and the middle one packed against the
    outermost (circle 102.5: about 74 px, against about 62.7 px on the middle
    radius, where evenly spaced lines put it); 60, 80 and 30 px fit only at all
    (the middle line holds 80 px only at all, at most about 88 px there, and
    under 75.5 px on the middle radius); and 70 px first on the innermost line
    fits nowhere (at most about 64 px)."""
    radial = multi_run["radial"]
    assert radial[0] == {"sure": True, "any": True}
    assert radial[1] == {"sure": False, "any": True}
    assert radial[2] == {"sure": False, "any": False}
    # Three lines need three words.
    assert radial[3] == {"sure": False, "any": False}
    assert radial[4] == {"sure": False, "any": False}
    arc = multi_run["arc"]
    assert arc[0]["sure"] is True
    assert arc[1]["sure"] is False
    assert arc[2]["sure"] is True
    assert arc[3] == {"sure": False, "any": True}
    assert arc[4] == {"sure": True, "any": True}
    assert arc[5] == {"sure": False, "any": False}
    assert arc[6] == {"sure": True, "any": True}
    assert arc[7] == {"sure": False, "any": True}
    assert arc[8] == {"sure": False, "any": False}


# ---------------------------------------------------------------------------
# The gutter
# ---------------------------------------------------------------------------

GUTTER_CHECKS = ["edge_icons", "gutter", "ticks", "upright"]


def test_the_module_checks_the_gutter_on_every_fixture() -> None:
    """The module exports them as ``GUTTER_CHECKS``, reports them per fixture
    under ``gutter``, counts a failed one against ``ok``, and measures them on
    every fixture (not behind an expectation)."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    m = re.search(
        r"^export const GUTTER_CHECKS = (\[.*?\]);", source, flags=re.M
    )
    assert m and json.loads(m.group(1)) == GUTTER_CHECKS
    assert re.search(
        r"\[r\.rings, r\.sun_rim, r\.travel, r\.labels, r\.gutter[\],]",
        source,
    )
    assert re.search(r"^\s*gutter: g\.checks,$", source, flags=re.M)
    assert re.search(
        r"^    await measureGutter\(scene, fixture, g, measured,",
        source,
        flags=re.M,
    )
    assert "\n    measureUpright(scene, fixture, g, measured);\n" in source
    for name, want in (
        ("RING_CHECKS", RING_CHECKS),
        ("SUN_RIM_CHECKS", SUN_RIM_CHECKS),
        ("TRAVEL_CHECKS", TRAVEL_CHECKS),
    ):
        got = re.search(
            rf"^export const {name} = (\[.*?\]);", source, flags=re.M
        )
        assert got and json.loads(got.group(1)) == want, name


def test_travel_icons_on_no_rim_colour_are_not_inconclusive() -> None:
    """A travel icon in the gutter lies on no day/night colour, so the travel
    icons' contrast check does not report it as inconclusive (the gutter's
    ``edge_icons`` judges its contrast)."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    assert "lies on no rim colour" not in source


_GUTTER_ABOUT = {
    "a sun icon at 00:00, travel icons merged and moved beside it, on a "
    "380 px dial",
    "a sun icon at 00:00, travel icons merged and moved beside it, on a "
    "280 px dial",
    "a sun icon at 23:59, travel icons merged and moved beside it, on a "
    "380 px dial",
    "a sun icon at 23:59, travel icons merged and moved beside it, on a "
    "280 px dial",
    "`show_sun: false` on a 380 px dial (ticks stay in the sky band)",
    "`show_sun: false` on a 280 px dial (ticks stay in the sky band)",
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
        rim = f["expect"]["rim"]
        if sun is None:
            assert f["config"]["show_sun"] is False, fid
            assert rim["mode"] == "none", fid
            continue
        assert {sun["rise"], sun["set"]} & {
            fx.GUTTER_SUNRISE,
            fx.GUTTER_SUNSET,
        }, fid
        assert (rim["mode"], rim["rise"], rim["set"]) == (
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

ALARM_CHECKS = ["icon", "no_icon", "moves"]


def test_the_module_checks_the_alarm_icon() -> None:
    """The module exports them as ``ALARM_CHECKS``, reports them per fixture
    under ``alarm`` and counts a failed one against ``ok``."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    m = re.search(
        r"^export const ALARM_CHECKS = (\[.*?\]);", source, flags=re.M
    )
    assert m and json.loads(m.group(1)) == ALARM_CHECKS
    m = re.search(
        r"^export const GUTTER_CHECKS = (\[.*?\]);", source, flags=re.M
    )
    assert m and json.loads(m.group(1)) == GUTTER_CHECKS
    assert re.search(
        r"\[r\.rings, r\.sun_rim, r\.travel, r\.labels, r\.gutter, "
        r"r\.alarm[\],]",
        source,
    )
    assert re.search(r"^\s*alarm: a\.checks,$", source, flags=re.M)


HAND_CHECKS = ["stops_at_gutter"]


def test_the_module_checks_the_hour_hand_on_every_fixture() -> None:
    """The hour hand stops at the sky band: the module exports the check as
    ``HAND_CHECKS``, reports it per fixture under ``hand``, counts a failed one
    against ``ok``, and measures it on every fixture (not behind an
    expectation), against the sky band ``measureGutter`` reads, with no pixel
    of the ``.hand`` allowed past that band's outer radius beyond the slack the
    gutter checks use."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    m = re.search(r"^export const HAND_CHECKS = (\[.*?\]);", source, flags=re.M)
    assert m and json.loads(m.group(1)) == HAND_CHECKS
    assert re.search(
        r"\[r\.rings, r\.sun_rim, r\.travel, r\.labels, r\.gutter, "
        r"r\.alarm, r\.hand[\],]",
        source,
    )
    assert re.search(r"^\s*hand: h\.checks,$", source, flags=re.M)
    assert re.search(
        r"^    await measureGutter\(scene, fixture, g, measured,.*\n.*\n"
        r"    \);\n    await measureHand\(scene, h, measured\);$",
        source,
        flags=re.M,
    )
    assert re.search(r"^  measured\.skyBand = band;$", source, flags=re.M)
    body = re.search(
        r"\nasync function measureHand\(scene, h, measured\) \{\n(.*?)\n\}\n",
        source,
        re.S,
    )
    assert body, "the module has no measureHand"
    assert 'querySelectorAll(".hand")' in body.group(1)
    assert "band.outer + BAND_SLACK_PX" in body.group(1)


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
# The weather stripes
# ---------------------------------------------------------------------------

WEATHER_CHECKS = [
    "ticks",
    "stripes",
    "temperature",
    "precipitation",
    "no_value",
    "numerals",
]


def test_the_module_checks_the_weather_stripes() -> None:
    """The module exports them as ``WEATHER_CHECKS``, reports them per
    fixture under ``weather``, counts a failed one against ``ok``, measures
    them after the hour hand on every fixture that expects weather, and
    hands the card a fake ``hass.connection``."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    m = re.search(
        r"^export const WEATHER_CHECKS = (\[.*?\]);", source, flags=re.M
    )
    assert m and json.loads(m.group(1)) == WEATHER_CHECKS
    assert re.search(
        r"\[r\.rings, r\.sun_rim, r\.travel, r\.labels, r\.gutter, "
        r"r\.alarm, r\.hand, r\.weather[\],]",
        source,
    )
    assert re.search(r"^\s*weather: wv\.checks,$", source, flags=re.M)
    assert re.search(
        r"^    await measureHand\(scene, h, measured\);\n"
        r"    await measureWeather\(scene, fixture, wv, measured,",
        source,
        flags=re.M,
    )
    assert re.search(
        r"^    connection: fakeConnection\(fixture\),$", source, flags=re.M
    )
    for name, want in (
        ("RING_CHECKS", RING_CHECKS),
        ("SUN_RIM_CHECKS", SUN_RIM_CHECKS),
        ("TRAVEL_CHECKS", TRAVEL_CHECKS),
        ("GUTTER_CHECKS", GUTTER_CHECKS),
        ("ALARM_CHECKS", ALARM_CHECKS),
        ("HAND_CHECKS", HAND_CHECKS),
    ):
        got = re.search(
            rf"^export const {name} = (\[.*?\]);", source, flags=re.M
        )
        assert got and json.loads(got.group(1)) == want, name


_WEATHER_ABOUT = {
    "a day of forecast hours across both clamps, on a 380 px dial",
    "a day of forecast hours across both clamps, on a 280 px dial",
    "ended hours, hours beyond the forecast, and missing or non-numeric values",
    "a day of forecast hours in °F",
    "`show_sun: false` with a forecast (the day/night stripe dark)",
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
    entity, with the fake subscription's forecast and the band's expectation
    (the dial day's forecast hours, recomputed here); every other fixture
    expects no weather and names no weather entity. The day-long cards expect
    every hour lit, at 380 and 280 px, across both clamps, and the fall-back
    day's first -10 °C at 02:00 is not the coldest shown hour: -1 °C is. The
    widths are worked out by hand: a number off by less than the browser
    check's tolerance fails nothing else."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    stripes = {f.id for f in fx.WEATHER_FIXTURES}
    assert {fixtures[i]["about"] for i in stripes} == _WEATHER_ABOUT
    # The weather-mark fixtures name the weather entity too.
    by_id = {f.id: f for f in (*fx.WEATHER_FIXTURES, *fx.MARK_FIXTURES)}
    assert set(by_id) <= set(fixtures)
    for fid, f in fixtures.items():
        if fid not in by_id:
            assert f["expect"]["weather"] is None, fid
            assert "weather_entity" not in f["config"], fid
            continue
        card = by_id[fid].weather
        assert card is not None
        assert f["config"]["weather_entity"] == fx.WEATHER_ENTITY, fid
        assert f["weather"]["entity"] == fx.WEATHER_ENTITY, fid
        assert f["weather"]["forecasts"] == [
            {"since": None, "forecast": json.loads(card.forecast_json)}
        ]
        assert f["expect"]["weather"] == card.expect_payload(f["frames"][0])
    modes = {fixtures[i]["expect"]["weather"]["mode"] for i in by_id}
    assert modes == set(fx.STRIPE_MODES)
    day = fixtures[fx.WEATHER_DAY.id]["expect"]["weather"]["hours"]
    assert [h["hour"] for h in day] == list(range(24))
    assert all(h["start"] is not None for h in day)
    temps = {h["temperature"] for h in day}
    assert {-25.0, -10.0, 30.0, 45.0} <= temps
    chances = [h["precipitation"] for h in day]
    assert {0.0, 100.0} <= set(chances)
    # 70 °C apart: 15 °C is 1 + 4 * 40 / 70 px.
    want = {-25: 1, 45: 5, 15: 1 + 160 / 70}
    got = {h["temperature"]: h["temperature_px"] for h in day}
    assert {t: got[t] for t in want} == pytest.approx(want)
    assert day[3]["precipitation_px"] == pytest.approx(6 * 60 / 100)
    assert fixtures[fx.WEATHER_DAY_NARROW.id]["width"] == 280
    ended = fixtures[fx.WEATHER_ENDED_AND_MISSING.id]["expect"]["weather"]
    lit = [h["hour"] for h in ended["hours"] if h["start"] is not None]
    assert lit == list(range(10, 18))
    fall = fixtures[fx.WEATHER_FALL_BACK.id]["expect"]["weather"]["hours"]
    assert (fall[2]["temperature"], fall[2]["precipitation"]) == (30.0, 90.0)
    assert (fall[2]["temperature_px"], fall[23]["temperature_px"]) == (5, 1)
    equal = fixtures[fx.MARKS_BESIDE_SUN.id]["expect"]["weather"]["hours"]
    assert {(h["temperature"], h["temperature_px"]) for h in equal} == {(10, 5)}
    spring = fixtures[fx.WEATHER_SPRING_FORWARD.id]["expect"]["weather"]
    assert spring["hours"][2]["start"] is None
    fahrenheit = fixtures[fx.WEATHER_FAHRENHEIT.id]["expect"]["weather"]
    assert [h["temperature"] for h in fahrenheit["hours"]] == pytest.approx(
        [h["temperature"] for h in day]
    )


# The weather instrument's pure parts, run in node: columns of synthetic
# dial images, the value judgements on hand-built colours, and the fake
# connection.
_WEATHER_JS = r"""
const mod = await import(process.argv[1]);
let input = "";
for await (const chunk of process.stdin) input += chunk;
const { images, judge, dark } = JSON.parse(input);
const mix = (a, b, t) => a.map((v, k) => Math.round(v * (1 - t) + b[k] * t));
const colourAt = (rings, r) => {
  let rgb = dark;
  for (const g of rings) if (r < g.outer && r >= g.inner) rgb = g.rgb;
  return rgb;
};
// Rings of colour on the dark dial; with *soft*, each pixel is the mean
// of four radial sub-samples across it (anti-aliased edges).
const image = ({ size, rings, soft }) => {
  const data = new Uint8ClampedArray(size * size * 4);
  const c = size / 2;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const r = Math.hypot(x + 0.5 - c, y + 0.5 - c);
      let rgb = colourAt(rings, r);
      if (soft) {
        const subs = [-0.375, -0.125, 0.125, 0.375].map((d) => colourAt(rings, r + d));
        rgb = [0, 1, 2].map((k) => Math.round(subs.reduce((acc, v) => acc + v[k], 0) / subs.length));
      }
      const o = (y * size + x) * 4;
      data[o] = rgb[0]; data[o + 1] = rgb[1]; data[o + 2] = rgb[2]; data[o + 3] = 255;
    }
  }
  return data;
};
const columns = images.map((im) => {
  const data = image(im);
  const each = im.angles.map((deg) => {
    const runs = mod.stripeRuns(mod.column(data, im.size, deg), dark);
    const st = mod.skyStripes(runs);
    return st && st.map((s) => ({ outer: s.outer, inner: s.inner, width: s.width, rgb: s.rgb }));
  });
  const found = each.filter(Boolean);
  return { each, median: found.length ? mod.medianStripes(found) : null };
});
const verdicts = judge.map(({ temps, chances }) => {
  const got = {};
  const wv = { check(c, ok, detail) {
    if (!got[c]) got[c] = { status: "pass", detail: [] };
    if (!ok) { got[c].status = "fail"; got[c].detail.push(detail); }
  } };
  mod.judgeWeatherValues(temps, chances, dark, wv);
  return got;
});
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
process.stdout.write(JSON.stringify({ columns, verdicts, fake }));
"""

_DARK = [37, 37, 38]
_GOLD = [140, 100, 16]
_NIGHT = [18, 24, 48]
_GREEN = [40, 150, 60]
_BLUE = [90, 120, 200]
_STRIPE_IMAGES = [
    # id, rings (outer, inner, colour), soft edges, the day/night stripe's
    # width (None: no such stripe)
    ("soft", [(170, 164, _GOLD), (164, 158, _GREEN)], True, 6),
    ("thin", [(170, 166, _GOLD), (166, 158, _GREEN)], False, 4),
    ("dark_beside_it", [(170, 164, _GOLD), (160, 158, _GREEN)], True, 6),
    ("dark_line_by_night", [(170, 164, _NIGHT), (163, 158, _BLUE)], True, 6),
    ("nothing", [], False, None),
]  # fmt: skip
# The middle of every hour, where the module reads the stripes.
_STRIPE_ANGLES = [h * 15 + 7.5 for h in range(24)]


def _hsl(hue: float) -> list[int]:
    r, g, b = colorsys.hls_to_rgb((hue % 360) / 360, 0.35, 0.7)
    return [round(r * 255), round(g * 255), round(b * 255)]


def _temp_rgb(t: float) -> list[int]:
    return _hsl(240 * (30 - min(30.0, max(-10.0, t))) / 40)


def _chance_rgb(
    p: float, full: tuple[int, int, int] = (111, 143, 191)
) -> list[int]:
    k = min(100.0, max(0.0, p)) / 100
    return [round(d + (f - d) * k) for d, f in zip(_DARK, full, strict=True)]


def _judge_case(
    temp_rgb: Any = _temp_rgb, chance_rgb: Any = _chance_rgb
) -> dict[str, Any]:
    temps = [
        {"value": t, "rgb": temp_rgb(t), "hour": h}
        for h, t in enumerate(fx.DAY_TEMPERATURES)
    ]
    chances = []
    for h, p in enumerate(fx.DAY_CHANCES):
        c = fx.chance(p)
        assert c is not None
        chances.append({"value": c, "rgb": chance_rgb(c), "hour": h})
    return {"temps": temps, "chances": chances}


def _swap(t: float) -> list[int]:
    """-5 °C coloured as 20 °C, and 20 °C as -5 °C."""
    return _temp_rgb(20 if t == -5 else -5 if t == 20 else t)


_JUDGE_CASES = [
    # id, case, checks expected to fail
    ("good", _judge_case(), set()),
    ("warmer_bluer", _judge_case(temp_rgb=_swap), {"temperature"}),
    ("cold_not_blue",
     _judge_case(temp_rgb=lambda t: _hsl(230) if t <= -10 else _temp_rgb(t)),
     {"temperature"}),
    ("hot_not_red",
     _judge_case(temp_rgb=lambda t: _hsl(8) if t >= 30 else _temp_rgb(t)),
     {"temperature"}),
    ("grey", _judge_case(temp_rgb=lambda t: [90, 90, 90] if t == 5 else _temp_rgb(t)),
     {"temperature"}),
    ("chance_falls",
     _judge_case(chance_rgb=lambda p: _chance_rgb(100 - p) if 0 < p < 100 else _chance_rgb(p)),
     {"precipitation"}),
    ("zero_lit",
     _judge_case(chance_rgb=lambda p: _chance_rgb(20) if p == 0 else _chance_rgb(p)),
     {"precipitation"}),
    ("full_dim",
     _judge_case(chance_rgb=lambda p: _chance_rgb(p, (60, 62, 70))), {"precipitation"}),
]  # fmt: skip


@pytest.fixture(scope="module")
def weather_run() -> dict[str, Any]:
    payload = {
        "images": [
            {
                "size": 380,
                "rings": [
                    {"outer": o, "inner": i, "rgb": c} for o, i, c in rings
                ],
                "soft": soft,
                "angles": _STRIPE_ANGLES,
            }
            for _, rings, soft, _ in _STRIPE_IMAGES
        ],
        "judge": [case for _, case, _ in _JUDGE_CASES],
        "dark": _DARK,
    }
    result = subprocess.run(
        [
            node_runtime.node_binary(),
            "--input-type=module",
            "-e",
            _WEATHER_JS,
            fr.MODULE_PATH.as_uri(),
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={"TZ": rt.TIME_ZONE},
        cwd="/",
    )
    assert result.returncode == 0, result.stderr
    loaded: dict[str, Any] = json.loads(result.stdout)
    return loaded


@pytest.mark.parametrize(
    "index", range(len(_STRIPE_IMAGES)), ids=[c[0] for c in _STRIPE_IMAGES]
)
def test_the_stripe_reading_finds_the_day_night_stripe(
    weather_run: dict[str, Any], index: int
) -> None:
    """The reading, on synthetic 380 px dials: the ring after the dark gutter
    is the day/night stripe at the middle of every hour, crisp or anti-aliased,
    beside a fill, beside dark or beside a 1 px dark line, its median width
    within half a pixel (a 4 px one under the 4.5 px the module requires), and
    the weather band's halves are the 6 px and the next 6 px inward of it; a
    dark dial has none."""
    name, rings, _, width = _STRIPE_IMAGES[index]
    got = weather_run["columns"][index]
    if width is None:
        assert got["each"] == [None] * len(_STRIPE_ANGLES), name
        return
    inner, color = rings[0][1:]
    assert all(c and c[0]["rgb"] == color for c in got["each"]), name
    day_night, *halves = got["median"]
    assert day_night["width"] == pytest.approx(width, abs=0.5)
    assert name != "thin" or day_night["width"] < 4.5
    assert [(h["outer"], h["inner"]) for h in halves] == [
        (inner, inner - 6),
        (inner - 6, inner - 12),
    ]


@pytest.mark.parametrize(
    "index", range(len(_JUDGE_CASES)), ids=[c[0] for c in _JUDGE_CASES]
)
def test_the_value_judgement_orders_temperatures_and_chances(
    weather_run: dict[str, Any], index: int
) -> None:
    """The judgement, on hand-built hour colours: a hue falling linearly from
    240 at -10 °C to 0 at 30 °C (clamped) and a precipitation colour
    brightening from the gutter's dark at 0 % pass; a warmer hour bluer than a
    colder one, a cold end off 240, a hot end off 0, a grey temperature, a
    falling contrast, a lit 0 % and a 100 % under 2:1 each fail their check and
    no other."""
    name, _, failing = _JUDGE_CASES[index]
    got = weather_run["verdicts"][index]
    assert set(got) == {"temperature", "precipitation"}, name
    assert {c for c, v in got.items() if v["status"] == "fail"} == failing, (
        name,
        got,
    )


def test_the_fake_connection_answers_only_the_hourly_forecast_subscribe(
    weather_run: dict[str, Any],
) -> None:
    """The browser render's fake ``hass.connection``: an hourly
    ``weather/subscribe_forecast`` for the fixture's entity, while it has a
    state, resolves, is sent the fixture's forecast once and closes on
    unsubscribe; another message type, entity or forecast type, a missing
    state or a failing subscribe rejects with Home Assistant's codes."""
    got = {f["name"]: f for f in weather_run["fake"]}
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


# The gutter's tick check on a weather card: the sky band is the day/night
# stripe and the weather band, which paints over the rim's inner 12 px and so
# hides it from the rim footprint. Run in node on synthetic dials: the rim
# footprint's band, the stripes' radii as measureWeather reads them, the
# band measureGutter chooses from the two, and the tick placement judged
# against it; and the card controlBand measures.
_GUTTER_BAND_JS = r"""
const mod = await import(process.argv[1]);
let input = "";
for await (const chunk of process.stdin) input += chunk;
const { size, dark, cards, ticks, angles, fixtures } = JSON.parse(input);
const image = (rings) => {
  const data = new Uint8ClampedArray(size * size * 4);
  const c = size / 2;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const r = Math.hypot(x + 0.5 - c, y + 0.5 - c);
      let rgb = dark;
      for (const g of rings) if (r < g.outer && r >= g.inner) rgb = g.rgb;
      const o = (y * size + x) * 4;
      data[o] = rgb[0]; data[o + 1] = rgb[1]; data[o + 2] = rgb[2]; data[o + 3] = 255;
    }
  }
  return data;
};
const grid = new mod.Grid(size);
// 2 px wide radial ticks, each from its inner to its outer radius.
const tickFlags = (list) => {
  const flags = new Uint8Array(grid.pixels.length);
  for (let i = 0; i < grid.pixels.length; i++) {
    const r = grid.radius[i];
    for (const t of list) {
      const d = Math.abs(((grid.angle[i] - t.deg + 540) % 360) - 180);
      if ((d * Math.PI * r) / 180 <= 1 && r >= t.inner && r <= t.outer) flags[i] = 1;
    }
  }
  return flags;
};
const judge = (band, flags) => {
  const got = { status: "pass", detail: [] };
  const g = { check(c, ok, detail) {
    if (c !== "ticks") throw new Error(`check ${c}`);
    if (!ok) { got.status = "fail"; got.detail.push(detail); }
  } };
  got.judged = mod.judgeTickPlacement(grid, flags, band, g);
  return got;
};
let cached = null;
const out = [];
for (const card of cards) {
  const renders = {
    withRim: { data: image(card.with_rim) },
    withoutRim: { data: image(card.without_rim) },
    edge: size / 2 - 1.5,
  };
  renders.footprint = mod.rimFootprint(grid, renders);
  const own = mod.skyBand({ grid }, renders);
  let radii = null;
  if (card.stripes) {
    // As weatherStripes: a card with no rim has no day/night stripe to read.
    const found = (own ? angles : [])
      .map((deg) => mod.skyStripes(mod.stripeRuns(mod.column(renders.withRim.data, size, deg), dark)))
      .filter(Boolean);
    radii = found.length >= 3 ? mod.medianStripes(found) : cached;
    if (found.length >= 3) cached = radii;
  }
  const chosen = mod.gutterBand(own, radii);
  const verdicts = {};
  for (const [name, list] of Object.entries(ticks)) {
    const flags = tickFlags(list);
    verdicts[name] = {
      chosen: chosen ? judge(chosen.band, flags) : null,
      own: own ? judge(own, flags) : null,
    };
  }
  out.push({ name: card.name, own, radii, chosen, verdicts });
}
const controls = fixtures.map((f) => {
  const before = JSON.stringify(f);
  const c = mod.controlCard(f);
  return { id: f.id, config: c.config, sun: c.states["sun.sun"] || null, untouched: JSON.stringify(f) === before };
});
process.stdout.write(JSON.stringify({ out, controls }));
"""

_SIZE = 380
_EDGE = _SIZE / 2
# The card's places, (outer, inner) px from the center of a 380 px dial: the
# rim 20 to 38 px in from the edge, its outer 6 px the visible day/night
# stripe, then a dark px, a full temperature fill 27 to 32 and a full
# precipitation fill 32 to 38.
_RIM = (_EDGE - 20, _EDGE - 38)
_DAY_NIGHT = (_EDGE - 20, _EDGE - 26)
_TEMPERATURE = (_EDGE - 27, _EDGE - 32)
_PRECIPITATION = (_EDGE - 32, _EDGE - 38)
_STRIPES = [(*_TEMPERATURE, _GREEN), (*_PRECIPITATION, _BLUE)]
_GUTTER_CARDS = [
    # name, rings with the rim, rings with the rim hidden, shows stripes
    ("weather", [(*_DAY_NIGHT, _GOLD), *_STRIPES], _STRIPES, True),
    # show_sun: false: no rim, a dark day/night stripe; its stripe radii
    # come from the last card of its width that showed them.
    ("weather_show_sun_false", _STRIPES, _STRIPES, True),
    ("plain", [(*_RIM, _GOLD)], [], False),
    ("uncoloured", [], [], False),
]  # fmt: skip


def _hour_ticks(**moved: tuple[float, float]) -> list[dict[str, float]]:
    """The 24 hour ticks, 156.5 to 169.5 px out (13 px, as the card paints
    them), but those *moved* (keyed ``at_<degrees>``) to their own inner and
    outer radius."""
    ticks = []
    for hour in range(24):
        inner, outer = moved.get(f"at_{hour * 15}", (156.5, 169.5))
        ticks.append({"deg": hour * 15.0, "inner": inner, "outer": outer})
    return ticks


_TICK_SETS = {
    "full": _hour_ticks(),
    # The 00:00 tick reaches 5 px into the gutter past the day/night edge.
    "into_gutter": _hour_ticks(at_0=(160.0, _DAY_NIGHT[0] + 5)),
    # The 06:00 tick reaches 6 px inward past the precipitation stripe.
    "past_precipitation": _hour_ticks(at_90=(_PRECIPITATION[1] - 6, 166.0)),
}


@pytest.fixture(scope="module")
def gutter_band_run(options: dict[str, Any]) -> dict[str, Any]:
    def rings(spec: list[tuple[float, float, list[int]]]) -> list[Any]:
        return [{"outer": o, "inner": i, "rgb": c} for o, i, c in spec]

    payload = {
        "size": _SIZE,
        "dark": _DARK,
        "cards": [
            {
                "name": name,
                "with_rim": rings(with_rim),
                "without_rim": rings(without),
                "stripes": stripes,
            }
            for name, with_rim, without, stripes in _GUTTER_CARDS
        ],
        "ticks": _TICK_SETS,
        "angles": _STRIPE_ANGLES,
        "fixtures": options["fixtures"],
    }
    result = subprocess.run(
        [
            node_runtime.node_binary(),
            "--input-type=module",
            "-e",
            _GUTTER_BAND_JS,
            fr.MODULE_PATH.as_uri(),
        ],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={"TZ": rt.TIME_ZONE},
        cwd="/",
    )
    assert result.returncode == 0, result.stderr
    loaded: dict[str, Any] = json.loads(result.stdout)
    return loaded


def _card(run: dict[str, Any], name: str) -> dict[str, Any]:
    card: dict[str, Any] = next(c for c in run["out"] if c["name"] == name)
    return card


def _failing_ticks(verdict: dict[str, Any]) -> list[str]:
    return [re.sub(r" deg .*", "", d) for d in verdict["detail"]]


@pytest.mark.parametrize("name", ["weather", "weather_show_sun_false"])
def test_the_gutter_sky_band_of_a_weather_card_is_the_stripes_span(
    gutter_band_run: dict[str, Any], name: str
) -> None:
    """The ticks on a card that shows the weather band: the sky band runs
    from the day/night stripe's outer edge to the weather band's inner edge,
    whether the rim shows (a coloured day/night stripe) or not (`show_sun:
    false`, radii from the last card of its width). The card's 13 px hour ticks
    lie in it. The rim footprint alone, which the weather band narrows to its
    outer 6 px, fails them (what a control card that kept its weather would
    read); without the rim there is no footprint."""
    card = _card(gutter_band_run, name)
    assert card["chosen"]["from"] == "stripes", card
    band = card["chosen"]["band"]
    assert band["outer"] == pytest.approx(_DAY_NIGHT[0], abs=0.5)
    assert band["inner"] == pytest.approx(_PRECIPITATION[1], abs=0.5)
    full = card["verdicts"]["full"]
    assert full["chosen"]["status"] == "pass", full
    assert full["chosen"]["judged"] == 24
    if name == "weather":
        own = card["own"]
        # The day/night stripe's 6 px alone (163.7..170.4 px in a browser).
        assert own["inner"] == pytest.approx(_DAY_NIGHT[1], abs=1.5), own
        assert own["outer"] == pytest.approx(_DAY_NIGHT[0], abs=1.5), own
        assert full["own"]["status"] == "fail"
        assert len(full["own"]["detail"]) == 24
    else:
        assert card["own"] is None
        assert card["radii"] == _card(gutter_band_run, "weather")["radii"]


@pytest.mark.parametrize("name", ["weather", "weather_show_sun_false", "plain"])
@pytest.mark.parametrize(
    ("ticks", "failing"),
    [
        ("into_gutter", ["tick at 0.00"]),
        ("past_precipitation", ["tick at 90.00"]),
    ],
)
def test_the_gutter_sky_band_still_fails_a_tick_outside_it(
    gutter_band_run: dict[str, Any], name: str, ticks: str, failing: list[str]
) -> None:
    """Taking the band from the stripes does not loosen the tick check: a tick
    pushed 5 px out into the gutter, or drawn 6 px inward past the
    precipitation stripe's inner edge, still fails, and only that tick, on a
    weather card with or without the rim and on a card with no stripes (whose
    band stays the rim footprint's)."""
    verdict = _card(gutter_band_run, name)["verdicts"][ticks]["chosen"]
    assert verdict["status"] == "fail", verdict
    assert _failing_ticks(verdict) == failing, verdict


def test_a_card_without_stripes_keeps_the_rim_footprint(
    gutter_band_run: dict[str, Any],
) -> None:
    """With no weather stripes the sky band is the rim footprint's, as
    before (the full 18 px rim, with the hour ticks in it); a card that
    paints neither has none, and measureGutter asks controlBand."""
    plain = _card(gutter_band_run, "plain")
    assert plain["chosen"]["from"] == "rim"
    assert plain["chosen"]["band"] == plain["own"]
    assert plain["own"]["outer"] == pytest.approx(_RIM[0], abs=1.5)
    assert plain["own"]["inner"] == pytest.approx(_RIM[1], abs=1.5)
    assert plain["verdicts"]["full"]["chosen"]["status"] == "pass"
    assert _card(gutter_band_run, "uncoloured")["chosen"] is None


def test_the_control_band_card_shows_no_weather(
    gutter_band_run: dict[str, Any], options: dict[str, Any]
) -> None:
    """controlBand, which places the sky band of a card that paints none,
    measures the same card with `show_sun: true`, a valid `sun.sun` and no
    `weather_entity`: on the `show_sun: false`, fall-back and
    spring-forward weather fixtures it would otherwise read the rim the
    stripes narrow. It leaves the fixture as it was; and the module reads
    the stripes before measureGutter, which judges by them."""
    fixtures = {f["id"]: f for f in options["fixtures"]}
    for c in gutter_band_run["controls"]:
        want = dict(fixtures[c["id"]]["config"], show_sun=True)
        want.pop("weather_entity", None)
        assert c["config"] == want, c["id"]
        assert c["sun"]["entity_id"] == "sun.sun", c["id"]
        assert c["untouched"], c["id"]
    weather = {f.id for f in fx.WEATHER_FIXTURES}
    assert weather <= {c["id"] for c in gutter_band_run["controls"]}
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    assert re.search(
        r"^  const control = controlCard\(fixture\);$", source, flags=re.M
    )
    assert re.search(
        r"^    await weatherStripes\(scene, fixture, measured, stripes, "
        r"width\);\n    await measureGutter\(scene, fixture, g, measured,",
        source,
        flags=re.M,
    )


# ---------------------------------------------------------------------------
# The weather marks
# ---------------------------------------------------------------------------

MARK_CHECKS = ["marks", "left_out", "read_out"]


def test_the_module_checks_the_weather_marks() -> None:
    """The module exports them as ``MARK_CHECKS``, reports them per fixture
    under ``marks``, counts a failed one against ``ok``, measures them after
    the weather stripes (so the sky band is known) on every fixture that
    expects marks, presses the marks after the alarm icon, and needs a fixture
    exercising the travel icon on a temperature only."""
    source = fr.MODULE_PATH.read_text(encoding="utf-8")
    m = re.search(r"^export const MARK_CHECKS = (\[.*?\]);", source, flags=re.M)
    assert m and json.loads(m.group(1)) == MARK_CHECKS
    assert re.search(
        r"\[r\.rings, r\.sun_rim, r\.travel, r\.labels, r\.gutter, "
        r"r\.alarm, r\.hand, r\.weather, r\.marks\]",
        source,
    )
    assert re.search(r"^\s*marks: mv\.checks,$", source, flags=re.M)
    assert re.search(
        r"^    await measureWeather\(scene, fixture, wv, measured, \(\) =>\n"
        r".*\n    \);\n    await measureMarks\(scene, fixture, mv, measured,",
        source,
        flags=re.M,
    )
    assert re.search(
        r"^    await pressAlarm\(.*\);\n    await pressMarks\(tag, fixture, "
        r"width, mv, measured\.marksPress \|\| \[\]\);$",
        source,
        flags=re.M,
    )
    assert "r.marks_temperature_only" in source
    for name, want in (
        ("WEATHER_CHECKS", WEATHER_CHECKS),
        ("ALARM_CHECKS", ALARM_CHECKS),
        ("GUTTER_CHECKS", GUTTER_CHECKS),
    ):
        got = re.search(
            rf"^export const {name} = (\[.*?\]);", source, flags=re.M
        )
        assert got and json.loads(got.group(1)) == want, name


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
    hours = [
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
