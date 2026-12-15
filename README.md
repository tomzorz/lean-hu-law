# lean-hu-law

> This is/was a fun experiment, inspired by some twitter posts and a few people on /r/hungary. If anyone wants to take it over or try the formalizing part of this more seriously (and with lawyers involved) please do so - I'm personally done with this.

Hungarian law written as Lean 4 data, so that Lean's kernel checks what the text says about its own structure: that every cross-reference names a provision that exists and is in force, and, where one does not, that it does not. Modelled on [lexifina/lean-us-law](https://github.com/lexifina/lean-us-law) (CC0), without its Gödel part.

On top of the proved layer sit read layers, done by language models and checked by programs where a program can check them: a reading of twelve core Acts for faults of logic and wording (with, for the tax and petty-offence Acts, who gains if the text is applied as written), a triage of the reference faults nothing explains, a look at names of bodies that no longer exist, and a sort of brackets and quotation marks that do not pair.

`results/faults.jsonl`, the film and its fonts are stored with Git LFS: install it before cloning, or run `git lfs pull` after.

## Where it stands

Every Act (törvény) in the Nemzeti Jogszabálytár's sitemap is in: 5,470 of them, 2,339 of those repealed as a whole. Texts are the consolidated ones njt.hu served on 2026.12.08. The sitemap listed 5,653 Act ids; the other 183 pages came back with no text. Decrees are not in yet; see Future steps.

| | |
|---|---:|
| Top-level units (§, cikk, annexes, headings) | 907,510 |
| Subdivisions (bekezdés, pont, alpont) | 487,233 |
| Units no longer in force (repealed or lapsed) | 77,999 |
| References proved to name a provision in force | 215,653 |
| References to laws outside the corpus (decrees, EU law), not checked | 9,962 |
| Faults, each with a theorem | 103,794 |
| Of those, nothing screens | 1,464 |

- `results/highlights.md`: ten findings worth fixing first.
- `results/film-hu.mp4`: a 93-second motion graphic in Hungarian, five of the highlights quoted from the statute text in `build/laws`, each with an example of what it could cause in practice. `python film/make_film.py` renders it in about a minute (`python film/make_film.py 23.4` renders a single still). `PACE` and `SCENE` at the bottom of the script set the speed. It is set in Jost and Libron, both under the SIL OFL, with their licences in `film/fonts/`.
- `results/faults.md`: the unscreened faults in full, and the screened ones as counts per reason with examples.
- `results/faults.jsonl`: every fault with its theorem's name and the words around the link.
- `results/summary.json`: counts per law, and the most-cited laws still outside the corpus.
- `results/readings.md`: the logic and wording faults found by reading.
- `results/triage.md`: what the unscreened reference faults turned out to be.
- `results/outdated.md`: provisions in force that still name a body or title that no longer exists.
- `results/typography.md`: brackets and quotation marks that do not pair.

## The faults the kernel proves

| Kind | Count | Unscreened | Means |
|---|---:|---:|---|
| unit-missing | 43,567 | 126 | the law cited has no such unit |
| law-repealed | 23,395 | 263 | the provision exists in a law no longer in force |
| subdivision-missing | 19,337 | 164 | the unit cited exists, the subdivision does not |
| provision-repealed | 16,711 | 357 | the provision cited exists and is no longer in force |
| identifier-twice-in-annex | 543 | 457 | two parts of an annex carry one identifier |
| designation-twice | 168 | 55 | two units carry one identifier and print the same designation |
| publisher-identifier-collision | 73 | 42 | two units carry one identifier and print different designations |

Most are not slips of the legislature, and a fixed check in `gen_lean.py` (`screen`) says why for 102,330 of them:

| Screened as | Faults |
|---|---:|
| the citing law is itself repealed | 53,041 |
| the citing law amends others (its amending provisions lapse once in force, Jat. 12. § (3)) | 20,427 |
| the citing words speak of force (a transitional rule) | 9,266 |
| the citing law is a budget or a closing account | 8,846 |
| the citing unit is unstructured text the publisher did not mark up | 5,281 |
| the citing words amend or quote new text | 2,133 |
| the citing words speak of an amendment (megállapított, módosított, beiktatott) | 1,937 |
| njt.hu holds only the gazette text of the citing law (see How it works) | 895 |
| the publisher writes one path two ways, with and without the BE0 step | 153 |
| a closing clause (cardinal, EU conformity) names its own Act's provision, now out of force | 139 |
| the link does not start at a section | 78 |
| a range's first member is no longer in force | 73 |
| one of two units sharing an identifier has no words | 61 |

