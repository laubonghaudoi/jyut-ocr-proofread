#!/usr/bin/env python3
"""Audit annotated or final historical-Chinese OCR Markdown."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Sequence

from jyut_ocr.core.ocr_markdown import (
    apply_boundary_contract_with_break_lines,
    boundary_contract_problems,
    classify_all_boundaries,
    FENCE_RE,
    FOOTNOTE_CALL_RE,
    FOOTNOTE_HEAD_RE,
    HEADING_RE,
    LIST_ITEM_RE,
    MarkerBoundary,
    PAGE_MARKER_CANDIDATE_RE,
    SCAN_MARK_CANDIDATE_RE,
    SCAN_MARK_RE,
    file_sha256,
    find_page_markers,
    is_blank,
    is_structural_line,
    line_body,
    load_boundary_manifest,
    load_page_manifest,
    marker_sequence_problems,
    page_manifest_marker_coverage_problems,
    page_manifest_problems,
    parse_page_spec,
    paths_refer_to_same_file,
    parse_boundary_manifest,
    scan_mark_line_map,
    scan_mark_problems,
    split_lines,
    strip_scan_marks,
)
from jyut_ocr.core.tables import (
    HTML_TABLE_OPEN_RE,
    HTML_TABLE_RE,
    mask_fences,
    parse_html_table,
)


DELIMITER_PAIRS = (
    ("“", "”"),
    ("‘", "’"),
    ("「", "」"),
    ("『", "』"),
    ("（", "）"),
    ("［", "］"),
    ("〈", "〉"),
    ("《", "》"),
    ("【", "】"),
    ("〔", "〕"),
)
SOURCE_EXCEPTION_CODES = frozenset(
    {
        "unmatched-opening-delimiter",
        "unmatched-closing-delimiter",
        "misnested-closing-delimiter",
    }
)
NOTATION_POLICY_KEYS = (
    "ascii_square_brackets",
    "fullwidth_square_brackets",
    "lenticular_brackets",
    "angle_brackets",
    "white_square",
    "rectangle",
    "explicit_uncertain_marker",
)
NOTATION_POLICY_LABELS = {
    "ascii_square_brackets": "ASCII square brackets",
    "fullwidth_square_brackets": "fullwidth square brackets ［］",
    "lenticular_brackets": "lenticular brackets 〔〕",
    "angle_brackets": "angle brackets 〈〉",
    "white_square": "white square □",
    "rectangle": "rectangle ▭",
    "explicit_uncertain_marker": "explicit uncertain marker 〔?〕",
}
NOTATION_ALLOWED_MEANINGS = {
    "ascii_square_brackets": frozenset({"source-editorial"}),
    "fullwidth_square_brackets": frozenset(
        {"source-apparatus", "source-editorial", "source-uncertain"}
    ),
    "lenticular_brackets": frozenset(
        {"source-apparatus", "source-editorial", "source-uncertain"}
    ),
    "angle_brackets": frozenset(
        {"source-apparatus", "source-editorial"}
    ),
    "white_square": frozenset(
        {
            "source-apparatus",
            "source-damage",
            "source-editorial",
            "source-illegible",
            "source-omission",
        }
    ),
    "rectangle": frozenset(
        {
            "source-apparatus",
            "source-damage",
            "source-editorial",
            "source-illegible",
            "source-omission",
        }
    ),
    "explicit_uncertain_marker": frozenset(
        {"source-apparatus", "source-editorial", "source-uncertain"}
    ),
}
OPTIONAL_GATE_ROLES = (
    "annotated_source",
    "boundary_manifest",
    "notation_policy",
    "page_manifest",
    "source_exceptions",
    "source_pdf",
)


class _JsonObject(list[tuple[str, object]]):
    """Retain object pairs so policy and exception duplicates cannot hide."""


@dataclass(frozen=True)
class Issue:
    severity: str
    code: str
    line: int | None
    message: str
    column: int | None = None
    token: str | None = None


@dataclass(frozen=True)
class AuditResult:
    mode: str
    marker_count: int
    boundaries: tuple[MarkerBoundary, ...]
    issues: tuple[Issue, ...]

    @property
    def error_count(self) -> int:
        return sum(issue.severity == "error" for issue in self.issues)

    @property
    def warning_count(self) -> int:
        return sum(issue.severity == "warning" for issue in self.issues)

    @property
    def accepted_count(self) -> int:
        return sum(issue.severity == "accepted" for issue in self.issues)


@dataclass(frozen=True)
class SourceNotationRule:
    notation: str
    meaning: str
    scan_page: int
    note: str


@dataclass(frozen=True)
class SourceNotationPolicy:
    rules: tuple[SourceNotationRule, ...]

    def declares(self, notation: str) -> bool:
        return any(rule.notation == notation for rule in self.rules)


@dataclass(frozen=True)
class SourceException:
    code: str
    line: int
    column: int
    delimiter: str
    text: str
    scan_page: int
    note: str


def _json_mapping(
    value: object, *, context: str, expected_keys: set[str]
) -> dict[str, object]:
    if not isinstance(value, _JsonObject):
        raise ValueError(f"{context} must be a JSON object")
    result: dict[str, object] = {}
    for key, item in value:
        if key in result:
            raise ValueError(f"duplicate {context} key: {key!r}")
        result[key] = item
    if set(result) != expected_keys:
        expected = ", ".join(sorted(expected_keys))
        raise ValueError(f"{context} must contain exactly: {expected}")
    return result


def _load_json(path: Path) -> object:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle, object_pairs_hook=_JsonObject)


def load_notation_policy(path: Path) -> SourceNotationPolicy:
    """Load explicit, book-specific declarations for source notation.

    The original one-key ``ascii_square_brackets`` schema remains valid.  A
    policy may now contain any non-empty subset of the known top-level keys,
    with one evidence record per notation.  Keeping the declarations separate
    prevents a policy for harmless source apparatus from blanket-authorizing
    unresolved OCR confidence brackets or uncertainty markers.
    """

    raw_root = _load_json(path)
    if not isinstance(raw_root, _JsonObject):
        raise ValueError("notation policy root must be a JSON object")
    root: dict[str, object] = {}
    for key, value in raw_root:
        if key in root:
            raise ValueError(f"duplicate notation policy root key: {key!r}")
        root[key] = value
    if not root:
        raise ValueError("notation policy root must not be empty")
    unexpected = sorted(set(root) - set(NOTATION_POLICY_KEYS))
    if unexpected:
        raise ValueError(
            "notation policy has unsupported key(s): " + ", ".join(unexpected)
        )

    rules: list[SourceNotationRule] = []
    for notation in NOTATION_POLICY_KEYS:
        if notation not in root:
            continue
        record = _json_mapping(
            root[notation],
            context=f"{notation} policy",
            expected_keys={"meaning", "scan_page", "note"},
        )
        meaning = record["meaning"]
        allowed_meanings = NOTATION_ALLOWED_MEANINGS[notation]
        if not isinstance(meaning, str) or meaning not in allowed_meanings:
            allowed = ", ".join(sorted(allowed_meanings))
            raise ValueError(
                f"{notation} meaning must be one of: {allowed}"
            )
        scan_page = record["scan_page"]
        if (
            not isinstance(scan_page, int)
            or isinstance(scan_page, bool)
            or scan_page < 1
        ):
            raise ValueError(
                f"{notation} scan_page must be a positive integer"
            )
        note = record["note"]
        if not isinstance(note, str) or not note.strip():
            raise ValueError(f"{notation} note must be a non-empty string")
        rules.append(
            SourceNotationRule(notation, meaning, scan_page, note)
        )
    return SourceNotationPolicy(tuple(rules))


def load_source_exceptions(path: Path) -> tuple[SourceException, ...]:
    """Load exact-location exceptions for verified source punctuation."""

    root = _json_mapping(
        _load_json(path),
        context="source exceptions root",
        expected_keys={"exceptions"},
    )
    raw_exceptions = root["exceptions"]
    if not isinstance(raw_exceptions, list) or isinstance(
        raw_exceptions, _JsonObject
    ):
        raise ValueError("source exceptions must be a JSON array")

    exceptions: list[SourceException] = []
    seen: set[tuple[str, int, int, str]] = set()
    for index, raw in enumerate(raw_exceptions, 1):
        record = _json_mapping(
            raw,
            context=f"source exception {index}",
            expected_keys={
                "code",
                "line",
                "column",
                "delimiter",
                "text",
                "scan_page",
                "note",
            },
        )
        code = record["code"]
        line = record["line"]
        column = record["column"]
        delimiter = record["delimiter"]
        text = record["text"]
        scan_page = record["scan_page"]
        note = record["note"]
        if not isinstance(code, str) or code not in SOURCE_EXCEPTION_CODES:
            allowed = ", ".join(sorted(SOURCE_EXCEPTION_CODES))
            raise ValueError(
                f"source exception {index} code must be one of: {allowed}"
            )
        if not isinstance(line, int) or isinstance(line, bool) or line < 1:
            raise ValueError(f"source exception {index} line must be positive")
        if not isinstance(column, int) or isinstance(column, bool) or column < 1:
            raise ValueError(f"source exception {index} column must be positive")
        allowed_delimiters = {
            character for pair in DELIMITER_PAIRS for character in pair
        }
        if not isinstance(delimiter, str) or delimiter not in allowed_delimiters:
            raise ValueError(
                f"source exception {index} delimiter must be one supported "
                "punctuation character"
            )
        opening_delimiters = {opening for opening, _ in DELIMITER_PAIRS}
        closing_delimiters = {closing for _, closing in DELIMITER_PAIRS}
        if code == "unmatched-opening-delimiter" and delimiter not in opening_delimiters:
            raise ValueError(
                f"source exception {index} needs an opening delimiter for {code}"
            )
        if code != "unmatched-opening-delimiter" and delimiter not in closing_delimiters:
            raise ValueError(
                f"source exception {index} needs a closing delimiter for {code}"
            )
        if not isinstance(text, str) or not text:
            raise ValueError(f"source exception {index} text must be non-empty")
        if (
            not isinstance(scan_page, int)
            or isinstance(scan_page, bool)
            or scan_page < 1
        ):
            raise ValueError(
                f"source exception {index} scan_page must be positive"
            )
        if not isinstance(note, str) or not note.strip():
            raise ValueError(f"source exception {index} note must be non-empty")
        key = (code, line, column, delimiter)
        if key in seen:
            raise ValueError(
                f"duplicate source exception for {code!r} at "
                f"line {line}, column {column}"
            )
        seen.add(key)
        exceptions.append(
            SourceException(
                code, line, column, delimiter, text, scan_page, note
            )
        )
    return tuple(exceptions)


def _protected_lines(lines: Sequence[str]) -> list[bool]:
    """Mask YAML frontmatter and fenced code, where prose rules do not apply."""

    protected = [False] * len(lines)
    if lines and line_body(lines[0]).lstrip("\ufeff") == "---":
        protected[0] = True
        for index in range(1, len(lines)):
            protected[index] = True
            if line_body(lines[index]) == "---":
                break

    open_fence: str | None = None
    for index, line in enumerate(lines):
        match = FENCE_RE.match(line_body(line))
        if open_fence is not None:
            protected[index] = True
            stripped = line_body(line).strip()
            if (
                match
                and stripped
                and set(stripped) == {open_fence[0]}
                and len(stripped) >= len(open_fence)
            ):
                open_fence = None
        elif match:
            protected[index] = True
            open_fence = match.group(1)
    return protected


def _protected_region_issues(text: str) -> list[Issue]:
    """Reject unclosed regions that would otherwise mask the remaining audit."""

    lines = split_lines(text)
    issues: list[Issue] = []
    content_start = 0
    if lines and line_body(lines[0]).lstrip("\ufeff") == "---":
        closing = next(
            (
                index
                for index in range(1, len(lines))
                if line_body(lines[index]) == "---"
            ),
            None,
        )
        if closing is None:
            return [
                Issue(
                    "error",
                    "unterminated-frontmatter",
                    1,
                    "opening YAML frontmatter has no closing '---' line",
                )
            ]
        content_start = closing + 1

    open_fence: str | None = None
    opening_line: int | None = None
    for index in range(content_start, len(lines)):
        body = line_body(lines[index])
        match = FENCE_RE.match(body)
        if open_fence is None:
            if match:
                open_fence = match.group(1)
                opening_line = index + 1
            continue
        stripped = body.strip()
        if (
            match
            and stripped
            and set(stripped) == {open_fence[0]}
            and len(stripped) >= len(open_fence)
        ):
            open_fence = None
            opening_line = None
    if open_fence is not None:
        issues.append(
            Issue(
                "error",
                "unterminated-fence",
                opening_line,
                f"opening {open_fence!r} fence has no valid closing fence",
            )
        )
    return issues


def _ordinary_line(line: str, protected: bool) -> bool:
    if protected or is_blank(line) or is_structural_line(line):
        return False
    stripped = line_body(line).strip()
    if stripped.startswith(("<", "[//]:", "[^")):
        return False
    return True


def _indent_width(value: str) -> int:
    return sum(4 if character == "\t" else 1 for character in value)


def _blank_is_inside_tight_list(
    lines: Sequence[str], previous: int, following: int
) -> bool:
    following_body = line_body(lines[following])
    following_match = LIST_ITEM_RE.match(following_body)
    if following_match:
        target_indent = _indent_width(following_match.group("indent"))
    else:
        leading = re.match(r"^[ \t]+", following_body)
        if leading is None:
            return False
        target_indent = _indent_width(leading.group(0))

    for index in range(previous, -1, -1):
        body = line_body(lines[index])
        if not body.strip():
            continue
        match = LIST_ITEM_RE.match(body)
        if match:
            if _indent_width(match.group("indent")) <= target_indent:
                return True
            continue
        if body.startswith(("  ", "\t")):
            continue
        return False
    return False


def _table_cells(value: str) -> list[str] | None:
    """Split a possible Markdown table row while respecting escaped pipes."""

    value = value.strip()
    cells = [""]
    unescaped_pipes = 0
    backslashes = 0
    for character in value:
        if character == "|" and backslashes % 2 == 0:
            cells.append("")
            unescaped_pipes += 1
        else:
            cells[-1] += character
        if character == "\\":
            backslashes += 1
        else:
            backslashes = 0
    if unescaped_pipes == 0:
        return None
    if value.startswith("|"):
        cells = cells[1:]
    trailing_backslashes = len(value[:-1]) - len(value[:-1].rstrip("\\"))
    if value.endswith("|") and trailing_backslashes % 2 == 0:
        cells = cells[:-1]
    return [cell.strip() for cell in cells]


def _table_blocks(
    lines: Sequence[str], protected: Sequence[bool]
) -> list[tuple[int, int, list[list[str]]]]:
    """Locate GFM-style tables, including rows with optional outer pipes."""

    blocks: list[tuple[int, int, list[list[str]]]] = []
    index = 0
    while index + 1 < len(lines):
        if protected[index] or protected[index + 1]:
            index += 1
            continue
        header = _table_cells(line_body(lines[index]))
        separator = _table_cells(line_body(lines[index + 1]))
        if (
            header is None
            or separator is None
            or not separator
            or not all(
                re.fullmatch(r":?-{3,}:?", cell) for cell in separator
            )
        ):
            index += 1
            continue
        rows = [header, separator]
        end = index + 2
        while end < len(lines) and not protected[end] and not is_blank(lines[end]):
            row = _table_cells(line_body(lines[end]))
            if row is None:
                break
            rows.append(row)
            end += 1
        blocks.append((index, end, rows))
        index = end
    return blocks


def _markdown_structure_issues(
    text: str,
    scope: str,
    allowed_loose_list_break_lines: frozenset[int] = frozenset(),
) -> list[Issue]:
    lines = split_lines(text)
    protected = _protected_lines(lines)
    issues: list[Issue] = []
    table_blocks = _table_blocks(lines, protected)
    table_lines = {
        line_index
        for start, end, _ in table_blocks
        for line_index in range(start, end)
    }

    for index in range(len(lines) - 1):
        if (
            index not in table_lines
            and index + 1 not in table_lines
            and _ordinary_line(lines[index], protected[index])
            and _ordinary_line(lines[index + 1], protected[index + 1])
        ):
            issues.append(
                Issue(
                    "error",
                    "ordinary-soft-break",
                    index + 2,
                    f"{scope}: adjacent ordinary prose lines need joining or a blank line",
                )
            )

    for index, line in enumerate(lines):
        if protected[index] or not HEADING_RE.match(line_body(line)):
            continue
        if (
            index > 0
            and not is_blank(lines[index - 1])
            and not PAGE_MARKER_CANDIDATE_RE.search(line_body(lines[index - 1]))
        ):
            issues.append(
                Issue(
                    "error",
                    "heading-spacing-before",
                    index + 1,
                    f"{scope}: heading needs a blank line before it",
                )
            )
        if (
            index + 1 < len(lines)
            and not is_blank(lines[index + 1])
            and not PAGE_MARKER_CANDIDATE_RE.search(line_body(lines[index + 1]))
        ):
            issues.append(
                Issue(
                    "error",
                    "heading-spacing-after",
                    index + 1,
                    f"{scope}: heading needs a blank line after it",
                )
            )

    index = 0
    while index < len(lines):
        if not is_blank(lines[index]):
            index += 1
            continue
        blank_start = index
        while index < len(lines) and is_blank(lines[index]):
            index += 1
        previous = blank_start - 1
        following = index
        if previous < 0 or following >= len(lines):
            continue
        if (
            blank_start + 1 not in allowed_loose_list_break_lines
            and _blank_is_inside_tight_list(lines, previous, following)
        ):
            issues.append(
                Issue(
                    "error",
                    "loose-list-blank",
                    blank_start + 1,
                    f"{scope}: remove blank line inside a tight list",
                )
            )

    for start, _, rows in table_blocks:
        expected = len(rows[0])
        for offset, row in enumerate(rows):
            observed = len(row)
            if observed == expected:
                continue
            issues.append(
                Issue(
                    "error",
                    "table-column-count",
                    start + offset + 1,
                    f"{scope}: table row has {observed} cell(s); expected {expected}",
                )
            )
    issues.extend(_html_table_issues(text, lines, protected, scope))
    return issues


_HTML_TAG_TOKEN_RE = re.compile(
    r"<(?P<slash>/?)(?P<tag>table|thead|tbody|tfoot|tr|td|th)\b[^>]*>",
    re.IGNORECASE,
)
_NUMERAL_OR_UNIT_NEIGHBORS = frozenset(
    "〇零一二三四五六七八九十百千萬億廿卅卌卄"
    "0123456789０１２３４５６７８９"
    "年第月日號頁卷條款度％%點分角元仙尺寸里畝頃兩錢斤"
)
_DENSE_SIDE_DOT_RE = re.compile(r"(?:[\u3400-\u9fff\U00020000-\U0003ffff]。){4,}")
_EMPTY_PAREN_RE = re.compile(r"（[ \t]*）|\([ \t]*\)|（[口□ \t]+）|\([口□ \t]+\)")
_SUSPICIOUS_KOU_RUN_RE = re.compile(r"口{2,}(?!聲聲|相傳)")
_REPO_METADATA_TAIL_RE = re.compile(
    r"Anna['’]s Archive|annas-archive|annas-blog\.org|"
    r'"filename_decoded"\s*:|"ipfs_cid"\s*:|"md5"\s*:\s*"[0-9a-f]{32}"',
    re.IGNORECASE,
)
_INTRA_LINE_DUPLICATE_RE = re.compile(
    r"([\u3400-\u9fff\U00020000-\U0003ffff]{18,})[，。、；： \t\u3000]*\1"
)
_HEADLESS_YEAR_HEADING_RE = re.compile(r"^ {0,3}#{1,6}[ \t]+年[ \t]*$")
_BARE_DATE_RE = re.compile(
    r"(?<![0-9０-９〇零一二三四五六七八九十廿卅正腊臘元冬閏闰本上中下前次當当每逐某同數数幾几半雙双整滿满連连×xX□口？?])"
    r"月[0-9０-９]{1,2}[日号號]"
    r"|[0-9０-９]{4}年月(?:[0-9０-９]{1,2}[日号號]?|[初底末中上下半間间，。、；：\s]|$)"
)
_REVERSED_DOUBLE_PAREN_RE = re.compile(r"[）)][ \t]*[）)][ \t]*[（(][ \t]*[（(]")


def _has_spurious_reversed_parens(text: str, window: int = 80) -> bool:
    """Detect doubled reversed parentheses ））（（ or non-local ）（ artifacts."""
    if _REVERSED_DOUBLE_PAREN_RE.search(text):
        return True
    for match in re.finditer(r"）（", text):
        close_depth = 1
        for pos in range(match.start() - 1, max(-1, match.start() - window - 1), -1):
            if text[pos] == "）":
                close_depth += 1
            elif text[pos] == "（":
                close_depth -= 1
                if close_depth == 0:
                    break
        if close_depth != 0:
            return True
        open_depth = 1
        for pos in range(match.end(), min(len(text), match.end() + window)):
            if text[pos] == "（":
                open_depth += 1
            elif text[pos] == "）":
                open_depth -= 1
                if open_depth == 0:
                    break
        if open_depth != 0:
            return True
    return False


def _offset_to_line_number(masked_text: str, offset: int) -> int:
    return masked_text.count("\n", 0, offset) + 1


def _mask_protected_lines(lines: Sequence[str], protected: Sequence[bool]) -> str:
    return "\n".join(
        " " * len(line_body(line)) if is_protected else line_body(line)
        for line, is_protected in zip(lines, protected)
    )


def _html_table_tag_balance_problem(markup: str) -> str | None:
    stack: list[str] = []
    for match in _HTML_TAG_TOKEN_RE.finditer(markup):
        closing = bool(match.group("slash"))
        tag = match.group("tag").lower()
        if not closing:
            stack.append(tag)
            continue
        if not stack or stack[-1] != tag:
            expected = f"</{stack[-1]}>" if stack else "no closing tag"
            return f"unexpected </{tag}> (expected {expected})"
        stack.pop()
    if stack:
        return f"unclosed <{stack[-1]}> inside HTML table"
    return None


def _html_table_issues(
    text: str,
    lines: Sequence[str],
    protected: Sequence[bool],
    scope: str,
) -> list[Issue]:
    if "<table" not in text.lower() and "</table" not in text.lower():
        return []
    masked = mask_fences(_mask_protected_lines(lines, protected))
    closed_spans: list[tuple[int, int]] = []
    issues: list[Issue] = []
    for match in HTML_TABLE_RE.finditer(masked):
        closed_spans.append((match.start(), match.end()))
        line_number = _offset_to_line_number(masked, match.start())
        markup = match.group(0)
        tag_problem = _html_table_tag_balance_problem(markup)
        if tag_problem is not None:
            issues.append(
                Issue(
                    "error",
                    "unclosed-html-table",
                    line_number,
                    f"{scope}: {tag_problem}",
                )
            )
            continue
        parsed = parse_html_table(markup)
        if parsed is None:
            issues.append(
                Issue(
                    "error",
                    "unclosed-html-table",
                    line_number,
                    f"{scope}: HTML <table> contains no valid rows",
                )
            )
            continue
        for problem in parsed.problems:
            issues.append(
                Issue(
                    "error",
                    "html-table-column-mismatch",
                    line_number,
                    f"{scope}: HTML table {problem}",
                )
            )

    for open_match in HTML_TABLE_OPEN_RE.finditer(masked):
        pos = open_match.start()
        if any(start <= pos < end for start, end in closed_spans):
            continue
        issues.append(
            Issue(
                "error",
                "unclosed-html-table",
                _offset_to_line_number(masked, pos),
                f"{scope}: opening <table> has no matching </table>",
            )
        )
    return issues


def _final_review_warning_issues(text: str, scope: str) -> list[Issue]:
    """Emit non-fatal final-mode warnings for high-frequency OCR proofreading traps."""

    lines = split_lines(text)
    protected = _protected_lines(lines)
    defined_footnotes = _defined_footnote_labels(lines, protected)
    issues: list[Issue] = []

    h1_seen = False
    prev_heading_level = 0
    for index, line in enumerate(lines):
        if protected[index]:
            continue
        body = line_body(line)
        line_number = index + 1
        heading_match = HEADING_RE.match(body)
        if heading_match is not None:
            stripped_heading = body.lstrip(" ")
            level = len(stripped_heading) - len(stripped_heading.lstrip("#"))
            if level == 1:
                if h1_seen:
                    issues.append(
                        Issue(
                            "warning",
                            "multiple-h1",
                            line_number,
                            f"{scope}: additional H1 '# ' heading; verify whether "
                            "it should be '##' or removed as running furniture",
                        )
                    )
                h1_seen = True
            if prev_heading_level and level > prev_heading_level + 1:
                issues.append(
                    Issue(
                        "warning",
                        "heading-level-jump",
                        line_number,
                        f"{scope}: heading jumps from H{prev_heading_level} to H{level}",
                    )
                )
            prev_heading_level = level

        stripped_links = _strip_links_and_defined_footnotes(body, defined_footnotes)
        if _EMPTY_PAREN_RE.search(stripped_links):
            issues.append(
                Issue(
                    "warning",
                    "empty-parentheses",
                    line_number,
                    f"{scope}: empty or placeholder parentheses; verify whether "
                    "embedded Latin text, a contents page number, or a note was dropped",
                )
            )
        if _HEADLESS_YEAR_HEADING_RE.match(stripped_links) or _BARE_DATE_RE.search(
            stripped_links
        ):
            issues.append(
                Issue(
                    "warning",
                    "headless-date-or-year",
                    line_number,
                    f"{scope}: bare '月N日', 'YYYY年月', or '# 年' heading; "
                    "verify whether an Arabic year or month figure was dropped",
                )
            )
        if _has_spurious_reversed_parens(stripped_links):
            issues.append(
                Issue(
                    "warning",
                    "suspicious-reversed-parentheses",
                    line_number,
                    f"{scope}: doubled '））（（' or non-local '）（' parentheses; "
                    "verify whether grounding boxes or cross-page brackets leaked",
                )
            )
        has_isolated_circle = any(
            body[pos] == "〇"
            and (body[pos - 1] if pos > 0 else "") not in _NUMERAL_OR_UNIT_NEIGHBORS
            and (body[pos + 1] if pos + 1 < len(body) else "")
            not in _NUMERAL_OR_UNIT_NEIGHBORS
            for pos in range(len(body))
        )
        if has_isolated_circle or _DENSE_SIDE_DOT_RE.search(body):
            issues.append(
                Issue(
                    "warning",
                    "suspicious-circle-punctuation",
                    line_number,
                    f"{scope}: isolated '〇' or dense per-character '。' run; "
                    "verify sentence-period vs numeral zero or side-dot emphasis",
                )
            )
        if _SUSPICIOUS_KOU_RUN_RE.search(body):
            issues.append(
                Issue(
                    "warning",
                    "suspicious-kou-run",
                    line_number,
                    f"{scope}: consecutive '口' characters; verify against scan "
                    "whether source prints '口' or illegible square '□'",
                )
            )
        if _ordinary_line(line, protected[index]) and _INTRA_LINE_DUPLICATE_RE.search(
            body
        ):
            issues.append(
                Issue(
                    "warning",
                    "adjacent-duplicate-span",
                    line_number,
                    f"{scope}: repeated 18+ character CJK span within one paragraph; "
                    "verify dual-engine alignment overlap",
                )
            )

    tail_start = max(0, len(lines) - 30)
    for index in range(tail_start, len(lines)):
        if protected[index]:
            continue
        body = line_body(lines[index])
        if _REPO_METADATA_TAIL_RE.search(body):
            issues.append(
                Issue(
                    "warning",
                    "repository-metadata-tail",
                    index + 1,
                    f"{scope}: digital repository metadata tail appears in final text",
                )
            )
    return issues


def _delimiter_issues(text: str, scope: str) -> list[Issue]:
    """Report unpaired source punctuation without silently repairing it."""

    lines = split_lines(text)
    protected = _protected_lines(lines)
    issues: list[Issue] = []
    opening_to_closing = dict(DELIMITER_PAIRS)
    closing_to_opening = {
        closing: opening for opening, closing in DELIMITER_PAIRS
    }
    stack: list[tuple[str, str, int, int]] = []
    for index, line in enumerate(lines):
        if protected[index]:
            continue
        for column, character in enumerate(line_body(line), 1):
            if character in opening_to_closing:
                stack.append(
                    (
                        character,
                        opening_to_closing[character],
                        index + 1,
                        column,
                    )
                )
                continue
            if character not in closing_to_opening:
                continue
            if stack and stack[-1][1] == character:
                stack.pop()
                continue
            matching_index = next(
                (
                    stack_index
                    for stack_index in range(len(stack) - 1, -1, -1)
                    if stack[stack_index][1] == character
                ),
                None,
            )
            if matching_index is None:
                issues.append(
                    Issue(
                        "error",
                        "unmatched-closing-delimiter",
                        index + 1,
                        f"{scope}: {character!r} has no matching "
                        f"{closing_to_opening[character]!r}",
                        column=column,
                        token=character,
                    )
                )
                continue
            expected = stack[-1][1]
            issues.append(
                Issue(
                    "error",
                    "misnested-closing-delimiter",
                    index + 1,
                    f"{scope}: {character!r} closes out of order; "
                    f"current nested delimiter expects {expected!r}",
                    column=column,
                    token=character,
                )
            )
            del stack[matching_index]

    for opening, closing, line_number, column in stack:
        issues.append(
            Issue(
                "error",
                "unmatched-opening-delimiter",
                line_number,
                f"{scope}: {opening!r} has no matching {closing!r}",
                column=column,
                token=opening,
            )
        )
    return issues


def _duplicate_paragraph_issues(
    text: str, minimum_characters: int, scope: str
) -> list[Issue]:
    lines = split_lines(text)
    protected = _protected_lines(lines)
    paragraphs: list[tuple[int, str]] = []
    current: list[str] = []
    start_line = 0

    def finish() -> None:
        nonlocal current, start_line
        if current:
            normalized = re.sub(r"\s+", "", "".join(current))
            if len(normalized) >= minimum_characters:
                paragraphs.append((start_line, normalized))
        current = []
        start_line = 0

    for index, line in enumerate(lines):
        if _ordinary_line(line, protected[index]):
            if not current:
                start_line = index + 1
            current.append(line_body(line))
        else:
            finish()
    finish()

    seen: dict[str, list[int]] = {}
    for line_number, paragraph in paragraphs:
        seen.setdefault(paragraph, []).append(line_number)

    issues: list[Issue] = []
    for locations in seen.values():
        if len(locations) > 1:
            issues.append(
                Issue(
                    "warning",
                    "duplicate-long-paragraph",
                    locations[1],
                    f"{scope}: exact long paragraph repeats at lines "
                    + ", ".join(map(str, locations)),
                )
            )
    return issues


def _defined_footnote_labels(
    lines: Sequence[str], protected: Sequence[bool]
) -> frozenset[str]:
    labels: set[str] = set()
    for index, line in enumerate(lines):
        if protected[index]:
            continue
        match = FOOTNOTE_HEAD_RE.match(line_body(line))
        if match is not None:
            labels.add(match.group("label"))
    return frozenset(labels)


def _strip_links_and_defined_footnotes(
    body: str, defined_footnotes: frozenset[str]
) -> str:
    without_links = re.sub(r"!?\[[^\]\n]*\]\([^\)\n]*\)", "", body)
    if not defined_footnotes:
        return without_links
    return FOOTNOTE_CALL_RE.sub(
        lambda m: "" if m.group("label") in defined_footnotes else m.group(0),
        without_links,
    )


def _notation_occurrence_count(
    lines: Sequence[str], notation: str
) -> tuple[int, str]:
    """Count declared notation outside metadata and fenced code."""

    protected = _protected_lines(lines)
    defined_footnotes = _defined_footnote_labels(lines, protected)
    bodies = [
        line_body(line)
        for index, line in enumerate(lines)
        if not protected[index]
    ]
    if notation == "ascii_square_brackets":
        count = 0
        for body in bodies:
            without_links = _strip_links_and_defined_footnotes(
                body, defined_footnotes
            )
            if not re.match(r"^\[[^\]]+\]:", without_links) and any(
                character in without_links for character in "[]"
            ):
                count += 1
        return count, "line(s)"
    if notation == "fullwidth_square_brackets":
        return sum(body.count("［") for body in bodies), "pair candidate(s)"
    if notation == "lenticular_brackets":
        return (
            sum(body.replace("〔?〕", "").count("〔") for body in bodies),
            "pair candidate(s)",
        )
    if notation == "angle_brackets":
        return sum(body.count("〈") for body in bodies), "pair candidate(s)"
    if notation == "white_square":
        return sum(body.count("□") for body in bodies), "occurrence(s)"
    if notation == "rectangle":
        return sum(body.count("▭") for body in bodies), "occurrence(s)"
    if notation == "explicit_uncertain_marker":
        return sum(body.count("〔?〕") for body in bodies), "occurrence(s)"
    raise ValueError(f"unknown notation policy key: {notation}")


def _notation_policy_issues(
    lines: Sequence[str], policy: SourceNotationPolicy
) -> list[Issue]:
    issues: list[Issue] = []
    for rule in policy.rules:
        count, unit = _notation_occurrence_count(lines, rule.notation)
        issues.append(
            Issue(
                "accepted",
                "source-notation-policy",
                None,
                f"{NOTATION_POLICY_LABELS[rule.notation]} are declared as "
                f"{rule.meaning}; inventory={count} {unit}, evidence scan page "
                f"{rule.scan_page}: {rule.note}",
                token=rule.notation,
            )
        )
    return issues


PADDLEX_IMG_TAG_RE = re.compile(
    r"""<img\b[^>]*?\bsrc\s*=\s*(?:"imgs/img_in_[^"]*"|'imgs/img_in_[^']*'|imgs/img_in_[^\s>]+)[^>]*>""",
    re.IGNORECASE,
)


