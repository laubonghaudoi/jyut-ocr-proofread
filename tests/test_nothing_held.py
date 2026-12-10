"""A 無 (nothing is printed here) on a block boundary's crop keeps the reading
it would delete (adjudicate.nothing_answer_held), and a page
sealed before that rule with such a 無 is not current (seal.validate_completion).
Shapes from 廣州大典 (2026-12-09): 鄭公酒法 at a column's head, 誥授 raised above
the frame, the 一 that opens each clause of a 章程."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import types
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from jyut_ocr.core.common import canonical_json_bytes  # noqa: E402
from jyut_ocr.proofread import adjudicate as A  # noqa: E402
from jyut_ocr.proofread import seal as S  # noqa: E402


class NoClient:
    def ask_answering(self, *args, **kwargs):  # pragma: no cover - must not be called
        raise AssertionError("a held 無 needs no blind read")


def seg(a: str, b: str, **extra) -> dict:
    return {"a": a, "b": b, "before": "然後雞肉汁內發之", "after": "公酒法白麵三十斤", **extra}


def empty_answer() -> tuple[str, dict, dict]:
    return "", {"resolved": "", "resolved_from": "adjudicator-empty", "winner": "A"}, {}


class NothingHeldTests(unittest.TestCase):
    def test_boundary_crop_keeps_the_reading(self) -> None:
        kept, record, _ = A.confirm_nothing(NoClient(), b"", seg("", "鄭", boundaryCrop={"blocks": [7, 8], "set": "columns"}),
                                            empty_answer(), 100)
        self.assertEqual(kept, "鄭")
        self.assertEqual(record["resolved_from"], "adjudicator-empty-unconfirmed")
        self.assertEqual(record["coverageRead"]["crop"], "boundary")
        self.assertEqual(record["answered"], "")

    def test_a_clause_marker_on_a_boundary_crop_is_kept(self) -> None:
        kept, record, _ = A.confirm_nothing(NoClient(), b"", seg("", "一", boundaryCrop={"set": "columns"}),
                                            empty_answer(), 100)
        self.assertEqual((kept, record["coverageRead"]["crop"]), ("一", "boundary"))

    def test_furniture_reading_still_goes(self) -> None:
        # A running head (or 版心) one engine read: 裁決's 無 stands.
        answer = empty_answer()
        self.assertEqual(A.confirm_nothing(NoClient(), b"", seg("碧琳琅館叢書", "", furnitureSides=["a"],
                                                                     boundaryCrop={"blocks": [1, 2], "set": "rows"}),
                                           answer, 100), answer)

    def test_a_figure_read_by_the_other_engine_still_goes(self) -> None:
        # Engine A read a figure (1) where engine B read 丄: not one engine's
        # text alone, so the 無 settles it as before.
        answer = empty_answer()
        self.assertEqual(A.confirm_nothing(NoClient(), b"", seg("（1）", "丄", boundaryCrop={"set": "columns"}),
                                           answer, 100), answer)

    def test_a_stand_in_among_reduced_marks_still_goes(self) -> None:
        answer = empty_answer()
        reduced = {"engineA": "", "engineB": "口一丄一", "marks": [["口", "。"], ["一", "（"], ["一", "）"]]}
        self.assertEqual(A.confirm_nothing(NoClient(), b"", seg("", "丄", markReduced=reduced,
                                                                     boundaryCrop={"set": "columns"}), answer, 100), answer)

    def test_other_answers_are_untouched(self) -> None:
        answer = empty_answer()
        # Not a boundary, not 一, no coverage to read blind: as before.
        self.assertEqual(A.confirm_nothing(NoClient(), b"", seg("", "照"), answer, 100), answer)
        picked = ("投", {"resolved": "投", "resolved_from": "adjudicator", "winner": "B"}, {})
        self.assertEqual(A.confirm_nothing(NoClient(), b"", seg("俟", "投", boundaryCrop={"set": "columns"}), picked, 100), picked)

    def test_record_nothing_held(self) -> None:
        boundary = {"resolved_from": "adjudicator-empty", "resolved": "", "draft_reading": "", "writer_reading": "鄭",
                    "boundaryCrop": {"blocks": [7, 8]}}
        self.assertEqual(A.record_nothing_held(boundary), "boundary")
        self.assertIsNone(A.record_nothing_held({"resolved_from": "adjudicator-empty", "resolved": "",
                                                 "draft_reading": "", "writer_reading": "一"}))
        self.assertIsNone(A.record_nothing_held({"resolved_from": "adjudicator-empty", "resolved": "",
                                                 "draft_reading": "", "writer_reading": "照"}))
        self.assertIsNone(A.record_nothing_held(dict(boundary, resolved_from="adjudicator")))


class StaleSealTests(unittest.TestCase):
    def page(self, folder: Path, adjudications: list[dict]) -> types.SimpleNamespace:
        record = {"schemaVersion": S.SCHEMA_VERSION, "provenance": {}, "adjudications": adjudications}
        out_json, out_md = folder / "page-0003.json", folder / "page-0003.md"
        out_json.write_bytes(canonical_json_bytes(record))
        out_md.write_text("text\n", encoding="utf-8")
        return types.SimpleNamespace(out_json=out_json, out_md=out_md, draft_json=None, draft2_text=None)

    def test_legacy_seal_with_a_held_nothing_is_stale(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            job = self.page(Path(tmp), [{"resolved_from": "adjudicator-empty", "resolved": "", "draft_reading": "",
                                         "writer_reading": "鄭", "boundaryCrop": {"blocks": [7, 8]}}])
            valid, reason = S.validate_completion(job, {"nothingAnswerHeld": "on"})
            self.assertFalse(valid)
            self.assertIn("nothingAnswerHeld", reason)

    def test_legacy_seal_without_one_is_not_made_stale_by_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            job = self.page(Path(tmp), [{"resolved_from": "adjudicator", "resolved": "投", "draft_reading": "俟",
                                         "writer_reading": "投"}])
            valid, reason = S.validate_completion(job, {"nothingAnswerHeld": "on"})
            self.assertNotIn("nothingAnswerHeld", reason)


if __name__ == "__main__":
    unittest.main()
