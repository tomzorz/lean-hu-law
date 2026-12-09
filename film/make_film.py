"""A short Hungarian film of what lean-hu-law found: a chart of the faults, then five of them in the statute's own words.

Every frame is drawn with Pillow at twice the output size and scaled down, then ffmpeg encodes the frames. The statute
text is the consolidated text njt.hu served, read from `build/laws/`; the chart's lines are the findings themselves.

Usage: python film/make_film.py [<seconds to render a still at>]   (no argument renders the whole film)
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from multiprocessing import Pool
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = Path(__file__).resolve().parent / "fonts"
FRAMES = ROOT / "build" / "film-frames"
OUT = ROOT / "results" / "film-hu.mp4"

S = 2  # drawn at twice the size, scaled down at the end
W, H, FPS = 1920, 1080, 30

PAPER = (247, 244, 238)
INK = (30, 30, 32)
MUTED = (92, 88, 82)  # 6.5:1 on paper
FAINT = (201, 195, 184)  # lines and chart marks only, never text
RED = (206, 41, 57)  # the flag's red, for marks and lines
RED_SOFT = (247, 214, 217)
RED_INK = (172, 26, 42)  # red type: the flag's red reads at only 3.9:1 on its own highlight
GREEN = (52, 110, 70)  # the flag's green, a touch deeper
GREEN_SOFT = (214, 232, 218)
GREEN_INK = (36, 92, 54)  # green type, 6:1 on its highlight
DEEP = {"red": RED_INK, "green": GREEN_INK}
SOFT = {"red": RED_SOFT, "green": GREEN_SOFT}

Color = tuple[int, int, int]
Spans = list[tuple[str, str]]  # (text, mark); mark is "", "red" or "green"; text "\n" starts a new paragraph


# ---------------------------------------------------------------------------------------------------------- basics

@cache
def font(name: str, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), round(size * S))


BOOK, MEDIUM, SEMI = "Jost-400-Book.ttf", "Jost-500-Medium.ttf", "Jost-600-Semi.ttf"
SERIF, SERIF_IT = "Libron-Regular.ttf", "Libron-Italic.ttf"


def clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def ease(x: float) -> float:
    x = clamp(x)
    return 4 * x**3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ramp(t: float, start: float, length: float) -> float:
    return ease((t - start) / length)


def mix(color: Color, a: float, under: Color = PAPER) -> Color:
    return tuple(round(u + (c - u) * a) for c, u in zip(color, under))  # type: ignore[return-value]


def lerp(a: Color, b: Color, x: float) -> Color:
    return tuple(round(p + (q - p) * x) for p, q in zip(a, b))  # type: ignore[return-value]


def hu(n: int) -> str:
    """5470 as Hungarian writes it: 5 470."""
    return f"{n:,}".replace(",", " ")  # Jost has no narrow no-break space


class Pen:
    """Drawing in output pixels on a canvas twice the size."""

    def __init__(self) -> None:
        self.img = Image.new("RGB", (W * S, H * S), PAPER)
        self.d = ImageDraw.Draw(self.img)

    def text(self, xy: tuple[float, float], s: str, name: str, size: float, color: Color, anchor: str = "la") -> None:
        self.d.text((xy[0] * S, xy[1] * S), s, font=font(name, size), fill=color, anchor=anchor)

    def width(self, s: str, name: str, size: float) -> float:
        return font(name, size).getlength(s) / S

    def tracked(self, xy: tuple[float, float], s: str, name: str, size: float, color: Color, track: float) -> float:
        x = xy[0]
        for ch in s:
            self.text((x, xy[1]), ch, name, size, color)
            x += self.width(ch, name, size) + track
        return x

    def rect(self, box: tuple[float, float, float, float], fill: Color | None = None, outline: Color | None = None,
             width: float = 1, radius: float = 0) -> None:
        x0, y0, x1, y1 = box
        if x1 <= x0 or y1 <= y0:
            return
        self.d.rounded_rectangle((x0 * S, y0 * S, x1 * S, y1 * S), radius=radius * S, fill=fill, outline=outline,
                                 width=max(1, round(width * S)))

    def line(self, a: tuple[float, float], b: tuple[float, float], color: Color, width: float = 2) -> None:
        self.d.line((a[0] * S, a[1] * S, b[0] * S, b[1] * S), fill=color, width=max(1, round(width * S)))

    def dashed(self, a: tuple[float, float], b: tuple[float, float], color: Color, width: float = 2,
               dash: float = 8, gap: float = 6) -> None:
        length = math.dist(a, b)
        if length == 0:
            return
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        at = 0.0
        while at < length:
            end = min(at + dash, length)
            self.line((a[0] + ux * at, a[1] + uy * at), (a[0] + ux * end, a[1] + uy * end), color, width)
            at = end + gap

    def circle(self, c: tuple[float, float], r: float, fill: Color | None = None, outline: Color | None = None,
               width: float = 2) -> None:
        self.d.ellipse(((c[0] - r) * S, (c[1] - r) * S, (c[0] + r) * S, (c[1] + r) * S), fill=fill, outline=outline,
                       width=max(1, round(width * S)))

    def arrow(self, a: tuple[float, float], b: tuple[float, float], color: Color, width: float = 3,
              head: float = 12) -> None:
        self.line(a, b, color, width)
        angle = math.atan2(b[1] - a[1], b[0] - a[0])
        left = (b[0] - head * math.cos(angle - 0.45), b[1] - head * math.sin(angle - 0.45))
        right = (b[0] - head * math.cos(angle + 0.45), b[1] - head * math.sin(angle + 0.45))
        self.d.polygon([(b[0] * S, b[1] * S), (left[0] * S, left[1] * S), (right[0] * S, right[1] * S)], fill=color)

    def done(self) -> Image.Image:
        return self.img


# ------------------------------------------------------------------------------------------- text with highlights

@dataclass(frozen=True)
class Word:
    x: float
    y: float
    w: float
    text: str
    mark: str


def lay(pen: Pen, spans: Spans, name: str, size: float, width: float, x0: float, y0: float,
        leading: float = 1.5) -> tuple[list[Word], float]:
    """Words placed in lines no wider than `width`; returns them and the y below the last line."""
    lh = size * leading
    space = pen.width(" ", name, size)
    words: list[Word] = []
    x, y = x0, y0
    ends_open = True  # the text so far ends at a space, so the next span starts a new word
    for text, mark in spans:
        if text == "\n":
            x, y, ends_open = x0, y + lh * 1.35, True
            continue
        for n, token in enumerate(text.split(" ")):
            if not token:
                continue
            w = pen.width(token, name, size)
            if n == 0 and not ends_open and words and token[0] in ",.;:)":  # "meghaladja" + ", a": the comma sticks to its word
                x -= space
            elif x > x0 and x + w > x0 + width:
                x, y = x0, y + lh
            words.append(Word(x, y, w, token, mark))
            x += w + space
        ends_open = text.endswith(" ")
    return words, y + lh


def draw_words(pen: Pen, words: list[Word], name: str, size: float, a: float, progress: dict[str, float],
               base: Color = INK) -> None:
    """Draw words, sweeping a highlight across each mark's words as its progress goes from 0 to 1."""
    space = pen.width(" ", name, size)
    by_mark: dict[str, list[int]] = {}
    for i, word in enumerate(words):
        if word.mark:
            by_mark.setdefault(word.mark, []).append(i)
    lit: dict[int, float] = {}
    for mark, idx in by_mark.items():
        p = progress.get(mark, 0.0)
        for k, i in enumerate(idx):
            lit[i] = clamp(p * len(idx) - k)
    for i, word in enumerate(words):
        f = lit.get(i, 0.0)
        if f > 0:
            nxt = words[i + 1] if i + 1 < len(words) else None
            joined = nxt is not None and nxt.mark == word.mark and nxt.y == word.y and f >= 1
            right = word.x + word.w * f + (space if joined else 4 * f)
            pen.rect((word.x - 4, word.y - size * 0.08, right, word.y + size * 1.22), fill=mix(SOFT[word.mark], a))
    for i, word in enumerate(words):
        f = lit.get(i, 0.0)
        color = lerp(base, DEEP[word.mark], min(1.0, f * 2)) if word.mark else base
        pen.text((word.x, word.y), word.text, name, size, mix(color, a))


