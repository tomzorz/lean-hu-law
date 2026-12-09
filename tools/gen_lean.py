"""Write the corpus as Lean: one structure module for each law, one reference module for each law that cites,
the root module that imports them, and the faults found, as `results/faults.jsonl` and `results/summary.json`.

A reference module is apart from its law's structure module because laws cite one another in circles, and Lean
modules cannot import in circles.

The corpus is every law parsed into `<build dir>/laws/`. Whether a law is in force is read off its page, and off the
status njt keeps for each Act in its own records, as GitJog republishes it (`data/gitjog/enumeralas.json`, pinned to
one commit of github.com/godavid/magyar-jog; the README says which). njt's robots.txt keeps crawlers from those records.

Usage: gen_lean.py <build dir> <repo root>
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path

from model import Link, ParsedLaw, Unit

REFS_PER_LIST = 400  # a list literal the elaborator takes in its stride; a law's references are cut into several
REFERENCE_FAULTS = ("unit-missing", "subdivision-missing", "provision-repealed", "law-repealed")
# Identifiers of headings (titles, chapters, parts, books). Their numbering starts over inside each larger division,
# so the publisher's identifier for "I. CÍM" recurs by design and says nothing about the law.
HEADING = re.compile(r"^(TA|AC|FC|FE|RE|KO|RR)")
ANNEX = re.compile(r"^ME")
# documentId -> "aktiv" (a time state in force or to come), "lezart" (out of force), "nincs-szoveg" (njt has no time
# state for it). Acts only.
NJT_STATUS = Path(__file__).resolve().parent.parent / "data" / "gitjog" / "enumeralas.json"


@dataclass(frozen=True)
class Sec:
    """A top-level unit with the subdivisions below it, as the Lean `Sec` holds them."""

    name: str  # its Lean name: the identifier, with "#2" after it when the identifier is used a second time
    unit: Unit
    subs: list[Unit]


@dataclass(frozen=True)
class Spot:
    """Where an identifier sits: its top-level unit, and its position among that unit's subdivisions."""

    sec: Sec
    idx: int | None  # None for the top-level unit itself
    unit: Unit


@dataclass(frozen=True)
class Law:
    id: str
    name: str
    edition: str
    in_force: bool  # neither the page nor njt's records say the law is out of force
    amended: bool  # the publisher notes some change on the page: it keeps this law's history
    listed: str  # njt's record of the law, as GitJog has it: "aktiv", "lezart", "nincs-szoveg", or "" for none
    secs: list[Sec]
    spots: dict[str, Spot]  # jhid -> the first unit that carries it
    links: list[Link]

    @property
    def module(self) -> str:
        return "L" + self.id.replace("-", "_")

    def printed(self, jhid: str) -> str:
        """A place as a reader would cite it: "4:69. § (3) a)"."""
        parts = jhid.split("@")
        ancestors = ["@".join(parts[: n + 1]) for n in range(len(parts))]
        return " ".join(self.spots[a].unit.label for a in ancestors if a in self.spots and self.spots[a].unit.label) or jhid


@dataclass(frozen=True)
class Fault:
    kind: str
    law: str
    at: str  # jhid of the citing unit, or of the identifier used twice
    at_printed: str
    cited_law: str
    cited: str  # jhid cited
    linked_words: str
    sentence: str  # the citing unit's own words
    theorem: str  # the Lean theorem that proves it
    screen: str = ""  # why the fault is probably no slip of the legislature; "" when nothing says so


def is_decree(law_id: str) -> bool:
    """A rendelet (type 20) or a törvényerejű rendelet (type 10), by the third part of the publisher's identifier."""
    return law_id.split("-")[2] in ("10", "20")


def without_be0(jhid: str) -> str:
    return jhid.replace("@BE0", "")


_PATHS_WITHOUT_BE0: dict[str, set[str]] = {}


