"""Tests of the parser and of the judgment on references, on markup cut down from real pages of njt.hu.

Run: python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from gen_lean import Fault, Law, Sec, Spot, judge, screen, twice_kind  # noqa: E402
from model import Link, ParsedLaw, Unit  # noqa: E402
from njt_parse import parse, repeals_law  # noqa: E402
from reading import check  # noqa: E402
from typography import unpaired  # noqa: E402

PAGE = """
<div data-ng-init="openDocument('jogszabaly','2099-1-00-00','2099. évi I. törvény','2099. évi I. törvény a próbáról', '1')"></div>
<span class="jhId" id="NR"></span><h1 class="mainTitle">2099. évi I. törvény</h1><div class="hataly">2026.12.05.</div>
<span class="jhId" id="SZ1"></span><div id="a" class="szakasz"><p class="szakaszCim mt"><span class="szakasz-jel">1. §<sup class="fnSup" data-note-id="fnr_1">1</sup> </span> [<i>Cím</i>]</p></div><!--n-->
<span class="jhId" id="SZ1@BE1"></span><div id="b" class="bekezdesNyito"><p><span class="jel"> (1)</span> Az első, lásd a <a class="link" data-jhid="SZ2@BE1@POA" data-type="belso">2. § (1) bekezdés a) pont</a>ját.</p></div>
<span class="jhId" id="SZ1@BE2"></span><div id="c" class="bekezdesNyito"><p><span class="jel"> (2)</span><sup class="fnSup" data-note-id="fnr_2">2</sup></p></div>
<span class="jhId" id="SZ2"></span><div id="d" class="szakasz"></div><!--n-->
<span class="jhId" id="SZ2@BE1"></span><div id="e" class="bekezdesNyito"><p class=" mt"><span class="jel"><span class="szakasz-jel">2. §</span> (1)</span> A hatóság</p></div>
<span class="jhId" id="SZ2@BE1@POA"></span><div id="f" class="betusPontNyito"><p><span class="jel"> a)</span> eljár a <a class="link" href="jogszabaly/2013-5-00-00" data-jhid="SZ6:1" data-type="kulso">Ptk. 6:1. §</a> és <a class="link" href="jogszabaly/2099-1-00-00" data-type="kulso">e törvény</a> szerint.</p></div>
<span class="jhId" id="SZ3"></span><div id="g" class="szakasz"><p class=" mt"><span class="szakasz-jel">3. §</span></p></div><!--i-->
<span class="jhId" id="SZ4"></span><div id="h" class="szakasz"></div><!--n-->
<span class="jhId" id="140"></span><div id="i" class="bekezdesNyito"><p class=" mt"><span class="jel"><span class="szakasz-jel">4. §</span></span> Egyetlen bekezdés.</p></div><!--i-->
<span class="jhId" id="SZ5"></span><div id="j" class="szakasz"><p class=" mt"><span class="szakasz-jel">5. §</span></p></div><!--n-->
<span class="jhId" id="SZ5@BE0@PO1"></span><div id="k" class="pontNyito"><p><span class="jel"> 1.</span> egy pont</p></div>
<div class="footnote" id="fnr_1"><sup>1</sup><p>Az 1. § a 2098. évi II. törvénnyel megállapított szöveg.</p></div>
<div class="footnote" id="fnr_2"><sup>2</sup><p>Az 1. § (2) bekezdését a <a class="link" href="jogszabaly/2098-2-00-00" data-type="kulso">2098. évi II. törvény</a> hatályon kívül helyezte.</p></div>
"""
FETCHED = "2026.12.09."


class ParseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.law = parse(PAGE, FETCHED)
        self.units = {u.jhid: u for u in self.law.units}

    def test_reads_the_law_and_its_edition(self) -> None:
        self.assertEqual((self.law.id, self.law.title, self.law.edition),
                         ("2099-1-00-00", "2099. évi I. törvény a próbáról", "2026.12.05."))

    def test_a_titled_section_keeps_its_number_as_label_and_its_title_as_words(self) -> None:
        self.assertEqual((self.units["SZ1"].label, self.units["SZ1"].words), ("1. §", "[Cím]"))

    def test_a_link_inside_a_word_does_not_part_the_word(self) -> None:
        self.assertEqual(self.units["SZ1@BE1"].words, "Az első, lásd a 2. § (1) bekezdés a) pontját.")

    def test_an_untitled_section_takes_its_number_from_its_first_bekezdes(self) -> None:
        self.assertEqual(self.units["SZ2"].label, "2. §")
        self.assertEqual((self.units["SZ2@BE1"].label, self.units["SZ2@BE1"].words), ("(1)", "A hatóság"))

    def test_a_unit_with_no_words_and_no_subdivisions_is_repealed_with_or_without_its_own_footnote(self) -> None:
        # 3. § stands for Katv. 3-14. §, repealed by one footnote on their chapter and printed bare. 4. § keeps its
        # one unnumbered paragraph under a bare number, as Inytv. 7. § does, and is in force. 5. § prints its points
        # with no paragraph mark between, as Mttv. 203. § does, and is in force.
        self.assertEqual([j for j, u in self.units.items() if u.repealed], ["SZ1@BE2", "SZ3"])

    def test_links_in_the_words_are_read_and_links_in_footnotes_are_not(self) -> None:
        self.assertEqual(self.law.links, [
            Link(src="SZ1@BE1", law="2099-1-00-00", target="SZ2@BE1@POA", words="2. § (1) bekezdés a) pont"),
            Link(src="SZ2@BE1@POA", law="2013-5-00-00", target="SZ6:1", words="Ptk. 6:1. §"),
            Link(src="SZ2@BE1@POA", law="2099-1-00-00", target=None, words="e törvény"),
        ])

    def test_a_page_with_notes_off_the_title_keeps_the_laws_history_and_one_without_is_the_gazettes(self) -> None:
        # 1993. évi CX. prints one note, on its title, saying when it was adopted, and none of the amendments it had.
        gazette = ("""<div data-ng-init="openDocument('jogszabaly','1993-110-00-00','1993. évi CX. törvény','1993. évi CX. """
                   """törvény a honvédelemről', '1')"></div><span class="jhId" id="CI"></span><h2>a honvédelemről<sup """
                   """class="fnSup" data-note-id="fnr_1">1</sup></h2><div class="hataly">1994.01.01.</div>"""
                   """<span class="jhId" id="SZ1"></span><div class="szakasz"><p>1. § Szöveg.</p></div>"""
                   """<div class="footnote" id="fnr_1"><sup>1</sup><p>A törvényt az Országgyűlés az 1993. december 7-i """
                   """ülésnapján fogadta el.</p></div>""")
        self.assertTrue(self.law.amended)
        self.assertFalse(parse(gazette, FETCHED).amended)

    def test_a_note_on_the_title_repeals_the_law_only_when_it_says_so_of_the_whole_law_and_the_day_has_come(self) -> None:
        adopted = "A törvényt az Országgyűlés az 1997. december 9-i ülésnapján fogadta el. A kihirdetés napja: 1997. december 15. "
        self.assertTrue(repeals_law(adopted + "A törvényt a 2017: CLI. törvény 138. §-a hatályon kívül helyezte 2018. "
                                              "január 1. napjával.", FETCHED))
        self.assertTrue(repeals_law(adopted + "A törvényt a 2023. évi XLIII. törvény 6. §-a hatályon kívül helyezte.",
                                    FETCHED))
        self.assertTrue(repeals_law(adopted + "A törvény a 2010: CXXX. törvény 12/B. §-a alapján hatályát vesztette "
                                              "2022. november 30. napján.", FETCHED))
        # Mvt. (1997. évi CXL.): words of the title went, the law stayed.
        self.assertFalse(repeals_law(adopted + "A törvény címéből a „kulturális javak védelméről” szövegrészt hatályon "
                                               "kívül helyezte a 2001: LXIV. törvény 100. § b) pontja.", FETCHED))
        # Ctv. (2006. évi V.): repealed from 2029, in force on the day fetched.
        self.assertFalse(repeals_law(adopted + "A törvényt a 2025. évi LIX. törvény 109. § a) pontja hatályon kívül "
                                               "helyezte 2029. január 1. napjával.", FETCHED))
        # 1997. évi XXXIX.: repealed on a treaty's day, which a later notice gave.
        self.assertTrue(repeals_law(adopted + "A törvényt a 2019: XXXVIII. törvény 6. § (1) bekezdése hatályon kívül "
                                              "helyezte az Egyezmény 14. Cikk (1) bekezdésében meghatározott időponttal. "
                                              "A 45/2019. (VIII. 15.) KKM közlemény alapján a hatályon kívül helyezés "
                                              "időpontja 2019. szeptember 1.", FETCHED))
        self.assertTrue(repeals_law(adopted + "a törvény a 2010: CXXX. törvény 12. § (3) bekezdése alapján hatályát "
                                              "vesztette 2014. november 22. napjával.", FETCHED))
        # 1927. évi XXXI.: repealed in 2003, held in force all the same.
        self.assertFalse(repeals_law(adopted + "Utóbb a törvényt a 2003: VIII. törvény 2. §-a 2003. március 7-ével hatályon "
                                               "kívül helyezte. Az Igazságügyminisztérium ... álláspontnak megfelelően azonban "
                                               "a törvények a 2003: VIII. törvény 2. §-tól függetlenül ma is hatályosak.", FETCHED))
        # 2005. évi LIII.: repealed on a protocol's day, which nothing in the note gives.
        self.assertFalse(repeals_law(adopted + "A törvényt a 2023. évi XLIII. törvény 6. §-a hatályon kívül helyezte a "
                                               "Módosító Jegyzőkönyv 37. cikkében meghatározott napon.", FETCHED))
        # 2000. évi CXV.: repealed when a treaty enters into force, a day the note does not give.
        self.assertFalse(repeals_law(adopted + "A törvényt a 2011: LVI. törvény 7. § (4) bekezdése hatályon kívül "
                                               "helyezte az Egyezmény hatálybalépésével egyidejűleg.", FETCHED))

    def test_a_link_of_unknown_shape_stops_the_parse(self) -> None:
        with self.assertRaisesRegex(ValueError, "link of unknown shape"):
            parse(PAGE.replace('data-type="belso"', 'data-type="uj"'), FETCHED)