def _residue_issues(
    lines: Sequence[str], mode: str, authorized_notations: frozenset[str]
) -> list[Issue]:
    issues: list[Issue] = []
    protected = _protected_lines(lines)
    defined_footnotes = _defined_footnote_labels(lines, protected)
    for index, line in enumerate(lines):
        body = line_body(line)
        line_number = index + 1
        if body.endswith((" ", "\t", "\u3000")):
            issues.append(
                Issue(
                    "error",
                    "trailing-whitespace",
                    line_number,
                    "line ends with horizontal whitespace",
                )
            )
        if not protected[index] and re.match(
            r"^ {0,3}#{1,6}\u3000|^[ \t]*(?:[-+*]|\d+[.)])\u3000|^[ \t]*>\u3000",
            body,
        ):
            issues.append(
                Issue(
                    "error",
                    "fullwidth-markdown-delimiter",
                    line_number,
                    "Markdown block marker uses fullwidth U+3000 instead of ASCII space",
                )
            )
        if re.search(r" +\t", body):
            issues.append(
                Issue(
                    "error",
                    "space-before-tab",
                    line_number,
                    "spaces appear before a tab character",
                )
            )
        if "\ufffd" in body:
            issues.append(
                Issue(
                    "error",
                    "replacement-character",
                    line_number,
                    "Unicode replacement character remains",
                )
            )
        if protected[index]:
            continue
        if re.search(r"gjcool\s+OCR", body, re.IGNORECASE):
            issues.append(
                Issue("error", "ocr-tool-heading", line_number, "GJ.cool OCR heading remains")
            )
        if PADDLEX_IMG_TAG_RE.search(body):
            issues.append(
                Issue(
                    "error",
                    "ocr-engine-image-tag",
                    line_number,
                    'PaddleX synthetic <img src="imgs/img_in_..."> tag remains',
                )
            )
        if "此頁OCR無有效文字" in body:
            issues.append(
                Issue(
                    "error",
                    "ocr-empty-page-notice",
                    line_number,
                    "OCR empty-page notice remains",
                )
            )
        without_links = _strip_links_and_defined_footnotes(
            body, defined_footnotes
        )
        if "ascii_square_brackets" not in authorized_notations and not re.match(
            r"^\[[^\]]+\]:", without_links
        ) and (
            "[" in without_links or "]" in without_links
        ):
            issues.append(
                Issue(
                    "error",
                    "low-confidence-bracket",
                    line_number,
                    "square bracket remains; verify whether it is OCR confidence markup",
                )
            )
        if (
            "explicit_uncertain_marker" not in authorized_notations
            and "〔?〕" in body
        ):
            issues.append(
                Issue(
                    "error",
                    "unclassified-uncertain-marker",
                    line_number,
                    "explicit uncertainty marker 〔?〕 remains; verify it or "
                    "declare that exact notation from the source",
                    token="〔?〕",
                )
            )
        for notation, symbol in (("white_square", "□"), ("rectangle", "▭")):
            if notation in authorized_notations or symbol not in body:
                continue
            issues.append(
                Issue(
                    "error",
                    "unclassified-source-placeholder",
                    line_number,
                    f"source placeholder {symbol} remains without an explicit "
                    f"{notation} notation policy",
                    token=symbol,
                )
            )
        if "∵" in body or "≡" in body:
            symbols = "".join(symbol for symbol in ("∵", "≡") if symbol in body)
            issues.append(
                Issue(
                    "warning",
                    "suspicious-ocr-symbol",
                    line_number,
                    f"verify suspicious OCR symbol(s): {symbols}",
                )
            )
        if mode == "final" and "<!--" in body and not PAGE_MARKER_CANDIDATE_RE.search(
            body
        ):
            issues.append(
                Issue(
                    "warning",
                    "html-comment-in-final",
                    line_number,
                    "HTML comment remains in final Markdown",
                )
            )
    return issues


