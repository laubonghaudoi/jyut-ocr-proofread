"""What the delivered text must not carry, taken out of the repaired book at
the finish (finish_book.py's third step, before the page markers go, so that
final.md and its scan-marked copy X.md are made from the same text): an OCR
loop that reached the text (repeated_passages) and a digitising library's
watermark and stamps (library_stamps).  Every cut is kept in
finish/residue.json and listed in doubts.md, with its page; nothing else of
the text is touched.

Loops.  A passage written back to back REPEAT_MIN_COPIES times or more, each
copy REPEAT_UNIT_MIN to REPEAT_UNIT_MAX characters and REPEAT_MIN_CHARS or
more in all, outside a table: every copy after the first goes.  Phase 3 cuts
the loops it can see in engine B's reply before it merges (furniture.py,
find_loops); this catches what got past it.  Measured on the 4,135 delivered
texts of a library built with this skill (2026-12-10): 278 such repetitions
in 170 books, 292,703 characters past the first copies - a passage of 64
characters 45 times, of 109 characters 32 times, of 1,700 characters almost
four times - and of the 80 read, every one an engine's loop (a speech, a
roster, a page of a table of contents written again and again), none a
printed repetition.  Two copies are not cut: a caption the text then
repeats, a document printed twice, a note quoted again are all printed
(775 such pairs of 200 characters or more in the same texts).  A unit is
the shortest that repeats: a run of one or a few characters (□□□, 〇〇〇,
leader dots, a column of 同右) is no passage and is left alone, as is a
table (HTML or pipe rows: a printed table repeats its rows) and anything
across a page marker.

Stamps.  Scans from a library's digitised copies carry its watermark on
every page, 「由國家圖書館數位化、典藏」 (the word 數位化 is the library's,
not the book's), and its stamps: the owner's (國立中央圖書館臺灣分館,
臺灣省立臺北師範專科學校圖書館), the date bought or given (中華民國玖拾叁年
捌月貳柒日購買), 教育部補助, a ministry's 資料供應中心, the call number
labels (書碼, 登錄號碼) and the borrowing slip (借閱圖書以二星期為限).  In
the same 4,135 texts the watermark stood 335 times in 326 books, and 435
lines made only of such stamps in 296 books; every one of the 124 lines of
a library's name alone that were read stood beside a call number label or a
stamp's date, or alone between two paragraphs - none a heading or a
publisher's line of the book.  The watermark goes wherever it stands; a
stamp only as a whole line (with its numerals and marks), at least one of
its words a library's, a purchase's or a grant's (STAMP_STRONG), never in a
table.  A line that holds a stamp and anything else stays: the person sees
the book's text, never a guess at where a stamp ends.
"""

from __future__ import annotations

import re
from typing import Any

from jyut_ocr.core.ocr_markdown import PAGE_MARKER_RE, SCAN_MARK_RE

REPEAT_UNIT_MIN = 50
REPEAT_UNIT_MAX = 8000
REPEAT_MIN_COPIES = 3
REPEAT_MIN_CHARS = 300
# The characters of a unit that must be text (CJK, letters or figures): a
# unit of marks, dots and spaces is a leader, not a passage.
REPEAT_TEXT_MIN = 20
PROBE = 16
STEP = 4
TRIES = 16
TABLE_LINE = re.compile(r"^[ \t]*\|")
TABLE_TAG = re.compile(r"</?t(?:able|r|d|h|body|head)\b", re.I)
WORD = re.compile(r"[\w㐀-鿿\U00020000-\U0003ffff]")

