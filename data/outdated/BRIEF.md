# Reading names of bodies that no longer exist

A program found provisions of Hungarian law in force that still name a body or title which another provision in force records as gone: the Legfelsőbb Bíróság after the Kúria took its place, the PSZÁF after the Magyar Nemzeti Bank took over its supervision, and so on. Screens already set aside transitional rules, succession rules, titles of cited laws, treaties and amending laws. Your job is to say, for each remaining provision, whether the name is a slip. You read Hungarian fluently.

## What you get

A range of lines in a cases file. Each line is one JSON object:

- `law_title`, `at_printed`: the law and the place whose words hold the name. `words`: those words, up to 300 characters on each side of the name.
- `old`: the name found. `new`: the body that took its place. `year`: the first calendar year wholly after the change. `source`: the provision that records the change.
- `kind`: `named-after-change` when the law was made in or after that year, `not-updated` when it is older.

## Verdicts

Choose one.

- `stale`: the provision still has work to do and names the old body as if it existed, so it should have been updated. This is a slip of the legislature.
- `historical`: the provision names the old body on purpose: past events, decisions or periods, documents it issued, time served there, rules for cases begun before the change.
- `spent`: the provision itself has no effect any more (a one-off, a passed date, a completed transfer), so nothing turns on the name.
- `unclear`: the case cannot be decided from what you have.

When you choose `stale`, think about whether the provision still has work to do today. If it does not, the verdict is `spent`, not `stale`. A name in a list beside the new body ("a Médiatanács, illetve az Országos Rádió és Televízió Testület") usually covers past and present decisions, which makes it `historical`.

## Output

Write one JSON object per case, one per line, to the file the task names, with the Write tool:

`{"case": <case number>, "verdict": "stale|historical|spent|unclear", "reason": "<one or two sentences in English>"}`

Every case in your range gets exactly one object. Use only the cases file; do not open other files and do not use the web. Answer with one line: the count of each verdict.
