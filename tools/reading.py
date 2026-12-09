"""The reading layer's fixed parts: cut a law into pieces a reader takes whole, and check what readers report.

A reading is a judgment, not a proof. What this program can hold a reading to is its evidence: every unit a finding
names has to exist, and every quote has to stand in that unit's words, character for character. A finding that
fails either is dropped and counted.

Usage: reading.py pieces <build/laws> <out dir> <law id>...
       reading.py check <build/laws> <folder of readers' .jsonl files> <out.jsonl>
       reading.py report <build/laws> <out.md> (<checked.jsonl> <folder of second readers' verdicts>)...
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from model import ParsedLaw

PIECE_CHARACTERS = 45_000  # what one reader is given: enough to see a chapter whole, little enough to read closely
KINDS = (
    "conflicting-rules",  # two rules that cannot both be followed
    "uncovered-case",  # a case none of a rule's branches reaches
    "never-applies",  # a rule that can never apply or never be met
    "circular-definition",  # a definition whose meaning depends on itself
    "term-two-meanings",  # one term with two meanings where both apply
    "opposite-of-meant",  # words that say the opposite of what the text shows is meant
    "conflicting-figures",  # a count, sum, range or date that disagrees with what it counts
    "wrong-reference",  # a reference that exists but cannot be the one meant
    "wording-slip",  # wrong, missing or repeated word; the meaning is still clear
)


@dataclass(frozen=True)
class Finding:
    law: str
    kind: str
    units: list[str]  # jhids of the units the finding rests on
    quotes: list[str]  # the words it rests on, each found in one of those units
    explanation: str
    strength: str  # "strong": changes who must do what or leaves a rule unworkable; "slip": the meaning is clear
    piece: str  # the piece the reader was given
    benefits: str = ""  # who gains if the text is applied as written: one of BENEFITS; "" in waves read without it
    who_gains: str = ""  # what the literal reading lets that party do, pay or avoid


BENEFITS = ("individual", "business", "state", "nobody", "unclear")


def pieces(law: ParsedLaw) -> list[str]:
    """The law's text, cut at top-level units into pieces of about PIECE_CHARACTERS."""
    out: list[str] = []
    current: list[str] = []
    size = 0
    for unit in law.units:
        line = f"{unit.jhid}\t{unit.label}\t{unit.words}"
        if "@" not in unit.jhid and size > PIECE_CHARACTERS:
            out.append("\n".join(current))
            current, size = [], 0
        current.append(line)
        size += len(line)
    if current:
        out.append("\n".join(current))
    return out


def squeeze(text: str) -> str:
    return " ".join(text.split())


def check(laws_dir: Path, readings: Path) -> tuple[list[Finding], list[str]]:
    kept: list[Finding] = []
    dropped: list[str] = []
    for path in sorted(readings.glob("*.jsonl")):
        law_id = path.stem.rsplit(".", 1)[0]
        words = {u.jhid: squeeze(u.words) for u in ParsedLaw.load(laws_dir / f"{law_id}.json").units}
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            where = f"{path.name}:{n}"
            try:
                raw = json.loads(line)
                finding = Finding(law=law_id, kind=raw["kind"], units=list(raw["units"]), quotes=list(raw["quotes"]),
                                  explanation=str(raw["explanation"]), strength=str(raw["strength"]), piece=path.stem,
                                  benefits=str(raw.get("benefits", "")), who_gains=str(raw.get("who_gains", "")))
            except (json.JSONDecodeError, KeyError, TypeError) as error:
                dropped.append(f"{where}: not a finding ({error})")
                continue
            if finding.kind not in KINDS:
                dropped.append(f"{where}: unknown kind {finding.kind!r}")
            elif finding.benefits and finding.benefits not in BENEFITS:
                dropped.append(f"{where}: unknown beneficiary {finding.benefits!r}")
            elif not finding.units or any(u not in words for u in finding.units):
                dropped.append(f"{where}: names a unit the law does not have: {[u for u in finding.units if u not in words]}")
            elif not finding.quotes or any(not any(squeeze(q) in words[u] for u in finding.units) for q in finding.quotes):
                dropped.append(f"{where}: a quote is not in the units named")
            else:
                kept.append(finding)
    return kept, dropped