# ---------------------------------------------------------------------------------------------------- the caption

def flag(pen: Pen, x: float, y: float, a: float) -> None:
    for k, c in enumerate((RED, (255, 255, 255), GREEN)):
        pen.rect((x + k * 14, y, x + k * 14 + 14, y + 5), fill=mix(c, a), outline=mix(FAINT, a) if k == 1 else None,
                 width=0.5)


def fit(pen: Pen, s: str, name: str, size: float, width: float = 1700) -> float:
    """The largest size up to `size` at which `s` fits on one line of `width`."""
    while size > 18 and pen.width(s, name, size) > width:
        size -= 1
    return size


def caption(pen: Pen, t: float, label: str, cite: str, headline: str, sub: str) -> None:
    a1, a2, a3 = ramp(t, 0.15, 0.5), ramp(t, 0.3, 0.6), ramp(t, 1.1, 0.6)
    flag(pen, 110, 880, a1)
    x = pen.tracked((166, 873), label.upper(), MEDIUM, 16, mix(RED_INK, a1), 1.6)
    pen.text((x + 14, 873), cite, BOOK, 17, mix(MUTED, a1))
    pen.text((110, 900 + 8 * (1 - a2)), headline, MEDIUM, fit(pen, headline, MEDIUM, 44), mix(INK, a2))
    pen.text((110, 964), sub, BOOK, fit(pen, sub, BOOK, 24), mix(MUTED, a3))


