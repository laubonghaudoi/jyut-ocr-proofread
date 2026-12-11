"""The Vision sentinel: page-level flags beside PaddleOCR-VL drafts.

Offline, on made-up pages: a page both engines agree on is not flagged; a page
Vision reads as empty but Paddle fills with text is a hallucination candidate;
a page whose Latin Paddle only partly recovers is dropped content; a run
Paddle writes twice is a reading loop; a page with only one engine's draft is
labelled missing rather than compared.  Nothing here reads a model: the
sentinel's job is to say which pages a person should look at.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import vision_sentinel as vs  # noqa: E402

AGREED = "PHRASES IN THE CANTON COLLOQUIAL DIALECT ARRANGED ACCORDING TO THE NUMBER"


class Book:
    """A book directory with one draft folder per engine, as the sentinel finds them."""

    def __init__(self, root: Path):
        self.root = root
        self.paddle = root / "ocr-paddle"
        self.vision = root / "ocr-vision"
        self.paddle.mkdir()
        self.vision.mkdir()

    def page(self, scan: int, paddle: str | None, vision: str | None):
        for directory, text in ((self.paddle, paddle), (self.vision, vision)):
            if text is not None:
                (directory / f"page-{scan:04d}.txt").write_text(text, encoding="utf-8")


class VisionSentinelTest(unittest.TestCase):
    def run_sentinel(self, book: Book) -> dict:
        report = book.root / "reports" / "vision-sentinel.json"
        self.assertEqual(vs.main([str(book.root), "--report", str(report),
                                  "--markdown", str(book.root / "vision-sentinel.md")]), 0)
        self.assertTrue((book.root / "vision-sentinel.md").is_file())
        return json.loads(report.read_text(encoding="utf-8"))

    def pages(self, report: dict) -> dict[int, dict]:
        return {page["scanPage"]: page for page in report["pages"]}

    def test_agreed_page_is_not_flagged(self):
        with tempfile.TemporaryDirectory() as temporary:
            book = Book(Path(temporary))
            (book.root / "renders").mkdir()
            (book.root / "renders/page-0001.png").write_bytes(b"first render")
            book.page(1, AGREED, AGREED)
            report = self.run_sentinel(book)
            self.assertEqual(report["summary"]["flagged"], 0)
            self.assertEqual(self.pages(report)[1]["flags"], [])
            validated = vs.validated_report(book.root / "reports/vision-sentinel.json",
                                            book.root, book.paddle, {1}, book.root / "renders")
            self.assertEqual(validated["pages"][1]["flags"], [])
            (book.root / "renders/page-0001.png").write_bytes(b"changed render")
            with self.assertRaisesRegex(ValueError, "stale render for page 1"):
                vs.validated_report(book.root / "reports/vision-sentinel.json",
                                    book.root, book.paddle, {1}, book.root / "renders")
            (book.paddle / "page-0001.txt").write_text("changed after the report", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "stale for page 1"):
                vs.validated_report(book.root / "reports/vision-sentinel.json",
                                    book.root, book.paddle, {1})

    def test_text_beside_an_empty_page_is_a_hallucination_candidate(self):
        with tempfile.TemporaryDirectory() as temporary:
            book = Book(Path(temporary))
            book.page(2, "煤" * 400, "•一。")
            page = self.pages(self.run_sentinel(book))[2]
            self.assertIn("possible-hallucination", page["flags"])
            self.assertIn("only 3 characters", " ".join(page["reasons"]))
            self.assertEqual(page["paddleChars"], 400)

    def test_page_paddle_only_partly_recovers_is_dropped_content(self):
        with tempfile.TemporaryDirectory() as temporary:
            book = Book(Path(temporary))
            words = " ".join(f"word{index:03d}" for index in range(80))
            book.page(3, " ".join(f"word{index:03d}" for index in range(10)), words)
            page = self.pages(self.run_sentinel(book))[3]
            self.assertIn("dropped-content", page["flags"])
            self.assertLess(page["latinRecall"], vs.LATIN_RECALL)

    def test_run_written_twice_is_flagged(self):
        with tempfile.TemporaryDirectory() as temporary:
            book = Book(Path(temporary))
            run = "煤炭衫梳來冷子耙基黑聾貴深澳門鴿下鼓鴨東面落趨怕火魚五旗腳叉檯四雞"
            book.page(5, run + "\n" + run, run)
            page = self.pages(self.run_sentinel(book))[5]
            self.assertIn("repeated-run", page["flags"])

    def test_a_run_that_appears_once_is_not_flagged(self):
        with tempfile.TemporaryDirectory() as temporary:
            book = Book(Path(temporary))
            run = "煤炭衫梳來冷子耙基黑聾貴深澳門鴿下鼓鴨東面落趨怕火魚五旗腳叉檯四雞"
            book.page(6, run, run)
            self.assertEqual(self.pages(self.run_sentinel(book))[6]["flags"], [])

    def test_missing_draft_is_labelled_not_compared(self):
        with tempfile.TemporaryDirectory() as temporary:
            book = Book(Path(temporary))
            book.page(9, None, "One leaf One page A fair wind")
            page = self.pages(self.run_sentinel(book))[9]
            self.assertEqual(page["flags"], ["missing-draft"])
            self.assertIn("PaddleOCR-VL has no draft", page["reasons"][0])

    def test_much_shorter_page_is_flagged(self):
        with tempfile.TemporaryDirectory() as temporary:
            book = Book(Path(temporary))
            book.page(7, "短" * 50, "長" * 400)
            page = self.pages(self.run_sentinel(book))[7]
            self.assertIn("much-shorter", page["flags"])

    def test_repeat_is_located_inside_its_paddle_block(self):
        with tempfile.TemporaryDirectory() as temporary:
            book = Book(Path(temporary))
            run = "Coal\nCoat\nComb\nCome\nCold\nCook\nChin\nCrab"
            book.page(10, run + "\n" + run, run)
            record = {"engine": "PaddleOCR-VL", "lines": [
                {"text": run + "\n" + run, "blockOrder": 7, "blockLabel": "text",
                 "boundingBox": [0.1, 0.1, 0.3, 0.8]}]}
            (book.paddle / "page-0010.json").write_text(json.dumps(record), encoding="utf-8")
            (book.paddle / "page-0010.txt").unlink()
            page = self.pages(self.run_sentinel(book))[10]
            repeat = page["repeatedRuns"][0]
            self.assertEqual((repeat["blockOrder"], repeat["lineIndex"]), (7, 0))
            self.assertEqual(repeat["boundingBox"], [0.1, 0.1, 0.3, 0.8])
            self.assertTrue(repeat["adjacent"])
            self.assertEqual(vs.normalise(repeat["text"]), vs.normalise(run))
            self.assertEqual(page["paddleDraft"]["jsonSha256"], vs.file_sha256(book.paddle / "page-0010.json"))
            self.assertIsNone(page["paddleDraft"]["textSha256"])

    def test_mixed_draft_formats_and_render_only_pages_are_not_lost(self):
        with tempfile.TemporaryDirectory() as temporary:
            book = Book(Path(temporary))
            book.page(1, "one", "one")
            (book.paddle / "page-0001.json").write_text(json.dumps({"lines": [{"text": "one"}]}),
                                                       encoding="utf-8")
            book.page(2, "two", "two")
            (book.root / "renders").mkdir()
            (book.root / "renders/page-0003.png").write_bytes(b"not an image")
            report = self.run_sentinel(book)
            self.assertEqual(report["summary"]["pages"], 3)
            self.assertEqual(self.pages(report)[3]["flags"], ["missing-draft"])
            self.assertEqual(vs.scan_number(book.paddle), [1, 2])

    def test_vision_furniture_is_not_compared(self):
        with tempfile.TemporaryDirectory() as temporary:
            book = Book(Path(temporary))
            book.page(8, AGREED, AGREED)
            record = {"engine": "Apple Vision", "lines": [
                {"blockLabel": "text", "furnitureCandidate": None, "text": AGREED},
                {"blockLabel": "text", "furnitureCandidate": "header", "text": "12"},
            ]}
            (book.vision / "page-0008.json").write_text(json.dumps(record), encoding="utf-8")
            (book.vision / "page-0008.txt").unlink()
            report = self.run_sentinel(book)
            self.assertEqual(self.pages(report)[8]["visionChars"], len(vs.normalise(AGREED)))
            self.assertEqual(report["summary"]["flagged"], 0)


if __name__ == "__main__":
    unittest.main()
