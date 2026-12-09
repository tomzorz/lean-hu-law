"""Cases for reading a reference fault against the text: the fault, the citing words, and what the cited law holds there.

A reference fault says the publisher's link points at a unit that is missing or repealed. Whether the legislature
left a citation behind, the publisher linked the wrong place, or the citation is meant to name old law is a reading,
and a reader needs the cited neighbourhood to make it. This program gathers that neighbourhood so the reader does not
have to open a law of a megabyte.

Usage: triage.py cases <results/faults.jsonl> <build/laws> <out.jsonl> <years> <how many> [<seed>
                       [<earlier cases files, comma-separated: skip their faults, number on from them>]]
       (<years>: the citing law's year, "2010-" from 2010 on, "-2009" up to 2009, "1990-2009" both ends)
       triage.py report <cases files, comma-separated> <verdict folders, comma-separated, later ones winning> <results/faults.jsonl>
                        <out.md> [<folder of second verdicts> [<folder of blind verdicts>]]
"""

from __future__ import annotations

import json
import random
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from model import ParsedLaw

KINDS = ("unit-missing", "subdivision-missing", "provision-repealed")
NEIGHBOURS = 6  # top-level units shown on each side of where a missing unit would stand


def natural(jhid: str) -> tuple[str | int, ...]:
    """"SZ2A" -> ("SZ", 2, "A"), "SZ6:12" -> ("SZ", 6, ":", 12): letters and numbers alternate, so keys compare."""
    return tuple(int(t) if t.isdigit() else t for t in re.findall(r"\d+|\D+", jhid))


def neighbourhood(law: ParsedLaw, cited: str) -> dict[str, object]:
    """What the cited law holds at and around the cited place."""
    top = cited.split("@")[0]
    units = {u.jhid: u for u in law.units}
    tops = [u for u in law.units if "@" not in u.jhid]
    out: dict[str, object] = {"cited_law_title": law.title}
    if cited in units:
        u = units[cited]
        out["cited_unit"] = {"label": u.label, "words": u.words, "repealed": u.repealed}
    if top in units:
        out["top_unit"] = {"label": units[top].label, "words": units[top].words[:600], "repealed": units[top].repealed}
        out["top_subdivisions"] = [f"{u.jhid}\t{u.label}\t{'[repealed] ' if u.repealed else ''}{u.words[:200]}"
                                   for u in law.units if u.jhid.startswith(top + "@")][:40]
    else:
        # Where the missing unit would stand: the first top-level unit of its kind whose number comes after it.
        # Identifiers compare by number, not as strings, or "SZ2A" would stand among "SZ38".."SZ44".
        key = natural(top)
        at = next((n for n, u in enumerate(tops) if natural(u.jhid)[0] == key[0] and natural(u.jhid) > key), len(tops))
        out["units_around"] = [f"{u.jhid}\t{u.label}\t{'[repealed] ' if u.repealed else ''}{u.words[:160]}"
                               for u in tops[max(0, at - NEIGHBOURS): at + NEIGHBOURS]]
    return out


VERDICTS = {
    "leftover": "Leftovers of the legislature: a citation in force names a provision since amended away",
    "mislink": "The publisher's link points elsewhere than the words",
    "unclear": "Unclear from the text at hand",
    "historical": "Deliberate citations of earlier text",
    "spent": "The citing provision has no work left",
}


def read_verdicts(folder: Path) -> dict[int, dict[str, str]]:
    out: dict[int, dict[str, str]] = {}
    for path in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                v = json.loads(line)
                out[int(v["case"])] = v
    return out


# A fault's theorem is numbered within its law, so a regeneration that finds more faults renumbers it. A case is
# matched to today's fault by its place: the reference module, the citing place, the cited identifier, the linked words.
Place = tuple[str, str, str, str]


def fault_place(f: dict[str, str]) -> Place:
    return f["theorem"].rsplit(".", 1)[0], f["at_printed"], f["cited"], f["linked_words"]


def case_place(c: dict[str, str]) -> Place:
    return c["theorem"].rsplit(".", 1)[0], c["at"], c["cited"], c["linked_words"]


