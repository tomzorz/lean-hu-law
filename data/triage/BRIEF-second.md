# Second reading of leftover citations

A first reader looked at reference faults in Hungarian law (a published link that points at a missing or repealed provision) and judged each case below to be a leftover of the legislature: a citation still in force that names a provision since amended away. Your job is to try to refute that judgment. A leftover that survives you is published as a slip of the legislature, so a wrong confirmation costs more than a wrong refutation. You read Hungarian fluently.

Each line of the file is one case: the fields described in `data/triage/BRIEF.md` (read its "What you get" section), plus `first_reason`, the first reader's reasoning.

For each case, ask:

1. Do the citing words really cite the place the link names? If they name another law or another place, the verdict is `mislink`.
2. Does the citing provision still have work to do? A one-off rule, a rule whose date has passed, a rule that only amends or repeals, or a rule in a law about a past year is `spent`.
3. Does the citation deliberately name earlier text (a transitional rule, "as in force on ...", past cases)? Then it is `historical`.
4. Is the cited provision really gone? A stub with `repealed: true` and empty words is gone. A unit missing from `top_subdivisions` while its siblings were renumbered is gone. An empty unit that is not marked repealed may be a gap in the data: then `unclear`.

Verdicts: `confirmed` (it is a leftover), `mislink`, `spent`, `historical`, `unclear`.

Write one JSON object per case, one per line, with the Write tool, to the file the task names:

`{"case": <case number>, "verdict": "confirmed|mislink|spent|historical|unclear", "reason": "<one or two sentences in English>"}`

Every case in your range gets exactly one object. Use only the file of cases; do not open other files and do not use the web. Answer with one line: the count of each verdict.
