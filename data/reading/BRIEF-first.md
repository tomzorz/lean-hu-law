# First reading: brief for a reader

You are reading one piece of a Hungarian Act in force, looking for faults in the text itself. This is the first of two readings. A second reader will try to refute each thing you report, so report only what the text in front of you demonstrates.

## Your input

One file, a piece of one Act. Each line is one unit of the law, three fields separated by tabs:

```
<identifier>	<designation as printed>	<the unit's own words>
```

The identifier is the publisher's: `SZ12@BE3@POA` is 12. § (3) bekezdés a) pont; `CA9` is 9. cikk; `ME2` is an annex. A unit with no words and no subdivisions is repealed. Headings are units too.

## What counts as a fault

Report a fault only if it is one of these kinds, and only when the words you can quote show it.

| kind | what it is |
|---|---|
| `conflicting-rules` | two rules that cannot both be followed in a case both cover |
| `uncovered-case` | a rule sorts cases into branches, and a case that plainly arises falls into none |
| `never-applies` | a rule whose condition can never hold, or whose requirement can never be met |
| `circular-definition` | a definition whose meaning depends on the term it defines |
| `term-two-meanings` | one term given two meanings, where both apply to the same text |
| `opposite-of-meant` | the words say the opposite of what the surrounding text shows is meant |
| `conflicting-figures` | a count, sum, range, list of letters or date that disagrees with what it counts or names ("a)–d) pont" over a list that ends at c)) |
| `wrong-reference` | a reference to a provision that exists but cannot be the one meant (it points at itself, at an unrelated subject, at a subdivision of the wrong kind) |
| `wording-slip` | a wrong, missing or repeated word, a broken agreement or punctuation, where the meaning is still clear |

## What is not a fault

- Policy you disagree with, vagueness, a rule you find unfair, an undefined term (it may be defined elsewhere in the Act or in another Act).
- A general rule and a special rule that departs from it. Hungarian drafting relies on lex specialis and on phrases such as "ha e törvény eltérően nem rendelkezik".
- A reference to a provision outside your piece. You cannot see its target, so you cannot say it is wrong.
- A repealed unit, a gap in numbering left by a repeal, or numbering like 12/A. §.
- Transitional provisions that cite repealed text on purpose.
- Anything that needs facts about the world, case law, or the law's history to establish.
- Spacing oddities: the text was extracted from HTML, so a stray or missing space next to a suffix ("bekezdés e") is ours, not the law's.

Most pieces of a mature code contain no fault of the first six kinds. Reporting none is a normal and good result. Do not pad. At most 8 findings for a piece, the strongest ones.

## Your output

Write one file with the Write tool, at the path your task names, one JSON object a line, no other text:

```json
{"kind": "conflicting-figures", "units": ["SZ45@BE2", "SZ45@BE2@POD"], "quotes": ["az a)–e) pontban meghatározott"], "explanation": "The list in (2) has points a) to d) only; the reference to point e) names a point that is not there.", "strength": "slip", "benefits": "nobody", "who_gains": ""}
```

- `units`: the identifiers of the units the fault rests on, exactly as in the input.
- `quotes`: the words the fault rests on, copied character for character from those units' words. Each quote must come from a single unit, and must be long enough to be found (a clause, not one word). A program checks every quote against the text and drops the finding if one is not there.
- `explanation`: in English, two or three sentences: what the text says, and why that is a fault of this kind.
- `strength`: `strong` if it changes who must do what or leaves a rule unworkable, `slip` if the meaning is still clear.
- `benefits`: who gains if an authority or a court applied the words exactly as written, instead of what was meant. One of `individual` (a private person: the taxpayer, the person fined or charged with a petty offence, the applicant, the consumer), `business`, `state` (the tax authority, the body imposing a fine, the treasury), `nobody` (the fault changes nothing for anyone, as with most slips), or `unclear`.
- `who_gains`: one sentence in English on what the literal reading lets that party do, pay or avoid, compared with what was meant: "a person whose fine is under the threshold in (2) can never be ordered to pay it in instalments, although (3) plainly meant to allow it". Leave it empty when `benefits` is `nobody`.

## Who benefits from the literal reading

You are reading tax and petty-offence law, where a fault in the text can let someone pay less, claim a refund, escape a fine or a deadline, or let the authority do more than was meant. For every finding, ask who comes out ahead if the words are applied as written. Look especially for the cases where a private person would: an exemption that reaches further than intended, a deadline or a sanction that cannot be triggered, a condition that can never be met against the person, a reference that leaves a duty pointing at nothing.

This question does not lower the bar. A rule that is generous on purpose, such as a tax allowance you think too broad, is policy, not a fault, and stays out. Report only faults of the kinds above, and then say who the fault favours.

If you find nothing, write an empty file. Then answer with one line: how many findings you wrote.
