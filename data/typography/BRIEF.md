# Brief: brackets and quotation marks that do not pair

You read hits of a mechanical check over Hungarian Acts in force, as njt.hu prints them. Each hit is one line of `results/typography.jsonl`: the law (`title`), the unit (`at_printed`), the mark the check found unpaired (`mark`), the text just before and after it (`before`, `after`), and everything the check read (`words`): the unit's own words for a bracket, the whole top-level unit for a quotation mark.

The check pairs `(` with `)`, `[` with `]`, and `„` with `”`. It treats a point's designation in running text ("b) pontja", "a), c) és e) pont") as closing nothing, and it gets that wrong sometimes.

For each hit, read `words` and decide:

- `slip`: the printed text really has a mark with no partner, or one closed by the wrong kind, and a careful editor would fix it. Say in a few words what is wrong and where: "opens "(263. § (1) bekezdés" and closes it with "]"", "a stray ")" after "a) pontja"", "the definition opens „ and never closes it".
- `noise`: the marks do pair once read properly, and the check misread something: a point designation, a numbered list item "1)", an emoticon-free enumerator, a range "a)–c)", a quotation that closes in the next unit, a bracket that belongs to a formula. Say what the check misread.
- `unclear`: you cannot tell from the words given.

Judge the words, not the law's merits. A slip here is typography; it changes no rule unless the bracket's reach is ambiguous, and if it is, say so in the reason.

Write one JSON object per line to the output file you are given, every case you were given, nothing else in the file:

```
{"case": 17, "verdict": "slip", "reason": "..."}
```

Reasons are English, one or two sentences, and quote the Hungarian words they rely on.
