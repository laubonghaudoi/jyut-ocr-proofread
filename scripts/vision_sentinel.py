#!/usr/bin/env python3
"""Vision as a sentinel beside PaddleOCR-VL: page-level checks, not a second reading.

Engine B (HunyuanOCR) reads every page again and the proofreader adjudicates the
differences.  Apple Vision cannot do that job on historical Chinese: on the 1853
Bonney phrasebook it recovered 17% of the characters PaddleOCR-VL read, so a
character-level comparison would ask the agent about the sentinel's own misses.
What it does catch, cheaply and independently, is everything at the page level:

    possible-hallucination  Vision sees (almost) no text, Paddle produced a lot
    dropped-content         Paddle's draft recovers little of the Latin Vision read
    much-shorter            Paddle's draft is under half of what Vision read
    repeated-run            Paddle repeated a run of 20+ characters (a reading loop)
    missing-draft           a rendered page lacks one or both drafts

Nothing here edits a page: the report says which pages to look at, and the
agent's ruling (or a doubt) still comes from the image and the skill's rules.

Usage:
    python3 scripts/vision_sentinel.py BOOK [--paddle DIR] [--vision DIR]
                                    [--renders DIR] [--report PATH]
                                    [--markdown PATH] [--min-ink FRACTION]

Exit 0 when the report is written; 2 on a usage or input error.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import re
import sys
from pathlib import Path

SCHEMA_VERSION = 2
DEFAULT_PADDLE = "ocr-paddle"
DEFAULT_VISION = "ocr-vision"
BLANK_VISION_CHARS = 8       # Vision found almost nothing on the page
HALLUCINATION_PADDLE_CHARS = 120   # ... yet Paddle wrote a page of text
LOW_INK = 0.004              # fraction of ink under which a page is faint/blank
LATIN_RECALL = 0.65          # Paddle must recover this share of the Latin letters Vision read
LATIN_FLOOR = 60             # ... on a page with at least this many Latin letters
SHORT_RATIO = 0.5            # Paddle below this share of Vision's characters
REPEAT_WINDOW = 20           # characters in a run that must not appear twice
FURNITURE_LABELS = {"header", "footer", "number", "footnote", "aside_text"}

WHITESPACE = re.compile(r"[\s\u3000]+")
CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")


def read_record(directory: Path, scan: int) -> dict | None:
    path = directory / f"page-{scan:04d}.json"
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def load_page(directory: Path, scan: int) -> tuple[str, str] | None:
    """The page's text and the draft's own record, from JSON when it has lines."""
    stem = f"page-{scan:04d}"
    record = read_record(directory, scan)
    if record is not None:
        lines = record.get("lines")
        if isinstance(lines, list) and lines:
            texts = []
            for line in lines:
                if not isinstance(line, dict):
                    continue
                if line.get("furnitureCandidate") in FURNITURE_LABELS:
                    continue
                text = line.get("text")
                if isinstance(text, str):
                    texts.append(text)
            text = "\n".join(texts)
            return text, record.get("engine") or directory.name
    text_path = directory / f"{stem}.txt"
    if text_path.is_file():
        return text_path.read_text(encoding="utf-8", errors="replace"), directory.name
    if record is not None:
        return "", record.get("engine") or directory.name
    return None


def file_sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def draft_signature(directory: Path, scan: int) -> dict[str, str | None]:
    stem = directory / f"page-{scan:04d}"
    return {"jsonSha256": file_sha256(stem.with_suffix(".json")),
            "textSha256": file_sha256(stem.with_suffix(".txt"))}


def validated_report(path: Path, book: Path, paddle_dir: Path,
                     scans: set[int], renders: Path | None = None) -> dict:
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"cannot read Vision sentinel report {path}: {error}") from error
    if not isinstance(report, dict) or report.get("schemaVersion") != SCHEMA_VERSION:
        raise ValueError(f"Vision sentinel report {path} has an unsupported schema")
    try:
        report_book = Path(report["book"]).expanduser().resolve()
        report_paddle = Path(report["summary"]["paddleDirectory"]).expanduser().resolve()
        entries = report["pages"]
    except (KeyError, TypeError) as error:
        raise ValueError(f"Vision sentinel report {path} is incomplete") from error
    if report_book != book.resolve() or report_paddle != paddle_dir.resolve():
        raise ValueError(f"Vision sentinel report {path} belongs to another book or Paddle directory")
    if not isinstance(entries, list):
        raise ValueError(f"Vision sentinel report {path} has no page array")
    by_scan = {}
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("scanPage"), int):
            raise ValueError(f"Vision sentinel report {path} has an invalid page entry")
        by_scan[entry["scanPage"]] = entry
    pages = {}
    for scan in sorted(scans):
        entry = by_scan.get(scan)
        if entry is None:
            raise ValueError(f"Vision sentinel report {path} has no entry for selected page {scan}")
        if entry.get("paddleDraft") != draft_signature(paddle_dir, scan):
            raise ValueError(f"Vision sentinel report {path} is stale for page {scan}; rerun the sentinel")
        if renders is not None:
            render = renders / f"page-{scan:04d}.png"
            if entry.get("renderSha256") != file_sha256(render):
                raise ValueError(f"Vision sentinel report {path} has a stale render for page {scan}; "
                                 "rerun the sentinel")
        flags = entry.get("flags")
        if not isinstance(flags, list) or not all(isinstance(flag, str) for flag in flags):
            raise ValueError(f"Vision sentinel report {path} has invalid flags for page {scan}")
        pages[scan] = {"flags": flags, "reasons": entry.get("reasons") or [],
                       "repeatedRuns": entry.get("repeatedRuns") or []}
    return {"sha256": file_sha256(path), "pages": pages}


def normalise(text: str) -> str:
    return WHITESPACE.sub("", text)


def latin_letters(text: str) -> Counter:
    return Counter("".join(letter for letter in text.lower() if "a" <= letter <= "z"))


def repeated_run_detail(text: str) -> dict | None:
    compact = normalise(text)
    if len(compact) < REPEAT_WINDOW * 2:
        return None
    seen: dict[str, int] = {}
    for start in range(len(compact) - REPEAT_WINDOW + 1):
        window = compact[start:start + REPEAT_WINDOW]
        previous = seen.get(window)
        if previous is not None and start >= previous + REPEAT_WINDOW:
            detail = {"window": window, "adjacent": False,
                      "compactOffsets": [previous, start]}
            length = start - previous
            candidate = compact[previous:start]
            if compact[start:start + length] == candidate:
                detail.update(adjacent=True, text=candidate, characters=len(candidate))
            return detail
        seen.setdefault(window, start)
    return None


def repeated_run(text: str) -> str | None:
    """A run of REPEAT_WINDOW characters that appears twice in the page, if any."""
    detail = repeated_run_detail(text)
    return detail["window"] if detail else None


def block_repeats(record: dict | None) -> list[dict]:
    if not record or not isinstance(record.get("lines"), list):
        return []
    found = []
    for index, line in enumerate(record["lines"]):
        if not isinstance(line, dict) or not isinstance(line.get("text"), str):
            continue
        detail = repeated_run_detail(line["text"])
        if detail:
            found.append({"lineIndex": index, "blockOrder": line.get("blockOrder"),
                          "blockLabel": line.get("blockLabel"),
                          "boundingBox": line.get("boundingBox"), **detail})
    return found


def ink_fraction(render: Path) -> float | None:
    try:
        from PIL import Image, ImageStat
    except ImportError:
        return None
    try:
        with Image.open(render) as image:
            grey = image.convert("L")
            grey.thumbnail((400, 400))
            histogram = grey.histogram()
            total = sum(histogram)
            dark = sum(count for level, count in enumerate(histogram) if level < 160)
    except (OSError, ValueError):
        return None
    return (dark / total) if total else None


def scan_number(directory: Path, suffixes: tuple[str, ...] = (".json", ".txt")) -> list[int]:
    pages = set()
    for suffix in suffixes:
        for path in directory.glob(f"page-*{suffix}"):
            match = re.fullmatch(rf"page-(\d{{4,}})\{suffix}", path.name)
            if match:
                pages.add(int(match.group(1)))
    return sorted(pages)


def survey_blanks(book: Path) -> set[int]:
    path = book / "survey-report.json"
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    if not isinstance(report, dict):
        return set()
    blanks: set[int] = set()
    for entry in report.get("blank_pages") or []:
        if isinstance(entry, dict):
            value = entry.get("scanPage") or entry.get("page")
        else:
            value = entry
        if isinstance(value, int):
            blanks.add(value)
    return blanks


def classify(scan: int, paddle: tuple[str, str] | None, vision: tuple[str, str] | None,
             ink: float | None, blank_expected: bool, min_ink: float,
             paddle_record: dict | None = None) -> dict:
    flags: list[str] = []
    reasons: list[str] = []
    detail: dict = {"scanPage": scan}
    if paddle is None or vision is None:
        missing = "PaddleOCR-VL" if paddle is None else "Apple Vision"
        other = vision[0] if paddle is None and vision else paddle[0] if paddle else ""
        detail.update(paddleChars=len(normalise(paddle[0])) if paddle else None,
                      visionChars=len(normalise(vision[0])) if vision else None,
                      ink=ink, flags=["missing-draft"],
                      reasons=[f"{missing} has no draft for this page; "
                               f"the other engine read {len(normalise(other))} characters"])
        return detail
    p_text = paddle[0] if paddle else ""
    v_text = vision[0] if vision else ""
    p_compact, v_compact = normalise(p_text), normalise(v_text)
    p_cjk = len(CJK.findall(p_compact))
    v_cjk = len(CJK.findall(v_compact))
    p_letters, v_letters = latin_letters(p_compact), latin_letters(v_compact)
    shared = sum((p_letters & v_letters).values())
    coverage = shared / sum(v_letters.values()) if sum(v_letters.values()) else None
    detail.update(paddleChars=len(p_compact), visionChars=len(v_compact),
                  paddleCjk=p_cjk, visionCjk=v_cjk, ink=ink,
                  latinLetters=sum(v_letters.values()),
                  latinRecall=None if coverage is None else round(coverage, 3))

    empty_page = []
    if blank_expected:
        empty_page.append("the survey calls this page blank")
    if ink is not None and ink < min_ink:
        empty_page.append(f"ink {ink:.4f} is under {min_ink}")
    if len(v_compact) <= BLANK_VISION_CHARS:
        empty_page.append(f"Vision found only {len(v_compact)} characters")
    if empty_page and len(p_compact) >= HALLUCINATION_PADDLE_CHARS:
        flags.append("possible-hallucination")
        reasons.append("; ".join(empty_page) + f", yet Paddle wrote {len(p_compact)} characters")
    if (coverage is not None and sum(v_letters.values()) >= LATIN_FLOOR
            and coverage < LATIN_RECALL):
        flags.append("dropped-content")
        reasons.append(f"Paddle recovers only {coverage:.0%} of the "
                       f"{sum(v_letters.values())} Latin letters Vision read")
    if len(v_compact) >= 200 and len(p_compact) < SHORT_RATIO * len(v_compact):
        flags.append("much-shorter")
        reasons.append(f"Paddle read {len(p_compact)} characters where Vision read {len(v_compact)}")
    repeat = repeated_run_detail(p_text)
    if repeat:
        flags.append("repeated-run")
        reasons.append(f"Paddle repeated the run {repeat['window']!r}")
        repeats = block_repeats(paddle_record)
        detail["repeatedRuns"] = repeats or [repeat]
    detail.update(flags=flags, reasons=reasons)
    return detail


def write_markdown(target: Path, book: Path, pages: list[dict], summary: dict) -> None:
    lines = ["# Vision sentinel", "",
             f"Book: `{book}`  ",
             f"Pages: {summary['pages']}  flagged: {summary['flagged']}", "",
             "| page | flags | Paddle chars | Vision chars | Latin recall | ink | why |",
             "|---:|---|---:|---:|---:|---:|---|"]
    for page in pages:
        if not page["flags"]:
            continue
        ink = page.get("ink")
        recall = page.get("latinRecall")
        paddle_chars = page.get("paddleChars")
        vision_chars = page.get("visionChars")
        lines.append("| {scan} | {flags} | {p} | {v} | {recall} | {ink} | {why} |".format(
            scan=page["scanPage"], flags=", ".join(page["flags"]),
            p="" if paddle_chars is None else paddle_chars,
            v="" if vision_chars is None else vision_chars,
            recall="" if recall is None else f"{recall:.2f}",
            ink="" if ink is None else f"{ink:.4f}",
            why="; ".join(page["reasons"]).replace("|", "/")))
    lines += ["", "Nothing here is a transcription: every flag says look at the image and rule.",
              "A flag that the image does not confirm is a doubt, not an edit.", ""]
    target.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Page-level Vision sentinel beside PaddleOCR-VL drafts.")
    parser.add_argument("book", type=Path, help="book work directory (holds ocr-paddle/ and ocr-vision/)")
    parser.add_argument("--paddle", type=Path, help=f"engine A's drafts (default BOOK/{DEFAULT_PADDLE})")
    parser.add_argument("--vision", type=Path, help=f"Vision's drafts (default BOOK/{DEFAULT_VISION})")
    parser.add_argument("--renders", type=Path, help="rendered pages, for the ink estimate (default BOOK/renders)")
    parser.add_argument("--report", type=Path, help="JSON report (default BOOK/reports/vision-sentinel.json)")
    parser.add_argument("--markdown", type=Path, help="readable report (default BOOK/vision-sentinel.md)")
    parser.add_argument("--min-ink", type=float, default=LOW_INK,
                        help=f"ink fraction under which a page counts as faint (default {LOW_INK})")
    options = parser.parse_args(argv)

    book = options.book.expanduser().resolve()
    if not book.is_dir():
        print(f"ERROR: not a book directory: {book}", file=sys.stderr)
        return 2
    paddle_dir = (options.paddle or book / DEFAULT_PADDLE).expanduser().resolve()
    vision_dir = (options.vision or book / DEFAULT_VISION).expanduser().resolve()
    for label, directory in (("PaddleOCR-VL", paddle_dir), ("Apple Vision", vision_dir)):
        if not directory.is_dir():
            print(f"ERROR: no {label} draft directory: {directory}", file=sys.stderr)
            return 2
    renders = (options.renders or book / "renders").expanduser().resolve()
    report_path = (options.report or book / "reports" / "vision-sentinel.json").expanduser()
    markdown_path = (options.markdown or book / "vision-sentinel.md").expanduser()

    if not 0 <= options.min_ink <= 1:
        print("ERROR: --min-ink must be between 0 and 1", file=sys.stderr)
        return 2
    blanks = survey_blanks(book)
    scan_set = set(scan_number(paddle_dir)) | set(scan_number(vision_dir))
    if renders.is_dir():
        scan_set.update(scan_number(renders, (".png",)))
    scans = sorted(scan_set)
    if not scans:
        print(f"ERROR: no page drafts in {paddle_dir} or {vision_dir}", file=sys.stderr)
        return 2

    pages = []
    for scan in scans:
        render = renders / f"page-{scan:04d}.png"
        ink = ink_fraction(render) if render.is_file() else None
        page = classify(scan, load_page(paddle_dir, scan), load_page(vision_dir, scan),
                        ink, scan in blanks, options.min_ink, read_record(paddle_dir, scan))
        page.update(paddleDraft=draft_signature(paddle_dir, scan),
                    visionDraft=draft_signature(vision_dir, scan),
                    renderSha256=file_sha256(render))
        pages.append(page)

    counts: dict[str, int] = {}
    for page in pages:
        for flag in page["flags"]:
            counts[flag] = counts.get(flag, 0) + 1
    summary = {"pages": len(pages), "flagged": sum(1 for page in pages if page["flags"]),
               "counts": counts, "paddleDirectory": str(paddle_dir),
               "visionDirectory": str(vision_dir)}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps({"schemaVersion": SCHEMA_VERSION, "book": str(book),
                                       "summary": summary, "pages": pages}, ensure_ascii=False,
                                      indent=1) + "\n", encoding="utf-8")
    write_markdown(markdown_path, book, pages, summary)

    parts = " ".join(f"{name}={count}" for name, count in sorted(counts.items()))
    print(f"[sentinel] RESULT pages={summary['pages']} flagged={summary['flagged']}"
          + (f" ({parts})" if parts else "")
          + f" report={report_path} markdown={markdown_path}", flush=True)
    for page in pages:
        if page["flags"]:
            print(f"  page {page['scanPage']}: {', '.join(page['flags'])}", flush=True)
    print(f"  {'nothing flagged' if not summary['flagged'] else 'look at the flagged images and rule'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
