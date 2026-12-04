"""The delivered text's page marks (references/long-book-workflow.md 〈頁碼標記〉):
apply_boundary_contract(scan_marks=True) puts a <!-- scan N --> where each PDF
page starts, never opening a line that holds text, and removing the marks
gives the unmarked text byte for byte; the folio table keeps the printed
page numbers the repair settled."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from jyut_ocr.core import ocr_markdown as om  # noqa: E402
from jyut_ocr.finish import deliver as _deliver  # noqa: E402
from jyut_ocr.finish import folio as _folio  # noqa: E402


def marked(text: str, boundaries: dict[int, str], pages=None, relocate: bool = False) -> str:
    return om.apply_boundary_contract(text, boundaries, relocate_footnotes=relocate, scan_marks=True,
                                      scan_pages=pages)


class ScanMarkPlacementTests(unittest.TestCase):
    def check(self, text: str, boundaries: dict[int, str], expected: str, pages=None, relocate: bool = False) -> None:
        out = marked(text, boundaries, pages, relocate)
        self.assertEqual(out, expected)
        self.assertEqual(om.strip_scan_marks(out),
                         om.apply_boundary_contract(text, boundaries, relocate_footnotes=relocate))
        self.assertEqual(om.scan_mark_problems(out, pages), [])

    def test_join_mark_sits_at_the_split(self) -> None:
        self.check("<!-- page_001 -->\n灌溉面积\n<!-- page_002 -->\n达三万亩。\n", {1: "start", 2: "join"},
                   "<!-- scan 1 -->\n灌溉面积<!-- scan 2 -->达三万亩。\n")

    def test_paragraph_and_structural_marks_end_the_page_before(self) -> None:
        self.check("<!-- page_001 -->\n第一段完。\n\n<!-- page_002 -->\n\n第二段。\n", {1: "start", 2: "paragraph"},
                   "<!-- scan 1 -->\n第一段完。<!-- scan 2 -->\n\n第二段。\n")
        self.check("<!-- page_001 -->\n第一段完。\n\n<!-- page_002 -->\n\n## 第二章\n", {1: "start", 2: "structural"},
                   "<!-- scan 1 -->\n第一段完。<!-- scan 2 -->\n\n## 第二章\n")

    def test_table_and_list_marks_stay_inside_the_row_and_item(self) -> None:
        self.check("<!-- page_001 -->\n| 年 | 户 |\n|---|---|\n| 1950 | 10 |\n<!-- page_002 -->\n| 1951 | 12 |\n",
                   {1: "start", 2: "table-cont"},
                   "<!-- scan 1 -->\n| 年 | 户 |\n|---|---|\n| 1950 | 10<!-- scan 2 --> |\n| 1951 | 12 |\n")
        self.check("<!-- page_001 -->\n- 甲事\n<!-- page_002 -->\n- 乙事\n", {1: "start", 2: "list-new"},
                   "<!-- scan 1 -->\n- 甲事<!-- scan 2 -->\n- 乙事\n")

    def test_heading_hashes_and_hard_breaks_stay_last(self) -> None:
        self.check("<!-- page_001 -->\n## 第一章 ##\n\n<!-- page_002 -->\n\n正文。\n", {1: "start", 2: "paragraph"},
                   "<!-- scan 1 -->\n## 第一章<!-- scan 2 --> ##\n\n正文。\n")
        self.check("<!-- page_001 -->\n第一行  \n\n<!-- page_002 -->\n\n第二段\n", {1: "start", 2: "paragraph"},
                   "<!-- scan 1 -->\n第一行<!-- scan 2 -->  \n\n第二段\n")

    def test_lines_without_inline_content_get_a_line_of_marks_after_them(self) -> None:
        self.check("<!-- page_001 -->\n```\ntree\n```\n\n<!-- page_002 -->\n\n正文。\n", {1: "start", 2: "paragraph"},
                   "<!-- scan 1 -->\n```\ntree\n```\n<!-- scan 2 -->\n\n正文。\n")
        self.check("<!-- page_001 -->\n正文。\n\n---\n\n<!-- page_002 -->\n\n下頁。\n", {1: "start", 2: "paragraph"},
                   "<!-- scan 1 -->\n正文。\n\n---\n<!-- scan 2 -->\n\n下頁。\n")

    def test_empty_left_out_and_trailing_pages_get_marks(self) -> None:
        self.check("<!-- page_001 -->\n封面字。\n\n<!-- page_002 -->\n\n<!-- page_003 -->\n\n正文。\n",
                   {1: "start", 2: "paragraph", 3: "paragraph"},
                   "<!-- scan 1 -->\n封面字。<!-- scan 2 --><!-- scan 3 -->\n\n正文。\n")
        self.check("<!-- page_002 -->\n正文一。\n\n<!-- page_004 -->\n\n正文二。\n", {2: "start", 4: "paragraph"},
                   "<!-- scan 1 --><!-- scan 2 -->\n正文一。<!-- scan 3 --><!-- scan 4 -->\n\n"
                   "正文二。<!-- scan 5 --><!-- scan 6 -->\n", pages=range(1, 7))

    def test_relocated_definitions_leave_the_mark_behind(self) -> None:
        text = "<!-- page_001 -->\n正文[^1]。\n\n[^1]: 注一。\n\n<!-- page_002 -->\n\n下頁。\n"
        out = marked(text, {1: "start", 2: "paragraph"}, relocate=True)
        self.assertIn("正文[^1]。<!-- scan 2 -->", out)
        self.assertEqual(om.strip_scan_marks(out),
                         om.apply_boundary_contract(text, {1: "start", 2: "paragraph"}, relocate_footnotes=True))

    def test_marked_input_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            marked("<!-- page_001 -->\n正文<!-- scan 9 -->。\n", {1: "start"})


class ScanMarkCheckTests(unittest.TestCase):
    def test_problems_name_what_breaks_a_reader(self) -> None:
        self.assertTrue(any("opens a line" in p for p in om.scan_mark_problems("<!-- scan 1 -->正文。\n")))
        self.assertTrue(any("cuts its block" in p
                            for p in om.scan_mark_problems("<!-- scan 1 -->\n正文\n<!-- scan 2 -->\n續文。\n")))
        self.assertTrue(any("rising order" in p
                            for p in om.scan_mark_problems("<!-- scan 2 -->\n正文<!-- scan 1 -->。\n")))
        self.assertTrue(any("missing 2" in p
                            for p in om.scan_mark_problems("<!-- scan 1 -->\n正文<!-- scan 3 -->。\n", [1, 2, 3])))
        self.assertTrue(any("fenced" in p for p in om.scan_mark_problems("```\n<!-- scan 1 -->\n```\n")))
        self.assertTrue(any("malformed" in p for p in om.scan_mark_problems("正文<!--scan 1-->。\n")))

    def test_line_map_skips_lines_of_marks(self) -> None:
        text = "<!-- scan 1 -->\n甲。<!-- scan 2 -->\n\n乙。\n```\nx\n```\n<!-- scan 3 -->\n丙。\n"
        clean = om.strip_scan_marks(text)
        self.assertEqual(clean, "甲。\n\n乙。\n```\nx\n```\n丙。\n")
        mapping = om.scan_mark_line_map(text)
        self.assertEqual(mapping, [2, 3, 4, 5, 6, 7, 9])
        doubts = "- final.md 第 1 行：x\n- final.md 第 7 行：y\n"
        self.assertEqual(_deliver.doubts_for_copy(doubts, "書.md", mapping), "- 書.md 第 2 行：x\n- 書.md 第 9 行：y\n")
        self.assertEqual(_deliver.doubts_for_copy(doubts, "書.md"), "- 書.md 第 1 行：x\n- 書.md 第 7 行：y\n")


class FinalizeScriptTests(unittest.TestCase):
    def test_scan_marks_option_writes_the_marks(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / "annotated.md").write_text("<!-- page_001 -->\n正文未\n<!-- page_002 -->\n完。\n", encoding="utf-8")
            (root / "boundaries.json").write_text('{"boundaries":{"1":"start","2":"join"}}', encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts" / "finalize_page_markers.py"), str(root / "annotated.md"),
                 "--expected-count", "3", "--skip-pages", "3", "--boundary-manifest", str(root / "boundaries.json"),
                 "--output", str(root / "final.md"), "--write", "--summary-only", "--scan-marks"],
                cwd=REPO_ROOT, text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("turned 2 page marker(s) into 3 scan mark(s)", result.stdout)
            self.assertEqual((root / "final.md").read_text(encoding="utf-8"),
                             "<!-- scan 1 -->\n正文未<!-- scan 2 -->完。<!-- scan 3 -->\n")


class FolioTableTests(unittest.TestCase):
    def test_runs_basis_and_unsettled_pages(self) -> None:
        model = {"pages": {
            "1": {"folio": None, "folioReadings": [], "folioCandidates": []},
            "5": {"folio": 1, "folioReadings": [1], "folioCandidates": [1]},
            "6": {"folio": 2, "folioReadings": [], "folioCandidates": [2]},
            "7": {"folio": 3, "folioReadings": [3], "folioCandidates": [3]},
            "8": {"folio": None, "folioReadings": [], "folioCandidates": [4, 6]},
            "9": {"folio": 7, "folioReadings": [7], "folioCandidates": [7]},
        }, "folio": {"runs": [], "jumps": [{"after": 7, "before": 9, "kind": "leaves-missing"}]}}
        table = _folio.table(model, "ab" * 32, 9)
        self.assertEqual(table["runs"], [{"scans": [5, 7], "first": 1}, {"scans": [9, 9], "first": 7}])
        self.assertEqual(table["pages"]["6"], {"folio": 2, "basis": "fitted"})
        self.assertEqual(table["pages"]["5"]["basis"], "read")
        self.assertEqual(table["pages"]["8"], {"folio": None, "candidates": [4, 6]})
        self.assertNotIn("1", table["pages"])
        self.assertEqual(table["jumps"][0]["kind"], "leaves-missing")
        self.assertEqual((_folio.label(table, 6), _folio.label(table, 8), _folio.label(table, 9)), (2, None, 7))

    def test_nothing_settled_is_no_table(self) -> None:
        self.assertIsNone(_folio.table({"pages": {"1": {"folio": None, "folioReadings": []}}}, None, 1))


if __name__ == "__main__":
    unittest.main()
