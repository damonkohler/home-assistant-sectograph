"""The sun markers' icons (``custom:sectograph-card``).

The sunrise marker shows ``mdi:weather-sunset-up`` and the sunset marker
``mdi:weather-sunset-down`` within 5 minutes of its time, and hovering over a
marker shows its name and time. The icon's 12 px minimum, its painted position
and what a press shows are checked by the browser fixture render
(``tests/sectograph_fixture_render.mjs``), which can lay out and press.

What the card must expose (``tests/sectograph_card_mdi.py`` says why the
icon is drawn inline rather than as ``ha-icon``):

* each marker is a ``.sun-marker`` naming its kind in ``data-kind``
  (pinned by ``tests/test_sectograph_card_sun.py``);
* inside the marker, an element carries the icon name as the value of an
  attribute (``data-icon="mdi:weather-sunset-up"``, ``icon=...``; the
  attribute's name is free), and that element draws the icon: it is, or
  holds, a ``<path>`` whose ``d`` is the ``@mdi/js`` path data, placed by
  transforms rather than rewritten;
* the marker or an element inside it has a tooltip (``title``, or an SVG
  ``<title>`` child) naming the marker (``Sunrise``/``Sunset``) and its
  time as ``H:MM`` or ``HH:MM``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

import pytest

from tests import sectograph_card_fixtures as fx
from tests import sectograph_card_mdi as mdi
from tests import sectograph_card_runtime as rt
from tests import test_sectograph_card_sun as sun

NAMES = {"rise": "Sunrise", "set": "Sunset"}
TIME_TOLERANCE_MIN = 5
_TIME = re.compile(r"\b(\d{1,2})[:.](\d{2})\b")


@dataclass(frozen=True)
class IconDay:
    """A card set up at *now* with ``sun.sun`` as it reads then, and the
    dial day's true sunrise and sunset."""

    id: str
    now: str
    sky: rt.State
    sunrise: str
    sunset: str

    def scenario(self) -> rt.Scenario:
        return sun.scenario(sun.errand_day(self.now[:10]), self.now, [self.sky])


ICON_DAYS = [
    IconDay(
        "before_dawn",
        fx.at(5),
        fx.sky_state(fx.DAWN_UTC, fx.SUNRISE_UTC, fx.SUNSET_UTC, fx.DUSK_UTC),
        fx.SUNRISE,
        fx.SUNSET,
    ),
    IconDay(
        "day",
        fx.at(12),
        fx.sky_state(
            fx.NEXT_DAWN_UTC,
            fx.NEXT_SUNRISE_UTC,
            fx.SUNSET_UTC,
            fx.DUSK_UTC,
            "above_horizon",
        ),
        fx.SUNRISE,
        fx.SUNSET,
    ),
    IconDay(
        "night",
        fx.at(21),
        fx.sky_state(
            fx.NEXT_DAWN_UTC,
            fx.NEXT_SUNRISE_UTC,
            fx.NEXT_SUNSET_UTC,
            fx.NEXT_DUSK_UTC,
        ),
        fx.SUNRISE,
        fx.SUNSET,
    ),
    # The eve of the autumn change: tomorrow's times are an hour off on the
    # wall clock.
    IconDay(
        "autumn_change_eve_night",
        "2026-10-24T21:00:00+02:00",
        fx.sky_state(
            "2026-10-25T05:14:18+00:00",
            "2026-10-25T05:49:37+00:00",
            "2026-10-25T15:50:23+00:00",
            "2026-10-25T16:25:40+00:00",
        ),
        "2026-10-24T07:47:48+02:00",
        "2026-10-24T17:52:27+02:00",
    ),
]


# ---------------------------------------------------------------------------
# Reading a marker's icon and tooltip
# ---------------------------------------------------------------------------


def named_elements(marker: rt.Element, name: str) -> list[rt.Element]:
    """Elements in *marker*'s subtree (itself included) carrying *name* as
    the value of an attribute."""
    return [
        el
        for el in marker.iter()
        if any(v.strip() == name for v in el.attrs.values())
    ]


def icon_failures(marker: rt.Element, kind: str) -> list[str]:
    """Why *marker* does not show its kind's icon: no element carries the icon
    name, none of those draws the icon's path, or it carries the other kind's
    icon name."""
    name, path = mdi.SUN_ICONS[kind]
    other = mdi.SUN_ICONS["set" if kind == "rise" else "rise"][0]
    out = []
    carriers = named_elements(marker, name)
    if not carriers:
        out.append(f"the {kind} marker carries no {name}")
    drawn = [
        p
        for el in carriers
        for p in el.iter()
        if p.tag == "path" and mdi.same_path(p.attrs.get("d", ""), path)
    ]
    if carriers and not drawn:
        out.append(f"the {kind} marker's {name} draws no {name} path")
    if named_elements(marker, other):
        out.append(f"the {kind} marker carries {other}")
    return out


def tooltips(marker: rt.Element) -> list[str]:
    return [t for el in marker.iter() if (t := rt.tooltip_of(el)) is not None]


def minutes_of(text: str) -> int:
    t = sun.local(text)
    return t.hour * 60 + t.minute


def tooltip_failures(marker: rt.Element, kind: str, truth: str) -> list[str]:
    """Why no tooltip in *marker* names it and a time within 5 minutes of
    *truth* (the dial day's local time)."""
    want = minutes_of(truth)
    for tip in tooltips(marker):
        if NAMES[kind].lower() not in tip.lower():
            continue
        for hh, mm in _TIME.findall(tip):
            got = int(hh) * 60 + int(mm)
            if abs(got - want) <= TIME_TOLERANCE_MIN:
                return []
    return [
        f"no tooltip of the {kind} marker names {NAMES[kind]} at "
        f"{sun.local(truth):%H:%M} (tooltips: {tooltips(marker)})"
    ]


