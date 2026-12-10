"""A page whose only text is the book's 版心 is sealed blank, with a doubt, not
failed (pipeline._strip_heads_only_page).  Shape from 廣州大典 (2026-12-10):
(康熙)廣東通志 p.579 and (同治)南海縣志 p.103 - engine A read the two page
numbers alone (labelled number), engine B the 版心 - failed "merge produced no
text" on every run and kept their books from finishing.

Synthetic pages and a fake client only: no model, no OCR engine, no network."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import proofread_pages as pp  # noqa: E402

IMAGE = b"synthetic page image bytes, no visual accuracy claim"
HEADS = {"stems": ["廣東通志"], "centres": {}}
FOLIOS = [("number", "253", [0.45, 0.95, 0.04, 0.02]), ("number", "579", [0.9, 0.95, 0.04, 0.02])]


class Fake:
    model, effort = "fake", None

    def __init__(self, **answers):
        self.answers, self.calls = answers, []

    def ask_answering(self, system, user_text, image, max_tokens, kind="other", **_):
        self.calls.append((kind, user_text))
        if kind == "census":
            return "符號：0\n形狀：無", {}
        answer = self.answers.get(kind, "")
        if callable(answer):
            answer = answer(user_text, sum(1 for k, _ in self.calls if k == kind))
        return answer, {}


def between(text):
    return text.split("---\n", 1)[1].split("\n---", 1)[0]


def page(root, draft, draft2, blocks, heads):
    render, a, b, layout = root / "page.png", root / "a.txt", root / "b.txt", root / "a.json"
    render.write_bytes(IMAGE)
    a.write_text(draft, encoding="utf-8")
    b.write_text(draft2, encoding="utf-8")
    layout.write_text(json.dumps({"lines": [
        {"text": text, "boundingBox": box, "blockLabel": label, "blockOrder": n}
        for n, (label, text, box) in enumerate(blocks)]}, ensure_ascii=False), encoding="utf-8")
    job = pp.PageJob(579, render, a, layout, b, root / "page-0579.json", root / "page-0579.md")
    args = pp.build_parser().parse_args([str(root), str(root), str(root), "--backend", "packet"])
    args.prefer_engine, args.fallback_engine, args.furniture, args.profile_data = "A", "A", frozenset(), None
    args.profile_sha, args.variant_rulings, args.variant_rulings_sha = "", {}, ""
    args.variant_engine, args.stale_pair_classes = None, []
    args.line_heads = heads
    return job, args


def run(job, args, client):
    with mock.patch.object(pp, "block_tiles", return_value=[]), mock.patch.object(pp, "column_reach", return_value=1):
        record = pp.proofread_page(job, client, args)
    return record, job.out_md.read_text(encoding="utf-8")


class HeadsOnlyPageTests(unittest.TestCase):
    def test_a_page_of_folios_and_the_banxin_alone_is_sealed_blank_with_a_doubt(self):
        with tempfile.TemporaryDirectory() as tmp:
            job, args = page(Path(tmp), "253\n579", "廣甫通志卷二百二十四 海防二(152,170),(841,900)", FOLIOS, HEADS)
            client = Fake()
            record, text = run(job, args, client)
            self.assertEqual((client.calls, text, record["mode"]), ([], "", "blank-page"))
            self.assertEqual([d["kind"] for d in record["doubts"]], ["heads-only-page"])
            self.assertIn("廣甫通志卷二百二十四 海防二", record["doubts"][0]["detail"])
            self.assertFalse(record["auditorClean"])
            self.assertEqual(record["lineHeadsDropped"][0]["engine"], "B")
            expect = {**pp.sealed_inputs(job), **pp.decision_provenance(args)}
            self.assertEqual(pp.validate_completion(job, expect), (True, "current"))

    def test_the_banxin_read_twice_on_a_map_leaf_goes_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            heads = {"stems": ["南海縣志"], "centres": {}}
            draft2 = "南海縣志卷之四圖二(155,125),(836,451)\n南海縣志卷之四圖二(155,568),(836,898)"
            folios = [("number", "274", FOLIOS[0][2]), ("number", "103", FOLIOS[1][2])]
            job, args = page(Path(tmp), "274\n103", draft2, folios, heads)
            record, text = run(job, args, Fake())
            self.assertEqual((text, record["mode"]), ("", "blank-page"))
            self.assertEqual(len(record["lineHeadsDropped"][0]["lines"]), 2)

    def test_a_page_with_text_beside_its_banxin_is_merged_as_before(self):
        body = "天地玄黃宇宙洪荒日月盈昃辰宿列張"
        with tempfile.TemporaryDirectory() as tmp:
            blocks = [("text", body, [0.2, 0.1, 0.6, 0.8]), *FOLIOS]
            job, args = page(Path(tmp), f"{body}\n253\n579", f"{body}\n廣東通志卷二 海防二", blocks, HEADS)
            record, text = run(job, args, Fake(format=lambda u, n: between(u)))
            self.assertNotEqual(record["mode"], "blank-page")
            self.assertIn(body, text)
            self.assertNotIn("heads-only-page", [d["kind"] for d in record["doubts"]])
            self.assertNotIn("廣東通志", text)

    def test_without_a_measured_banxin_the_page_is_left_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            job, args = page(Path(tmp), "253\n579", "廣甫通志卷二百二十四 海防二", FOLIOS, {})
            with mock.patch.object(pp, "block_tiles", return_value=[]), \
                    mock.patch.object(pp, "column_reach", return_value=1):
                try:
                    record = pp.proofread_page(job, Fake(format=lambda u, n: between(u)), args)
                except Exception:
                    return
            self.assertNotIn("heads-only-page", [d["kind"] for d in record.get("doubts") or []])


if __name__ == "__main__":
    unittest.main()
