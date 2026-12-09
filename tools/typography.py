"""Find brackets and quotation marks that do not pair up in the words of laws in force: `results/typography.jsonl`.

A bracket opened and never closed, closed and never opened, or closed by the other kind ("(263. § (1) bekezdés]")
is a slip in the text as the publisher prints it, or in how it prints it. The check reads each structured unit (a §
or a cikk and everything below it) on its own, because a quotation in an amending provision may run across units.
A point named in running text ("b) pontja", "a), c) és e) pont") closes no bracket, and most of the code below is
about telling that apart from a bracket that closes one.

Quotation marks are checked per top-level unit, and only in laws whose „ and ” do not balance as a whole: an amending
provision quotes text over several units, and the law evens out.

Nothing here is proved in Lean: brackets are words, and the kernel holds structure only.

`report` writes `results/typography.md` from a reader's verdicts on each mark (the brief is `data/typography/BRIEF.md`).

Usage: typography.py <build dir> <repo root>
       typography.py report <repo root> <verdicts dir>
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from gen_lean import Law, load_law, unrecorded

STRUCTURED = re.compile(r"SZ|CA")
# An amending law is quotations of other laws' new text, cut across its units: its brackets pair across units or
# not at all. "Magyarország Alaptörvényének első módosítása", "egyes törvények módosításáról".
AMENDING = re.compile(r"módosítás")
# The designation of a point, standing alone just before its ")": "b", "ba", "A", "12". "§-a)" is a word.
LABEL = re.compile(r"(?:^|[\s–−\[;:,]|\)-|\)–|(?<=\w)\.)([a-z]{1,2}|[ivx]{1,4}|[A-Z]|\d{1,2})$")
NAMES_A_POINT = re.compile(r"\s*(?:pont|alpont|cikk|rész|alrészlet|alcím|szerint|[-–−/])")
CITES_A_POINT = re.compile(r"(?:pont|bekezdés|§)\s$")
IN_A_LIST = re.compile(r"\s*(?:,|és\b|vagy\b|illetve\b|valamint\b)")
AFTER_A_LABEL = re.compile(r"[a-z\d]\)\s*(?:,|és|vagy|illetve|valamint|[-–−])?\s*$")
ROMAN_AFTER_POINT = re.compile(r"pont\s+[ivx]{1,4}$")
CAPITAL_AFTER_PART = re.compile(r"(?:melléklet|rész|\w\.)\s?$")
# Two-letter words that end a bracketed phrase ("ideértve a pénzeszközöket is)", "Mód2. tv)") and are no sub-point.
WORDS = {"is", "ki", "le", "el", "ez", "az", "ha", "de", "se", "ma", "on", "en", "ig", "ok", "tv", "hu"}
PARTNER = {")": "(", "]": "["}
CONTEXT = 90


def closes_nothing(text: str, i: int) -> bool:
    """Whether the ")" at i ends a point's designation in running text: "b) pontja", "a), c) és e) pont",
    "alpont ii)", "melléklet A) alcíme", "feltételeknek: ba) tulajdonosi ..."."""
    if ROMAN_AFTER_POINT.search(text, 0, i):
        return True
    label = LABEL.search(text, 0, i)
    if not label:
        return False
    token, after = label.group(1), text[i + 1 : i + 30]
    if NAMES_A_POINT.match(after) or CITES_A_POINT.search(text, max(0, label.start(1) - 12), label.start(1)):
        return True
    if AFTER_A_LABEL.search(text, 0, label.start(1)):
        return True
    if token.isupper():
        return bool(CAPITAL_AFTER_PART.search(text, 0, label.start(1)))
    if token.isdigit() or token in WORDS:
        return False
    return bool(IN_A_LIST.match(after)) or len(token) == 2  # a list of points, or an inline list of sub-points


def unpaired(text: str) -> int | None:
    """Where the first bracket stands that has no partner, or the wrong one; None when every bracket pairs."""
    stack: list[int] = []
    for i, ch in enumerate(text):
        if ch in "([":
            stack.append(i)
        elif ch in ")]":
            if ch == ")" and closes_nothing(text, i):
                continue
            if not stack or text[stack[-1]] != PARTNER[ch]:
                return i
            stack.pop()
    return stack[0] if stack else None


@dataclass(frozen=True)
class Slip:
    kind: str  # "bracket" or "quote"
    law: str
    title: str
    at: str  # jhid of the unit
    at_printed: str
    mark: str  # the character that does not pair
    before: str
    after: str
    words: str  # everything the check read: the unit's words, or for a quote the top-level unit's


def slips(law: Law) -> list[Slip]:
    found: list[Slip] = []
    units = [spot.unit for spot in law.spots.values() if STRUCTURED.match(spot.unit.jhid) and spot.unit.words]
    for unit in units:
        at = unpaired(unit.words)
        if at is not None:
            w = unit.words
            found.append(Slip("bracket", law.id, law.name, unit.jhid, law.printed(unit.jhid), w[at],
                              w[max(0, at - CONTEXT) : at], w[at + 1 : at + 1 + CONTEXT], w))
    whole = " ".join(u.words for u in units)
    if whole.count("„") != whole.count("”"):
        by_top: dict[str, list[str]] = defaultdict(list)
        for unit in units:
            by_top[unit.jhid.split("@")[0]].append(unit.words)
        for top, words in by_top.items():
            text = " ".join(words)
            if text.count("„") != text.count("”"):
                mark = "„" if text.count("„") > text.count("”") else "”"
                at = text.rfind("„") if mark == "„" else text.find("”")
                found.append(Slip("quote", law.id, law.name, top, law.printed(top), mark,
                                  text[max(0, at - CONTEXT) : at], text[at + 1 : at + 1 + CONTEXT], text))
    return found


VERDICTS = {"slip": "Slips in the printed text", "unclear": "Unclear", "noise": "Detector noise: the marks pair"}


def report(root: Path, verdicts_dir: Path) -> None:
    marks = [json.loads(line) for line in (root / "results" / "typography.jsonl").read_text(encoding="utf-8").splitlines()]
    verdicts = {v["case"]: v for path in sorted(verdicts_dir.glob("*.jsonl"))
                for v in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if v}
    unread = [m["case"] for m in marks if m["case"] not in verdicts]
    if unread:
        sys.exit(f"{len(unread)} marks have no verdict, first {unread[:10]}")
    count = Counter(verdicts[m["case"]]["verdict"] for m in marks)
    lines = ["# Brackets and quotation marks that do not pair", "",
             "`typography.py` looked for a bracket or a „ ” that has no partner in the words of every Act in force, "
             "leaving out amending Acts and those njt.hu holds only as gazette text. A language model then read each "
             "hit in its unit and judged it a slip, detector noise, or unclear. The text is njt.hu's, so a slip may be "
             "the publisher's and not the Magyar Közlöny's.", "",
             ", ".join(f"{count[v]} {v}" for v in VERDICTS) + f", of {len(marks)} marks.", ""]
    for verdict, heading in VERDICTS.items():
        chosen = [m for m in marks if verdicts[m["case"]]["verdict"] == verdict]
        lines += [f"## {heading} ({len(chosen)})", ""]
        if verdict == "noise":
            lines += ["Listed so the detector's misses stay visible; each line is the reader's reason.", ""]
        for m in chosen:
            lines.append(f"- **{m['title']}, {m['at_printed']}** ({m['kind']}, `{m['mark']}`): «…{m['before'][-60:]}"
                         f"**{m['mark']}**{m['after'][:40]}…» {verdicts[m['case']]['reason']}")
        lines.append("")
    out = root / "results" / "typography.md"
    out.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(dict(count), "->", out)


def main() -> None:
    if len(sys.argv) == 4 and sys.argv[1] == "report":
        report(Path(sys.argv[2]), Path(sys.argv[3]))
        return
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    build, root = Path(sys.argv[1]), Path(sys.argv[2])
    found: list[Slip] = []
    for path in sorted((build / "laws").glob("*.json")):
        law = load_law(path)
        if law.in_force and not unrecorded(law) and not AMENDING.search(law.name):
            found += slips(law)
    out = root / "results" / "typography.jsonl"
    out.write_text("".join(json.dumps({"case": n, **asdict(s)}, ensure_ascii=False) + "\n" for n, s in enumerate(found, 1)),
                   encoding="utf-8", newline="\n")
    print(f"{len(found)} marks that do not pair -> {out}:", dict(Counter((s.kind, s.law.split('-')[2]) for s in found)))


if __name__ == "__main__":
    main()