def law_of(law_id: str, in_force: bool, units: list[Unit], name: str = "", edition: str = "2026.12.05.",
           amended: bool = True, listed: str = "") -> Law:
    spots: dict[str, Spot] = {}
    secs: list[Sec] = []
    for unit in units:
        if "@" not in unit.jhid:
            secs.append(Sec(name=unit.jhid, unit=unit, subs=[]))
            spots[unit.jhid] = Spot(sec=secs[-1], idx=None, unit=unit)
        else:
            spots[unit.jhid] = Spot(sec=secs[-1], idx=len(secs[-1].subs), unit=unit)
            secs[-1].subs.append(unit)
    return Law(id=law_id, name=name or law_id, edition=edition, in_force=in_force, amended=amended, listed=listed,
               secs=secs, spots=spots, links=[])


def unit(jhid: str, repealed: bool = False) -> Unit:
    return Unit(jhid=jhid, label="", words="" if repealed else "words", repealed=repealed)


class JudgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.citing = law_of("A", True, [unit("SZ1")])
        self.cited = law_of("B", True, [unit("SZ1"), unit("SZ1@BE1"), unit("SZ1@BE2", repealed=True), unit("SZ2", repealed=True)])
        self.old = law_of("C", False, [unit("SZ1"), unit("SZ1@BE1")])

    def verdict(self, citing: Law, cited: Law, target: str) -> str:
        return judge(citing, Link(src="SZ1", law=cited.id, target=target, words=""), cited)

    def test_each_way_a_reference_can_fare(self) -> None:
        self.assertEqual(self.verdict(self.citing, self.cited, "SZ1@BE1"), "ok")
        self.assertEqual(self.verdict(self.citing, self.cited, "SZ9"), "unit-missing")
        self.assertEqual(self.verdict(self.citing, self.cited, "SZ1@BE7"), "subdivision-missing")
        self.assertEqual(self.verdict(self.citing, self.cited, "SZ1@BE2"), "provision-repealed")

    def test_a_subdivision_of_a_repealed_unit_is_repealed_not_missing(self) -> None:
        self.assertEqual(self.verdict(self.citing, self.cited, "SZ2@BE1"), "provision-repealed")

    def test_a_repealed_law_may_cite_itself_and_no_other_law_may_cite_it(self) -> None:
        self.assertEqual(self.verdict(self.old, self.old, "SZ1@BE1"), "ok")
        self.assertEqual(self.verdict(self.citing, self.old, "SZ1@BE1"), "law-repealed")

    def test_what_an_identifier_used_twice_amounts_to(self) -> None:
        same = [Unit("SZ5@BE4", "(4)", "a", False), Unit("SZ5@BE4", "(4)", "b", False)]
        differ = [Unit("SZ5@PO6", "6.", "a", False), Unit("SZ5@PO6", "6/A.", "b", False)]
        self.assertEqual(twice_kind("SZ5@BE4", same), "designation-twice")
        self.assertEqual(twice_kind("SZ5@PO6", differ), "publisher-identifier-collision")
        self.assertEqual(twice_kind("ME2@MP1", same), "identifier-twice-in-annex")
        self.assertIsNone(twice_kind("FCI.", same))


class ScreenTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cited = law_of("B", True, [unit("SZ5"), unit("SZ5@BE0"), unit("SZ5@BE0@POA"), unit("SZ6"), unit("SZ6@POB")])

    def why(self, kind: str, cited: str, citing_name: str = "2020. évi I. törvény a próbáról", sentence: str = "a 5. §",
            edition: str = "2026.12.05.", amended: bool = True, listed: str = "") -> str:
        citing = law_of("A", True, [unit("SZ1")], name=citing_name, edition=edition, amended=amended, listed=listed)
        fault = Fault(kind=kind, law="A", at="SZ1", at_printed="1. §", cited_law="B", cited=cited, linked_words="",
                      sentence=sentence, theorem="t")
        return screen(fault, {"A": citing, "B": self.cited})

    def test_a_fault_with_no_ordinary_reason_is_left_for_reading(self) -> None:
        self.assertEqual(self.why("subdivision-missing", "SZ5@BE0@POC"), "")

    def test_an_amending_act_or_a_budget_is_spent(self) -> None:
        self.assertIn("Jat. 12. § (3)", self.why("unit-missing", "SZ9", "2020. évi I. törvény egyes törvények módosításáról"))
        self.assertIn("budget", self.why("unit-missing", "SZ9", "2013. évi I. törvény a Hatóság 2014. évi egységes költségvetéséről"))

    def test_a_gazette_page_from_before_the_publishers_record_does_not_show_its_law_in_force(self) -> None:
        self.assertIn("gazette text", self.why("unit-missing", "SZ9", edition="1994.01.01.", amended=False))
        self.assertIn("gazette text", self.why("unit-missing", "SZ9", edition="2010.03.02.", amended=False))
        self.assertEqual(self.why("unit-missing", "SZ9", edition="1994.01.01.", amended=True), "")
        # The NMHH's budget for 2026: in force, and nobody amended it.
        self.assertEqual(self.why("unit-missing", "SZ9", edition="2026.01.01.", amended=False), "")
        # A treaty promulgated in 1999 and never amended, which njt's record holds in force.
        self.assertEqual(self.why("unit-missing", "SZ9", edition="1999.01.01.", amended=False, listed="aktiv"), "")
        self.assertIn("gazette text", self.why("unit-missing", "SZ9", edition="1999.01.01.", amended=False,
                                               listed="nincs-szoveg"))

    def test_the_bekezdes_zero_step_is_ignored_both_ways(self) -> None:
        self.assertIn("BE0", self.why("subdivision-missing", "SZ5@POA"))  # the link leaves the step out
        self.assertIn("BE0", self.why("subdivision-missing", "SZ6@BE0@POB"))  # the link puts a step in

    def test_a_cardinality_list_naming_its_own_dead_provision_classifies_nothing(self) -> None:
        # The list item says only "a 41. §,"; the clause above it says what the list is for.
        law = law_of("A", True, [Unit("SZ90", "90. §", "", False),
                                 Unit("SZ90@BE0", "", "Az Alaptörvény 46. cikk (6) bekezdése alapján sarkalatosnak minősül", False),
                                 Unit("SZ90@BE0@POA", "a)", "a 41. §,", False), unit("SZ41", repealed=True)])

        def why(cited_law: str) -> str:
            fault = Fault(kind="provision-repealed", law="A", at="SZ90@BE0@POA", at_printed="90. § a)", cited_law=cited_law,
                          cited="SZ41", linked_words="41. §", sentence="a 41. §,", theorem="t")
            return screen(fault, {"A": law, "B": law_of("B", True, [unit("SZ41", repealed=True)])})

        self.assertIn("closing clause", why("A"))
        self.assertEqual(why("B"), "")  # resting on another law's dead provision is a leftover to read