def _apply_source_exceptions(
    issues: Sequence[Issue], text: str, exceptions: Sequence[SourceException]
) -> list[Issue]:
    """Replace exact, current punctuation issues with auditable acceptances."""

    if not exceptions:
        return list(issues)
    lines = split_lines(text)
    suppressed: set[int] = set()
    additions: list[Issue] = []
    for exception in exceptions:
        line_matches = (
            exception.line <= len(lines)
            and line_body(lines[exception.line - 1]) == exception.text
        )
        delimiter_matches = (
            exception.column <= len(exception.text)
            and exception.text[exception.column - 1] == exception.delimiter
        )
        if not line_matches or not delimiter_matches:
            additions.append(
                Issue(
                    "error",
                    "stale-source-exception",
                    exception.line,
                    f"{exception.code}: exact line, column, or delimiter no longer "
                    "matches the ledger",
                    column=exception.column,
                    token=exception.delimiter,
                )
            )
            continue
        matches = [
            index
            for index, issue in enumerate(issues)
            if issue.code == exception.code
            and issue.line == exception.line
            and issue.column == exception.column
            and issue.token == exception.delimiter
        ]
        if len(matches) != 1:
            additions.append(
                Issue(
                    "error",
                    "stale-source-exception",
                    exception.line,
                    f"{exception.code}: expected exactly one current issue for "
                    f"{exception.delimiter!r} at column {exception.column}, found "
                    f"{len(matches)}",
                    column=exception.column,
                    token=exception.delimiter,
                )
            )
            continue
        suppressed.update(matches)
        additions.append(
            Issue(
                "accepted",
                "source-exception",
                exception.line,
                f"accepted {exception.code} for {exception.delimiter!r} at column "
                f"{exception.column} as printed at scan page "
                f"{exception.scan_page}: {exception.note}",
                column=exception.column,
                token=exception.delimiter,
            )
        )
    return [issue for index, issue in enumerate(issues) if index not in suppressed] + additions