def paths_without_be0(law: Law) -> set[str]:
    """Every place in the law, with the unnumbered paragraph step dropped, as the publisher sometimes links it."""
    if law.id not in _PATHS_WITHOUT_BE0:
        _PATHS_WITHOUT_BE0[law.id] = {without_be0(j) for j, spot in law.spots.items() if not spot.unit.repealed}
    return _PATHS_WITHOUT_BE0[law.id]


# The publisher notes a repeal on the law's title only for laws it kept in its consolidated record; a law repealed
# before that record began keeps the page the gazette printed, with no note of any change and none of its repeal. Of
# 343 references readers judged in pre-2010 pages of that kind, 5 came back leftover, and those 5 sat in laws repealed
# before 2005 (1994. évi XXXIX., 1994. évi LI., 1995. évi C.). A page without notes from 2011 on is a law in force that
# nobody amended (the NMHH budget for 2026).
# ceiling: a cut-off read off the corpus; the publisher's own status per law, if it ever serves one to robots.
UNRECORDED_BEFORE = "2011"


def unrecorded(law: Law) -> bool:
    """The page is the gazette's text of a law from before the publisher's record, and njt's record does not hold
    it in force either (treaties promulgated before 2011 it does): nothing shows the law in force."""
    return not law.amended and law.edition < UNRECORDED_BEFORE and law.listed != "aktiv"


def citing_screen(law: Law, at: str, words: str) -> str:
    """Why words in force that name old law are probably no slip: the reasons that lie in the citing words and law.
    Used for reference faults and for the names of bodies that no longer exist (`outdated.py`)."""
    if not law.in_force:
        return "citing law is repealed: its last text is read as it stood"
    if "hatály" in words.lower():
        return "the citing words speak of force (hatály): a transitional or historical reference"
    if re.search(r"megállapított|módosított|beiktatott", words):
        return "the citing words speak of an amendment (megállapított, módosított, beiktatott): a transitional rule"
    if re.search(r"módosításáról|módosítás[aá]ról", law.name):
        return "the citing law amends others: its amending provisions lapse once in force (Jat. 12. § (3))"
    if re.search(r"évi\b.{0,40}költségvetés|zárszámadás", law.name):
        return "the citing law is a budget or its closing account: it speaks of its year's law"
    if re.search(r"egészül ki|helyébe|módosul|^[,„”\"]", words):
        return "the citing words amend another law or quote its new text: the reference is to the text as amended"
    if at.isdigit():
        return "the citing unit is unstructured text (an old act the publisher did not mark up by section)"
    # Last: most such pages are treaties and spent Acts, and the reasons above say so more exactly.
    if unrecorded(law):
        return ("the publisher holds only the gazette text of the citing law, from before 2011 with no change noted: "
                "it does not show the law still in force, and such laws are nearly all long repealed")
    return ""


def screen(fault: Fault, corpus: dict[str, Law]) -> str:
    """A fixed check for the ordinary reasons a reference fails without anyone having erred."""
    if not corpus[fault.law].in_force:
        return "citing law is repealed: its last text is read as it stood"
    if fault.kind in REFERENCE_FAULTS and (reason := citing_screen(corpus[fault.law], fault.at, fault.sentence)):
        return reason
    if fault.kind in REFERENCE_FAULTS and not re.match(r"SZ|CA|CR|CB|AR|ME|PR", fault.cited):
        return "the publisher's link does not begin at a section: a relative citation or one to a heading"
    if fault.kind == "subdivision-missing" and without_be0(fault.cited) in paths_without_be0(corpus[fault.cited_law]):
        return "the publisher writes this path two ways, with and without the BE0 step, and the provision exists"
    if fault.kind == "provision-repealed" and "–" in fault.linked_words:
        return "a range: the link names its first member only, and that one is repealed"
    if fault.kind == "designation-twice" and "" in fault.sentence.split(" | "):
        return "one of the units has no words: a repealed stub beside its replacement"
    if fault.kind == "provision-repealed" and fault.cited_law == fault.law and CLOSING_CLAUSE.search(
            words_above(corpus[fault.law], fault.at)):
        return "a closing clause (cardinal, EU conformity) names its own Act's provision, now out of force: it classifies nothing"
    return ""


