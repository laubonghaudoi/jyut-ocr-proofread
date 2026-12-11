"""A page transcribed from one engine's draft, where the writer answers
nothing with the draft as its hint, is asked once more with the image alone,
and a doubt says so (pipeline._transcribe_page).  Shape from 廣州大典
GZDD011526001 p.405 (2026-12-10, 廣韻, two leaves of small dense type):
engine B's reply failed (HTTP 500), engine A read 56 characters, wrote
「鵲 鳥」 501 times, then read the lower leaf; with that draft as its hint the
writer spent every effort rung's tokens reasoning and answered nothing, on
every retry ("writer returned empty output"), and the book could not finish.

Synthetic pages and a fake client only: no model, no OCR engine, no network."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import proofread_pages as pp  # noqa: E402

IMAGE = b"synthetic page image bytes, no visual accuracy claim"
TEXT = ("天地玄黃宇宙洪荒日月盈昃辰宿列張寒來暑往秋收冬藏閏餘成歲律呂調陽雲騰致雨露結為霜金生麗水"
        "玉出崑岡劍號巨闕珠稱夜光果珍李柰菜重芥薑海鹹河淡鱗潛羽翔龍師火帝鳥官人皇始制文字乃服衣裳"
        "推位讓國有虞陶唐弔民伐罪周發殷湯坐朝問道垂拱平章愛育黎首臣伏戎羌遐邇一體率賓歸王鳴鳳在竹"
        "白駒食場化被草木賴及萬方蓋此身髮四大五常恭惟鞠養豈敢毀傷女慕貞潔男效才良知過必改得能莫忘"
        "罔談彼短靡恃己長信使可覆器欲難量墨悲絲染詩讚羔羊景行維賢克念作聖德建名立形端表正空谷傳聲")
HEAD, TAIL = TEXT[:56], TEXT[56:]
LOOPED = f"{HEAD}\n" + "鵲\n鳥\n" * 300 + TAIL


class Writer:
    """The writer: WITH_HINT is its answer when the prompt holds a draft,
    BARE its answer to the image alone."""
    model, effort = "fake", None

    def __init__(self, with_hint, bare):
        self.with_hint, self.bare, self.prompts = with_hint, bare, []

    def ask_answering(self, system, user_text, image, max_tokens, kind="other", **_):
        if kind == "census":
            return "符號：0\n形狀：無", {}
        if kind == "writer":
            self.prompts.append(user_text)
            return (self.with_hint if "OCR 底稿" in user_text else self.bare), {}
        return "", {}


def page(root, draft):
    render, a, layout = root / "page.png", root / "a.txt", root / "a.json"
    render.write_bytes(IMAGE)
    a.write_text(draft, encoding="utf-8")
    layout.write_text(json.dumps({"lines": [
        {"text": line, "boundingBox": [0.1, 0.1, 0.8, 0.8], "blockLabel": "text", "blockOrder": 0}
        for line in draft.split("\n") if line]}, ensure_ascii=False), encoding="utf-8")
    job = pp.PageJob(405, render, a, layout, None, root / "page-0405.json", root / "page-0405.md",
                     missing_engine="B")
    args = pp.build_parser().parse_args([str(root), str(root), str(root), "--backend", "packet"])
    args.prefer_engine, args.fallback_engine, args.furniture, args.profile_data = "A", "A", frozenset(), None
    args.profile_sha, args.variant_rulings, args.variant_rulings_sha = "", {}, ""
    args.variant_engine, args.stale_pair_classes = None, []
    args.line_heads = {}
    return job, args


def run(job, args, client):
    with mock.patch.object(pp, "block_tiles", return_value=[]), mock.patch.object(pp, "column_reach", return_value=1):
        record = pp.proofread_page(job, client, args)
    return record, job.out_md.read_text(encoding="utf-8")


class WriterWithoutHintTests(unittest.TestCase):
    def test_an_empty_answer_with_the_hint_is_asked_again_with_the_image_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            job, args = page(Path(tmp), LOOPED)
            client = Writer("", TEXT)
            record, text = run(job, args, client)
            self.assertEqual(len(client.prompts), 2)
            self.assertIn("鵲\n鳥\n鵲", client.prompts[0])
            self.assertNotIn("OCR 底稿", client.prompts[1])
            self.assertEqual(record["mode"], "transcribe")
            self.assertIn(TEXT, text)
            kinds = [d["kind"] for d in record["doubts"]]
            self.assertIn("transcribed-without-hint", kinds)
            self.assertIn("engine-draft-missing", kinds)
            self.assertFalse(record["auditorClean"])
            expect = {**pp.sealed_inputs(job), **pp.decision_provenance(args)}
            self.assertEqual(pp.validate_completion(job, expect), (True, "current"))

    def test_an_answer_with_the_hint_is_taken_as_before(self):
        with tempfile.TemporaryDirectory() as tmp:
            job, args = page(Path(tmp), f"{HEAD}\n{TAIL}")
            client = Writer(TEXT, "")
            record, text = run(job, args, client)
            self.assertEqual(len(client.prompts), 1)
            self.assertNotIn("transcribed-without-hint", [d["kind"] for d in record["doubts"]])
            self.assertIn(TEXT, text)

    def test_nothing_either_way_still_fails_the_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            job, args = page(Path(tmp), LOOPED)
            client = Writer("", "")
            with self.assertRaisesRegex(pp.ProofreadError, "writer returned empty output"):
                run(job, args, client)
            self.assertEqual(len(client.prompts), 2)
            self.assertFalse(job.out_md.exists())


if __name__ == "__main__":
    unittest.main()