def label(pen: Pen, xy: tuple[float, float], s: str, a: float) -> None:
    pen.tracked(xy, s.upper(), MEDIUM, 15, mix(MUTED, a), 1.4)


EXAMPLE_AT = 4.8  # scene beats: after the diagram has made its point


def example(pen: Pen, t: float, text: str) -> None:
    """What the fault could do to someone, under the statute on the left."""
    a = ramp(t, EXAMPLE_AT, 0.7)
    if a <= 0:
        return
    label_at = 650 + 8 * (1 - a)
    pen.tracked((132, label_at), "A GYAKORLATBAN PÉLDÁUL", MEDIUM, 15, mix(RED_INK, a), 1.6)
    words, bottom = lay(pen, [(text, "")], BOOK, 23, 960, 132, label_at + 32, leading=1.45)
    pen.rect((110, label_at - 2, 114, bottom - 10), fill=mix(RED, a))
    draw_words(pen, words, BOOK, 23, a, {})


# ---------------------------------------------------------------------------------------------------------- data

def law(law_id: str) -> dict[str, dict[str, str]]:
    raw = json.loads((ROOT / "build" / "laws" / f"{law_id}.json").read_text(encoding="utf-8"))
    return {u["jhid"]: u for u in raw["units"]}


@cache
def words_of(law_id: str, jhid: str) -> str:
    return law(law_id)[jhid]["words"]


def chart_lines() -> list[tuple[str, int, list[list[tuple[str, bool]]]]]:
    """The chart's bars: a name, a count, and per finding one line of words, each marked if it is the fault."""

    def line(text: str, faults: list[str]) -> list[tuple[str, bool]]:
        marked = set(min(faults, key=len).split())  # the narrowest quote: the fault, not the sentence around it
        return [(w, w in marked) for w in text.split()][:60]

    readings: dict[str, list[list[tuple[str, bool]]]] = {}
    units: dict[str, dict[str, dict[str, str]]] = {}
    for checked, second in (("w1-checked.jsonl", "second"), ("w2-checked.jsonl", "w2/second")):
        verdicts = {}
        for path in sorted((ROOT / "data" / "reading" / second).glob("*.jsonl")):
            for raw in path.read_text(encoding="utf-8").splitlines():
                if raw.strip():
                    v = json.loads(raw)
                    verdicts[int(v["line"])] = v["verdict"]
        lines = (ROOT / "data" / "reading" / checked).read_text(encoding="utf-8").splitlines()
        for n, raw in enumerate(lines, start=1):
            f = json.loads(raw)
            if verdicts.get(n) != "confirmed":
                continue
            unit = units.setdefault(f["law"], law(f["law"])).get(f["units"][0], {}).get("words", "")
            readings.setdefault(f["kind"], []).append(line(unit or " ".join(f["quotes"]), f["quotes"]))

    sys.path.insert(0, str(ROOT / "tools"))
    from triage import judge  # the same verdicts results/triage.md lists

    tri = ROOT / "data" / "triage"
    judged = judge([tri / f"cases{s}.jsonl" for s in ("", "-2", "-3", "-4")],
                   [tri / d for d in ("first", "redo", "first-2", "first-3", "first-4")],
                   ROOT / "results" / "faults.jsonl", tri / "second", tri / "blind")
    leftovers = [line(c["citing_words"].strip("…"), [c["linked_words"]])
                 for c, verdict, _, _ in judged.cases if verdict == "leftover"]

    contradiction = sum((readings.get(k, []) for k in
                         ("conflicting-rules", "conflicting-figures", "opposite-of-meant", "term-two-meanings")), [])
    return sorted([
        ("Nyelvi hiba", len(readings["wording-slip"]), readings["wording-slip"]),
        ("Elavult hivatkozás", len(leftovers), leftovers),
        ("Ellentmondás", len(contradiction), contradiction),
        ("Soha nem alkalmazható", len(readings["never-applies"]), readings["never-applies"]),
        ("Téves belső hivatkozás", len(readings["wrong-reference"]), readings["wrong-reference"]),
        ("Szabályozatlan eset", len(readings["uncovered-case"]), readings["uncovered-case"]),
    ], key=lambda b: -b[1])


# ------------------------------------------------------------------------------------------------------- scenes

BAR_W, BAR_X0, BASE_Y, MAX_H = 240.0, 110.0, 770.0, 600.0
BARS = chart_lines()
TOTAL = sum(b[1] for b in BARS)
PITCH = MAX_H / max(b[1] for b in BARS)


def bar_x(i: int) -> float:
    gap = (1700 - len(BARS) * BAR_W) / (len(BARS) - 1)
    return BAR_X0 + i * (BAR_W + gap)


@cache
def bar_geometry(i: int) -> list[list[tuple[float, float, bool]]]:
    """Per line, the word boxes (x offset, width, marked) as tiny type would set them."""
    size, space = 4.2, 1.6
    rows = []
    for words in BARS[i][2]:
        x, row = 0.0, []
        for w, marked in words:
            width = font(BOOK, size).getlength(w) / S
            if x + width > BAR_W:
                break
            row.append((x, width, marked))
            x += width + space
        rows.append(row)
    return rows


