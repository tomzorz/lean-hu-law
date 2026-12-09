"""Read every law's page from the Nemzeti Jogszabálytár (njt.hu) in a folder into `<out dir>/<law>.json`.
A page whose parse is newer than the page and than these tools is left alone.

The publisher marks every structural unit with an empty `<span class="jhId" id="CA1@BE2@POA">` in front of it, and
every reference with `<a class="link">`, carrying the cited provision's own jhid in `data-jhid` and the cited law in
`href`. So nothing here reads Hungarian: the structure and the references are the publisher's, taken as given.

Usage: njt_parse.py <folder of pages> <out dir>
"""

from __future__ import annotations

import html
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

from model import Link, ParsedLaw, Unit

# ceiling: regular expressions over machine-generated markup, a real HTML parser if a law's page stops fitting them.
# Every expectation the expressions rest on is checked below and fails loudly, naming what it met.
UNIT_MARK = re.compile(r'<span class="jhId" id="([^"]*)"></span>')
LAW_ID = re.compile(r"openDocument\('jogszabaly','([^']+)','[^']*','([^']*)'")
EDITION = re.compile(r'<div class="hataly">([^<]*)</div>')
FOOTNOTE = re.compile(r'<div class="footnote" id="([^"]+)">(.*?)</div>', re.S)
FOOTNOTE_MARK = re.compile(r'<sup class="fnSup" data-note-id="([^"]+)"[^>]*>.*?</sup>', re.S)
LINK = re.compile(r'<a class="link"([^>]*)>(.*?)</a>', re.S)
ATTR = re.compile(r'([\w-]+)="([^"]*)"')
TAG = re.compile(r"<[^>]+>")
INLINE_TAG = re.compile(r"</?(?:a|i|b|u|em|strong|span|sup|sub)\b[^>]*>")
TOP_LEVEL_WITH_PRINTED_LABEL = ("cikkArab", "cikkRomai", "cikkBetu", "rendelkezes", "szakasz")
# On the law's title: "A törvényt a 2017: CLI. törvény 138. §-a hatályon kívül helyezte 2018. január 1. napjával." or
# "A törvény a 2010: CXXX. törvény 12/B. §-a alapján hatályát vesztette 2022. november 30. napján." One sentence each:
# the note opens "A törvényt az Országgyűlés ... fogadta el", and a later "A törvény címéből a ... szövegrészt hatályon
# kívül helyezte" repeals words of the title, not the law.
LAW_REPEALED = re.compile(r"[Aa] (?:törvényt|törvényerejű rendeletet|rendeletet) (?!az Országgyűlés)(?:(?!\. A ).){0,200}?"
                          r"hatályon kívül helyezte(?P<tail>.{0,120})|"
                          r"[Aa] (?:törvény|törvényerejű rendelet|rendelet) (?:(?!\. A ).){0,200}?hatályát vesztette(?P<tail2>.{0,120})")
# The 1872-1927 Acts the 2003: VIII. törvény repealed: "... azonban a törvények a 2003: VIII. törvény 2. §-tól
# függetlenül ma is hatályosak."
STILL_IN_FORCE = re.compile(r"ma is hatályos")
# "... helyezte 2029. január 1. napjával": a repeal still to come. "... az Egyezmény hatálybalépésével egyidejűleg": a
# repeal waiting on an event, dated, when it came, by a notice the note goes on to cite: "A 45/2019. (VIII. 15.) KKM
# közlemény alapján a hatályon kívül helyezés időpontja 2019. szeptember 1."
REPEAL_DAY = re.compile(r"(\d{4})\. (\w+) (\d{1,2})\b")
REPEAL_ON_EVENT = re.compile(r"^\s*(?:az?|e)\s.{0,100}?(?:hatálybalépésével|napján|napon|időpontban|időponttal)")
MONTHS = ("január", "február", "március", "április", "május", "június", "július", "augusztus", "szeptember", "október",
          "november", "december")
# On a unit: "a 2003: XIV. törvény 25. §-ával megállapított", "... iktatta be", "... szerint módosított szöveg".
AMENDMENT_NOTE = re.compile(r"módosít|megállapít|iktatta be|beiktat|hatályon kívül|hatálytalan|nem hatályos|hatályát veszt|"
                            r"számozás|kiigazít", re.I)
