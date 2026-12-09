"""Names of bodies that no longer exist, in the words of laws in force: where the law still speaks of the Legfelsőbb
Bíróság fourteen years after the Kúria took its place.

Each rename below is one the corpus itself records: the provision named in `source` says the body ceased or names
its successor. A name in force is a lead, not a fault: most such names sit in transitional rules, in the titles of
laws cited, in amending provisions or in treaties promulgated as signed, and the screens of `gen_lean.citing_screen`
and the ones here set those aside. What is left goes to a reader, as with the reference faults. Nothing here is proved.

Usage: outdated.py scan <build dir> <repo root>      writes results/outdated.jsonl and data/outdated/cases.jsonl
       outdated.py report <repo root>                writes results/outdated.md, with the verdicts in data/outdated/first
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from gen_lean import Law, citing_screen, load_law


@dataclass(frozen=True)
class Rename:
    old: str  # the name's stem as printed; Hungarian suffixes follow it ("Legfelsőbb Bíróság" + "nak")
    new: str
    year: int  # the first calendar year wholly after the change
    source: str  # the provision in force that records the change
    general: str = ""  # a provision that reads the old name as the new wherever a law uses it, if there is one
    older: bool = True  # whether a law older than the change that still uses the name goes to a reader


RENAMES = [
    Rename("Legfelsőbb Bíróság", "Kúria", 2012, "Alaptörvény Záró és vegyes rendelkezések 14. (1); Bszi. 189. § (1)"),
    Rename("Országos Igazságszolgáltatási Tanács", "Országos Bírósági Hivatal (elnöke)", 2012,
           "Alaptörvény Záró és vegyes rendelkezések 14. (1)"),
    Rename("Fővárosi Bíróság", "Fővárosi Törvényszék", 2012, "Bszi. 189. § (2)"),
    Rename("megyei bíróság", "törvényszék", 2012, "Bszi. 189. § (2)"),
    Rename("országgyűlési biztos", "alapvető jogok biztosa", 2012, "Alaptörvény Záró és vegyes rendelkezések 16.; Ajbt. 45. § (1)"),
    Rename("Adó- és Pénzügyi Ellenőrzési Hivatal", "Nemzeti Adó- és Vámhivatal", 2011, "Nav. tv. 90. § (3)",
           general="Nav. tv. 90. § (3)"),
    Rename("Vám- és Pénzügyőrség", "Nemzeti Adó- és Vámhivatal", 2011, "Nav. tv. 90. § (4)", general="Nav. tv. 90. § (4)"),
    Rename("Pénzügyi Szervezetek Állami Felügyelet", "Magyar Nemzeti Bank", 2014, "MNB tv. 176. § (1)"),
    Rename("Országos Rádió és Televízió Testület", "Médiatanács", 2011, "Mttv. 123. § (1)"),
    Rename("Magyar Energia Hivatal", "Magyar Energetikai és Közmű-szabályozási Hivatal", 2014, "2013. évi XXII. törvény 23. § (1)"),
    # The state's own name: older laws keep it by the thousand (treaties, decorations, titles), so only a law made
    # after the Alaptörvény that still says it goes to a reader.
    Rename("Magyar Köztársaság", "Magyarország", 2012, "Alaptörvény (az állam neve)", older=False),
]

WINDOW = 300  # characters of the words kept on each side of the name


@dataclass(frozen=True)
class Hit:
    kind: str  # "named-after-change": the law is from the change's year on; "not-updated": it is older
    law: str
    law_title: str
    at: str
    at_printed: str
    old: str
    new: str
    year: int
    source: str
    words: str
    screen: str = ""


def screen(law: Law, at: str, words: str, found: int, rename: Rename) -> str:
    if reason := citing_screen(law, at, words):
        return reason
    if "kihirdetéséről" in law.name:
        return "the law promulgates a treaty or agreement: it names bodies as the text promulgated does"
    if re.search(r"(?:ról|ről)\s+szóló", words[found : found + len(rename.old) + 80]):
        return "the name is part of the title of a law or a document cited"
    if re.search(r"jogutód|helyébe|helyett", words):
        return "the words name the successor or the change: a succession rule"
    if rename.general:
        return f"a general clause ({rename.general}) reads the name as {rename.new}"
    if int(law.id[:4]) < rename.year and not rename.older:
        return "a law older than the change: such laws keep the name by the thousand, and only newer ones are read"
    return ""


def scan(law: Law) -> list[Hit]:
    hits: list[Hit] = []
    for spot in law.spots.values():
        unit = spot.unit
        if unit.repealed or not unit.words:
            continue
        low = unit.words.lower()
        for rename in RENAMES:
            found = low.find(rename.old.lower())
            if found < 0:
                continue
            start, end = max(0, found - WINDOW), found + len(rename.old) + WINDOW
            words = ("…" if start else "") + unit.words[start:end] + ("…" if end < len(unit.words) else "")
            hits.append(Hit(kind="named-after-change" if int(law.id[:4]) >= rename.year else "not-updated",
                            law=law.id, law_title=law.name, at=unit.jhid, at_printed=law.printed(unit.jhid),
                            old=rename.old, new=rename.new, year=rename.year, source=rename.source, words=words,
                            screen=screen(law, unit.jhid, unit.words, found, rename)))
    return hits


Place = tuple[str, str, str]


def place(h: dict[str, object]) -> Place:
    return str(h["law"]), str(h["at"]), str(h["old"])


def main_scan(build: Path, root: Path) -> None:
    hits: list[Hit] = []
    for path in sorted((build / "laws").glob("*.json")):
        law = load_law(path)
        if law.in_force:
            hits += scan(law)
    out = root / "results" / "outdated.jsonl"
    out.write_text("".join(json.dumps(asdict(h), ensure_ascii=False) + "\n" for h in hits), encoding="utf-8", newline="\n")

    # Cases keep their numbers across scans: a hit already a case keeps its number, a new one is numbered on.
    cases_path = root / "data" / "outdated" / "cases.jsonl"
    earlier = [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines()] if cases_path.exists() else []
    known = {place(c): c["case"] for c in earlier}
    cases = list(earlier)
    for h in hits:
        if not h.screen and place(asdict(h)) not in known:
            cases.append({"case": len(cases) + 1, **{k: v for k, v in asdict(h).items() if k != "screen"}})
    cases_path.parent.mkdir(parents=True, exist_ok=True)
    cases_path.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8", newline="\n")
    print(f"{len(hits)} names in force, {sum(not h.screen for h in hits)} unscreened; {len(cases) - len(earlier)} new cases, "
          f"{len(cases)} in all")
    for old, n in Counter(h.old for h in hits if not h.screen).most_common():
        print(f"  {old}: {n} unscreened of {sum(h.old == old for h in hits)}")


VERDICTS = {
    "stale": "Stale: a rule with work to do names a body that no longer exists",
    "historical": "Deliberately names the old body (past events, cases, documents)",
    "spent": "The provision has no work left",
    "unclear": "Unclear from the text at hand",
}


def main_report(root: Path) -> None:
    hits = [json.loads(line) for line in (root / "results" / "outdated.jsonl").read_text(encoding="utf-8").splitlines()]
    cases = {c["case"]: c for c in map(json.loads, (root / "data" / "outdated" / "cases.jsonl").read_text(encoding="utf-8").splitlines())}
    verdicts: dict[int, dict[str, str]] = {}
    for path in sorted((root / "data" / "outdated" / "first").glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                v = json.loads(line)
                verdicts[int(v["case"])] = v
    today = {place(h): h for h in hits if not h["screen"]}
    groups: dict[str, list[str]] = {k: [] for k in VERDICTS}
    unread = 0
    for n, c in sorted(cases.items()):
        if place(c) not in today:
            continue  # screened or gone since
        v = verdicts.get(n)
        if v is None:
            unread += 1
            continue
        groups[v["verdict"]].append(f"- **{c['law_title']}, {c['at_printed']}** names the {c['old']} ({c['new']} since "
                                    f"{c['year']}, {c['source']}): {v['reason']}")
    screened = Counter(h["screen"] for h in hits if h["screen"])
    by_name = Counter(h["old"] for h in hits)
    out = ["# Names of bodies that no longer exist", "",
           f"{len(hits)} provisions in force name one of {len(RENAMES)} bodies or titles that a provision in force records "
           f"as gone. Screens set {sum(screened.values())} aside; a language model read the rest, once each, so every verdict "
           "is a lead to check.", "",
           "| Name | Successor | Since | In force | Unscreened |", "|---|---|---:|---:|---:|",
           *(f"| {r.old} | {r.new} | {r.year} | {by_name[r.old]} | {sum(1 for h in today.values() if h['old'] == r.old)} |"
             for r in RENAMES), "",
           "| Screened as | Provisions |", "|---|---:|", *(f"| {r} | {n} |" for r, n in screened.most_common()), "",
           ", ".join(f"{len(groups[k])} {k}" for k in VERDICTS) + (f"; {unread} not read yet" if unread else "") + ".", ""]
    for k, title in VERDICTS.items():
        out += [f"## {title} ({len(groups[k])})", "", *groups[k], ""]
    (root / "results" / "outdated.md").write_text("\n".join(out), encoding="utf-8", newline="\n")
    print(", ".join(f"{len(groups[k])} {k}" for k in VERDICTS), f"{unread} unread")


def main() -> None:
    if len(sys.argv) == 4 and sys.argv[1] == "scan":
        main_scan(Path(sys.argv[2]), Path(sys.argv[3]))
    elif len(sys.argv) == 3 and sys.argv[1] == "report":
        main_report(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