def intro(t: float) -> Image.Image:
    pen = Pen()
    for i, (name, count, _) in enumerate(BARS):
        x0 = bar_x(i)
        rows = bar_geometry(i)
        for k, row in enumerate(rows):
            a = ramp(t, 0.2 + i * 0.15 + 1.5 * k / max(1, len(rows)), 0.25)
            if a <= 0:
                continue
            y = BASE_Y - (k + 1) * PITCH
            for dx, w, marked in row:
                pen.rect((x0 + dx, y, x0 + dx + w, y + PITCH * 0.68), fill=mix(RED if marked else FAINT, a))
        top = BASE_Y - len(rows) * PITCH
        a = ramp(t, 0.9 + i * 0.15, 0.5)
        pen.text((x0, top - 38), hu(count), MEDIUM, 28, mix(INK, a))
        pen.text((x0, BASE_Y + 12), name, BOOK, 19, mix(MUTED, a))
    caption(pen, t - 1.0, "lean-hu-law", f"{hu(5470)} törvény Leanben",
            f"A magyar törvények LLM használatával végzett formalizálása {TOTAL} hibát tárt fel.",
            "Mindegyik a hatályos szövegben áll, és mindegyiket egy második olvasás is megerősítette.")
    return pen.done()


def text_column(pen: Pen, t: float, blocks: list[tuple[str, Spans]], marks: dict[str, float],
                size: float = 25) -> float:
    """The statute on the left: a small heading over each block, the words below it."""
    a = ramp(t, 0.1, 0.5)
    y = 112.0
    for heading, spans in blocks:
        label(pen, (110, y), heading, a)
        words, y = lay(pen, spans, SERIF, size, 1000, 110, y + 30)
        draw_words(pen, words, SERIF, size, a, marks)
        y += 26
    return y


def sweep(t: float, start: float) -> float:
    return ramp(t, start, 0.9)


SZTE = ("Az 1. § (3)–(5) bekezdése, a 2. §, a 3. § (1) és (4) bekezdése, a 4. §, az 5. § (1) és (4)–(5) bekezdése, "
        "a 6. § (1), (5) és (7) bekezdése, a 6/A. §, a 6/B. §, a 6/G. §, a 6/I. §, a 7. §, a 8. §, a 9. § (1) és (3) "
        "bekezdése, a 9/A. §, a 12. §, valamint az 1–4. melléklet ")
FOOTNOTE = ("A 38. cikk (6) bekezdését az Alaptörvény kilencedik módosítása (2020. december 22.) 7. cikke iktatta be, "
            "a Magyarország Alaptörvényének tizenhatodik módosítása (2026. június 15.) 4. cikke hatályon kívül helyezte.")
CITING = ["1997. évi CLIV.", "1997. évi LXXXIII.", "2011. évi CXXXII.", "2011. évi CXCIX.", "2011. évi CCIV.",
          "2012. évi XXXVI.", "2019. évi CVII.", "2020. évi CXLII.", "2020. évi XXXV.", "2020. évi XXXVII.",
          "2020. évi XXXVIII.", "2020. évi LXXII.", "2021. évi XI.", "2021. évi CXX.", "2021. évi XIII.",
          "2021. évi XX.", "2021. évi XXI.", "2021. évi XXIII.", "2021. évi XXVI.", "2023. évi LXIX.",
          "2024. évi XXXII."]