# "E törvény 73. §-a az Alaptörvény 43. cikk (4) bekezdése alapján sarkalatosnak minősül." and "... az ... irányelv
# ... való megfelelést szolgálja." The provisions they name are mostly the Act's amendments of other laws, which lapse
# under Jat. 12. § (2) once in force.
CLOSING_CLAUSE = re.compile(r"sarkalatos|Alaptörvény .{0,40}cikk.{0,80}alapján|megfelelést szolgál|irányelv")


def words_above(law: Law, jhid: str) -> str:
    """The words of a unit and of every unit it sits in: a cardinality clause's list item says nothing on its own."""
    parts = jhid.split("@")
    return " ".join(law.spots[p].unit.words for p in ("@".join(parts[:n]) for n in range(1, len(parts) + 1)) if p in law.spots)


EXCERPT = 400  # characters kept on each side of the linked words


def excerpt(fault: Fault) -> str:
    at = fault.sentence.find(fault.linked_words) if fault.linked_words else 0
    at = max(at, 0)
    start, end = max(0, at - EXCERPT), at + len(fault.linked_words) + EXCERPT
    return ("…" if start else "") + fault.sentence[start:end] + ("…" if end < len(fault.sentence) else "")


def lean_str(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def status(repealed: bool) -> str:
    return ".repealed" if repealed else ".inForce"


def sub_path(unit: Unit) -> str:
    return unit.jhid.partition("@")[2]


@cache
def njt_records() -> dict[str, str]:
    return json.loads(NJT_STATUS.read_text(encoding="utf-8"))


def load_law(path: Path) -> Law:
    parsed = ParsedLaw.load(path)
    secs: list[Sec] = []
    latest: dict[str, Sec] = {}  # top-level identifier -> the unit that last carried it, which its subdivisions follow
    times: Counter[str] = Counter()
    spots: dict[str, Spot] = {}

    def place(spot: Spot) -> None:
        # Of several units with one identifier a reference means the one in force: the publisher leaves a repealed
        # unit's empty stub standing beside the unit that replaced it.
        held = spots.get(spot.unit.jhid)
        if held is None or (held.unit.repealed and not spot.unit.repealed):
            spots[spot.unit.jhid] = spot

    def open_sec(unit: Unit) -> Sec:
        times[unit.jhid] += 1
        sec = Sec(name=unit.jhid if times[unit.jhid] == 1 else f"{unit.jhid}#{times[unit.jhid]}", unit=unit, subs=[])
        secs.append(sec)
        latest[unit.jhid] = sec
        place(Spot(sec=sec, idx=None, unit=unit))
        return sec

    for unit in parsed.units:
        top, _, rest = unit.jhid.partition("@")
        if not rest:
            open_sec(unit)
            continue
        # Some annexes carry marks only on their parts ("ME3/A@CI"), none on the annex. The annex exists all the
        # same, so it gets a unit with no words of its own.
        sec = latest.get(top) or open_sec(Unit(jhid=top, label="", words="", repealed=False))
        place(Spot(sec=sec, idx=len(sec.subs), unit=unit))
        sec.subs.append(unit)
    # Out of force when either says so. A page notes a lapse with no time state after it (Jat. 12/B. §), which njt's
    # record still calls "aktiv"; the record knows of repeals the page never noted (1987. évi XI., the old Jat.).
    listed = njt_records().get(parsed.id, "")
    return Law(id=parsed.id, name=parsed.title, edition=parsed.edition,
               in_force=not parsed.repealed and listed != "lezart", amended=parsed.amended, listed=listed, secs=secs,
               spots=spots, links=parsed.links)


def loc(law: Law, jhid: str) -> str:
    """The Lean `Loc` of an identifier that exists."""
    spot = law.spots[jhid]
    return (f"⟨HuLaw.{law.module}.«{spot.sec.name}», {lean_str(sub_path(spot.unit))}, "
            f"{'none' if spot.idx is None else f'some {spot.idx}'}⟩")


def twice_kind(jhid: str, sharing: list[Unit]) -> str | None:
    """What an identifier carried by several units amounts to, or None when it is a heading's and means nothing."""
    top = jhid.partition("@")[0]
    if HEADING.match(top):
        return None
    if ANNEX.match(top):
        return "identifier-twice-in-annex"
    return "designation-twice" if len({u.label for u in sharing}) == 1 else "publisher-identifier-collision"


def structure_module(law: Law) -> tuple[str, list[Fault]]:
    out = ["import HuLaw.Kernel.Basic", "",
           f"/-! {law.name} ({law.id}), from the consolidated text of the Nemzeti Jogszabálytár in force from {law.edition}",
           "Generated by `tools/gen_lean.py`; do not edit. -/", "",
           f"namespace HuLaw.{law.module}", "open HuLaw", ""]
    for sec in law.secs:
        subs = ", ".join(f"({lean_str(sub_path(s))}, {status(s.repealed)})" for s in sec.subs)
        out += [f"/-- {sec.unit.label or sec.unit.jhid} -/",
                f"noncomputable def «{sec.name}» : Sec := ⟨{lean_str(sec.unit.jhid)}, {status(sec.unit.repealed)}, [{subs}]⟩", ""]
    n_subs = sum(len(s.subs) for s in law.secs)
    out += [f"noncomputable def law : Law := ⟨{lean_str(law.id)}, {status(not law.in_force)}, "
            f"[{', '.join(f'«{s.name}»' for s in law.secs)}]⟩", "",
            f"/-- {len(law.secs)} top-level units and {n_subs} subdivisions. -/",
            f"theorem size : law.secs.length = {len(law.secs)} ∧ (law.secs.map (fun s => s.subs.length)).sum = {n_subs} "
            ":= by decide +kernel", ""]

    # Each identifier used twice gets a theorem. That no other identifier is used twice is this program's word, not
    # the kernel's: comparing every pair of a large law's identifiers took the kernel 8 GB of memory a law.
    faults: list[Fault] = []

    def record(jhid: str, sharing: list[Unit], claim: str) -> None:
        kind = twice_kind(jhid, sharing)
        if kind is None:
            return
        name = f"twice_{len(faults) + 1}"
        labels = ", ".join(f"„{u.label}”" for u in sharing)
        out.extend([f"/-- {len(sharing)} units carry the identifier {jhid}, printed {labels}. -/",
                    f"theorem {name} : {claim} = {len(sharing)} := by decide +kernel", ""])
        faults.append(Fault(kind=kind, law=law.id, at=jhid, at_printed=law.printed(jhid), cited_law="", cited="",
                            linked_words=" | ".join(u.label for u in sharing),
                            sentence=" | ".join(u.words[:200] for u in sharing), theorem=f"HuLaw.{law.module}.{name}"))

    by_top: dict[str, list[Sec]] = {}
    for sec in law.secs:
        by_top.setdefault(sec.unit.jhid, []).append(sec)
    for top, sharing_secs in by_top.items():
        if len(sharing_secs) > 1:
            record(top, [s.unit for s in sharing_secs], f"law.count {lean_str(top)}")
    for sec in law.secs:
        for path, n in Counter(sub_path(s) for s in sec.subs).items():
            if n > 1:
                record(f"{sec.unit.jhid}@{path}", [s for s in sec.subs if sub_path(s) == path],
                       f"«{sec.name}».count {lean_str(path)}")
    out += [f"end HuLaw.{law.module}", ""]
    return "\n".join(out), faults


def judge(law: Law, link: Link, cited: Law) -> str:
    """How an in-corpus link with a target fares: "ok", or the kind of its fault."""
    target = link.target or ""
    top = target.partition("@")[0]
    if top not in cited.spots:
        return "unit-missing"
    if cited.spots[top].unit.repealed:
        return "provision-repealed"  # a repealed unit prints no subdivisions, so ask this before asking for one
    if target not in cited.spots:
        return "subdivision-missing"
    if cited.spots[target].unit.repealed:
        return "provision-repealed"
    # A repealed law citing itself is no fault: its text is read as it stood.
    return "ok" if cited.in_force or cited.id == law.id else "law-repealed"


def ref_list(law: Law, cited: Law, links: list[Link]) -> str:
    return ",\n  ".join(f"⟨{loc(law, r.src)}, {loc(cited, r.target or '')}⟩" for r in links)


def reference_module(law: Law, corpus: dict[str, Law]) -> tuple[str, list[Fault], Counter[str]]:
    counts: Counter[str] = Counter()
    sound: dict[str, list[Link]] = {}
    into_repealed: dict[str, list[Link]] = {}
    body: list[str] = []
    faults: list[Fault] = []
    cited_laws: set[str] = set()

    for link in law.links:
        if not link.target:
            counts["names a law as a whole"] += 1
            continue
        if link.law not in corpus:
            counts["cites a law outside the corpus"] += 1
            continue
        cited = corpus[link.law]
        cited_laws.add(cited.id)
        verdict = judge(law, link, cited)
        if verdict == "ok":
            sound.setdefault(cited.id, []).append(link)
            counts["proved"] += 1
            continue
        counts[verdict] += 1
        top, _, path = link.target.partition("@")
        name = f"fault_{len(faults) + 1}"
        quoted = f"{law.printed(link.src)} cites {cited.id} {link.target}: „{link.words}”"
        if verdict == "unit-missing":
            body += [f"/-- {quoted}; that law has no unit {top}. -/",
                     f"theorem {name} : HuLaw.{cited.module}.law.lacks {lean_str(top)} = true := by decide +kernel", ""]
        elif verdict == "subdivision-missing":
            body += [f"/-- {quoted}; {top} has no subdivision {path}. -/",
                     f"theorem {name} : HuLaw.{cited.module}.«{cited.spots[top].sec.name}».has {lean_str(path)} = false "
                     ":= by decide +kernel", ""]
        elif verdict == "provision-repealed" and cited.spots[top].unit.repealed:
            body += [f"/-- {quoted}; {top} is repealed. -/",
                     f"theorem {name} : ({loc(law, link.src)} : Loc).valid = true ∧ "
                     f"HuLaw.{cited.module}.«{cited.spots[top].sec.name}».status = .repealed := by decide +kernel", ""]
        elif verdict == "provision-repealed":
            body += [f"/-- {quoted}; the provision cited is repealed. -/",
                     f"theorem {name} : ({loc(law, link.src)} : Loc).valid = true ∧ "
                     f"({loc(cited, link.target)} : Loc).valid = true ∧ "
                     f"({loc(cited, link.target)} : Loc).inForce = false := by decide +kernel", ""]
        else:
            into_repealed.setdefault(cited.id, []).append(link)
            name = f"into_{cited.module}_placed"
        faults.append(Fault(kind=verdict, law=law.id, at=link.src, at_printed=law.printed(link.src), cited_law=cited.id,
                            cited=link.target, linked_words=link.words, sentence=law.spots[link.src].unit.words,
                            theorem=f"HuLaw.Refs.{law.module}.{name}"))

    lists: list[str] = []
    for cited_id, links in sound.items():
        cited = corpus[cited_id]
        standing = "the law is in force" if cited.in_force else "the law is repealed and cites itself as it stood"
        for n, at in enumerate(range(0, len(links), REFS_PER_LIST), start=1):
            part = links[at : at + REFS_PER_LIST]
            name = f"to_{cited.module}_{n}"
            lists += [f"noncomputable def {name} : List Ref := [\n  {ref_list(law, cited, part)}]", "",
                      f"/-- {len(part)} references into {cited.name}: {standing}, and each names a provision of it",
                      "that exists and is in force, from a subdivision that exists. -/",
                      f"theorem {name}_ok : HuLaw.{cited.module}.law.status = {status(not cited.in_force)} ∧ "
                      f"{name}.length = {len(part)} ∧ {name}.all Ref.ok = true := by decide +kernel", ""]
    for cited_id, links in into_repealed.items():
        cited = corpus[cited_id]
        name = f"into_{cited.module}"
        lists += [f"noncomputable def {name} : List Ref := [\n  {ref_list(law, cited, links)}]", "",
                  f"/-- {len(links)} references into {cited.name}: each names a provision that exists there, and the law",
                  "as a whole is no longer in force. -/",
                  f"theorem {name}_placed : HuLaw.{cited.module}.law.status = .repealed ∧ {name}.length = {len(links)} ∧ "
                  f"{name}.all Ref.placed = true := by decide +kernel", ""]

    imports = [f"import HuLaw.Laws.{corpus[c].module}" for c in sorted(cited_laws | {law.id})]
    head = [*imports, "",
            f"/-! The references in the words of {law.name} ({law.id}) to provisions of laws in the corpus, as the",
            "Nemzeti Jogszabálytár links them. Generated by `tools/gen_lean.py`; do not edit. -/", "",
            f"namespace HuLaw.Refs.{law.module}", "open HuLaw", ""]
    if not lists and not body:
        return "", faults, counts  # nothing to prove: no module
    return "\n".join([*head, *lists, *body, f"end HuLaw.Refs.{law.module}", ""]), faults, counts


SCREENED_SHOWN = 25  # examples per screen on the page; the full list is in faults.jsonl


def report(faults: list[Fault], corpus: dict[str, Law]) -> str:
    """The faults as a page to read: those nothing screens first, then the rest under the reason that screens them."""

    def cell(text: str) -> str:
        return text.replace("|", "¦").replace("\n", " ")

    def table(rows: list[Fault]) -> list[str]:
        out = ["| Kind | Where | Cites | Words |", "|---|---|---|---|"]
        for f in rows:
            at = f.sentence.find(f.linked_words) if f.cited else 0
            words = f.sentence[max(0, at - 80) : at + len(f.linked_words) + 80] if f.cited else f.linked_words
            cited = f"{corpus[f.cited_law].name.split(' törvény')[0]} {f.cited}" if f.cited else ""
            out.append(f"| {f.kind} | {cell(corpus[f.law].name.split(' törvény')[0])}, {cell(f.at_printed)} | "
                       f"{cell(cited)} | {cell(words)} |")
        return [*out, ""]

    groups: dict[str, list[Fault]] = {}
    for f in faults:
        groups.setdefault(f.screen, []).append(f)
    screened = sorted(((r, rows) for r, rows in groups.items() if r), key=lambda g: -len(g[1]))
    out = ["# Faults", "",
           f"{len(faults)} faults, each with a Lean theorem (`results/faults.jsonl` names it and holds every one). A "
           f"fixed check screens {len(faults) - len(groups.get('', []))} of them as probably no slip of the legislature; "
           f"this page lists those by reason with {SCREENED_SHOWN} examples each. `results/triage.md` reads the "
           "unscreened faults that cite a missing or repealed provision.", "",
           "| Screened as | Faults |", "|---|---:|", *(f"| {cell(r)} | {len(rows)} |" for r, rows in screened), "",
           f"## Nothing screens these ({len(groups.get('', []))})", "", *table(groups.get("", []))]
    for reason, rows in screened:
        out += [f"## Screened: {reason} ({len(rows)}, {min(len(rows), SCREENED_SHOWN)} shown)", "",
                *table(rows[:SCREENED_SHOWN])]
    return "\n".join(out)


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    build, root = Path(sys.argv[1]), Path(sys.argv[2])
    corpus = {law.id: law for law in (load_law(path) for path in sorted((build / "laws").glob("*.json")))}

    (root / "HuLaw" / "Laws").mkdir(parents=True, exist_ok=True)
    (root / "HuLaw" / "Refs").mkdir(parents=True, exist_ok=True)
    written: set[Path] = set()

    def write(path: Path, text: str) -> None:
        written.add(path)
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8", newline="\n")

    # Every Act is modelled whole, in force or not. A decree the page does not show in force is modelled only as a law
    # cited: its structure, when a modelled law cites it, and no references of its own. Its own references would all
    # be screened (the citing law is repealed, or its page is the gazette's), and decrees of that kind run to thousands.
    modelled = {i for i, law in corpus.items() if not is_decree(i) or (law.in_force and not unrecorded(law))}
    ref_faults: dict[str, list[Fault]] = {}
    ref_counts: dict[str, Counter[str]] = {}
    cited: set[str] = set()
    outside: Counter[str] = Counter()
    refs_modules: list[str] = []
    for law in corpus.values():
        if law.id not in modelled:
            continue
        text, ref_faults[law.id], ref_counts[law.id] = reference_module(law, corpus)
        if text:
            write(root / "HuLaw" / "Refs" / f"{law.module}.lean", text)
            refs_modules.append(f"HuLaw.Refs.{law.module}")
        cited |= {link.law for link in law.links if link.target and link.law in corpus}
        outside.update(link.law for link in law.links if link.target and link.law not in corpus)

    all_faults: list[Fault] = []
    summary: list[dict[str, object]] = []
    modules = ["HuLaw.Kernel.Basic"]
    for law in corpus.values():
        if law.id not in modelled and law.id not in cited:
            continue
        structure, twice = structure_module(law)
        write(root / "HuLaw" / "Laws" / f"{law.module}.lean", structure)
        modules.append(f"HuLaw.Laws.{law.module}")
        faults, counts = ref_faults.get(law.id, []), ref_counts.get(law.id, Counter())
        # Screen on the citing unit's whole words, keep only the stretch around the link: an old Act the publisher
        # did not mark up is one unit of a megabyte, and it would be stored once per link it holds.
        all_faults += [Fault(**{**asdict(f), "screen": screen(f, corpus), "sentence": excerpt(f)}) for f in twice + faults]
        summary.append({"law": law.id, "name": law.name, "edition": law.edition, "in force": law.in_force,
                        "gazette text only": unrecorded(law), "njt record (GitJog)": law.listed,
                        "modelled": "whole" if law.id in modelled else "as a law cited only",
                        "top-level units": len(law.secs), "subdivisions": sum(len(s.subs) for s in law.secs),
                        "repealed units": sum(s.unit.repealed + sum(u.repealed for u in s.subs) for s in law.secs),
                        **dict(counts), **dict(Counter(f.kind for f in twice))})
    modules += refs_modules

    for stale in [*(root / "HuLaw" / "Laws").glob("*.lean"), *(root / "HuLaw" / "Refs").glob("*.lean")]:
        if stale not in written:
            stale.unlink()
    write(root / "HuLaw.lean", "".join(f"import {m}\n" for m in modules))

    results = root / "results"
    results.mkdir(exist_ok=True)
    (results / "faults.jsonl").write_text(
        "".join(json.dumps(asdict(f), ensure_ascii=False) + "\n" for f in all_faults), encoding="utf-8", newline="\n")
    (results / "faults.md").write_text(report(all_faults, corpus), encoding="utf-8", newline="\n")
    (results / "summary.json").write_text(json.dumps(
        {"laws": summary, "faults by kind": dict(Counter(f.kind for f in all_faults)),
         "faults by kind, nothing screening them": dict(Counter(f.kind for f in all_faults if not f.screen)),
         "most cited laws outside the corpus": dict(outside.most_common(40))},
        ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")

    print(f"{len(corpus)} laws, {sum(1 for law in corpus.values() if not law.in_force)} of them repealed, "
          f"{sum(1 for law in corpus.values() if law.in_force and unrecorded(law))} more held as gazette text only; "
          f"{len(modelled)} modelled whole, {len(cited - modelled)} as laws cited only")
    print("faults by kind:", dict(Counter(f.kind for f in all_faults)))
    print("unscreened:", dict(Counter(f.kind for f in all_faults if not f.screen)))
    print("totals:", {k: sum(int(r.get(k, 0)) for r in summary) for k in
                      ("top-level units", "subdivisions", "repealed units", "proved", "cites a law outside the corpus")})


if __name__ == "__main__":
    main()