FIGURES = "零〇一二三四五六七八九十廿卅壹貳贰叁參叄肆伍陸陆柒捌玖拾佰0-9０-９"
WATERMARK = re.compile(r"由?國?家圖書館數位化(?:[、，,]?典藏)?|由國家圖書館典藏(?:[、，,]?數位化)?")
STAMP_TOKENS = (
    rf"中華民國[{FIGURES}]+年(?:[{FIGURES}]+月)?(?:[{FIGURES}]+日)?[，、]?(?:購買|貯買|購置|贈送|贈|入藏|登記)",
    r"(?:民國)?[0-9０-９]{2,3}年度?教育部補助", r"教育部補助",
    r"國家圖書館籍?", r"國立中央圖書館(?:[台臺]灣分館)?", r"國立[台臺]灣圖書館", r"[台臺]灣省立?圖書館",
    r"(?:[臺台]灣)?省立[臺台]北師範專科學校圖書館", r"省[立北]?[臺台]?北?師(?:院|範學院)圖書館",
    r"(?:國防部)?總政(?:治)?(?:作)?戰部資料供應中心", r"資料供應中心",
    rf"中華民國[{FIGURES}]+年(?:[{FIGURES}]+月)?(?:[{FIGURES}]+日)?",
    r"借閱圖書以[一二三四兩]星期為限", r"請勿圈點[、，]?評註[、，]?污損[、，]?折角",
    r"設有[缺映][頁貢真貫]情事時?[，。]?請[卽即]?[，。]?通知出納員", r"不出借",
    r"書[碼码](?:號[碼码])?", r"登[錄記]號[碼码]?", r"總號", r"分類號", r"類碼", r"索書號", r"舊書碼",
    r"購買", r"貯買", r"贈送", r"來源", r"送贈", r"卷次", r"備註", r"注意",
)
STAMP_TOKEN = re.compile("|".join(f"(?:{token})" for token in STAMP_TOKENS))
STAMP_STRONG = re.compile(r"圖書館|資料供應中心|教育部補助|購買|貯買|借閱圖書|圈點[、，]?評註|通知出納員")
STAMP_FILLER = re.compile(rf"[\s{FIGURES}.．·•:：,，、。;；\-—–()（）\[\]［］#*_>+]+")
# A stamp's date on a line of its own, beside a stamp line: in the financial
# figures a date stamp prints (捌拾陸年玖月拾叁日), none of the ordinary ones.
STAMP_DATE = re.compile(r"^中華民國[零〇壹貳贰叁參叄肆伍陸陆柒捌玖拾佰廿卅]+年(?:[零〇壹貳贰叁參叄肆伍陸陆柒捌玖拾廿卅]+月?)?"
                        r"(?:[零〇壹貳贰叁參叄肆伍陸陆柒捌玖拾廿卅]+日?)?$")
# A date in the ordinary figures (中華民國二十四年九月): the book's own - a
# colophon's, a document's - even on the line after a stamp.  Measured on the
# library's texts: one such line followed a library stamp, the printing date
# of the colophon below it.
ORDINARY_DATE = re.compile(r"中華民國[〇零一二三四五六七八九十廿卅0-9０-９]+年")
LINE_MARKUP = re.compile(r"^[ \t]*(?:#{1,6}[ \t]+|[-*+][ \t]+|\d+[.)][ \t]+|>[ \t]*)?")


def _pages(text: str) -> list[tuple[int, int]]:
    """(offset, page) of each page marker in TEXT, in order."""
    out = []
    at = 0
    for line in text.splitlines(keepends=True):
        match = PAGE_MARKER_RE.match(line.rstrip("\r\n"))
        if match:
            out.append((at, int(match.group("page"))))
        at += len(line)
    return out


def _page_at(markers: list[tuple[int, int]], offset: int) -> int | None:
    page = None
    for at, number in markers:
        if at > offset:
            break
        page = number
    return page


def _run_length(text: str, a: int, b: int) -> int:
    """The largest n with text[a:a + n] == text[b:b + n] (a < b)."""
    most = len(text) - b
    if most <= 0:
        return 0
    good, size = 0, 64
    while True:
        size = min(size, most)
        if text[a:a + size] != text[b:b + size]:
            bad = size
            break
        good = size
        if size == most:
            return good
        size *= 2
    while bad - good > 1:
        middle = (good + bad) // 2
        if text[a:a + middle] == text[b:b + middle]:
            good = middle
        else:
            bad = middle
    return good


