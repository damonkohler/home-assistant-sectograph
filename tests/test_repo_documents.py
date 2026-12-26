"""The README, the licences and the headers of the installed files."""

from __future__ import annotations

import json
import posixpath
import re
from typing import Any

import pytest
import yaml

from tests import sectograph_card_page as page
from tests.repo import CARD_FILE, read, repo_files

DOCUMENTS = [name for name in repo_files() if name.endswith(".md")]

_FENCE = re.compile(r"^ *```(\w*)[^\n]*\n(.*?)^ *```$", re.M | re.S)
_LINK = re.compile(r"\]\(\s*<?([^)\s>]+)|(?:src|href)=\"([^\"]+)\"")


def yaml_examples(document: str) -> list[dict[str, Any]]:
    return [
        yaml.safe_load(body)
        for language, body in _FENCE.findall(read(document))
        if language == "yaml"
    ]


def card_configs(document: str) -> list[dict[str, Any]]:
    """The card configurations among *document*'s YAML examples."""
    card = f"custom:{page.CARD_TAG}"
    return [b for b in yaml_examples(document) if b.get("type") == card]


def test_the_readme_holds_its_parts_in_order() -> None:
    """A picture; the installation with the lowest Home Assistant version the
    installers check, its three ways, the setting that older versions hide
    the **Resources** menu behind, and the resource entry for a dashboard
    managed in YAML; an example with only what the card cannot do without; the
    options; help; and the credits. The drawing rules are a document of their
    own."""
    text = read("README.md")
    # A document may leave out a last ".0".
    lowest = json.loads(read("hacs.json"))["homeassistant"].removesuffix(".0")
    position = 0
    for part in (
        r'src="docs/sectograph\.png"',
        r"^## Install",
        rf"Home Assistant {re.escape(lowest)}(?!\d)",
        r"^### Marketplace",
        r"^### HACS",
        r"^### By hand",
        r"^4\. (?:.+\n)*?.*\*\*Resources\*\*(?:.+\n)*?.*\*\*Advanced mode\*\*",
        rf"^ +- url: \S+/{CARD_FILE}\S*\n +type: module$",
        r"^## Example",
        r"^## Options",
        r"^## Troubleshoot",
        r"^## Credits",
    ):
        found = re.compile(part, re.M).search(text, position)
        assert found, f"no {part!r} after {text[:position][-40:]!r}"
        position = found.end()
    assert set(card_configs("README.md")[0]) == {"type", "entities"}
    assert "](docs/drawing-rules.md)" in text


def test_the_resources_in_yaml_have_the_setting_they_need() -> None:
    """Home Assistant ignores ``resources`` in YAML without ``resource_mode:
    yaml``. Before 2026.2 it knew only ``mode: yaml``, and refused the other
    one. So each range of versions has its own block."""
    blocks = {
        versions: yaml.safe_load(body)["lovelace"]
        for versions, body in re.findall(
            r"^\*\*Home Assistant ([^*]+):\*\*\n\n```yaml\n(.*?)^```$",
            read("README.md"),
            re.M | re.S,
        )
    }
    resources = blocks["2026.2 and newer"]["resources"]
    assert [entry["type"] for entry in resources] == ["module"]
    assert blocks == {
        "2026.2 and newer": {"resource_mode": "yaml", "resources": resources},
        "2023.12 to 2026.1": {"mode": "yaml", "resources": resources},
    }
    assert sum("lovelace" in b for b in yaml_examples("README.md")) == 2


def test_the_card_takes_every_documented_configuration() -> None:
    configs = [c for document in DOCUMENTS for c in card_configs(document)]
    _, *results = page.visit(page.load(), *map(page.configure, configs))
    assert [result["error"] for result in results] == [None] * len(configs)


# Every option the card has, and its default.
OPTIONS = {
    "entities": "none",
    "hide_full_day_events": "false",
    "show_sun": "true",
    "transit_entities": "none",
    "alarm_time_entity": "none",
    "alarm_switch_entity": "none",
    "weather_entity": "none",
}


def test_the_readme_lists_every_option_with_its_default() -> None:
    """The option table has every option the card reads, each with its default,
    and the README names the keys of an entry of ``transit_entities``."""
    text = read("README.md")
    rows = re.findall(r"^\| `(\w+)` \| `?(\w+)", text, re.M)
    assert dict(rows) == OPTIONS
    read_by_card = re.findall(r"\b_?config\.([a-z]\w*)", read(CARD_FILE))
    assert set(read_by_card) == set(OPTIONS)
    for key in ("entity", "name"):
        assert f"\n- `{key}`:" in text


def anchors(text: str) -> set[str]:
    """The addresses GitHub gives *text*'s headings."""
    headings = re.findall(r"^#+ (.+)$", _FENCE.sub("", text), re.M)
    return {
        re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")
        for heading in headings
    }


@pytest.mark.parametrize("document", DOCUMENTS)
def test_links_and_pictures_lead_somewhere(document: str) -> None:
    """Every link and picture to this repo names a file or heading that is
    there."""
    for groups in _LINK.findall(_FENCE.sub("", read(document))):
        target, _, anchor = "".join(groups).partition("#")
        if ":" in target:
            continue
        folder = posixpath.dirname(document)
        name = posixpath.normpath(posixpath.join(folder, target))
        name = name if target else document
        assert name in repo_files(), target
        assert not anchor or anchor in anchors(read(name)), f"{target}#{anchor}"


@pytest.mark.parametrize(
    ("document", "words"),
    [
        (
            "LICENSE",
            # The date is that of the licence's third version, and of no other.
            r"GNU GENERAL PUBLIC LICENSE.*29 June 2007"
            r".*END OF TERMS AND CONDITIONS",
        ),
        (
            "THIRD_PARTY_NOTICES.md",
            r"Google LLC.*Redistribution and use in source and binary forms"
            r".*Material Design Icons.*Pictogrammers.*Apache License",
        ),
        (
            "README.md",
            r"## Credits.*github\.com/000miix/DailyGrapher"
            r".*\b(?:changed|modified)\b.*\b20\d\d\b",
        ),
    ],
    ids=["LICENSE", "THIRD_PARTY_NOTICES.md", "README.md"],
)
def test_the_repo_holds_the_licence_texts_and_credits(
    document: str, words: str
) -> None:
    """The full GPL-3.0 text, the notices the licences of Lit and Material
    Design Icons ask to keep, and the credit to DailyGrapher with a note that
    the card was changed, and when."""
    assert re.search(words, read(document), re.S)


@pytest.mark.parametrize(
    "name", [n for n in repo_files() if "/" not in n and n.endswith(".js")]
)
def test_an_installed_files_header_names_its_licence(name: str) -> None:
    """A person who opens an installed file sees its licence and copyright
    holders first. The card's header also says that it was changed from
    DailyGrapher, and links to this repo."""
    expected = [
        r"Copyright[^\n]*\d [A-Za-z]{2}",
        r"SPDX-License-Identifier: \S",
    ]
    if name == CARD_FILE:
        expected += [
            r"GPL-3\.0",
            r"changed from DailyGrapher",
            r"Copyright[^\n]*000miix, trstns",
            r"github\.com/damonkohler/home-assistant-sectograph",
        ]
    header = re.match(r"/\*.*?\*/", read(name), re.S)
    assert header, "no header"
    for words in expected:
        assert re.search(words, header[0], re.I), f"no {words!r}"