def load_cases(paths: list[Path]) -> dict[int, dict[str, str]]:
    return {c["case"]: c for p in paths for c in map(json.loads, p.read_text(encoding="utf-8").splitlines())}


@dataclass
class Judged:
    """Where every case stands today: the cases still faults no screen explains, each with its final verdict."""
    cases: list[tuple[dict, str, dict[str, str], str]]  # (case with today's theorem and kind, verdict, first reading, note)
    gone: int
    screened: int
    confirmed: int
    agreed: int
    disputed: int


def judge(cases_paths: list[Path], verdicts_dirs: list[Path], faults_path: Path, second_dir: Path | None = None,
          blind_dir: Path | None = None) -> Judged:
    """Every case's final verdict, leaving out any case a screen now explains.

    A leftover the second reader confirmed stays a leftover; one it judged otherwise takes the second verdict.
    The second reader saw the first's reasoning, so a blind reader, given the case alone, judges the leftovers again:
    where it does not agree the case becomes unclear."""
    today = {fault_place(f): f for f in map(json.loads, faults_path.read_text(encoding="utf-8").splitlines())}
    cases = load_cases(cases_paths)
    gone = 0
    # Later folders re-judge cases read on a wrong neighbourhood; a second reading of the old verdict no longer applies.
    verdicts: dict[int, dict[str, str]] = {}
    rejudged: set[int] = set()
    for n, folder in enumerate(verdicts_dirs):
        found = read_verdicts(folder)
        if n:
            rejudged |= found.keys()
        verdicts.update(found)
    second = {k: v for k, v in (read_verdicts(second_dir) if second_dir else {}).items() if k not in rejudged}
    blind = read_verdicts(blind_dir) if blind_dir else {}
    judged: list[tuple[dict, str, dict[str, str], str]] = []
    screened = confirmed = agreed = disputed = 0
    for n, c in sorted(cases.items()):
        fault = today.get(case_place(c))
        if fault is None:
            gone += 1
            continue
        if fault["screen"]:
            screened += 1
            continue
        c = {**c, "theorem": fault["theorem"], "kind": fault["kind"]}
        v = verdicts.get(n, {"verdict": "unclear", "means": "", "reason": "no verdict"})
        verdict, note = v["verdict"], ""
        if verdict == "leftover" and n in second:
            s = second[n]
            if s["verdict"] == "confirmed":
                confirmed += 1
                note = f" *Read twice:* {s['reason']}"
            else:
                verdict, note = s["verdict"], f" *Second reader, against the first's leftover:* {s['reason']}"
        if verdict == "leftover" and n in blind:
            b = blind[n]
            if b["verdict"] == "leftover":
                agreed += 1
                note += " *Blind reader agrees.*"
            else:
                disputed += 1
                verdict = "unclear"
                note += f" *Blind reader, given the case alone, judged it {b['verdict']}:* {b['reason']}"
        judged.append((c, verdict, v, note))
    return Judged(judged, gone, screened, confirmed, agreed, disputed)


