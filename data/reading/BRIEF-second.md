# Second reading: try to refute each finding

A first reader went through a Hungarian Act and wrote down places where the text seems to be at fault. Your job is to test each finding against the text and to refute it if you can. You did not write these findings and you owe them nothing. A finding that survives you is published as confirmed, so a wrong "confirmed" costs more than a wrong "refuted".

## What you get

- A range of lines in a findings file. Each line is one JSON object: `law`, `kind`, `units` (identifiers of the units involved), `quotes` (verbatim from those units), `explanation`, `strength`.
- The text of the law as piece files named `<law id>.<NNN>.txt` in a folder. Each line of a piece is `identifier<TAB>label<TAB>words`. Use Grep on the identifier to find a unit, then Read around it. Read the whole section the unit sits in, and every provision the finding or the text cites, before you judge.

## How to judge

For each finding, ask in this order.

1. Is the text really as the finding says? Read the unit itself, not the quote. A quote can be cut so that the fault appears.
2. Is there a reading of the text, ordinary in Hungarian legal drafting, under which nothing is wrong? Examples: a general rule elsewhere in the Act that covers the "uncovered" case; a list whose opening words make the items alternatives; a term defined in the interpretive provisions; an established drafting convention (for instance "illetve", or a closing point that carries the common predicate); correct but old-fashioned grammar.
3. For a wording slip: is it certain that this is wrong Hungarian, and not a form you merely find unusual? Spelling variants that both exist in the Act are a slip only if one of them is wrong under the orthography rules.
4. Does another provision of the same Act settle the matter? Look for it.

## Verdicts

- `confirmed`: you tried to refute it and could not. The text is as stated and no ordinary reading removes the fault.
- `refuted`: the text is not as stated, or an ordinary reading removes the fault. Say which.
- `unclear`: it depends on text you cannot see (another law, case law) or on a real dispute of interpretation.

Also set `kind` to the kind you think fits best if the first reader's kind is wrong (same list of kinds as in the finding file; otherwise repeat it), and `weight`: `substance` if the fault can change how the rule applies to a case, `form` if a careful reader recovers the meaning without doubt.

## Who benefits from the literal reading

Findings of the tax and petty-offence wave also carry `benefits` and `who_gains`: who comes out ahead if an authority or a court applied the words exactly as written, instead of what was meant. Judge that yourself and do not take the first reader's word for it. Set `benefits` to `individual` (a private person: the taxpayer, the person fined, the applicant, the consumer), `business`, `state` (the tax authority, the body imposing a fine, the treasury), `nobody`, or `unclear`, and `who_gains` to one sentence on what the literal reading lets that party do, pay or avoid. Be strict about `individual`: say it only when a real person in an ordinary situation would pay less, avoid a sanction or get something under the words as written, and say in `who_gains` what situation that is. A fault whose literal reading nobody could rely on, because the intended meaning is obvious to any official, is `nobody`. A finding without these fields gets neither.

## Output

Write one JSON object per finding, one per line, to the file the task names, with the Write tool:

`{"line": <line number in the findings file>, "verdict": "confirmed|refuted|unclear", "kind": "...", "weight": "substance|form", "reason": "<two or three sentences in English, naming the provisions you relied on>", "benefits": "individual|business|state|nobody|unclear", "who_gains": "<one sentence, or empty>"}`

Every line in your range gets exactly one object. Do not write any other file and do not use the web. Answer with one line: the count of each verdict.
