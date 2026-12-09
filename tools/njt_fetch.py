"""Fetch laws from the Nemzeti Jogszabálytár, whole, into `<out dir>/<law id>.html`.

A long law's page carries only its first part; the rest sits behind placeholders (`class="pH"`) that the site's own
script fills from `/ajax/njtGetBlock.json`, one request per group of blocks. This does the same and writes one page
with the placeholders replaced by their text, which is what `njt_parse.py` reads. A law already fetched is skipped.

Usage: njt_fetch.py <out dir> <law id | @file of ids>...   (a law id is the last part of its address: 2013-5-00-00)
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HOST = "https://njt.jog.gov.hu"
AGENT = "lean-hu-law-fetch/0.1"
BORDER = re.compile(r'<div[^>]*class="pH borderStart"[^>]*>')
SHOW_ORDER = re.compile(r'data-(show-order|last-show-order)="(\d+)"')
BLOCKS_PER_REQUEST = 10
PAUSE_SECONDS = 0.5


def request(path: str, body: dict[str, object] | None = None) -> str:
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"User-Agent": AGENT}
    if data is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    try:
        with urllib.request.urlopen(urllib.request.Request(HOST + path, data=data, headers=headers), timeout=120) as r:
            return r.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"{HOST}{path} answered {error.code} to {body!r}") from error


def fetch(law_id: str) -> str:
    page = request(f"/jogszabaly/{law_id}")
    borders = BORDER.findall(page)
    if not borders:
        return page

    blocks: list[dict[str, int]] = []
    for border in borders:
        orders = dict(SHOW_ORDER.findall(border))
        if "show-order" not in orders:
            raise RuntimeError(f"{law_id}: a block placeholder without data-show-order: {border}")
        block = {"start": int(orders["show-order"])}
        if "last-show-order" in orders:
            block["last"] = int(orders["last-show-order"])
        blocks.append(block)

    loaded: list[str] = []
    for at in range(0, len(blocks), BLOCKS_PER_REQUEST):
        time.sleep(PAUSE_SECONDS)
        loaded.append(request("/ajax/njtGetBlock.json", {"documentId": law_id, "data": blocks[at : at + BLOCKS_PER_REQUEST]}))

    first_placeholder = page.rfind("<div", 0, page.index('class="pH'))
    after = page.find('<div class="footnote"', first_placeholder)
    if after < 0:
        # No footnotes: the placeholders run to the end of the law's own element, and nothing after it is law.
        after = len(page)
    whole = page[:first_placeholder] + "\n".join(loaded) + page[after:]
    if 'class="pH' in whole:
        raise RuntimeError(f"{law_id}: placeholders left after loading {len(blocks)} blocks")
    return whole


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    out_dir = Path(sys.argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    failed: list[str] = []
    for law_id in law_ids(sys.argv[2:]):
        out = out_dir / f"{law_id}.html"
        if out.exists():
            continue
        whole = fetch_patiently(law_id)
        if whole is None:
            failed.append(law_id)
            continue
        out.write_text(whole, encoding="utf-8", newline="\n")
        units = whole.count('class="jhId"')
        print(f"{law_id}: {len(whole):,} characters, {units:,} units", flush=True)
        time.sleep(PAUSE_SECONDS)
    if failed:
        sys.exit(f"{len(failed)} laws not fetched: {' '.join(failed)}")


def law_ids(arguments: list[str]) -> list[str]:
    """The ids named, where `@file` stands for the ids in a file, one a line."""
    ids: list[str] = []
    for argument in arguments:
        ids += Path(argument[1:]).read_text(encoding="utf-8").split() if argument.startswith("@") else [argument]
    return ids


def fetch_patiently(law_id: str) -> str | None:
    """The law, or None after three failed tries; each failure is printed with its cause."""
    for attempt in range(1, 4):
        try:
            return fetch(law_id)
        except (RuntimeError, OSError, ValueError) as error:
            print(f"{law_id}: try {attempt} failed: {error}", file=sys.stderr, flush=True)
            time.sleep(10 * attempt)
    return None


if __name__ == "__main__":
    main()