def scene_kekva(t: float) -> Image.Image:
    pen = Pen()
    assert words_of("2021-23-00-00", "SZ11@BE0").startswith(SZTE.strip())
    y = text_column(pen, t, [
        ("2021. évi XXIII. törvény (SZTE), 11. §",
         [(SZTE, ""), ("az Alaptörvény 38. cikk (6) bekezdése alapján", "red"), ("sarkalatosnak minősül.", "")]),
        ("Magyarország Alaptörvénye, 38. cikk", [("(5) " + words_of("2011-4301-02-00", "CA38@BE5"), "")]),
    ], {"red": sweep(t, 0.9)})
    a = ramp(t, 0.1, 0.5)
    gone = ramp(t, 3.7, 0.6)
    pen.text((110, y - 8), "(6)", SERIF, 25, mix(INK, a))
    pen.rect((160, y - 10, 1080, y + 28), outline=mix(lerp(FAINT, RED, gone), a), width=1.5, radius=4)
    words, _ = lay(pen, [(FOOTNOTE, "")], SERIF_IT, 18, 1000, 110, y + 46)
    draw_words(pen, words, SERIF_IT, 18, gone, {}, MUTED)

    # Each column of citing Acts hangs on a bus line; the three buses run into the paragraph they all rest on.
    #   1997. évi CLIV. ─┤     ├─ ...
    #   2011. évi CXCIX. ─┤     │
    #                     └──┐  │
    #                        (6)
    target = (1495.0, 655.0)
    wire = lerp(FAINT, RED, gone)
    rows = math.ceil(len(CITING) / 3)
    bus_end = 120 + rows * 40
    for col in range(3):
        bx = 1180 + col * 210
        down = ramp(t, 1.3 + col * 0.12, 0.7)
        pen.line((bx, 128), (bx, 128 + (bus_end - 128) * down), wire, 1.6)
        run = ramp(t, 2.0 + col * 0.12, 0.8)
        if run > 0:
            end = (bx + (target[0] - bx) * run, bus_end + (target[1] - 62 - bus_end) * run)
            pen.line((bx, bus_end), end, wire, 1.6)
    for k, name in enumerate(CITING):
        col, row = k // rows, k % rows
        bx, yy = 1180 + col * 210, 120 + row * 40
        ak = ramp(t, 0.7 + k * 0.06, 0.4)
        pen.line((bx, yy + 11), (bx + 12 * ak, yy + 11), wire, 1.6)
        pen.text((bx + 20, yy), name, BOOK, 17, mix(INK, ak))
    at = ramp(t, 1.2, 0.6)
    if gone < 1:
        pen.circle(target, 60, fill=mix(GREEN_SOFT, at * (1 - gone)), outline=mix(GREEN, at * (1 - gone)), width=2)
    if gone > 0:
        for k in range(36):
            ang = k * math.tau / 36
            pen.line((target[0] + 60 * math.cos(ang), target[1] + 60 * math.sin(ang)),
                     (target[0] + 60 * math.cos(ang + 0.1), target[1] + 60 * math.sin(ang + 0.1)), mix(RED, gone), 2.4)
    pen.text((target[0], target[1] - 12), "Alaptörvény", MEDIUM, 18, mix(lerp(GREEN_INK, RED_INK, gone), at), "mm")
    pen.text((target[0], target[1] + 12), "38. cikk (6)", MEDIUM, 18, mix(lerp(GREEN_INK, RED_INK, gone), at), "mm")
    pen.text((target[0], target[1] + 88), "hatályon kívül, 2026. június 15.", MEDIUM, 19, mix(RED_INK, gone), "mm")
    caption(pen, t, "Elavult hivatkozás", "Alaptörvény 38. cikk (6)",
            "21 hatályos törvény egy törölt alaptörvényi bekezdésre hivatkozik.",
            "Ez a bekezdés tette kétharmadossá a rendelkezéseiket, és 2026. június 15. óta nincs hatályban.")
    example(pen, t, "Ha az Országgyűlés egyszerű többséggel módosítja a szegedi egyetem alapítványi törvényét, "
                    "vitatható lesz, hogy ehhez kellett-e kétharmad. A törvény szerint igen, de az alaptörvényi "
                    "bekezdés, amelyre ezt alapozza, már nincs hatályban.")
    return pen.done()


def axis(pen: Pen, x0: float, x1: float, y: float, lo: int, hi: int, ticks: list[int], a: float,
         fmt: str = "{}") -> Callable[[float], float]:
    def at(v: float) -> float:
        return x0 + (x1 - x0) * (v - lo) / (hi - lo)

    pen.line((x0, y), (x1, y), mix(INK, a), 2)
    for v in ticks:
        pen.line((at(v), y - 6), (at(v), y + 6), mix(INK, a), 2)
        pen.text((at(v), y + 16), fmt.format(v), BOOK, 18, mix(MUTED, a), "ma")
    return at