def audit_text(
    text: str,
    *,
    mode: str = "auto",
    expected_count: int | None = None,
    skip_pages: set[int] | None = None,
    duplicate_min_characters: int = 120,
    boundary_contract: dict[int, str] | None = None,
    notation_policy: SourceNotationPolicy | None = None,
    source_exceptions: Sequence[SourceException] = (),
    allowed_loose_list_break_lines: frozenset[int] = frozenset(),
    relocate_footnotes: bool = False,
) -> AuditResult:
    """Audit Markdown text without relying on Git tracking state.

    A final text that holds ``<!-- scan N -->`` page marks (the delivered
    X.md) has the marks themselves checked (scan_mark_problems: errors
    ``scan-mark``) and the rest audited without them, each issue on the line
    of TEXT it stands on; ALLOWED_LOOSE_LIST_BREAK_LINES and SOURCE_EXCEPTIONS
    then name lines of the text without the marks."""

    if mode not in {"auto", "annotated", "final"}:
        raise ValueError(f"unknown mode: {mode}")
    if duplicate_min_characters < 1:
        raise ValueError("duplicate paragraph minimum must be at least 1")
    if mode != "annotated" and SCAN_MARK_CANDIDATE_RE.search(text) and not find_page_markers(split_lines(text))[0]:
        scan_issues = []
        for problem in scan_mark_problems(text):
            where = re.match(r"line (\d+): (.*)", problem)
            scan_issues.append(Issue("error", "scan-mark", int(where.group(1)) if where else None,
                                     where.group(2) if where else problem))
        line_map = scan_mark_line_map(text)
        result = audit_text(
            strip_scan_marks(text),
            mode=mode,
            expected_count=expected_count,
            skip_pages=skip_pages,
            duplicate_min_characters=duplicate_min_characters,
            boundary_contract=boundary_contract,
            notation_policy=notation_policy,
            source_exceptions=source_exceptions,
            allowed_loose_list_break_lines=allowed_loose_list_break_lines,
            relocate_footnotes=relocate_footnotes,
        )
        moved = [
            replace(issue, line=line_map[issue.line - 1])
            if issue.line is not None and 0 < issue.line <= len(line_map)
            else issue
            for issue in result.issues
        ]
        return replace(result, issues=tuple(scan_issues + moved))

    lines = split_lines(text)
    verified_break_lines = set(allowed_loose_list_break_lines)
    markers, malformed = find_page_markers(lines)
    resolved_mode = (
        "annotated" if mode == "auto" and (markers or malformed) else "final"
    )
    if mode != "auto":
        resolved_mode = mode

    authorized_notations = (
        frozenset(rule.notation for rule in notation_policy.rules)
        if notation_policy is not None and resolved_mode == "final"
        else frozenset()
    )
    issues = _residue_issues(lines, resolved_mode, authorized_notations)
    issues.extend(_protected_region_issues(text))
    if not text:
        issues.append(
            Issue("error", "empty-file", None, "OCR Markdown file is empty")
        )
    elif not text.endswith(("\n", "\r")):
        issues.append(
            Issue(
                "error",
                "missing-final-newline",
                len(lines),
                "file must end with one newline",
            )
        )
    if lines and is_blank(lines[-1]):
        issues.append(
            Issue(
                "error",
                "extra-blank-line-at-eof",
                len(lines),
                "remove blank line at end of file",
            )
        )
    if notation_policy is not None:
        issues.extend(_notation_policy_issues(lines, notation_policy))
        if resolved_mode != "final":
            issues.append(
                Issue(
                    "error",
                    "notation-policy-requires-final",
                    None,
                    "source notation policy is a final-mode classification; "
                    "resolve annotated OCR confidence candidates first",
                )
            )
    boundaries: list[MarkerBoundary] = []
    if resolved_mode == "annotated":
        if not markers:
            issues.append(
                Issue(
                    "error",
                    "missing-page-markers",
                    None,
                    "annotated mode requires canonical page markers",
                )
            )
        for line_number, body in malformed:
            issues.append(
                Issue(
                    "error",
                    "malformed-page-marker",
                    line_number,
                    f"use canonical '<!-- page_001 -->' syntax: {body!r}",
                )
            )
        for problem in marker_sequence_problems(
            markers, expected_count, set(skip_pages or ())
        ):
            issues.append(Issue("error", "page-marker-sequence", None, problem))

        boundaries = classify_all_boundaries(lines, markers)
        if boundary_contract is None:
            issues.append(
                Issue(
                    "warning",
                    "unresolved-boundaries",
                    None,
                    "boundary suggestions are heuristic; provide --boundary-manifest "
                    "for an exact virtual-final audit",
                )
            )
            structural_scope = "annotated Markdown within page boundaries"
            structural_text = text
        else:
            contract_problems = boundary_contract_problems(
                lines, markers, boundary_contract
            )
            for problem in contract_problems:
                issues.append(
                    Issue("error", "boundary-contract", None, problem)
                )
            if malformed or contract_problems:
                structural_scope = "annotated Markdown within page boundaries"
                structural_text = text
            else:
                structural_scope = "virtual final from explicit boundary manifest"
                structural_text, virtual_break_lines = (
                    apply_boundary_contract_with_break_lines(
                        text,
                        boundary_contract,
                        relocate_footnotes=relocate_footnotes,
                    )
                )
                verified_break_lines.update(virtual_break_lines)
    else:
        for marker in markers:
            issues.append(
                Issue(
                    "error",
                    "page-marker-in-final",
                    marker.line_number,
                    f"page marker {marker.page} remains in final Markdown",
                )
            )
        for line_number, body in malformed:
            issues.append(
                Issue(
                    "error",
                    "page-marker-in-final",
                    line_number,
                    f"page-marker-like comment remains: {body!r}",
                )
            )
        if expected_count is not None or skip_pages:
            issues.append(
                Issue(
                    "warning",
                    "page-expectation-ignored",
                    None,
                    "page expectations cannot be verified in final mode",
                )
            )
        if boundary_contract is not None:
            issues.append(
                Issue(
                    "warning",
                    "boundary-contract-ignored",
                    None,
                    "boundary manifest is ignored in final mode",
                )
            )
        structural_scope = "final Markdown"
        structural_text = text

    issues.extend(
        _markdown_structure_issues(
            structural_text,
            structural_scope,
            frozenset(verified_break_lines),
        )
    )
    if resolved_mode == "final":
        issues.extend(_delimiter_issues(structural_text, structural_scope))
        issues.extend(_final_review_warning_issues(structural_text, structural_scope))
    issues.extend(
        _duplicate_paragraph_issues(
            structural_text, duplicate_min_characters, structural_scope
        )
    )
    if source_exceptions and resolved_mode != "final":
        issues.append(
            Issue(
                "error",
                "source-exceptions-require-final",
                None,
                "exact-location source exceptions can only be applied in final mode",
            )
        )
    else:
        issues = _apply_source_exceptions(
            issues, structural_text, source_exceptions
        )
    return AuditResult(
        mode=resolved_mode,
        marker_count=len(markers),
        boundaries=tuple(boundaries),
        issues=tuple(issues),
    )


