"""The parsed form of one law, as it travels from `njt_parse.py` to `gen_lean.py` in `build/<law>.json`."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Unit:
    """One structural unit the publisher gave an identifier: a cikk, a bekezdés, a pont."""

    jhid: str  # the publisher's path, "CA1@BE2@POA" for 1. cikk (2) bekezdés a) pont
    label: str  # the designation as printed, "1. cikk" or "(2)" or "a)"
    words: str  # the unit's own words, without its designation and footnote marks
    repealed: bool


@dataclass(frozen=True)
class Link:
    """One reference the publisher marked up in the words of a unit."""

    src: str  # jhid of the unit whose words hold the link
    law: str  # identifier of the law cited ("2011-4301-02-00"); the citing law's own for an internal link
    target: str | None  # jhid of the provision cited; None when the link names the law as a whole
    words: str  # the linked words, as printed


@dataclass(frozen=True)
class ParsedLaw:
    id: str
    title: str  # "2013. évi V. törvény a Polgári Törvénykönyvről"
    edition: str  # the day the consolidated text read came into force, as the page prints it: "2026.12.05."
    repealed: bool  # the footnote on the law's title says the law as a whole was repealed or lapsed
    amended: bool  # some footnote off the title notes a change: the publisher keeps the law's history, not only its gazette text
    units: list[Unit]
    links: list[Link]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), encoding="utf-8")

    @staticmethod
    def load(path: Path) -> ParsedLaw:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return ParsedLaw(
            id=raw["id"],
            title=raw["title"],
            edition=raw["edition"],
            repealed=raw["repealed"],
            amended=raw["amended"],
            units=[Unit(**u) for u in raw["units"]],
            links=[Link(**link) for link in raw["links"]],
        )