def scene_200(t: float) -> Image.Image:
    pen = Pen()
    p1, p3 = words_of("2013-5-00-00", "SZ3:124@BE1"), words_of("2013-5-00-00", "SZ3:124@BE3")
    g, r = "a kétszáz főt meghaladja", "elérte a kétszáz főt"
    i1, i3 = p1.index(g), p3.index(r)
    text_column(pen, t, [
        ("Ptk. 3:124. § (1)", [(p1[:i1], ""), (g, "green"), (p1[i1 + len(g):], "")]),
        ("Ptk. 3:124. § (3)", [(p3[:i3], ""), (r, "red"), (p3[i3 + len(r):], "")]),
    ], {"green": sweep(t, 0.8), "red": sweep(t, 1.4)})
    a = ramp(t, 1.6, 0.5)
    at = axis(pen, 1200, 1790, 560, 196, 204, list(range(196, 205)), a)
    pen.text((1806, 560), "fő", BOOK, 18, mix(MUTED, a), "lm")
    gg, rr = ramp(t, 2.1, 1.0), ramp(t, 2.5, 1.0)
    pen.text((1200, 382), "(1) meghaladja", MEDIUM, 20, mix(GREEN_INK, gg))
    pen.rect((at(200), 412, at(200) + (1790 - at(200)) * gg, 436), fill=mix(GREEN_SOFT, gg), radius=12)
    pen.circle((at(200), 424), 9, fill=mix(PAPER, gg), outline=mix(GREEN, gg), width=2.5)
    pen.text((1200, 452), "(3) elérte", MEDIUM, 20, mix(RED_INK, rr))
    pen.rect((at(200), 482, at(200) + (1790 - at(200)) * rr, 506), fill=mix(RED_SOFT, rr), radius=12)
    pen.circle((at(200), 494), 9, fill=mix(RED, rr), outline=mix(RED, rr), width=2.5)
    c = ramp(t, 3.6, 0.6)
    pen.dashed((at(200), 370), (at(200), 548), mix(INK, c), 2)
    pen.text((at(200), 640), "pontosan 200 fő", MEDIUM, 22, mix(INK, c), "ma")
    pen.text((at(200), 676), "(1): nincs munkavállalói részvétel", BOOK, 20, mix(GREEN_INK, c), "ma")
    pen.text((at(200), 706), "(3): meg kell választani a küldötteket", BOOK, 20, mix(RED_INK, c), "ma")
    caption(pen, t, "Ellentmondó számok", "Ptk. 3:124. § (1), (3)",
            "Pontosan 200 dolgozónál a Ptk. két bekezdése ellentmond egymásnak.",
            "Az (1) bekezdés csak 200 fő fölött ad helyet a munkavállalóknak a felügyelőbizottságban, "
            "a (3) már 200 főnél választatna.")
    example(pen, t, "Egy cég éves átlagban pontosan 200 embert foglalkoztat teljes munkaidőben. A (3) bekezdés "
                    "szerint meg kell választania a munkavállalói küldötteket, az (1) szerint viszont nincs helyük "
                    "a felügyelőbizottságban.")
    return pen.done()


def scene_insurer(t: float) -> Image.Image:
    pen = Pen()
    p = words_of("2013-5-00-00", "SZ6:444@BE4")
    g, r = "arra tizenöt napon belül nem válaszol", "a módosító javaslat kézhezvételétől számított tizenöt napon belül"
    ig, ir = p.index(g), p.index(r)
    text_column(pen, t, [("Ptk. 6:444. § (4)", [(p[:ig], ""), (g, "green"), (p[ig + len(g):ir], ""), (r, "red"),
                                               (p[ir + len(r):], "")])], {"green": sweep(t, 0.8), "red": sweep(t, 1.4)})
    a = ramp(t, 1.6, 0.5)
    at = axis(pen, 1200, 1790, 600, 0, 30, [0, 5, 10, 15, 20, 25, 30], a, "{}.")
    pen.text((1790, 640), "nap a javaslat kézhezvételétől", BOOK, 18, mix(MUTED, a), "ra")
    grow = ramp(t, 2.1, 1.6)
    day = 15 * grow
    pen.text((1200, 398), "a szerződő fél válaszideje", MEDIUM, 20, mix(GREEN_INK, a))
    pen.rect((at(0), 428, at(day), 456), fill=mix(GREEN_SOFT, a), outline=mix(GREEN, a), width=1.5, radius=6)
    pen.text((1200, 482), "a biztosító felmondási ideje", MEDIUM, 20, mix(RED_INK, a))
    pen.rect((at(0), 512, at(day), 540), fill=mix(RED_SOFT, a), outline=mix(RED, a), width=1.5, radius=6)
    c = ramp(t, 3.9, 0.6)
    pen.dashed((at(15), 380), (at(15), 590), mix(INK, c), 2)
    pen.text((at(15) + 14, 432), "itt derül ki, hogy nem válaszolt", BOOK, 19, mix(GREEN_INK, c))
    pen.text((at(15) + 14, 516), "itt jár le a felmondási idő", BOOK, 19, mix(RED_INK, c))
    caption(pen, t, "Soha nem alkalmazható", "Ptk. 6:444. § (4)",
            "A biztosító felmondási joga azon a napon jár le, amelyen megnyílik.",
            "Mindkét tizenöt napos határidő a módosító javaslat kézhezvételétől fut.")
    example(pen, t, "A szerződő fél válaszideje és a biztosító felmondási ideje ugyanazon a napon jár le. Mire "
                    "kiderül, hogy nem jött válasz, felmondani már késő, és a biztosító a saját feltételeitől "
                    "eltérő szerződéssel marad.")
    return pen.done()