A screen is a heuristic, not a proof: it says a fault is probably no slip, and it can hide one.

## Triage of the unscreened reference faults

A language model read every unscreened fault that cites a missing unit, a missing subdivision or a repealed provision: 1,538 cases in four rounds, Acts since 2010 first, then the older ones. Each case came with the citing words and the cited law's neighbourhood: the cited unit, its siblings, or the units around where a missing one would stand. Each verdict is one of these:

- leftover: the citation in force names a provision since amended away, a slip of the legislature.
- mislink: the words cite something that exists, and the publisher's link points elsewhere.
- historical: the citation means old law on purpose.
- spent: the citing provision has done its work.
- unclear.

| Citing law | Leftover | Mislink | Unclear | Historical | Spent |
|---|---:|---:|---:|---:|---:|
| Act before 2010 | 93 | 110 | 19 | 36 | 76 |
| Act of 2010 or later | 112 | 66 | 14 | 12 | 109 |
| All | 205 | 176 | 33 | 48 | 185 |

Another 885 cases have since been explained by screens the triage prompted, most of them by the gazette-text screen and the GitJog status described under How it works, and 6 are no longer faults. Examples of leftovers: Abtv. 41. § (2) still tells the Constitutional Court to respect 37. cikk (4) and (5) of the Fundamental Law, both repealed. Several cardinality clauses still rest on Alaptörvény 38. cikk (6), which is repealed. Among the older Acts, the judicial employees' Act (1997. évi LXVIII.) 22. § (5) cites Tny. 18. § (2a) a), and (2a) no longer has points. The Act on health activities (2003. évi LXXXIV.) 12/E. § (3) and 12/G. § (2) cite points of Mt. 113. § (2), which was rewritten without them.

The leftovers were read more than once. A blind reader judged every leftover again from the case file alone, with no earlier verdict. It agreed on 205 and judged 11 otherwise, and those now stand as unclear. The first round's leftovers were also read by a reader told to refute them, but it could see the first reader's reasoning, so its 105 confirmations are anchored and weak. The blind readers were all given leftovers, so their agreement is not an independent estimate of how often the first reader is right. Every other verdict was read once and is a lead, not a finding.

The 263 unscreened law-repealed faults, which cite a provision of a whole law no longer in force, have not been triaged.

## Readings for logic and wording

A language model first read seven Acts in pieces of about 45,000 characters: the labour code (Mt.), the Fundamental Law, the general administrative procedure Act (Ákr.), the Act on legislation (Jat.), the criminal code (Btk.), the civil code (Ptk.) and the civil procedure code (Pp.). It noted what seemed wrong: a contradiction, a cross-reference that cannot mean what it says, a list joined with the wrong connective, a slip of spelling. `reading.py check` dropped every finding whose quotes were not in the named units word for word. A second reader then tried to refute each finding and weighed it as substance (it can change how the rule applies) or form.

The result: 191 confirmed, 34 refuted and 6 unclear. 15 of the confirmed findings are substance. A few examples:

- Mt. 72. § (2) joins two conditions with "vagy" inside a list that is otherwise cumulative.
- Ptk. 3:124 says "exceeds" 200 where its neighbours say "reaches".
- Pp. 585. § (3) asks for something "leghamarabb ... hatvan napon belül", which reads as a lower and an upper limit at once.
- Unclear: Alaptörvény 20. cikk (2) h) sets an eight-year limit that 16. cikk (5) and 22. cikk do not mention.

