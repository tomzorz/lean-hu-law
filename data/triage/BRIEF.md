# Triage of reference faults

A program checked every cross-reference that the publisher of Hungarian law (njt.hu) marked up as a link, and proved in Lean that some of them point at a unit that is missing or repealed in the text in force. Your job is to say, for each such fault, why the reference fails. You read Hungarian fluently.

## What you get

A range of lines in a cases file. Each line is one JSON object:

- `kind`: `unit-missing` (the cited law has no such section or article), `subdivision-missing` (the section exists, the paragraph or point does not), `provision-repealed` (the cited provision exists and is repealed).
- `citing_law`, `at`: the law and the place whose words hold the reference. `citing_words`: those words. `linked_words`: the words the publisher made into the link.
- `cited`: the publisher's identifier of the cited place. `SZ84@BE2@POA` is 84. § (2) a); `CA9` is 9. cikk; `ME1@MP6` is point 6 of Annex 1. `cited_law_title`: the law cited.
- `cited_unit`, `top_unit`, `top_subdivisions`: what the cited law holds at that place (empty words and `repealed: true` mean a repealed stub). `units_around`: when the section itself is missing, the sections around where it would stand.

## Verdicts

Choose one.

- `leftover`: the legislature amended or repealed the cited provision and did not update this citation, which is still in force and still means something. This is a slip of the legislature.
- `mislink`: the words cite something that exists, but the publisher's link points elsewhere (another law, another section, a wrong path). Name the place the words mean.
- `historical`: the citation deliberately names a provision as it stood earlier (a transitional rule, a rule about past cases, a citation of the text in force at a given date), so its failure in today's text is expected.
- `spent`: the citing provision itself has no effect any more (it was a one-off, its date passed, it amends something), so nothing turns on the citation.
- `unclear`: the case cannot be decided from what you have.

When you choose `leftover`, think about whether the citing provision still has work to do today. If it does not, the verdict is `spent`, not `leftover`.

## Output

Write one JSON object per case, one per line, to the file the task names, with the Write tool:

`{"case": <case number>, "verdict": "leftover|mislink|historical|spent|unclear", "means": "<for mislink: the place the words mean; else empty>", "reason": "<one or two sentences in English>"}`

Every case in your range gets exactly one object. Use only the cases file; do not open other files and do not use the web. Answer with one line: the count of each verdict.
