"""版心 (the fold strip of a woodblock leaf) found by place and recurrence and taken
out of both engines' readings before the merge (furniture.measure_line_heads,
strip_line_heads).  Shapes from 廣州大典 (2026-12-09): 漫堂墨品 (翠琅玕館叢書),
粵東文海, (康熙)廣東通志."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from jyut_ocr.proofread import furniture as F  # noqa: E402
from jyut_ocr.proofread.core import CJK, load_blocks  # noqa: E402


def line(text: str, box: list[float], label: str = "vertical_text") -> dict:
    return {"text": text, "boundingBox": box, "blockLabel": label, "blockOrder": 1}


def write_book(folder: Path, pages: list[list[dict]]) -> list[Path]:
    paths = []
    for n, lines in enumerate(pages, 1):
        path = folder / f"page-{n:04d}.json"
        path.write_text(json.dumps({"lines": lines}, ensure_ascii=False), encoding="utf-8")
        (folder / f"page-{n:04d}.txt").write_text("\n".join(x["text"] for x in lines), encoding="utf-8")
        paths.append(path)
    return paths


# Two leaves a page, centre line at 0.50: a right half (0.51-0.81), the 版心 on
# the line, a left half (0.19-0.49); the reprint's margin at 0.93.
def leaf_page(n: int, title_line: str = "漫堂墨品", body_before: str = "觀妙齋墨一面吳肇一製㫄萬曆壬子楷書漱金嵌珠") -> list[dict]:
    numbers = "〇一二三四五六七八九十"
    return [
        line("廣州大典第十一輯·翠琅玕館叢書", [0.93, 0.15, 0.02, 0.4], "header"),
        line("玄蟬露一面精一齋藏上辛亥楷書漱金重二錢四分\n來喜閣製墨下覺我方印萬曆巳未楷書墨首兩面盤", [0.70, 0.13, 0.11, 0.33]),
        line(f"九玄三極一面建元二字楷書式甚奇古重一錢八分\n{body_before}\n{title_line}\n{numbers[n]}翠琅玕館叢書",
             [0.488, 0.13, 0.20, 0.33]),
        line("重二錢四分", [0.452, 0.13, 0.025, 0.08]),
        line("玄玉一面吳雲卿珍藏八分書重三錢六分\n靑藜光一面蘊眞閣藏歙方林宗製上爲朱太史先生", [0.19, 0.13, 0.25, 0.33]),
    ]


class BanxinTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_measures_title_and_series_stems_and_centres(self) -> None:
        pages = [leaf_page(1, title_line="濠堂墨品"), leaf_page(2), leaf_page(3)]
        heads = F.measure_line_heads(write_book(self.folder, pages))
        self.assertEqual(heads["stems"], ["漫堂墨品", "翠琅玕館"])   # 濠堂墨品 is a misread of the one title
        self.assertAlmostEqual(heads["centres"]["1"], 0.5, places=2)

    def test_strips_the_banxin_at_a_block_end_and_keeps_the_body(self) -> None:
        paths = write_book(self.folder, [leaf_page(1, title_line="濠堂墨品"), leaf_page(2), leaf_page(3)])
        heads = F.measure_line_heads(paths)
        blocks = load_blocks(paths[0])
        draft = paths[0].with_suffix(".txt").read_text(encoding="utf-8")
        draft2 = "觀妙齋墨一面吳肇一製㫄萬曆壬子楷書漱金嵌珠\n一翠琅玕館叢書\n重二錢四分"
        out = F.strip_line_heads(blocks, draft, draft2, heads, scan_page=1)
        self.assertEqual([d["lines"] for d in out["dropped"]], [["濠堂墨品", "一翠琅玕館叢書"], ["一翠琅玕館叢書"]])
        self.assertNotIn("一翠琅玕館叢書", out["draft"])
        self.assertNotIn("濠堂墨品", out["draft"])
        self.assertIn("嵌珠", out["draft"])
        self.assertIn("重二錢四分", out["draft"])
        self.assertEqual(CJK("".join(b["text"] for b in out["blocks"])), CJK(out["draft"]))
        self.assertEqual(out["draft2"], "觀妙齋墨一面吳肇一製㫄萬曆壬子楷書漱金嵌珠\n重二錢四分")

    def test_a_short_last_line_of_the_body_before_the_banxin_stays(self) -> None:
        paths = write_book(self.folder, [leaf_page(n, body_before="決遣") for n in (1, 2, 3)])
        heads = F.measure_line_heads(paths)
        out = F.strip_line_heads(load_blocks(paths[1]), paths[1].with_suffix(".txt").read_text(encoding="utf-8"),
                                 None, heads, scan_page=2)
        self.assertEqual(out["dropped"][0]["lines"], ["漫堂墨品", "二翠琅玕館叢書"])
        self.assertIn("決遣", out["draft"])

    def test_juan_title_at_the_leaf_edge_and_a_display_title_stay(self) -> None:
        pages = [leaf_page(n) for n in (1, 2, 3)]
        # The 卷端 title opens the right half's first column; the book's title in
        # display type on a title leaf: neither is on the centre line.
        pages[0].insert(1, line("漫堂墨品卷一", [0.79, 0.13, 0.025, 0.12]))
        pages[0].insert(1, line("漫堂墨品", [0.60, 0.14, 0.12, 0.29]))
        paths = write_book(self.folder, pages)
        heads = F.measure_line_heads(paths)
        draft = paths[0].with_suffix(".txt").read_text(encoding="utf-8")
        out = F.strip_line_heads(load_blocks(paths[0]), draft, "漫堂墨品卷一\n漫堂墨品", heads, scan_page=1)
        texts = [b["text"] for b in out["blocks"]]
        self.assertIn("漫堂墨品卷一", texts)
        self.assertIn("漫堂墨品", texts)
        self.assertEqual(out["draft2"], "漫堂墨品卷一\n漫堂墨品")   # one 卷 number, or none: kept

    def test_engine_b_line_with_juan_and_leaf_numbers_goes(self) -> None:
        paths = write_book(self.folder, [leaf_page(n) for n in (1, 2, 3)])
        heads = F.measure_line_heads(paths)
        out = F.strip_line_heads([], "", "漫堂墨品卷一勅七\n正文", heads, scan_page=1)
        self.assertEqual(out["draft2"], "正文")

    def test_thin_centre_blocks_go_once_the_page_has_its_banxin(self) -> None:
        def page(n: int) -> list[dict]:
            return [
                line("盧崇峻\n遼東人生員康熙三年以兵部右侍", [0.70, 0.14, 0.11, 0.30]),
                line("廣東通志卷十三", [0.49, 0.14, 0.03, 0.19]),
                line("職官上", [0.50, 0.27, 0.02, 0.05]),
                line("聖", [0.49, 0.35, 0.02, 0.02]),
                line("劉秉篚\n遼東人", [0.20, 0.14, 0.26, 0.31]),
            ]
        paths = write_book(self.folder, [page(n) for n in (1, 2, 3, 4)])
        heads = F.measure_line_heads(paths)
        self.assertEqual(heads["stems"], ["廣東通志"])
        out = F.strip_line_heads(load_blocks(paths[0]), paths[0].with_suffix(".txt").read_text(encoding="utf-8"),
                                 None, heads, scan_page=1)
        self.assertEqual(sorted(x for d in out["dropped"] for x in d["lines"]), sorted(["廣東通志卷十三", "職官上", "聖"]))
        self.assertIn("遼東人", out["draft"])

    def test_a_line_printed_twice_is_cut_from_its_own_block(self) -> None:
        # A 目錄 heading at the leaf's edge and the 版心 that repeats it: the 版心's
        # copy is cut, the heading stays, and the page text still matches its blocks.
        def page(n: int) -> list[dict]:
            return [
                line("揚皆德風也以故屬吏亦樂擾咸相戒言無忍負長\n者長者今且以述職行矣天子異日儻親問太守", [0.51, 0.12, 0.30, 0.33]),
                line("粤東文海卷二十二序圭", [0.49, 0.12, 0.03, 0.26]),
                line("粵東文海卷二十三目錄", [0.81, 0.56, 0.02, 0.15]),
                line("懷惠祠集序", [0.70, 0.56, 0.02, 0.10]),
                line("粵東文海卷二十三目錄", [0.49, 0.56, 0.03, 0.26]),
                line("饒平縣志序\n送李少偕令嘉興序", [0.20, 0.56, 0.25, 0.33]),
            ]
        paths = write_book(self.folder, [page(n) for n in (1, 2, 3)])
        heads = F.measure_line_heads(paths)
        blocks = load_blocks(paths[0])
        out = F.strip_line_heads(blocks, paths[0].with_suffix(".txt").read_text(encoding="utf-8"), None, heads, scan_page=1)
        self.assertEqual([d["block"] for d in out["dropped"]], [1, 4])
        self.assertEqual(out["draft"].count("粵東文海卷二十三目錄"), 1)
        self.assertEqual(CJK("".join(b["text"] for b in out["blocks"])), CJK(out["draft"]))

    def test_engine_b_reading_of_each_banxin_goes_with_its_own_leaf_number(self) -> None:
        def page(n: int) -> list[dict]:
            return [
                line("勅朕受命子人義兼君父思致可封\n之間自有萬邦幾將二紀而刑政或\n粵東文海卷一\n勅\n三", [0.49, 0.12, 0.32, 0.33]),
                line("故一切還州將矯其弊卿等至彼明\n中外爲隔唯以億兆爲憂頃以天下", [0.17, 0.12, 0.31, 0.33]),
            ]
        paths = write_book(self.folder, [page(n) for n in (1, 2, 3)])
        heads = F.measure_line_heads(paths)
        draft2 = "粤東文海卷之一\n勅朕受命子人義兼君父思致可封之間自有萬邦\n粤東文海卷一敕老\n故一切還州將矯其弊"
        out = F.strip_line_heads(load_blocks(paths[0]), paths[0].with_suffix(".txt").read_text(encoding="utf-8"),
                                 draft2, heads, scan_page=1)
        self.assertEqual(out["dropped"][0]["lines"], ["粵東文海卷一", "勅", "三"])
        # Its leaf number misread (老) and 敕 for 勅: still engine B's reading of
        # that 版心; the 卷端 title (卷之一) is not.
        self.assertEqual(out["draft2"], "粤東文海卷之一\n勅朕受命子人義兼君父思致可封之間自有萬邦\n故一切還州將矯其弊")

    def test_no_banxin_no_change(self) -> None:
        pages = [[line("余性嗜墨向於黃州得三十六丸", [0.2, 0.1, 0.6, 0.3])] for _ in range(4)]
        self.assertEqual(F.measure_line_heads(write_book(self.folder, pages)), {})

    def test_draft_that_cannot_be_matched_leaves_engine_a_alone(self) -> None:
        paths = write_book(self.folder, [leaf_page(n) for n in (1, 2, 3)])
        heads = F.measure_line_heads(paths)
        blocks = load_blocks(paths[0])
        out = F.strip_line_heads(blocks, "不相干嘅文字", None, heads, scan_page=1)
        self.assertEqual(out["draft"], "不相干嘅文字")
        self.assertEqual(out["dropped"], [])


if __name__ == "__main__":
    unittest.main()