A third wave read five tax and petty-offence Acts the same way: the personal income tax Act (Szja., 1995. évi CXVII.), the tax procedure Act (Art., 2017. évi CL.), the VAT Act (Áfa., 2007. évi CXXVII.), the Act on duties (Itv., 1990. évi XCIII.) and the petty-offence Act (Szabs. tv., 2012. évi II.). Both readers also said who gains if a finding's text is applied as written: the individual, a business, the state, nobody (any official would read it as meant) or unclear. The second reader judged that on its own and was told to be strict about the individual. The result: 224 confirmed, 27 refuted and 9 unclear; 29 of the confirmed are substance. Seven substance findings read as written favour the individual, and `results/readings.md` lists them first:

- Szja. 17. § (5) joins the two conditions against double relief on rent with "vagy", so a landlord whose own rent elsewhere is reimbursed by the employer meets one of them.
- Szja. 58. § (10a) says "nem egyéni vállalkozóként vagy nem mezőgazdasági őstermelőként", which anyone not acting in both capacities at once satisfies.
- Áfa. 257. § (2) is worded as an unconditional exemption from filing a return, while (1) grants it only for a period with no tax to pay.
- Art. 60. § (3) gives the tax authority sixty more days when fewer than sixty are left, but only inside a sentence that requires the deadline to have passed already.
- Szabs. tv. 79. § (4) counts a deadline from a request that only (3) involves, but cites (2).
- Szabs. tv. 133/D. § (1) starts a preclusive deadline from a notice of inadmissibility that no provision creates.
- Unclear: Art. 2. melléklet I/A 2.2 sets no deadline for reporting the end of a vehicle tax exemption.

Whether any of these would hold before an authority or a court is a lawyer's question. None has been tried.

## Names of bodies that no longer exist

`tools/outdated.py` takes 11 bodies and titles that a provision in force records as replaced (Legfelsőbb Bíróság by the Kúria, the PSZÁF by the Magyar Nemzeti Bank, Magyar Köztársaság by Magyarország, and others) and finds the provisions in force that still name them: 7,633. Screens set 7,615 aside, among them transitional rules, the succession provisions themselves and repealed citing laws. A language model read the other 18 once each and judged 3 stale and 15 historical:

- Mpt. (1997. évi LXXXII.) 13. § (1) still defines "Felügyelet" as the PSZÁF, so every later "Felügyelet" in the Act hangs off a body that no longer exists. 7. § (3) gives the PSZÁF a task too.
- Ptk. 6:559. § (2) says "Magyar Köztársaság által ratifikált", though the Ptk. was passed in 2013, after the state was renamed.

## Brackets and quotation marks

`tools/typography.py` looks for a bracket or a „ ” with no partner in the words of every Act in force, leaving out amending Acts and those njt.hu holds only as gazette text. It found 220. A language model read each hit once, in its unit: 39 are slips in the printed text, 177 are the detector misreading a point designation or a quotation that closes elsewhere, and 4 are unclear. A few slips change how a provision reads. In the road traffic Act (1988. évi I.) 9/B. § (5) c), a doubled ")" leaves open whether "biztosíték" belongs to the "pl." aside. In Nkt. 89/A. § (3), the definition of "ellenőrző szerv" never closes its bracket, so where the defined term ends has to be guessed. Most are cosmetic: Btk. 282. § (3) a) closes "(263. § (1) bekezdés" with "]", the Ptk. 6:147. § heading ends in a stray "]", and Szabs. tv. 99/A. § has a „ typed where a comma belongs.

A second one-off check compared the level word of each of 116,814 internal links ("pont", "bekezdés", "§") with the level of the unit it points at. It found no mismatch, so it was not kept as a tool.

## How it works

The Nemzeti Jogszabálytár (njt.hu) serves each law as an HTML page. It marks every structural unit with an identifier (`SZ4:69@BE3` is 4:69. § (3) bekezdés) and every reference with a link carrying the cited law and the cited provision's identifier. The tools take both as given, so nothing here parses Hungarian citations.