def scene_sixty(t: float) -> Image.Image:
    pen = Pen()
    p = words_of("2016-130-00-00", "SZ585@BE3")
    first = p[: p.index("határozni.") + len("határozni.")]
    ig, ir = first.index("leghamarabb"), first.index("hatvan napon belül")
    text_column(pen, t, [("Pp. 585. § (3)", [(first[:ig], ""), ("leghamarabb", "green"), (first[ig + 11:ir], ""),
                                            ("hatvan napon belül", "red"), (first[ir + 18:], "")])],
                {"green": sweep(t, 0.8), "red": sweep(t, 1.3)}, size=28)
    a = ramp(t, 1.6, 0.5)
    at = axis(pen, 1200, 1790, 600, 0, 120, [0, 30, 60, 90, 120], a, "{}.")
    pen.text((1790, 640), "nap a keresetlevél benyújtásától", BOOK, 18, mix(MUTED, a), "ra")
    gg, rr = ramp(t, 2.1, 0.9), ramp(t, 2.6, 0.9)
    pen.text((at(60) + 4, 400), "leghamarabb: a 60. nap után", MEDIUM, 20, mix(GREEN_INK, gg))
    if gg > 0:
        pen.arrow((at(60), 440), (at(60) + (at(120) - at(60)) * gg, 440), mix(GREEN, gg), 4)
    pen.text((at(60) - 4, 480), "hatvan napon belül: a 60. napig", MEDIUM, 20, mix(RED_INK, rr), "ra")
    if rr > 0:
        pen.arrow((at(60), 520), (at(60) - (at(60) - at(0)) * rr, 520), mix(RED, rr), 4)
    c = ramp(t, 3.7, 0.6)
    pen.circle((at(60), 600), 13, fill=mix(PAPER, c), outline=mix(INK, c), width=2.5)
    pen.text((at(60), 690), "alsó határ vagy felső határ?", MEDIUM, 22, mix(INK, c), "ma")
    caption(pen, t, "Nyelvi hiba", "Pp. 585. § (3)", "Leghamarabb, de hatvan napon belül.",
            "A „leghamarabb” alsó határt szab, a „napon belül” felsőt, így a mondat két ellentétes szabályként "
            "is olvasható.")
    example(pen, t, "Ha a bíróság a 30. napon dönt az engedélyezésről, az egyik olvasat szerint túl korán döntött. "
                    "Ha a 90. napon, a másik szerint túl későn. A vesztes fél mindkét esetben eljárási "
                    "szabálysértésre hivatkozhat.")
    return pen.done()


def toggle(pen: Pen, x: float, y: float, on: float, color: Color, a: float) -> None:
    track = lerp(FAINT, lerp(PAPER, color, 0.35), on)
    pen.rect((x, y, x + 84, y + 40), fill=mix(track, a), radius=20)
    pen.circle((x + 20 + 44 * ease(on), y + 20), 15, fill=mix(lerp((255, 255, 255), color, on), a))


def scene_mandate(t: float) -> Image.Image:
    pen = Pen()
    mt = law("2012-1-00-00")
    pts = [mt[f"SZ255@BE0@PO{k}"] for k in "ABCDE"]
    b238 = words_of("2012-1-00-00", "SZ238@BE1")
    spans: Spans = [("255. § " + mt["SZ255@BE0"]["words"], "")]
    for u in pts:
        spans.append(("\n", ""))
        if u["jhid"].endswith("POA"):
            w = u["words"]
            i = w.index("feltétel bekövetkeztével")
            spans += [(u["label"] + " " + w[:i], ""), ("feltétel bekövetkeztével", "red"),
                      (w[i + len("feltétel bekövetkeztével"):], "")]
        else:
            spans.append((u["label"] + " " + u["words"], ""))
    i = b238.index("választható")
    text_column(pen, t, [("Mt. 255. §", spans),
                         ("Mt. 238. § (1)", [(b238[:i], ""), ("választható", "green"), (b238[i + 11:], "")])],
                {"red": sweep(t, 0.9), "green": sweep(t, 1.4)}, size=24)
    a = ramp(t, 1.6, 0.5)
    x = 1260
    pen.text((x, 330), "a 238. § (1) feltétele", MEDIUM, 21, mix(INK, a))
    on1 = ramp(t, 2.2, 0.4)
    toggle(pen, x, 366, on1, GREEN, a)
    pen.text((x + 104, 386), "fennáll: megválasztható", BOOK, 20, mix(lerp(MUTED, GREEN_INK, on1), a), "lm")
    pen.text((x, 470), "megbízatás", MEDIUM, 21, mix(INK, a))
    elected = ramp(t, 2.4, 0.3)
    ended = ramp(t, 3.2, 0.35)
    toggle(pen, x, 506, elected * (1 - ended), GREEN, a)
    state = "megszűnik: a 255. § a) pont" if ended > 0.5 else ("fennáll" if elected > 0.5 else "")
    pen.text((x + 104, 526), state, BOOK, 20, mix(RED_INK if ended > 0.5 else GREEN_INK, a), "lm")
    c = ramp(t, 3.7, 0.6)
    pen.text((x, 610), "ugyanazon a napon", MEDIUM, 22, mix(RED_INK, c))
    caption(pen, t, "A szándékolt ellentéte", "Mt. 255. § a)",
            "Szó szerint a tanácstag megbízatása már a megválasztásakor megszűnik.",
            "A választhatóság megszűnésével kellene véget érnie, nem azzal, hogy a feltétel teljesül.")
    example(pen, t, "Ha egy tagot másik telephelyre helyeznek át, már nem lenne választható. A megbízatását mégsem "
                    "szünteti meg semmi: az a) pont a feltétel bekövetkezéséről szól, nem a megszűnéséről.")
    return pen.done()


