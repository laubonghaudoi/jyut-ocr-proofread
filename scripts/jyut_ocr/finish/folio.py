"""The printed page numbers of a book's PDF pages (references/long-book-workflow.md
〈頁碼標記〉), from the repair's book model.

The repair reads the folio printed beside each page's running head and fits,
run by run, the offset between scan and folio that the readings agree on
(scripts/jyut_ocr/repair/model.py, M-4); it strips the folios from the text.
This module keeps what it found, as finish/folio.json, delivered beside the
PDF as X-folio.json:

    {"schema": "jyut-ocr-folio/1",
     "pdf_sha256": "...", "pdf_pages": 412, "status": "machine",
     "runs": [{"scans": [13, 212], "first": 1}, {"scans": [215, 412], "first": 201}],
     "pages": {"13": {"folio": 1, "basis": "read", "read": [1]},
               "14": {"folio": 2, "basis": "fitted"},
               "120": {"folio": null, "candidates": [107, 108]}},
     "jumps": [...]}

A run is a stretch of consecutive scans whose folio goes up by one a page:
scan s prints first + (s - scans[0]).  A page outside every run has no folio
the model could settle (unprinted, unread, or between two stretches).  The
key is the PDF (its SHA-256 and page count), not the text: the folios belong
to the scans, so correcting the text never moves them.  `basis` says whether
the folio was read on that page or fitted from its neighbours; `status`
"machine" says no person checked them against the pages.
"""

from __future__ import annotations

from typing import Any, Mapping

SCHEMA = "jyut-ocr-folio/1"


def _ints(values: Any) -> list[int]:
    return sorted({v for v in values or [] if isinstance(v, int) and not isinstance(v, bool)})


def table(model: Mapping[str, Any], pdf_sha256: str | None, pdf_pages: int) -> dict[str, Any] | None:
    """The folio table of a book MODEL (book-model.json), or None when the
    model settled no page's folio."""
    pages: dict[int, dict[str, Any]] = {}
    for key, page in (model.get("pages") or {}).items():
        if not isinstance(page, Mapping):
            continue
        try:
            scan = int(key)
        except (TypeError, ValueError):
            continue
        folio = page.get("folio")
        folio = folio if isinstance(folio, int) and not isinstance(folio, bool) else None
        read = _ints(page.get("folioReadings"))
        candidates = _ints(page.get("folioCandidates"))
        if folio is None and not read and not candidates:
            continue
        entry: dict[str, Any] = {"folio": folio}
        if folio is not None:
            entry["basis"] = "read" if folio in read else "fitted"
        if read:
            entry["read"] = read
        if folio is None and candidates:
            entry["candidates"] = candidates
        pages[scan] = entry
    settled = sorted(scan for scan, entry in pages.items() if entry["folio"] is not None)
    if not settled:
        return None
    runs: list[dict[str, Any]] = []
    for scan in settled:
        folio = pages[scan]["folio"]
        if runs:
            run = runs[-1]
            last = run["scans"][1]
            if scan == last + 1 and folio == run["first"] + (scan - run["scans"][0]):
                run["scans"][1] = scan
                continue
        runs.append({"scans": [scan, scan], "first": folio})
    jumps = [dict(jump) for jump in (model.get("folio") or {}).get("jumps") or [] if isinstance(jump, Mapping)]
    return {"schema": SCHEMA, "pdf_sha256": pdf_sha256, "pdf_pages": pdf_pages, "status": "machine",
            "runs": runs, "pages": {str(scan): pages[scan] for scan in sorted(pages)},
            **({"jumps": jumps} if jumps else {})}


def label(folios: Mapping[str, Any], scan: int) -> int | None:
    """The printed page number of SCAN in a folio table, or None."""
    for run in folios.get("runs") or []:
        first, last = run["scans"]
        if first <= scan <= last:
            return run["first"] + (scan - first)
    return None