1. `tools/njt_fetch.py` fetches a law whole. A long law's page holds only its first part; the rest comes from the same block endpoint the site's own script calls. It keeps to njt.hu's robots.txt. The id lists in `data/ids/` come from njt.hu's `sitemap.xml` of 2026.12.08, split three ways for three workers.
2. `tools/njt_parse.py` reads units, links and repeal notices from each page into `build/laws/<law>.json`. A law counts as repealed when a note on its title repeals the whole law ("A törvényt a ... hatályon kívül helyezte", "A törvény ... hatályát vesztette") on a day no later than the page was fetched, unless the note says it is still in force ("ma is hatályos"). A repeal tied to an event (another law entering into force) counts once a later notice in the note dates it.
3. `tools/gen_lean.py` writes:
   - `HuLaw/Laws/L<id>.lean`: each unit as a `Sec`, the law as a `Law`.
   - `HuLaw/Refs/L<id>.lean`: the sound references in lists of 400 with one theorem per list, and one theorem per failing reference.
   - `HuLaw.lean`.
   - `results/`.

   It rewrites a Lean file only when its text changed, so a rerun rebuilds only what moved.

   A law's status has a second source: the index of [GitJog](https://github.com/godavid/magyar-jog) (CC0), which records for each Act whether njt.hu holds a time state for it now (`aktiv`), only past ones (`lezart`) or none. A law counts as out of force when its page or GitJog says so. GitJog's Markdown drops link targets and unit identifiers, so it cannot replace the pages. The index is pinned at commit `dceffc0a5d47d0f463a925ab177cad848d0e069c` (2026.12.08) in `data/gitjog/enumeralas.json`; to refresh it, `curl -o data/gitjog/enumeralas.json https://raw.githubusercontent.com/godavid/magyar-jog/<commit>/index/enumeralas.json` and write the new commit here.

   njt.hu holds some laws only as their gazette text, with no amendment or repeal notes, so the page cannot show whether the law is still in force. When such a law is from before 2011 and GitJog does not list it as `aktiv`, its faults are screened: of 343 such cases the readers judged, 5 were leftovers, all in Acts repealed long ago.
4. `lake build` checks every theorem with `decide +kernel`. No `sorry`, no axioms.
5. The read layers. `tools/reading.py` cuts a law into pieces for readers, checks their quotes, and writes `results/readings.md`. `tools/triage.py` builds triage cases with their context and writes `results/triage.md`. `tools/outdated.py` finds the old names and writes `results/outdated.md`. `tools/typography.py` finds the unpaired marks and writes `results/typography.md`. The briefs the readers follow are in `data/reading/`, `data/triage/`, `data/outdated/` and `data/typography/`, beside their verdicts.

`HuLaw/Kernel/Basic.lean` is hand-written, adapted from the US project's kernel. Everything under `HuLaw/Laws/` and `HuLaw/Refs/` is generated.

## Run it

Lean comes from elan (`%USERPROFILE%\.elan`), which reads `lean-toolchain`. The tools need Python 3.11 and nothing outside the standard library.

```
python tools/njt_fetch.py src/njt @data/ids/acts-0.txt
python tools/njt_fetch.py src/njt @data/ids/acts-1.txt
python tools/njt_fetch.py src/njt @data/ids/acts-2.txt
python tools/njt_parse.py src/njt build/laws
python tools/gen_lean.py build .
lake build
python -m unittest discover -s tests

python tools/reading.py pieces build/laws data/reading/pieces 2012-1-00-00
python tools/reading.py check <pieces dir> <findings dir> <checked.jsonl>
python tools/reading.py report build/laws results/readings.md data/reading/w1-checked.jsonl data/reading/second data/reading/w2-checked.jsonl data/reading/w2/second data/reading/w3-checked.jsonl data/reading/w3/second

python tools/triage.py cases results/faults.jsonl build/laws data/triage/cases.jsonl 2010- 330
python tools/triage.py cases results/faults.jsonl build/laws data/triage/cases-2.jsonl 2010- 1000 1 data/triage/cases.jsonl
python tools/triage.py cases results/faults.jsonl build/laws data/triage/cases-3.jsonl -2009 5000 1 data/triage/cases.jsonl,data/triage/cases-2.jsonl
python tools/triage.py cases results/faults.jsonl build/laws data/triage/cases-4.jsonl - 10000 1 data/triage/cases.jsonl,data/triage/cases-2.jsonl,data/triage/cases-3.jsonl
python tools/triage.py report data/triage/cases.jsonl,data/triage/cases-2.jsonl,data/triage/cases-3.jsonl,data/triage/cases-4.jsonl data/triage/first,data/triage/redo,data/triage/first-2,data/triage/first-3,data/triage/first-4 results/faults.jsonl results/triage.md data/triage/second data/triage/blind

python tools/outdated.py scan build .
python tools/outdated.py report .

python tools/typography.py build .
python tools/typography.py report . data/typography/first
```