class TypographyTests(unittest.TestCase):
    def test_points_named_in_running_text_close_no_bracket(self) -> None:
        for words in ("Az 1. § (1) bekezdése szerinti eljárások közül az a), c), e)–j) és l) pontban meghatározott eljárások",
                      "a 187. § (3) bekezdés b)-c) pontja szerinti jogkövetkezmények",
                      "a 407. § a)−d) pontja alapján",
                      "az Alaptörvény P) cikk (2) bekezdése alapján sarkalatosnak minősül",
                      "a Bit. 1. melléklete A) részének 3–6. pontja szerinti biztosítási ágazatok",
                      "458. cikk (2) bekezdés d) pont i), ii) és v)–vii) alpont alkalmazásában",
                      "amely megfelel a következő feltételeknek: ba) tulajdonosi szerkezete átlátható",
                      "ingatlan és ingó (ideértve a pénzeszközöket is) dolog",
                      "a 2001/83/EK irányelve (2001. november 6) az emberi felhasználásra szánt gyógyszerek",
                      "nagy (az 1:10 000 és annál nagyobb), közepes (az 1:10 000 és 1:100 000 közötti) méretarány",
                      "(a továbbiakban együtt: kizáró ok)."):
            self.assertIsNone(unpaired(words), words)

    def test_a_bracket_without_its_partner_or_with_the_wrong_one_is_found(self) -> None:
        # Btk. 282. § (3) a), Nkt. 89/A. § (4), 2021. évi LXXX. 4. § (1), 2024. évi LXXIV. 253. § (1).
        for words, mark in (("[kivéve az állam elleni bűncselekmény feljelentésének elmulasztása (263. § (1) bekezdés],", "]"),
                            ("a kedvezményezett az (1) bekezdés a) pontja) szerinti célból", ")"),
                            ("gazdasági társaság (a továbbiakban: építtető)) a Beruházás tekintetében", ")"),
                            ("a Kbt. 9. § (1) bekezdés a)–c,), e), f), h) és i) pontjában", ")")):
            at = unpaired(words)
            self.assertIsNotNone(at, words)
            self.assertEqual(words[at], mark, words)