def _read_utf8(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return handle.read()


def _ordered_issue_counts(
    issues: Sequence[Issue],
) -> list[tuple[str, str, int]]:
    counts = Counter((issue.severity, issue.code) for issue in issues)
    severity_order = {"error": 0, "warning": 1, "accepted": 2}
    return [
        (severity, code, count)
        for (severity, code), count in sorted(
            counts.items(),
            key=lambda item: (
                severity_order.get(item[0][0], len(severity_order)),
                item[0][0],
                item[0][1],
            ),
        )
    ]


def _issue_json(issue: Issue) -> dict[str, object]:
    """Return replay-stable issue identity without host-dependent messages."""

    return {
        "code": issue.code,
        "column": issue.column,
        "line": issue.line,
        "token": issue.token,
    }


def _write_json_report(
    path: Path,
    result: AuditResult,
    exit_status: int,
    *,
    target_text: str,
    requested_mode: str,
    expected_count: int | None,
    skip_pages: set[int],
    duplicate_min_characters: int,
    gate_paths: dict[str, Path],
    gate_sha256_overrides: dict[str, str] | None = None,
) -> None:
    """Write a stable report without timestamps or report-path-dependent data."""

    target_bytes = target_text.encode("utf-8")
    sealed_gate_hashes = gate_sha256_overrides or {}
    input_sha256 = {
        role: (
            sealed_gate_hashes[role]
            if role in sealed_gate_hashes
            else file_sha256(gate_paths[role])
            if gate_paths[role].is_file()
            else None
        )
        for role in OPTIONAL_GATE_ROLES
        if role in gate_paths
    }
    report = {
        "accepted_exceptions": [
            _issue_json(issue)
            for issue in result.issues
            if issue.severity == "accepted"
        ],
        "audit_profile": {
            "duplicate_min_chars": duplicate_min_characters,
            "expected_count": expected_count,
            "optional_gates": {
                role: role in gate_paths for role in OPTIONAL_GATE_ROLES
            },
            "requested_mode": requested_mode,
            "skip_pages": sorted(skip_pages),
        },
        "counts": {
            "accepted_exceptions": result.accepted_count,
            "errors": result.error_count,
            "markers": result.marker_count,
            "warnings": result.warning_count,
        },
        "errors": [
            _issue_json(issue)
            for issue in result.issues
            if issue.severity == "error"
        ],
        "exit_status": exit_status,
        "issue_counts": [
            {"code": code, "count": count, "severity": severity}
            for severity, code, count in _ordered_issue_counts(result.issues)
        ],
        "input_sha256": input_sha256,
        "mode": result.mode,
        "schema_version": 1,
        "target": {
            "bytes": len(target_bytes),
            "sha256": hashlib.sha256(target_bytes).hexdigest(),
        },
        "tool": {
            "name": "audit_ocr_markdown.py",
            "sha256": file_sha256(Path(__file__)),
        },
        "warnings": [
            _issue_json(issue)
            for issue in result.issues
            if issue.severity == "warning"
        ],
    }
    rendered = json.dumps(
        report, ensure_ascii=False, indent=2, sort_keys=True
    ) + "\n"
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(rendered)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit annotated or final Jyut OCR Markdown without Git dependencies."
    )
    parser.add_argument("target", type=Path, help="Markdown file to audit")
    parser.add_argument(
        "--mode",
        choices=("auto", "annotated", "final"),
        default="auto",
        help="auto detects annotated files from page-marker comments",
    )
    parser.add_argument(
        "--expected-count",
        "--expected-page-count",
        "--expected-pages",
        dest="expected_count",
        type=int,
        help="total PDF page count (before --skip-pages exclusions)",
    )
    parser.add_argument(
        "--skip-pages",
        action="append",
        metavar="SPEC",
        help=(
            "annotated-mode pages intentionally without markers, for example "
            "17 or 2,5-7; a page manifest must also record marker_expected=false"
        ),
    )
    parser.add_argument(
        "--boundary-manifest",
        type=Path,
        help="explicit JSON boundary contract for an exact annotated-to-final audit",
    )
    parser.add_argument(
        "--annotated-source",
        type=Path,
        help=(
            "structured-profile annotated source used with --boundary-manifest "
            "to reconstruct and verify a final target"
        ),
    )
    parser.add_argument(
        "--duplicate-min-chars",
        type=int,
        default=120,
        metavar="N",
        help="minimum normalized paragraph length for duplicate warnings (default: 120)",
    )
    parser.add_argument(
        "--notation-policy",
        type=Path,
        help=(
            "book-specific JSON inventory of explicitly authorized source "
            "notation; OCR confidence markup still requires separate resolution"
        ),
    )
    parser.add_argument(
        "--source-exceptions",
        type=Path,
        help=(
            "duplicate-safe JSON ledger for exact-location, PDF-verified unmatched "
            "source punctuation; final mode only"
        ),
    )
    parser.add_argument(
        "--page-manifest",
        type=Path,
        help=(
            "page/render provenance manifest; use together with --source-pdf to "
            "rehash the selected PDF and every declared render; annotated mode "
            "immediately verifies marker_expected coverage, while final mode "
            "verifies the coverage of --annotated-source"
        ),
    )
    parser.add_argument(
        "--source-pdf",
        type=Path,
        help=(
            "current path of the source PDF whose SHA-256 must match "
            "--page-manifest; use together with --page-manifest"
        ),
    )
    parser.add_argument(
        "--relocate-footnotes",
        action="store_true",
        help=(
            "match finalize_page_markers.py --relocate-footnotes when replaying "
            "a boundary manifest against --annotated-source or virtual-final mode"
        ),
    )
    parser.add_argument(
        "--summary-only",
        action="store_true",
        help=(
            "suppress per-boundary and per-issue lines while retaining "
            "deterministic issue counts and the normal audit summary"
        ),
    )
    parser.add_argument(
        "--json-report",
        type=Path,
        metavar="PATH",
        help=(
            "write a deterministic machine-readable audit report; stdout and "
            "the normal exit status are unchanged"
        ),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.source_pdf is not None and args.page_manifest is None:
        parser.error("--page-manifest and --source-pdf must be used together")
    if args.page_manifest is not None and args.source_pdf is None:
        manifest_is_images_dir = False
        try:
            manifest_is_images_dir = (
                load_page_manifest(args.page_manifest).source_kind == "images-dir"
            )
        except (OSError, UnicodeDecodeError, ValueError):
            manifest_is_images_dir = False
        if not manifest_is_images_dir:
            parser.error("--page-manifest and --source-pdf must be used together")
    if args.annotated_source is not None and args.boundary_manifest is None:
        parser.error("--annotated-source requires --boundary-manifest")
    if args.annotated_source is not None and paths_refer_to_same_file(
        args.annotated_source, args.target
    ):
        parser.error("--annotated-source must differ from the final target")
    if (
        args.annotated_source is not None
        and args.boundary_manifest is not None
        and paths_refer_to_same_file(
            args.annotated_source, args.boundary_manifest
        )
    ):
        parser.error("--annotated-source must differ from --boundary-manifest")
    gate_paths = {
        role: path
        for role, path in (
            ("annotated_source", args.annotated_source),
            ("boundary_manifest", args.boundary_manifest),
            ("notation_policy", args.notation_policy),
            ("page_manifest", args.page_manifest),
            ("source_exceptions", args.source_exceptions),
            ("source_pdf", args.source_pdf),
        )
        if path is not None
    }
    if args.json_report is not None:
        input_paths = (args.target, Path(__file__), *gate_paths.values())
        for input_path in input_paths:
            if paths_refer_to_same_file(args.json_report, input_path):
                parser.error(
                    "--json-report must differ from every audit input: "
                    f"{input_path}"
                )
    try:
        skip_pages = parse_page_spec(args.skip_pages)
        structured_annotated_text: str | None = None
        gate_sha256_overrides: dict[str, str] = {}
        if args.annotated_source is not None:
            annotated_bytes = args.annotated_source.read_bytes()
            structured_annotated_text = annotated_bytes.decode("utf-8")
            assert args.boundary_manifest is not None
            boundary_bytes = args.boundary_manifest.read_bytes()
            boundary_contract = parse_boundary_manifest(boundary_bytes)
            gate_sha256_overrides = {
                "annotated_source": hashlib.sha256(annotated_bytes).hexdigest(),
                "boundary_manifest": hashlib.sha256(boundary_bytes).hexdigest(),
            }
        else:
            boundary_contract = (
                load_boundary_manifest(args.boundary_manifest)
                if args.boundary_manifest is not None
                else None
            )
        notation_policy = (
            load_notation_policy(args.notation_policy)
            if args.notation_policy is not None
            else None
        )
        source_exceptions = (
            load_source_exceptions(args.source_exceptions)
            if args.source_exceptions is not None
            else ()
        )
        text = _read_utf8(args.target)
        preview_markers, preview_malformed = find_page_markers(split_lines(text))
        target_is_final = args.mode == "final" or (
            args.mode == "auto" and not preview_markers and not preview_malformed
        )
        verified_break_lines: set[int] = set()
        structured_proof_issues: list[Issue] = []
        if structured_annotated_text is not None:
            if not target_is_final:
                structured_proof_issues.append(
                    Issue(
                        "error",
                        "annotated-source-requires-final",
                        None,
                        "--annotated-source can only prove a final-mode target",
                    )
                )
            else:
                assert boundary_contract is not None
                rebuilt, structured_break_lines = (
                    apply_boundary_contract_with_break_lines(
                        structured_annotated_text,
                        boundary_contract,
                        relocate_footnotes=args.relocate_footnotes,
                    )
                )
                if rebuilt != (strip_scan_marks(text) if SCAN_MARK_RE.search(text) else text):
                    structured_proof_issues.append(
                        Issue(
                            "error",
                            "structured-final-stale",
                            None,
                            "final target is not the exact result of applying the "
                            "supplied boundary manifest to --annotated-source",
                        )
                    )
                else:
                    verified_break_lines.update(structured_break_lines)
        result = audit_text(
            text,
            mode=args.mode,
            expected_count=args.expected_count,
            skip_pages=skip_pages,
            duplicate_min_characters=args.duplicate_min_chars,
            boundary_contract=(
                None if structured_annotated_text is not None else boundary_contract
            ),
            notation_policy=notation_policy,
            source_exceptions=source_exceptions,
            allowed_loose_list_break_lines=frozenset(verified_break_lines),
            relocate_footnotes=args.relocate_footnotes,
        )
        gate_issues: list[Issue] = list(structured_proof_issues)
        if args.page_manifest is not None:
            gate_issues.extend(
                Issue("error", code, None, message)
                for code, message in page_manifest_problems(
                    args.page_manifest,
                    source_pdf_path=args.source_pdf,
                )
            )
            if result.mode == "annotated":
                gate_issues.extend(
                    Issue("error", code, None, message)
                    for code, message in page_manifest_marker_coverage_problems(
                        args.page_manifest,
                        annotated_path=args.target,
                    )
                )
            elif structured_annotated_text is not None:
                assert args.annotated_source is not None
                gate_issues.extend(
                    Issue("error", code, None, message)
                    for code, message in page_manifest_marker_coverage_problems(
                        args.page_manifest,
                        annotated_path=args.annotated_source,
                    )
                )
        if gate_issues:
            result = AuditResult(
                mode=result.mode,
                marker_count=result.marker_count,
                boundaries=result.boundaries,
                issues=(*result.issues, *gate_issues),
            )
    except (OSError, UnicodeError, ValueError) as error:
        parser.error(str(error))

    exit_status = 1 if result.error_count else 0
    if args.json_report is not None:
        try:
            _write_json_report(
                args.json_report,
                result,
                exit_status,
                target_text=text,
                requested_mode=args.mode,
                expected_count=args.expected_count,
                skip_pages=skip_pages,
                duplicate_min_characters=args.duplicate_min_chars,
                gate_paths=gate_paths,
                gate_sha256_overrides=gate_sha256_overrides,
            )
        except (OSError, UnicodeError, ValueError) as error:
            parser.error(str(error))

    print(f"MODE {result.mode}")
    print(f"PAGE MARKERS {result.marker_count}")
    if args.summary_only:
        for severity, code, count in _ordered_issue_counts(result.issues):
            print(
                f"ISSUE-COUNT severity={severity} code={code} count={count}"
            )
    else:
        for boundary in result.boundaries:
            marker = boundary.marker
            print(
                "BOUNDARY-SUGGESTION "
                f"line={marker.line_number} page={marker.page} "
                f"suggested={boundary.kind} "
                f"previous={boundary.previous_line or '-'} "
                f"next={boundary.next_line or '-'} "
                "authority=heuristic-only"
            )
        for issue in result.issues:
            location = str(args.target)
            if issue.line is not None:
                location += f":{issue.line}"
                if issue.column is not None:
                    location += f":{issue.column}"
            print(
                f"{issue.severity.upper()} {location} "
                f"[{issue.code}] {issue.message}"
            )
    print(
        f"SUMMARY errors={result.error_count} warnings={result.warning_count} "
        f"accepted={result.accepted_count} markers={result.marker_count}"
    )
    return exit_status


if __name__ == "__main__":
    sys.exit(main())