TITLE_UNITS = ("NR", "CI")
NOT_SERVED = "not served"


class NotALawPage(ValueError):
    """The site answered a law's address with its front page: it holds no text of that law for today."""


def plain(markup: str) -> str:
    """The words of a piece of markup: no tags, no footnote marks, entities decoded, whitespace collapsed."""
    # An inline tag sits inside a word ("<a>Alaptörvény</a>ét"), so it leaves nothing; any other tag parts words.
    return " ".join(html.unescape(TAG.sub(" ", INLINE_TAG.sub("", FOOTNOTE_MARK.sub("", markup)))).split())


def repeals_law(note: str, as_of: str) -> bool:
    """Whether a note on the law's title says the law as a whole is out of force on a day ("2026.12.09.").

    A repeal from a later day is still to come; one waiting on an event the note dates nowhere is not shown to have
    happened. A repeal with no day took effect with the repealing law. The day is the page's, not its edition's: a
    repealed law's page holds its last text, which came into force before the repeal."""

    def first_day(text: str, at: int, anchored: bool) -> str | None:
        found = REPEAL_DAY.match(text, at) if anchored else REPEAL_DAY.search(text, at)
        if not found or found.group(2) not in MONTHS:
            return None
        return f"{found.group(1)}.{MONTHS.index(found.group(2)) + 1:02}.{int(found.group(3)):02}."

    if STILL_IN_FORCE.search(note):
        return False
    for found in LAW_REPEALED.finditer(note):
        tail_at = found.start("tail") if found.group("tail") is not None else found.start("tail2")
        tail = found.group("tail") or found.group("tail2") or ""
        if REPEAL_ON_EVENT.match(tail):
            day = first_day(note, found.end(), anchored=False)  # the notice that dated the event, if any
            if day and day <= as_of:
                return True
            continue
        day = first_day(note, tail_at + len(tail) - len(tail.lstrip()), anchored=True)
        if day is None or day <= as_of:
            return True
    return False


JEL = re.compile(r'<span class="jel">\s*(?:<span class="szakasz-jel">(.*?)</span>)?(.*?)</span>', re.S)
SZAKASZ_JEL = re.compile(r'<span class="szakasz-jel">(.*?)</span>', re.S)


def labels_of(chunk: str) -> tuple[str, str]:
    """The designation a unit prints, and the designation of the § it opens ("" when it opens none).

    "(2)" or "a)" comes from the unit's `jel` span, "1. cikk" from a top-level unit's own div. A § without a title
    prints nothing of its own: its number sits in the `jel` of its first bekezdés, in front of the "(1)".
    """
    first_div = re.match(r'\s*<div[^>]*class="([^"]*)"[^>]*>(.*?)</div>', chunk, re.S)
    if first_div and first_div.group(1) in TOP_LEVEL_WITH_PRINTED_LABEL and plain(first_div.group(2)):
        own = SZAKASZ_JEL.search(first_div.group(2))
        return plain(own.group(1) if own else first_div.group(2)), ""
    jel = JEL.search(chunk)
    if jel:
        return plain(jel.group(2)), plain(jel.group(1) or "")
    return "", ""


