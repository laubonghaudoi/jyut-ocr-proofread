#!/usr/bin/env python3
"""Safely remove temporary OCR page markers from Markdown."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import sys
from typing import Sequence

from jyut_ocr.core.ocr_markdown import (
    SCAN_MARK_RE,
    apply_boundary_contract,
    boundary_contract_problems,
    find_page_markers,
    load_boundary_manifest,
    marker_context,
    marker_sequence_problems,
    parse_page_spec,
    paths_refer_to_same_file,
    split_lines,
)


def _read_utf8(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _write_utf8(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Remove canonical <!-- page_001 --> comments while preserving join, "
            "paragraph-break, and Markdown-line boundary semantics."
        )
    )
    parser.add_argument("target", type=Path, help="annotated Markdown input")
    parser.add_argument(
        "--output",
        type=Path,
        help="final destination; required by --write and never allowed to equal TARGET",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="write the result to --output; the annotated TARGET is never overwritten",
    )
    parser.add_argument(
        "--boundary-manifest",
        type=Path,
        help=(
            "JSON contract {'boundaries': {'1': 'start', '2': 'join', ...}}; "
            "required by --write"
        ),
    )
    parser.add_argument(
        "--expected-count",
        "--expected-page-count",
        dest="expected_count",
        type=int,
        help="total PDF page count (before --skip-pages exclusions)",
    )
    parser.add_argument(
        "--skip-pages",
        action="append",
        metavar="SPEC",
        help=(
            "pages intentionally without markers, for example 17 or 2,5-7; "
            "also record marker_expected=false in a sealed page manifest"
        ),
    )
    parser.add_argument(
        "--relocate-footnotes",
        action="store_true",
        help=(
            "opt-in: relocate unambiguous [^label]: definitions right after "
            "their calling blocks instead of keeping them at page/section foot"
        ),
    )
    parser.add_argument(
        "--scan-marks",
        action="store_true",
        help=(
            "turn each page marker into a <!-- scan N --> where its page starts "
            "instead of removing it (references/long-book-workflow.md 〈頁碼標記〉); "
            "with --expected-count, pages without a marker get theirs too"
        ),
    )
    parser.add_argument(
        "--summary-only",
        action="store_true",
        help="suppress per-marker context while retaining errors and summaries",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        skip_pages = parse_page_spec(args.skip_pages)
        source = _read_utf8(args.target)
        boundary_contract = (
            load_boundary_manifest(args.boundary_manifest)
            if args.boundary_manifest is not None
            else None
        )
    except (OSError, UnicodeError, ValueError) as error:
        parser.error(str(error))

    lines = split_lines(source)
    markers, malformed = find_page_markers(lines)
    errors: list[str] = []
    for line_number, body in malformed:
        errors.append(
            f"line {line_number}: malformed page marker; use "
            f"'<!-- page_001 -->': {body!r}"
        )
    errors.extend(
        marker_sequence_problems(markers, args.expected_count, skip_pages)
    )
    if args.write and boundary_contract is None:
        errors.append("--write requires --boundary-manifest; inference is forbidden")
    if args.write and args.output is None:
        errors.append("--write requires --output; annotated TARGET is never overwritten")
    if (
        args.write
        and args.output is not None
        and paths_refer_to_same_file(args.output, args.target)
    ):
        errors.append("--output must differ from annotated TARGET")
    if (
        args.write
        and args.output is not None
        and args.boundary_manifest is not None
        and paths_refer_to_same_file(args.output, args.boundary_manifest)
    ):
        errors.append("--output must differ from --boundary-manifest")
    if boundary_contract is not None:
        errors.extend(boundary_contract_problems(lines, markers, boundary_contract))
    if errors:
        for error in errors:
            print(f"ERROR {args.target}: {error}", file=sys.stderr)
        print(
            f"SUMMARY errors={len(errors)} markers={len(markers)} written=no",
            file=sys.stderr,
        )
        return 1

    scan_pages = (
        range(1, args.expected_count + 1)
        if args.scan_marks and args.expected_count is not None
        else None
    )
    labels = Counter()
    for marker in markers:
        previous, following = marker_context(lines, marker)
        label = (
            boundary_contract[marker.page]
            if boundary_contract is not None
            else "UNRESOLVED"
        )
        if boundary_contract is not None:
            labels[label] += 1
        if not args.summary_only:
            print(
                "MARKER "
                f"line={marker.line_number} page={marker.page} contract={label} "
                f"left={previous!r} right={following!r}"
            )

    if not args.write:
        if boundary_contract is None:
            print(
                f"DRY-RUN inspected {len(markers)} page marker(s); "
                "boundaries=UNRESOLVED; written=no"
            )
            if args.output is not None:
                print(f"DRY-RUN output path not written: {args.output}")
            print(
                "Provide --boundary-manifest to resolve boundaries; "
                "use --write only after review."
            )
            return 0

        result = apply_boundary_contract(
            source,
            boundary_contract,
            relocate_footnotes=args.relocate_footnotes,
            scan_marks=args.scan_marks,
            scan_pages=scan_pages,
        )
        counts = " ".join(
            f"{label}={labels.get(label, 0)}"
            for label in (
                "start",
                "join",
                "paragraph",
                "structural",
                "list-cont",
                "list-new",
                "table-cont",
            )
        )
        print(
            f"DRY-RUN would remove {len(markers)} page marker(s); {counts}; written=no"
        )
        if args.output is not None:
            print(f"DRY-RUN output path not written: {args.output}")
        print("Use --write to create --output after reviewing every boundary.")
        return 0

    assert boundary_contract is not None
    try:
        result = apply_boundary_contract(
            source,
            boundary_contract,
            relocate_footnotes=args.relocate_footnotes,
            scan_marks=args.scan_marks,
            scan_pages=scan_pages,
        )
    except ValueError as error:
        print(f"ERROR {args.target}: {error}", file=sys.stderr)
        return 1
    counts = " ".join(
        f"{label}={labels.get(label, 0)}"
        for label in (
            "start",
            "join",
            "paragraph",
            "structural",
            "list-cont",
            "list-new",
            "table-cont",
        )
    )
    assert args.output is not None
    destination = args.output
    try:
        _write_utf8(destination, result)
    except (OSError, UnicodeError) as error:
        print(f"ERROR {destination}: {error}", file=sys.stderr)
        return 1
    done = "turned" if args.scan_marks else "removed"
    marks = (
        f" into {len(SCAN_MARK_RE.findall(result))} scan mark(s)" if args.scan_marks else ""
    )
    print(f"WROTE {destination}: {done} {len(markers)} page marker(s){marks}; {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