def report(cases_paths: list[Path], verdicts_dirs: list[Path], faults_path: Path, second_dir: Path | None = None,
           blind_dir: Path | None = None) -> str:
    """The cases as a page, grouped by their final verdict, each with the readings that led there."""
    j = judge(cases_paths, verdicts_dirs, faults_path, second_dir, blind_dir)
    groups: dict[str, list[str]] = {k: [] for k in VERDICTS}
    for c, verdict, v, note in j.cases:
        means = f" Means: {v['means']}." if v.get("means") else ""
        groups[verdict].append(f"- **{c['citing_law']}, {c['at']}** cites `{c['cited']}` in *{c.get('cited_law_title', '')}* "
                               f"(`{c['kind']}`, theorem `{c['theorem']}`): «{c['linked_words']}». {v['reason']}{means}{note}")
    confirmed, agreed, disputed, screened, gone = j.confirmed, j.agreed, j.disputed, j.screened, j.gone
    by_group = Counter((citing_group(c["theorem"]), verdict) for c, verdict, _, _ in j.cases)
    groups_seen = [g for g in GROUPS if any(by_group[(g, k)] for k in VERDICTS)]
    table = ["| Citing law | " + " | ".join(VERDICTS) + " |", "|---|" + "---:|" * len(VERDICTS),
             *(f"| {g} | " + " | ".join(str(by_group[(g, k)]) for k in VERDICTS) + " |" for g in groups_seen)]
    head = ("# Triage of reference faults\n\nEvery reference fault no screen explains, read against the citing words and "
            "the cited law's neighbourhood by a language model. Every leftover was read again by a blind reader given the "
            "case alone; a leftover the blind reader judged otherwise is listed as unclear. The leftovers of the first "
            "round were also read by a reader told to refute them, who saw the first reader's reasoning. Every other "
            "verdict was read once, so treat it as a lead to check.\n\n"
            + ", ".join(f"{len(groups[k])} {k}" for k in VERDICTS)
            + f"; {confirmed} leftovers confirmed by the second reader, {agreed} agreed by the blind reader and "
            f"{disputed} disputed by it; {screened} since explained by a screen"
            + (f"; {gone} no longer a fault" if gone else "") + ".\n\n" + "\n".join(table) + "\n")
    return head + "".join(f"\n## {VERDICTS[k]} ({len(groups[k])})\n\n" + "\n".join(groups[k]) + "\n" for k in VERDICTS)


GROUPS = ("Act before 2010", "Act of 2010 or later", "decree")


def citing_group(theorem: str) -> str:
    """The kind of law a fault's theorem sits in, from its module: `HuLaw.Refs.L2011_151_00_00.fault_2`."""
    year, _, kind, _ = theorem.split(".")[2].removeprefix("L").split("_")
    if kind in ("10", "20"):
        return "decree"
    return "Act before 2010" if int(year) < 2010 else "Act of 2010 or later"


def main() -> None:
    if len(sys.argv) in (6, 7, 8) and sys.argv[1] == "report":
        second = Path(sys.argv[6]) if len(sys.argv) >= 7 else None
        blind = Path(sys.argv[7]) if len(sys.argv) == 8 else None
        firsts = [Path(p) for p in sys.argv[3].split(",")]
        Path(sys.argv[5]).write_text(report([Path(p) for p in sys.argv[2].split(",")], firsts, Path(sys.argv[4]), second, blind),
                                     encoding="utf-8", newline="\n")
        return
    if len(sys.argv) not in (7, 8, 9) or sys.argv[1] != "cases":
        sys.exit(__doc__)
    faults_path, laws_dir, out_path = Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
    first, _, last = sys.argv[5].partition("-")
    years = range(int(first or 0), int(last or 9999) + 1)
    many = int(sys.argv[6])
    seed = int(sys.argv[7]) if len(sys.argv) >= 8 else 1
    earlier = load_cases([Path(p) for p in sys.argv[8].split(",")]) if len(sys.argv) == 9 else {}
    known = {case_place(c) for c in earlier.values()}
    faults = [json.loads(line) for line in faults_path.read_text(encoding="utf-8").splitlines()]
    pool = [f for f in faults if f["kind"] in KINDS and not f["screen"] and int(f["law"][:4]) in years
            and fault_place(f) not in known]
    picked = sorted(random.Random(seed).sample(pool, min(many, len(pool))), key=lambda f: (f["law"], f["at"]))
    cache: dict[str, ParsedLaw] = {}
    lines = []
    for n, f in enumerate(picked, start=max(earlier, default=0) + 1):
        citing = cache.setdefault(f["law"], ParsedLaw.load(laws_dir / f"{f['law']}.json"))
        cited = cache.setdefault(f["cited_law"], ParsedLaw.load(laws_dir / f"{f['cited_law']}.json"))
        case = {"case": n, "kind": f["kind"], "theorem": f["theorem"], "citing_law": citing.title, "at": f["at_printed"],
                "citing_words": f["sentence"], "linked_words": f["linked_words"], "cited": f["cited"]}
        case.update(neighbourhood(cited, f["cited"]))
        lines.append(json.dumps(case, ensure_ascii=False))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(picked)} of {len(pool)} faults -> {out_path}")


if __name__ == "__main__":
    main()