class ReadingCheckTests(unittest.TestCase):
    """A finding stands on its quotes; the beneficiary is optional, and must be one of the named parties."""

    def test_beneficiary_is_kept_when_known_and_dropped_when_not(self) -> None:
        law = ParsedLaw(id="2099-1-00-00", title="2099. évi I. törvény", edition="2026.12.05.", repealed=False,
                        amended=False, units=[Unit("SZ1@BE1", "(1)", "A bírság összege legalább tízezer forint.", False)],
                        links=[])
        finding = {"kind": "never-applies", "units": ["SZ1@BE1"], "quotes": ["legalább tízezer forint"],
                   "explanation": "x", "strength": "strong"}
        with tempfile.TemporaryDirectory() as tmp:
            laws, readings = Path(tmp) / "laws", Path(tmp) / "first"
            law.save(laws / "2099-1-00-00.json")
            readings.mkdir()
            lines = [finding, {**finding, "benefits": "individual", "who_gains": "pays nothing"},
                     {**finding, "benefits": "the little man"}]
            (readings / "2099-1-00-00.001.jsonl").write_text("".join(json.dumps(f) + "\n" for f in lines),
                                                             encoding="utf-8")
            kept, dropped = check(laws, readings)
        self.assertEqual([(f.benefits, f.who_gains) for f in kept], [("", ""), ("individual", "pays nothing")])
        self.assertEqual(len(dropped), 1)
        self.assertIn("unknown beneficiary", dropped[0])


if __name__ == "__main__":
    unittest.main()