def parse(page: str, as_of: str) -> ParsedLaw:
    """One page, read as of the day it was fetched ("2026.12.09.")."""
    opened = LAW_ID.search(page)
    if not opened:
        raise NotALawPage("no openDocument('jogszabaly', ...) call")
    law_id, title = opened.group(1), html.unescape(opened.group(2))
    edition = EDITION.search(page)
    if not edition:
        raise ValueError(f"{law_id}: the page prints no edition day (div.hataly)")

    footnotes_at = page.find('<div class="footnote"')
    body = page if footnotes_at < 0 else page[:footnotes_at]
    footnotes = {m.group(1): plain(m.group(2)) for m in FOOTNOTE.finditer(page)}

    marks = list(UNIT_MARK.finditer(body))
    if not marks:
        raise ValueError(f"{law_id}: no jhId marks in the page")
    stray = body.count('class="jhId"') - len(marks)
    if stray:
        raise ValueError(f"{law_id}: {stray} jhId marks in a form the parser does not know")

    jhids = [m.group(1) for m in marks]
    # Every ancestor, not only the parent: Mttv. 203. § prints its points as `SZ203@BE0@PO1` with no `SZ203@BE0` mark.
    with_children = {j[: m.start()] for j in jhids for m in re.finditer("@", j)}
    # A § of one unnumbered paragraph keeps that paragraph under a bare number (`id="140"`), not under `SZ7@...`.
    with_children |= {j for j, after in zip(jhids, jhids[1:]) if after.isdigit()}
    units: list[Unit] = []
    links: list[Link] = []
    law_repealed = False
    title_notes: set[str] = set()
    for mark, nxt in zip(marks, [*marks[1:], None]):
        jhid = mark.group(1)
        chunk = body[mark.end() : nxt.start() if nxt else len(body)]
        label, opened = labels_of(chunk)
        words = plain(chunk)
        for printed in (opened, label):
            words = words[len(printed) :].strip() if printed and words.startswith(printed) else words
        noted = [footnotes.get(n, "") for n in FOOTNOTE_MARK.findall(chunk)]
        # The publisher prints a bare designation for text no longer in force, whatever ended it: a repeal noted on
        # the unit, a repeal noted once on the chapter around it ("A II. fejezetet (3–14. §) ... hatályon kívül
        # helyezte"), or an amending provision that lapsed under Jat. 12. § (2) ("hatályát vesztette"). Reading the
        # unit's own footnote for "hatályon kívül helyez" missed the last two and proved citations of them sound.
        repealed = not words and jhid not in with_children
        if jhid in TITLE_UNITS:
            title_notes.update(FOOTNOTE_MARK.findall(chunk))
            law_repealed = law_repealed or any(repeals_law(n, as_of) for n in noted)
        if opened and units and units[-1].jhid == jhid.rsplit("@", 1)[0] and not units[-1].label:
            units[-1] = Unit(jhid=units[-1].jhid, label=opened, words=units[-1].words, repealed=units[-1].repealed)
        units.append(Unit(jhid=jhid, label=label, words=words, repealed=repealed))

        for attrs_text, linked in LINK.findall(chunk):
            attrs = dict(ATTR.findall(attrs_text))
            kind = attrs.get("data-type")
            if kind == "belso":
                cited_law = law_id
            elif kind == "kulso" and attrs.get("href", "").startswith("jogszabaly/"):
                cited_law = attrs["href"].removeprefix("jogszabaly/")
            else:
                raise ValueError(f"{law_id} {jhid}: link of unknown shape: {attrs_text!r}")
            links.append(Link(src=jhid, law=cited_law, target=attrs.get("data-jhid"), words=plain(linked)))

    # The title's note says when the law was adopted, and a repeal; a note anywhere else is the publisher's record of
    # a change. A page with none holds the law as the gazette printed it.
    amended = any(AMENDMENT_NOTE.search(text) for note, text in footnotes.items() if note not in title_notes)
    return ParsedLaw(id=law_id, title=title, edition=edition.group(1).strip(), repealed=law_repealed, amended=amended,
                     units=units, links=links)


def parse_file(page_path: Path, out_dir: Path) -> str | None:
    """Parse one page into the out dir; the reason it could not be parsed, or None when it was."""
    try:
        fetched = datetime.fromtimestamp(page_path.stat().st_mtime).strftime("%Y.%m.%d.")
        parse(page_path.read_text(encoding="utf-8"), fetched).save(out_dir / f"{page_path.stem}.json")
    except NotALawPage:
        return NOT_SERVED
    except ValueError as error:
        return f"{page_path.name}: {error}"
    return None


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    newest_tool = max(p.stat().st_mtime for p in Path(__file__).parent.glob("*.py"))
    pages = [p for p in sorted(src.glob("*.html"))
             if not (out := out_dir / f"{p.stem}.json").exists() or out.stat().st_mtime < max(p.stat().st_mtime, newest_tool)]
    out_dir.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor() as pool:
        outcomes = list(pool.map(parse_file, pages, [out_dir] * len(pages), chunksize=20))
    failures = [o for o in outcomes if o and o != NOT_SERVED]
    for failure in failures:
        print(failure, file=sys.stderr)
    print(f"{outcomes.count(None)} pages parsed into {out_dir}, {outcomes.count(NOT_SERVED)} hold no law "
          f"(the site served its front page), {len(failures)} could not be parsed")
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