def _passage(unit: str) -> bool:
    """Whether UNIT may be a loop's passage: text, not a table, no marker."""
    if "<!--" in unit or TABLE_TAG.search(unit) or any(TABLE_LINE.match(line) for line in unit.split("\n")):
        return False
    return len(WORD.findall(unit)) >= REPEAT_TEXT_MIN


def repeated_passages(text: str) -> list[dict[str, Any]]:
    """Each passage TEXT writes back to back (see the module's docstring):
    start (where its first copy begins), period (the copy's length), copies
    (1 + the repeated characters / period, the last copy may be partial)
    and end (where the repetition ends), in order, none overlapping."""
    found: list[dict[str, Any]] = []
    n = len(text)
    i = 0
    while i + PROBE <= n:
        probe = text[i:i + PROBE]
        low, hit = i + 1, None
        for _ in range(TRIES):
            j = text.find(probe, low, min(n, i + REPEAT_UNIT_MAX + PROBE))
            if j < 0:
                break
            period = j - i
            run = _run_length(text, i, j)
            back = 0
            while back < period and i - back - 1 >= 0 and text[i - back - 1] == text[j - back - 1]:
                back += 1
            start, repeated = i - back, run + back
            if repeated >= period:
                # The shortest unit repeating here: a passage's, or a run of
                # one or a few characters (left alone).
                hit = (start, period, repeated)
                break
            low = j + 1
        if hit is None:
            i += STEP
            continue
        start, period, repeated = hit
        end = start + period + repeated
        if (period >= REPEAT_UNIT_MIN and 1 + repeated / period >= REPEAT_MIN_COPIES
                and period + repeated >= REPEAT_MIN_CHARS and _passage(text[start:start + period])
                and (not found or found[-1]["end"] <= start)):
            found.append({"start": start, "period": period, "copies": round(1 + repeated / period, 2),
                          "end": end})
        i = max(i + STEP, end - PROBE + 1) if period >= REPEAT_UNIT_MIN else i + STEP
    return found


def cut_repeated_passages(text: str) -> tuple[str, list[dict[str, Any]]]:
    """TEXT with every copy of each repeated passage after the first cut, and
    one record per cut: page, copies, the characters cut and the passage's
    opening words."""
    markers = _pages(text)
    cuts = []
    out, at = [], 0
    for loop in repeated_passages(text):
        unit = text[loop["start"]:loop["start"] + loop["period"]]
        # A unit that starts with the line break between its copies (the
        # run reaches back to the break before the first copy) counts as a
        # last partial copy the break before the line after the loop: the
        # copy kept takes its break along, so that line keeps a line of its
        # own.  Without it the next page's marker was glued to the kept copy
        # and finalize_page_markers.py refused the book (a gazetteer of 326
        # pages, 2026-12-11: a notice of 185 characters five times, to the
        # page's end), and any other next line was joined to it.
        lead = len(unit) - len(unit.lstrip())
        keep = loop["start"] + lead + loop["period"]
        out.append(text[at:keep])
        cuts.append({"page": _page_at(markers, loop["start"]), "copies": loop["copies"],
                     "unitCharacters": loop["period"], "cutCharacters": loop["end"] - keep,
                     "passage": " ".join(unit.split())[:40]})
        at = loop["end"]
    out.append(text[at:])
    return "".join(out), cuts


def _stamp_line(line: str, strong: bool = True) -> bool:
    """Whether LINE is made only of stamps (STAMP_TOKEN), their numerals and
    marks, with one of STAMP_STRONG unless not STRONG (the line after a
    stamp: 書碼 and 登錄號碼 under the library's name); never a table's."""
    if TABLE_LINE.match(line) or TABLE_TAG.search(line):
        return False
    body = LINE_MARKUP.sub("", line).strip()
    if not body or (strong and not STAMP_STRONG.search(body)) or not STAMP_TOKEN.search(body):
        return False
    if not strong and ORDINARY_DATE.search(body):
        return False
    return not STAMP_FILLER.sub("", STAMP_TOKEN.sub("", body))