The fetches run in parallel, one per list; three workers at njt_fetch's half-second pause already draw an occasional 429 from njt.hu, which the fetcher waits out. A fetch skips pages it already has, so a stopped one resumes where it left off. The reading and triage steps between `pieces`/`cases`/`scan` and `check`/`report` are subagents following the briefs; no script runs them. `src/` and `build/` are fetched and derived; neither is source. Generating takes a few minutes. The full `lake build` is 10,337 jobs. On 2026.12.09 a rebuild after the repeal fix took 57 minutes, most of it spent on the few largest reference modules, the slowest at 53 minutes on its own.

## Limits

- A theorem proves a statement about the publisher's markup: the linked target exists, or does not, in the published structure. A citation the publisher did not link is invisible here, and a citation it linked to the wrong place passes if that place exists. How many citations go unlinked is not measured.
- A unit counts as no longer in force when the publisher prints its designation with no words and no subdivisions. That covers a repeal noted on the unit, a repeal noted once on the chapter around it, and an amending provision that lapsed under Jat. 12. § (2). An earlier rule asked for a "hatályon kívül helyez" footnote on the unit itself, missed the last two, and proved about 9,000 citations of dead text sound. A repealed § that keeps its title is missed.
- A law's status rests on the repeal note on its title and on GitJog's index. GitJog lists some laws as `aktiv` that lapsed on a stated day under Jat. 12/B. §, which is why either source can mark a law dead and neither can revive one. A law with no note, no GitJog record and only its gazette text on njt.hu is read as in force; the gazette-text screen covers the faults in those before 2011.
- Only the text in force on the day of the fetch is modelled, and only Acts: decrees and EU law are outside.
- The readings, the triage, the stale names and the typography sort are a language model's judgement, not proofs. The text read is njt.hu's, so a slip of spelling or a stray bracket may be the publisher's and not the Magyar Közlöny's. Nothing here has been checked against the Magyar Közlöny.

## Future steps

- **Decrees.** The tools handle government and ministerial decrees (njt type 20) and law-decrees (type 10): a decree in force is modelled whole, one out of force only as a law others cite (its structure, with no references of its own), and the triage table has a row for decrees. The fetch was stopped on 2026.12.09 with 8,097 of the sitemap's 38,103 decree pages in `src/njt-decrees/`, every one whole. To finish, run the three fetches below in parallel (they skip what is there), then parse into the same `build/laws` and continue from `gen_lean.py` as above. About 30,000 pages are left. Then triage the new faults (the `cases` step skips every fault in the earlier files and numbers on from case 1538), blind-read the leftovers, and rerun the stale-names scan and the typography check.

  ```
  python tools/njt_fetch.py src/njt-decrees @data/ids/decrees-0.txt
  python tools/njt_fetch.py src/njt-decrees @data/ids/decrees-1.txt
  python tools/njt_fetch.py src/njt-decrees @data/ids/decrees-2.txt
  python tools/njt_parse.py src/njt-decrees build/laws
  python tools/gen_lean.py build .
  lake build
  python tools/triage.py cases results/faults.jsonl build/laws data/triage/cases-5.jsonl - 10000 1 data/triage/cases.jsonl,data/triage/cases-2.jsonl,data/triage/cases-3.jsonl,data/triage/cases-4.jsonl
  ```

  Only decrees in force are modelled, so most of the time goes on pages that only say a decree is gone. A listing of the decrees in force from njt.hu would cut that; none has been found yet (`/search_cif/` answers 404).
- **The law-repealed faults.** 263 unscreened faults cite a provision of a repealed law and have no triage verdict.
- **The Magyar Közlöny.** Nothing has been checked against the official gazette, so no finding here tells a slip of the legislature from one of the publisher.

## Licence

CC0 1.0 (`LICENSE`), like lean-us-law and GitJog. The fonts in `film/fonts/` keep their own SIL OFL licences.

IANAL, nyilvánvalóan :) - tom
