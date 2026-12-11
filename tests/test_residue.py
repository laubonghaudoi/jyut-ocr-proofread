#!/usr/bin/env python3
"""Offline tests of what the finish takes out of the repaired book before the
page markers go (scripts/jyut_ocr/finish/residue.py): an OCR loop that
reached the text and a digitising library's watermark and stamps, and of how
finish_book.py lists them (doubts.md's 要先核嘅頁, the WARNING line).

The shapes are the measured ones (2026-12-10, the 4,135 delivered texts of a
library built with this skill): a passage of 755 characters written eleven
times (a 1946 periodical's p.5), a roster written three times over, the
watermark 「由國家圖書館數位化、典藏」 glued to a title line, a library's name
over its call-number label, a purchase stamp's date, the borrowing slip.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import offline  # noqa: E402,F401  (private stores, closed endpoint)
from jyut_ocr.finish import residue  # noqa: E402

PASSAGE = "".join(chr(0x5000 + 7 * i) for i in range(64))


class RepeatedPassageTests(unittest.TestCase):
    def test_a_loop_keeps_its_first_copy(self):
        text = "<!-- page_005 -->\n\n前文。" + PASSAGE * 45 + PASSAGE[:20] + "後文。\n"
        cut, cuts = residue.cut_repeated_passages(text)
        self.assertEqual(cut, "<!-- page_005 -->\n\n前文。" + PASSAGE + "後文。\n")
        self.assertEqual(len(cuts), 1)
        self.assertEqual(cuts[0]["page"], 5)
        self.assertEqual(cuts[0]["unitCharacters"], 64)
        self.assertEqual(cuts[0]["cutCharacters"], 64 * 44 + 20)
        self.assertGreaterEqual(cuts[0]["copies"], 45)

    def test_a_loop_that_starts_inside_the_text_it_repeats(self):
        # The engine read the passage, then went back to its start: the
        # periodic run begins at the first reading, which stays whole.
        head, passage = "聽到報告", "".join(chr(0x6000 + 5 * i) for i in range(300))
        text = head + passage + passage + passage + passage[:100] + "\n\n下一段。\n"
        cut, cuts = residue.cut_repeated_passages(text)
        self.assertEqual(cut, head + passage + "\n\n下一段。\n")
        self.assertEqual(cuts[0]["unitCharacters"], 300)

    def test_a_loop_of_lines_keeps_the_line_break_after_it(self):
        # Copies on lines of their own, the run reaching back to the break
        # before the first: the last break, before the next page's marker or
        # the next line, stays (2026-12-11: the marker was glued to the kept
        # copy and finalize_page_markers.py refused the book).
        line = "".join(chr(0x7000 + 3 * i) for i in range(185))
        for after in ("<!-- page_288 -->\n\n下頁。\n", "下一段。\n"):
            text = "<!-- page_287 -->\n\n前文。\n" + ("\n" + line) * 5 + "\n" + after
            cut, cuts = residue.cut_repeated_passages(text)
            self.assertEqual(cut, "<!-- page_287 -->\n\n前文。\n\n" + line + "\n" + after)
            self.assertEqual(len(cuts), 1)
            self.assertEqual(cuts[0]["cutCharacters"], 4 * (len(line) + 1))
        text = "<!-- page_287 -->\n\n前文。\n" + ("\n" + line) * 5 + "\n<!-- page_288 -->\n\n下頁。\n"
        cleaned, record = residue.clean(text)
        self.assertIn(line + "\n<!-- page_288 -->\n", cleaned)
        self.assertEqual(len(record["loops"]), 1)

    def test_what_stays(self):
        two = "前文。" + PASSAGE * 2 + "後文。"                       # two copies: printed twice
        runs = "□" * 300 + "〇" * 300 + "同右" * 200 + "……" * 200   # short units, no passage
        table = "<table>" + ("<tr><td>" + PASSAGE + "</td></tr>") * 5 + "</table>"
        pipes = "\n".join(f"| {PASSAGE} |" for _ in range(5))
        across = PASSAGE + "\n<!-- page_002 -->\n" + PASSAGE + "\n<!-- page_003 -->\n" + PASSAGE
        for text in (two, runs, table, pipes, across):
            self.assertEqual(residue.cut_repeated_passages(text), (text, []), text[:30])


class LibraryStampTests(unittest.TestCase):
    def test_the_watermark_goes_wherever_it_stands(self):
        text = ("<!-- page_001 -->\n\n# 飲冰室合集\n\n上海中華書局印行由國家圖書館數位化\n\n由國家圖書館數位化、典藏\n\n"
                "# 飲冰室專集之二\n")
        cut, cuts = residue.library_stamps(text)
        self.assertEqual(cut, "<!-- page_001 -->\n\n# 飲冰室合集\n\n上海中華書局印行\n\n# 飲冰室專集之二\n")
        self.assertEqual([(c["page"], c["kind"]) for c in cuts], [(1, "watermark"), (1, "watermark")])

    def test_stamp_lines_with_their_labels_dates_and_slip(self):
        text = ("<!-- page_099 -->\n\n正文最後一句。\n\n"
                "- 1借閱圖書以二星期為限\n- 2請勿圈點、評註、污損、折角\n- 3設有缺頁情事時請卽通知出納員\n\n"
                "臺灣省圖書館中華民國捌拾陸年玖月拾叁日\n\n國立中央圖書館台灣分館\n\n不出借\n\n"
                "中華民國捌拾陸年拾月拾肆日\n\n國家圖書館\n\n### 國立中央圖書館\n書碼8664.4登錄號碼007148\n\n"
                "民國93年度教育部補助中華民國玖拾叁年捌月卅日購買\n\n# 下一篇\n")
        cut, cuts = residue.library_stamps(text)
        self.assertEqual(cut, "<!-- page_099 -->\n\n正文最後一句。\n\n# 下一篇\n")
        self.assertEqual(len(cuts), 11)
        self.assertTrue(all(c["page"] == 99 and c["kind"] == "stamp" for c in cuts))

    def test_what_stays(self):
        kept = ("國立中央圖書館成立於中華民國二十二年。\n\n"          # a sentence that names it
                "| 國立中央圖書館臺灣分館 |\n\n"                        # in a table
                "<td>國家圖書館</td>\n\n"
                "中華民國叁拾柒年拾月\n\n"                              # a date, no stamp beside it
                "書碼\n\n"                                              # a label alone, no stamp before it
                "國家圖書館 National Library\n")                        # with words of its own
        self.assertEqual(residue.library_stamps(kept), (kept, []))

    def test_a_colophon_date_after_a_stamp_stays(self):
        # A date in the ordinary figures is the book's, even right under a stamp.
        text = "國家圖書館\n中華民國二十四年九月\n\n正文。\n"
        cut, cuts = residue.library_stamps(text)
        self.assertEqual(cut, "中華民國二十四年九月\n\n正文。\n")
        self.assertEqual([c["text"] for c in cuts], ["國家圖書館"])

    def test_page_marks_on_a_line_that_goes_are_kept(self):
        from jyut_ocr.core.ocr_markdown import strip_scan_marks
        text = ("正文最後一句。\n\n國立中央圖書館台灣分館<!-- scan 2 -->\n\n# 書名\n\n"
                "由國家圖書館數位化、典藏<!-- scan 3 -->\n\n下頁正文。\n")
        cut, cuts = residue.library_stamps(text)
        self.assertEqual(cut, "正文最後一句。<!-- scan 2 -->\n\n# 書名<!-- scan 3 -->\n\n下頁正文。\n")
        self.assertEqual(len(cuts), 2)
        self.assertEqual(strip_scan_marks(cut), "正文最後一句。\n\n# 書名\n\n下頁正文。\n")


class FinishTests(unittest.TestCase):
    def test_the_finish_cuts_lists_and_warns(self):
        import check_finish_book as cfb
        with tempfile.TemporaryDirectory() as tmp:
            book = cfb.phase3_book(Path(tmp) / "book")
            page = book / "proofread" / "page-0002.md"
            looped = PASSAGE * 6 + PASSAGE[:10]      # 394 characters: REPEAT_MIN_CHARS or more
            cfb.reseal(book, 2, text=page.read_text(encoding="utf-8").rstrip("\n")
                       + "\n\n" + looped + "\n\n由國家圖書館數位化、典藏\n")
            code, lines = cfb.finish(book)
            self.assertEqual(code, 0, lines)
            final = (book / "final.md").read_text(encoding="utf-8")
            self.assertEqual(final.count(PASSAGE), 1)
            self.assertNotIn("數位化", final)
            self.assertIn("1 OCR loop(s) cut", lines[0])
            self.assertIn("1 library stamp(s) taken out", lines[0])
            kept = json.loads((book / "finish" / "residue.json").read_text(encoding="utf-8"))
            self.assertEqual([c["page"] for c in kept["loops"]], [2])
            doubts = (book / "doubts.md").read_text(encoding="utf-8")
            self.assertIn("## 要先核嘅頁", doubts)
            self.assertIn("| 2 | OCR 迴圈：同一段字重複，剪走咗 |", doubts)
            self.assertLess(doubts.index("## 要先核嘅頁"), doubts.index("## 每類幾多項"))
            self.assertIn("浮水印「由國家圖書館數位化、典藏」", doubts)
            log = (book / "finish" / "finish-book.log").read_text(encoding="utf-8")
            self.assertIn("page(s) to check first against the PDF", log)
            self.assertIn("p.2 OCR 迴圈", log)
            # X.md's marked copy is made from the same text.
            from jyut_ocr.core.ocr_markdown import strip_scan_marks
            marked = (book / "finish" / "final-scan.md").read_text(encoding="utf-8")
            self.assertEqual(strip_scan_marks(marked), final)


if __name__ == "__main__":
    unittest.main()