# ---------------------------------------------------------------------------
# The icons, their places and their tooltips
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("row", ICON_DAYS, ids=[r.id for r in ICON_DAYS])
def test_sun_markers_show_the_sunset_up_and_down_icons(row: IconDay) -> None:
    """The sunrise marker shows ``mdi:weather-sunset-up`` and the sunset marker
    ``mdi:weather-sunset-down`` (the name carried and the ``@mdi/js`` path
    drawn, never the other kind's), each within 5 minutes of its time, before
    dawn, by day, at night and on the eve of the autumn change."""
    frame = sun.render_ok(row.scenario())
    markers = sun.the_markers(frame)
    failures = [f for k, m in markers.items() for f in icon_failures(m, k)]
    failures += sun.angle_failures(frame, row.sunrise, row.sunset)
    assert failures == []


@pytest.mark.parametrize("row", ICON_DAYS, ids=[r.id for r in ICON_DAYS])
def test_hovering_a_sun_marker_shows_its_name_and_time(row: IconDay) -> None:
    """Each marker's tooltip names it and its time on the dial day (within 5
    minutes, as ``H:MM`` or ``HH:MM``)."""
    frame = sun.render_ok(row.scenario())
    markers = sun.the_markers(frame)
    failures = tooltip_failures(markers["rise"], "rise", row.sunrise)
    failures += tooltip_failures(markers["set"], "set", row.sunset)
    assert failures == []


def test_the_fixture_sun_markers_show_their_icons() -> None:
    """On the browser render's sun fixtures, offline: every fixture with sun
    markers shows both icons."""
    failures = []
    for fixture in fx.SUN_FIXTURES:
        frame = sun.render_ok(fixture.scenario())
        for kind, marker in sun.the_markers(frame).items():
            failures += [
                f"{fixture.id}: {f}" for f in icon_failures(marker, kind)
            ]
    assert failures == []


# ---------------------------------------------------------------------------
# The instruments, on hand-written markup
# ---------------------------------------------------------------------------


def _marker(inner: str, kind: str = "rise") -> rt.Element:
    root = rt.parse_html(
        f'<div class="sun-marker" data-kind="{kind}">{inner}</div>'
    )
    (marker,) = [e for e in root.iter() if "sun-marker" in e.classes]
    return marker


def _svg(name: str, d: str, title: str = "") -> str:
    return (
        f'<svg viewBox="0 0 24 24" data-icon="{name}">'
        f"{f'<title>{title}</title>' if title else ''}"
        f'<path d="{d}"></path></svg>'
    )


@pytest.mark.parametrize(
    ("inner", "ok"),
    [
        (_svg(mdi.SUNSET_UP, mdi.SUNSET_UP_PATH), True),
        # Another spelling of the same path still matches.
        (
            _svg(
                mdi.SUNSET_UP,
                mdi.SUNSET_UP_PATH.replace(",", " ").replace("M", " M "),
            ),
            True,
        ),
        # The name alone, or the name over the other icon's path.
        (f'<span icon="{mdi.SUNSET_UP}"></span>', False),
        (_svg(mdi.SUNSET_UP, mdi.SUNSET_DOWN_PATH), False),
        # The right path under the other icon's name.
        (_svg(mdi.SUNSET_DOWN, mdi.SUNSET_UP_PATH), False),
        # A plain triangle glyph.
        ('<div class="sun-glyph" title="Sunrise 7:30">▲</div>', False),
    ],
    ids=[
        "inline_svg",
        "respelled_path",
        "name_only",
        "wrong_path",
        "wrong_name",
        "triangle_glyph",
    ],
)
def test_instrument_recognises_only_the_drawn_icon(
    inner: str, ok: bool
) -> None:
    """The icon reader accepts a marker that carries the name and draws the
    ``@mdi/js`` path, and refuses a name without the path, the other icon's
    path or name, and a plain triangle."""
    assert (icon_failures(_marker(inner), "rise") == []) is ok


@pytest.mark.parametrize(
    ("title", "ok"),
    [
        ("Sunrise 7:30", True),
        ("Sunrise 07:33", True),
        ("sunrise at 7.26", True),
        ("Sunrise 7:41", False),
        ("Sunset 7:30", False),
        ("Sunrise", False),
    ],
)
def test_instrument_reads_the_tooltip_name_and_time(
    title: str, ok: bool
) -> None:
    """The tooltip reader wants the marker's name and a time within 5
    minutes of the truth (07:30:58), in an SVG ``<title>`` as in a
    ``title`` attribute."""
    in_svg = _marker(_svg(mdi.SUNSET_UP, mdi.SUNSET_UP_PATH, title))
    in_attr = _marker(f'<div title="{title}"></div>')
    for marker in (in_svg, in_attr):
        assert (tooltip_failures(marker, "rise", fx.SUNRISE) == []) is ok


def test_the_icon_days_are_berlin_instants() -> None:
    """Every row's instant and truths carry Europe/Berlin's offset."""
    for row in ICON_DAYS:
        for text in (row.now, row.sunrise, row.sunset):
            instant = datetime.fromisoformat(text)
            assert (
                instant.utcoffset() == instant.astimezone(fx.ZONE).utcoffset()
            )