REPO = "github.com/tomzorz/lean-hu-law"


def outro(t: float) -> Image.Image:
    pen = Pen()
    a1, a2, a3, a4, a5 = (ramp(t, 0.1, 0.6), ramp(t, 0.6, 0.6), ramp(t, 1.1, 0.6), ramp(t, 1.8, 0.7),
                          ramp(t, 2.6, 0.7))
    stale = next(b[1] for b in BARS if b[0] == "Elavult hivatkozás")
    flag(pen, W / 2 - 21, 350, a1)
    pen.text((W / 2, 410), "lean-hu-law", SEMI, 66, mix(INK, a1), "ma")
    pen.text((W / 2, 510), f"{hu(5470)} törvény  ·  {hu(215653)} ellenőrzött hivatkozás  ·  {hu(stale)} elavult "
                           f"hivatkozás  ·  {hu(TOTAL - stale)} nyelvi és logikai hiba", BOOK, 26, mix(INK, a2), "ma")
    pen.text((W / 2, 564), "A Nemzeti Jogszabálytár egységes szerkezetű szövege alapján, 2026. december 8.", BOOK, 21,
             mix(MUTED, a3), "ma")
    pen.text((W / 2, 668), "A kód és a teljes hibalista", BOOK, 21, mix(MUTED, a4), "ma")
    pen.text((W / 2, 702), REPO, MEDIUM, 34, mix(RED_INK, a4), "ma")
    pen.text((W / 2, 800), "IANAL, nyilvánvalóan :) - tom", SERIF_IT, 24, mix(MUTED, a5), "ma")
    return pen.done()


# ------------------------------------------------------------------------------------------------------ timeline

# Scenes are written in beats; PACE stretches a beat into seconds, so one number slows a whole scene evenly.
#   beat 0-1.4 statute and headline · 0.8-2.3 highlights · 1.6-4.3 diagram · 4.8 the real-life example
INTRO, INTRO_PACE = 11.0, 1.4
SCENE, PACE = 15.0, 1.7
SCENES = [scene_kekva, scene_200, scene_insurer, scene_sixty, scene_mandate]
FADE = 0.6
FIRST = INTRO - FADE
OUTRO_AT = FIRST + len(SCENES) * SCENE
LENGTH = OUTRO_AT + 8.0


def zoomed(img: Image.Image, scale: float, cx: float, cy: float) -> Image.Image:
    """The frame scaled up around a point, as a camera pushing in."""
    w, h = img.size[0] / scale, img.size[1] / scale
    x0 = min(max(cx * S - w / 2, 0), img.size[0] - w)
    y0 = min(max(cy * S - h / 2, 0), img.size[1] - h)
    return img.resize(img.size, Image.Resampling.BICUBIC, box=(x0, y0, x0 + w, y0 + h))


def frame(t: float) -> Image.Image:
    out = Image.new("RGB", (W * S, H * S), PAPER)
    if t < INTRO:
        img = intro(t / INTRO_PACE)
        push = ramp(t, INTRO - 1.6, 1.6)
        if push > 0:
            target = next(i for i, b in enumerate(BARS) if b[0] == "Elavult hivatkozás")
            img = zoomed(img, 1 + 2.2 * push, bar_x(target) + BAR_W / 2, BASE_Y - 160)
        out = Image.blend(out, img, 1 - ramp(t, INTRO - FADE, FADE))
    for k, scene in enumerate(SCENES):
        start = FIRST + k * SCENE
        if start <= t < start + SCENE:
            lt = t - start
            a = min(clamp(lt / FADE), clamp((SCENE - lt) / FADE))
            out = Image.blend(out, scene(lt / PACE), a)
    if t >= OUTRO_AT:
        out = Image.blend(out, outro((t - OUTRO_AT) / INTRO_PACE), clamp((LENGTH - t) / 1.0))
    return out.resize((W, H), Image.Resampling.LANCZOS)


def render(n: int) -> None:
    frame(n / FPS).save(FRAMES / f"f{n:05d}.png", compress_level=1)


def main() -> None:
    if len(sys.argv) == 2:
        t = float(sys.argv[1])
        still = ROOT / "build" / f"film-still-{t:05.1f}.png"
        frame(t).save(still)
        print(still)
        return
    FRAMES.mkdir(parents=True, exist_ok=True)
    for old in FRAMES.glob("*.png"):
        old.unlink()
    count = round(LENGTH * FPS)
    with Pool() as pool:
        for done, _ in enumerate(pool.imap_unordered(render, range(count), chunksize=4), start=1):
            if done % 150 == 0:
                print(f"{done}/{count} frames", flush=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", str(FRAMES / "f%05d.png"),
                    "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(OUT)], check=True)
    print(f"{count} frames, {LENGTH:.1f} s -> {OUT}")


if __name__ == "__main__":
    main()