def verdicts(folder: Path) -> dict[int, dict[str, str]]:
    """Second readers' verdicts, by the line of the checked file each one judges."""
    out: dict[int, dict[str, str]] = {}
    for path in sorted(folder.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                raw = json.loads(line)
                out[int(raw["line"])] = raw
    return out


def cited(law, jhid: str) -> str:
    """A place as a reader would cite it, with the annex in front for a point of an annex: "2. melléklet 2.2"."""
    from gen_lean import ANNEX

    printed = law.printed(jhid)
    if (spot := law.spots.get(jhid)) is None:
        return printed
    at = law.secs.index(spot.sec)
    annex = next((s.unit for s in reversed(law.secs[: at + 1]) if ANNEX.match(s.unit.jhid)), None)
    if annex is None:
        return printed
    head = re.match(r"\s*(\d+(?:/?[A-Z])?\.(?: számú)? melléklet)", annex.words)
    if printed != jhid:
        point = printed
    else:  # a paragraph of the annex with no label of its own: its leading number, or the annex alone
        number = re.match(r"\s*(\d+(?:\.\d+)*\.?)\s", spot.unit.words)
        point = number[1] if number else ""
    return " ".join(p for p in (head[1] if head else annex.jhid, point) if p)


def report(laws_dir: Path, waves: list[tuple[Path, Path]]) -> str:
    """Findings as a page to read: confirmed ones that touch substance first, refuted ones only counted."""
    from gen_lean import load_law

    laws: dict[str, object] = {}
    groups: dict[str, list[str]] = {"individual": [], "substance": [], "form": [], "unclear": []}
    counts = {"confirmed": 0, "refuted": 0, "unclear": 0, "not read twice": 0}
    for checked, second in waves:
        judged = verdicts(second)
        for n, line in enumerate(checked.read_text(encoding="utf-8").splitlines(), start=1):
            finding = json.loads(line)
            verdict = judged.get(n)
            if verdict is None:
                counts["not read twice"] += 1
                continue
            counts[verdict["verdict"]] += 1
            if verdict["verdict"] == "refuted":
                continue
            law = laws.setdefault(finding["law"], load_law(laws_dir / f"{finding['law']}.json"))
            where = "; ".join(cited(law, u) for u in finding["units"])
            quotes = "\n".join(f"> {q}" for q in finding["quotes"])
            gains = (f"\n\nRead as written, it favours **{verdict['benefits']}**: {verdict.get('who_gains', '')}"
                     + (" (the second reader left the fault itself unclear)" if verdict["verdict"] == "unclear" else "")
                     if verdict.get("benefits") else "")
            entry = (f"### {law.name}, {where}\n\n`{verdict['kind']}`\n\n{quotes}\n\n"
                     f"First reader: {finding['explanation']}\n\nSecond reader: {verdict['reason']}{gains}\n")
            group = ("individual" if verdict.get("benefits") == "individual" and verdict["weight"] == "substance"
                     else "unclear" if verdict["verdict"] == "unclear" else verdict["weight"])
            groups[group].append(entry)
    head = ("# Readings\n\nFaults two readers found in the text, not proofs. A first reader (a language model) read each "
            "law in pieces and wrote down what seemed wrong; a program dropped every finding whose quotes were not in "
            "the text word for word; a second reader tried to refute each one. The text read is the publisher's "
            "(njt.hu), so a slip of spelling may be the publisher's and not the Magyar Közlöny's.\n\n"
            + ", ".join(f"{v} {k}" for k, v in counts.items()) + ".\n")
    titles = {"individual": "Read as written, these favour the individual (the taxpayer, the person fined, the applicant)",
              "substance": "Confirmed, can change how the rule applies", "unclear": "Unclear to the second reader",
              "form": "Confirmed, the meaning is still clear"}
    return head + "".join(f"\n## {titles[k]} ({len(groups[k])})\n\n" + "\n".join(groups[k]) for k in titles)


def main() -> None:
    if len(sys.argv) >= 5 and sys.argv[1] == "pieces":
        laws_dir, out_dir = Path(sys.argv[2]), Path(sys.argv[3])
        out_dir.mkdir(parents=True, exist_ok=True)
        for law_id in sys.argv[4:]:
            cut = pieces(ParsedLaw.load(laws_dir / f"{law_id}.json"))
            for n, text in enumerate(cut, start=1):
                (out_dir / f"{law_id}.{n:03}.txt").write_text(text, encoding="utf-8", newline="\n")
            print(f"{law_id}: {len(cut)} pieces")
    elif len(sys.argv) == 5 and sys.argv[1] == "check":
        kept, dropped = check(Path(sys.argv[2]), Path(sys.argv[3]))
        Path(sys.argv[4]).write_text("".join(json.dumps(asdict(f), ensure_ascii=False) + "\n" for f in kept),
                                     encoding="utf-8", newline="\n")
        for reason in dropped:
            print(reason, file=sys.stderr)
        print(f"{len(kept)} findings kept, {len(dropped)} dropped -> {sys.argv[4]}")
    elif len(sys.argv) >= 6 and sys.argv[1] == "report" and len(sys.argv) % 2 == 0:
        rest = [Path(a) for a in sys.argv[4:]]
        Path(sys.argv[3]).write_text(report(Path(sys.argv[2]), list(zip(rest[::2], rest[1::2]))),
                                     encoding="utf-8", newline="\n")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