def _stamp_date(line: str) -> bool:
    return bool(STAMP_DATE.match(re.sub(r"\s+", "", LINE_MARKUP.sub("", line))))


def _carry_marks(out: list[str], marks: str) -> None:
    """MARKS (the <!-- scan N --> of a line taken out) at the end of the last
    line of OUT that holds text, where the page marks stand (the end of a
    page's last line); on a line of their own when there is none."""
    if not marks:
        return
    for back in range(len(out) - 1, -1, -1):
        line = out[back]
        bare = line.rstrip("\r\n")
        if bare.strip() and not PAGE_MARKER_RE.match(bare):
            out[back] = bare + marks + line[len(bare):]
            return
    out.append(marks + "\n")


def library_stamps(text: str) -> tuple[str, list[dict[str, Any]]]:
    """TEXT without the digitising library's watermark (anywhere outside a
    table) and the lines made only of its stamps - with a stamp's date on a
    line of its own next to one (STAMP_DATE: blank lines between) - and one
    record per cut: page and what went.  Where a whole line goes, the blank
    line after it goes too when one stands before it: paragraphs stay one
    blank line apart.  A page mark (<!-- scan N -->) on a line that goes is
    kept, at the end of the line before (_carry_marks)."""
    out: list[str] = []
    cuts: list[dict[str, Any]] = []
    page = None
    after_stamp = cut = False
    for line in text.splitlines(keepends=True):
        bare = line.rstrip("\r\n")
        if not bare.strip():
            if not (cut and out and not out[-1].strip()):
                out.append(line)
            continue
        cut = False
        marker = PAGE_MARKER_RE.match(bare)
        if marker:
            page = int(marker.group("page"))
            out.append(line)
            after_stamp = False
            continue
        if TABLE_LINE.match(bare) or TABLE_TAG.search(bare):
            out.append(line)
            after_stamp = False
            continue
        marks = "".join(m.group(0) for m in SCAN_MARK_RE.finditer(bare))
        plain = SCAN_MARK_RE.sub("", bare)
        if _stamp_line(plain, strong=not after_stamp) or (after_stamp and _stamp_date(plain)):
            # A stamp's date just before it, on a line of its own, goes too.
            back = len(out) - 1
            while back >= 0 and not out[back].strip():
                back -= 1
            if back >= 0 and not PAGE_MARKER_RE.match(out[back].rstrip("\r\n")):
                before = out[back].rstrip("\r\n")
                if _stamp_date(SCAN_MARK_RE.sub("", before)):
                    cuts.append({"page": page, "kind": "stamp", "text": SCAN_MARK_RE.sub("", before).strip()})
                    del out[back:back + 2 if back + 1 < len(out) and not out[back + 1].strip() else back + 1]
                    _carry_marks(out, "".join(m.group(0) for m in SCAN_MARK_RE.finditer(before)))
            cuts.append({"page": page, "kind": "stamp", "text": plain.strip()})
            _carry_marks(out, marks)
            after_stamp = cut = True
            continue
        after_stamp = False
        if WATERMARK.search(plain):
            left = WATERMARK.sub("", bare)
            cuts.append({"page": page, "kind": "watermark",
                         "text": " ".join(m.group(0) for m in WATERMARK.finditer(plain))})
            if not LINE_MARKUP.sub("", SCAN_MARK_RE.sub("", left)).strip():
                _carry_marks(out, marks)
                cut = True
                continue
            line = left.rstrip() + line[len(bare):]
        out.append(line)
    return "".join(out), cuts


def clean(text: str) -> tuple[str, dict[str, list[dict[str, Any]]]]:
    """TEXT (the repaired book, with its page markers) with its loops and the
    library's stamps taken out, and what was taken: {"loops": [...],
    "stamps": [...]}."""
    text, loops = cut_repeated_passages(text)
    text, stamps = library_stamps(text)
    return text, {"loops": loops, "stamps": stamps}
