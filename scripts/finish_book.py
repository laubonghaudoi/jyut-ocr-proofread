#!/usr/bin/env python3
"""Finish a proofread book in one command: assemble its sealed pages, repair
the book, take out the page markers, write the doubt list, and clean up the
working files once the book is delivered.

    python3 scripts/finish_book.py BOOK

BOOK is the book's folder: the one that holds phase 3's sealed pages, both
engines' drafts, the renders, book-profile.json and the page manifest
(survey_pdf.py's).  Each is found by the book's layout (proofread/,
ocr-paddle/, ocr-hunyuan/, renders/, book-profile.json, page-manifest.json),
by what the profile (`sources`) and the page manifest (`render_file`) name,
or by the files themselves (the one folder of sealed pages; the one folder of
each engine's drafts); --proofread, --renders, --ocr-a, --ocr-b, --profile
and --page-manifest name one when the book lays them out otherwise.

The chain, in order.  Every step can be run again: a step whose output is
current is kept, and a step that was stopped goes on where it stopped.

1. assemble.  Every page the page manifest expects must be sealed by phase 3
   (complete, its seal intact, sealed on the manifest's render).  Missing or
   incomplete pages exit 3; invalid seals, or invalid content-fidelity-v2
   evidence on a page that has any, exit 2.  write_assembly_inputs() writes
   the sealed texts, verbatim, as one segment with canonical page markers
   (assembled/segments/), the ordered segment manifest, the page list
   (page-sources.json) and a byte copy of the page manifest, and
   assemble_ocr_segments.py writes
   assembled/combined-annotated.md and its receipt.  All of it is built in a
   partial folder and renamed into place.  An assembly that still matches
   the sealed pages (the page list's hashes, a replay of the segments, each
   page's text) is kept; one that does not is moved aside
   (assembled.stale-<time>/), never deleted.
2. repair.  repair_book.py BOOK --output BOOK/repaired: rules on the CPU,
   no model and no model server.  A finished repair of the same inputs,
   code and options is kept; any other earlier repair folder is repaired
   into again (--resume).
3. finalize.  finalize_page_markers.py with the boundaries.json the repair
   wrote turns repaired/combined-repaired.md into BOOK/final.md, which must
   then hold no page marker; the final audit (audit_ocr_markdown.py --mode
   final) runs on it, and its errors are doubts, not a failure, on both
   routes (--single-engine too): doubts.md lists them, the RESULT line counts
   them, and the book is delivered.  Before it,
   each figure (a map, a chart, a picture, a plate reproducing an original:
   scripts/_figures.py) is cut from its render into BOOK/figures/ and its
   image line put after its caption in a copy of the repaired book
   (finish/combined-figures.md), which the marker removal and the audit
   then read; finish/figures.json lists them.  A plate's transcription
   goes from that copy, its image line in its place, every line taken out
   listed in doubts.md; a page break that ran such a line on is a
   paragraph break in finish/boundaries.json, a copy of the repair's
   boundaries the marker removal and the audit read then.
   In that copy, after the image lines, each call and note a page pairs
   are written as a Markdown footnote (scripts/_footnotes.py: the printed
   number as its label, [^240]; a number used again gets [^1-2], [^1-3]
   ..., so labels are unique; --renumber-footnotes numbers them 1, 2, 3
   ... through the book), the rule above a page's notes taken when all of
   them are written; what does not pair stays as printed, finish/
   footnotes.json says why, and doubts.md has one doubt for each such page
   unless phase 3 doubts its note numbers already.  Definitions stay where
   the notes are printed; with --relocate-footnotes the marker removal
   puts each one after the block that holds its call
   (_ocr_markdown.place_footnotes).
4. doubts.  BOOK/doubts.md: a list, by kind and page, of what the
   pipeline could not settle - the research queue (proper names no glyph can
   settle), phase 3's doubts, the repair's doubts, the defect counters still
   hit after the repair, the final audit's errors - ranked: a count of every
   kind, then what most likely changes the text first (the characters, then
   the marks, the structure, the tables, the figures, the format), every
   item's detail (a kind's first ten shown, the rest folded in a <details>
   block, a line a page: its copy beside the PDF is all the cleanup
   leaves), a doubt whose flagged text is the running head's (the repair's
   book model: its stems, suffixes, the page's folio) folded last with no
   detail; and
   finish/doubts.json with every item (`noise` marks the folded ones).  One
   item for each figure links its picture; a doubt on a line a plate took
   out says so; doubts.md names no crop: it is for the person who reads
   the book against the PDF.
5. clean.  Once the copies are beside the PDF (written, or already
   current there), clean_book.py's default cleanup with the renders kept:
   the pictures the pipeline cuts again from the renders (phase 3's crops
   beside the sealed pages, repaired/crops/, book-profile-crops/), the
   stale assemblies, the pipeline's temporary files and the draft
   (BOOK/draft.md, and the X-draft.md beside the PDF when the pipeline
   wrote it) go; the text state stays - the sealed pages, the drafts,
   repaired/ without its crops, assembled/, the profile, the page
   manifest, finish/, final.md and doubts.md - so the book can be repaired
   in place, and so do the renders, because that repair verifies every
   render against the page manifest and renders cut again from the PDF
   match only while pdftoppm renders the same bytes (3 pages of a 396-page
   book did under poppler 26.01 after the OS upgrade of 2026-10-02; under
   another poppler the book could not be repaired in place at all).
   --clean-renders removes them too, as `clean_book.py BOOK` on its own
   does (survey_pdf.py --renders-only puts them back; a run of this
   command without renders says so, exit 2).  BOOK/cleaned.json records
   what went.  Measured by du on a 609-page book (2026-10-02): about 460 of
   635 MB would go, 132 of them the renders; a 396-page book's folder gave
   back 250 of 411 MB when the command ran, renders included, on a scratch
   copy.  --keep-work keeps everything; so does --no-deliver, or a copy
   that could not be written, since the cleanup checks the copies beside
   the PDF.  A cleanup refused or crashed is a WARNING line, never a
   failed finish; one stopped part way (a removal failed) is a WARNING
   line naming what went and the command that finishes it.

final.md and doubts.md are the person's once written: when the command runs
again and either is not what it last wrote there (the user's corrections,
ticks in the doubt list, or a file this command never wrote), that file is
moved aside to final.edited-<time>.md / doubts.edited-<time>.md, never
overwritten, and the RESULT line names the copy.  finish/written.json keeps
the SHA-256 of what it wrote.  Nothing the command reads may lie in
assembled/, which it moves aside when stale (exit 2).

Beside the book's PDF (the one the page manifest names), final.md and
doubts.md are copied as X.md and X-doubts.md for X.pdf, and the figures'
pictures into X-圖/, read from there by X.md's image lines
(scripts/_deliver.py; --no-deliver: not).  A copy never replaces a file the
pipeline did not write there, and one the person edited is moved aside
first; a copy that cannot be written is a WARNING line, never a failure.

What an agent sees is one line and the paths.  stdout is exactly
`[finish] RESULT exit=N STATE finish_book.py: ...`, then `final.md: PATH` and
`doubts.md: PATH` when they are written, then `figures beside the PDF: PATH
(N pictures)`, `final.md beside the PDF: PATH` and `doubts.md beside the PDF:
PATH` for the copies written.  The RESULT line says `N of M figures kept as
pictures in figures/` when the book has figures, and ends with `; freed M MB`
when the fifth step cleaned, `; cleanup stopped` when it stopped part way,
`; work kept` when it did not run.
Every step's own output goes to
BOOK/finish/finish-book.log, which also gets `[finish] step K of 5: ...`
lines, and `WARNING ...` lines (counted in the RESULT line) for what the
agent must pass on; scripts/wait_for_run.py BOOK LOG reads them while the run
goes on (LOG is the file this command's stdout goes to) and reads the RESULT
line when it ends.  A second run on the same book is refused before it
writes anything there.  Nothing is printed or written for the agent to look
at a page image: phase 3's questions and doubts.md stand in for that (the
figures' pictures are the person's).

Engine A must be PaddleOCR-VL and engine B HunyuanOCR, as their drafts' JSON
says (proofread_pages.engine_roles_problem): swapped folders, or another
engine's drafts in either role, exit 2 before anything is written.  A book
made from a folder of images (survey_pdf.py --images-dir: no source PDF) is
not copied anywhere, and its working files are kept.

Exit codes:
    0  done: final.md and doubts.md are written (and delivered beside the PDF
       unless --no-deliver), the final audit's errors among the doubts
    1  a step failed: the assembly or the repair did not verify (repair exit
       4 or 5), finalize refused, or page markers are left - read
       finish/finish-book.log; the same command fails the same way
    2  wrong arguments, or the book's inputs are missing, ambiguous or fail
       verification (a sealed page edited after sealing, a sealed page the
       manifest does not know, engine drafts in the wrong roles, another
       finish_book.py on the same book)
    3  not ready: pages the manifest expects are not sealed yet (phase 3 has
       not finished them) - run proofread_pages.py on them first
    4  stopped (SIGTERM, SIGINT) - run the same command again; nothing done
       is lost
"""

from __future__ import annotations

import argparse
import contextlib
from dataclasses import dataclass, field
import datetime as _dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import sys
import time
from typing import Any, Callable, Iterator, Mapping, Sequence

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from jyut_ocr.finish import deliver as _deliver  # noqa: E402
from jyut_ocr.finish import figures as _figures  # noqa: E402
from jyut_ocr.finish import footnotes as _footnotes  # noqa: E402
from jyut_ocr.finish import folio as _folio  # noqa: E402
from jyut_ocr.finish import residue as _residue  # noqa: E402
from jyut_ocr.core.ocr_markdown import SCAN_MARK_RE  # noqa: E402

EXIT_DONE, EXIT_FAILED, EXIT_USAGE, EXIT_NOT_READY, EXIT_STOPPED = 0, 1, 2, 3, 4
STATE = {EXIT_DONE: "DONE", EXIT_FAILED: "FAILED", EXIT_USAGE: "FAILED", EXIT_NOT_READY: "NOT READY",
         EXIT_STOPPED: "STOPPED"}

# What the command writes, under BOOK.
FINAL = "final.md"
DOUBTS = "doubts.md"
FINISH_DIR = "finish"                      # its own files
LOG_NAME = "finish-book.log"
REPORT_NAME = "finish-report.json"
DOUBTS_JSON = "doubts.json"
AUDIT_NAME = "final-audit.json"
WRITTEN_NAME = "written.json"              # the SHA-256 of each final.md and doubts.md it wrote
WRITTEN_KEPT = 50                          # how many of them it remembers, per file
CLEANED_NAME = "cleaned.json"              # clean_book.py's record of the fifth step
FIGURES_JSON = "figures.json"              # finish/: the figures kept as pictures (scripts/_figures.py)
FIGURES_SOURCE = "combined-figures.md"     # finish/: the repaired book with their image lines and footnotes, its loops and stamps out
FOOTNOTES_JSON = "footnotes.json"          # finish/: the footnotes written, the pages left as printed (_footnotes.py)
RESIDUE_JSON = "residue.json"              # finish/: the OCR loops and library stamps taken out (jyut_ocr/finish/residue.py)
SCAN_FINAL = "final-scan.md"               # finish/: final.md with a <!-- scan N --> where each PDF page starts, delivered as X.md
FOLIO_NAME = "folio.json"                  # finish/: each PDF page's printed page number (scripts/jyut_ocr/finish/folio.py), as X-folio.json
# The repair's B4 mark of an unpaired note at a line's start (_repair_brackets.UNPAIRED_HEAD),
# written a blockquote in final.md.
UNPAIRED_NOTE_LINE = re.compile(r"(?m)^( {0,3})\[\^unpaired-\d+-\d+\]: ")
BOUNDARIES_NAME = "boundaries.json"        # finish/: the repair's, a join to a plate's text taken out made a break
LOCK_NAME = ".lock"
ASSEMBLED = "assembled"
PARTIAL = ".assembled.partial"
REPAIRED = "repaired"
STEPS = 5
RESULT_PREFIX = "[finish] RESULT"
STEP_PREFIX = "[finish] step"
TOOL = "finish_book.py"

# The engines' names in their drafts' JSON (run_paddleocr_vl.py, run_hunyuanocr.py).
ENGINE_A_NAME = "PaddleOCR-VL"
ENGINE_B_NAME = "HunyuanOCR"
SEGMENT_NAME = "segments/s01-p{start:04d}-{end:04d}.md"
# doubts.md: detail lines shown per kind; the rest folded under them.
SHOWN_PER_KIND = 10
DETAIL_CHARS = 220


class FinishError(Exception):
    """A step cannot go on: CODE is the exit code, the message says why."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


class Stopped(BaseException):
    """SIGTERM or SIGINT (a BaseException: no tool's `except Exception` keeps it)."""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=TOOL, description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("book", type=Path, help="the book's folder (phase 3's sealed pages, drafts, renders, profile)")
    for name, what in (("proofread", "phase 3's sealed pages"), ("renders", "the page renders"),
                       ("ocr-a", "engine A's drafts (PaddleOCR-VL)"), ("ocr-b", "engine B's drafts (HunyuanOCR)"),
                       ("profile", "book-profile.json"), ("page-manifest", "survey_pdf.py's page-manifest.json")):
        parser.add_argument(f"--{name}", type=Path, help=f"{what} (default: found in the book's folder)")
    parser.add_argument("--single-engine", action="store_true",
                        help="finalize image-reviewed single-engine pages; requires --ocr-a, rejects --ocr-b, "
                             "skips two-engine repair, keeps unresolved page joins separate and keeps work")
    parser.add_argument("--workers", type=int, default=min(6, os.cpu_count() or 1),
                        help="CPU processes for the repair's book model and counters")
    parser.add_argument("--extract-figures", action="store_true",
                        help="opt in to cropping figure/plate regions into figures/ and replacing plate transcriptions "
                             "with image links (default: disabled so full-page plate/chart transcriptions stay intact)")
    parser.add_argument("--renumber-footnotes", action="store_true",
                        help="renumber paired footnotes sequentially 1, 2, 3... across the book (default: preserve "
                             "each footnote's printed numeric label such as [^240]; a printed number used again "
                             "becomes [^1-2], [^1-3]... so labels stay unique)")
    parser.add_argument("--relocate-footnotes", action="store_true",
                        help="relocate footnote definitions immediately after the block holding their call when "
                             "removing page markers (default: keep definitions in place at the page/section foot)")
    parser.add_argument("--no-scan-marks", action="store_true",
                        help="deliver X.md without its <!-- scan N --> page marks (default: final.md's text with a mark "
                             "where each PDF page starts, finish/final-scan.md; references/long-book-workflow.md "
                             "〈頁碼標記〉)")
    parser.add_argument("--no-deliver", action="store_true",
                        help="do not copy final.md and doubts.md beside the book's PDF as X.md and X-doubts.md "
                             "(scripts/jyut_ocr/finish/deliver.py: the PDF the page manifest names; a file there the pipeline did "
                             "not write is left alone)")
    parser.add_argument("--keep-work", action="store_true",
                        help="keep the working files after the delivery: no fifth step (clean_book.py's cleanup of "
                             "the crops, the stale assemblies, the temporary files and the draft)")
    parser.add_argument("--clean-renders", action="store_true",
                        help="the fifth step removes the renders too (by default they stay: a repair in place needs "
                             "renders that hash to the page manifest's, and survey_pdf.py --renders-only gives those "
                             "back only under the same pdftoppm)")
    return parser


# --- where the inputs are -------------------------------------------------------------------

@dataclass
class Inputs:
    book: Path
    proofread: Path
    renders: Path
    ocr_a: Path
    ocr_b: Path | None
    profile: Path | None
    page_manifest: Path
    notes: list[str] = field(default_factory=list)
    single_engine: bool = False

    def as_dict(self) -> dict[str, str | None]:
        return {name: (str(getattr(self, name)) if getattr(self, name) is not None else None)
                for name in ("proofread", "renders", "ocr_a", "ocr_b", "profile", "page_manifest")}


PAGE_FILE = re.compile(r"page-(\d{4,})\.(md|json|txt|png)")


def _page_numbers(folder: Path, suffix: str) -> list[int]:
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    out = []
    for name in names:
        match = PAGE_FILE.fullmatch(name)
        if match and match.group(2) == suffix:
            out.append(int(match.group(1)))
    return sorted(out)


def _is_sealed_folder(folder: Path) -> bool:
    """Whether FOLDER holds phase 3's sealed pages: page-NNNN.md beside a
    page-NNNN.json that carries a Markdown seal."""
    for scan in _page_numbers(folder, "md")[:3]:
        try:
            record = json.loads((folder / f"page-{scan:04d}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(record, dict) and (record.get("provenance") or {}).get("markdownSha256"):
            return True
    return False


def _draft_engine(folder: Path) -> str | None:
    """The engine that wrote the drafts in FOLDER (their JSON's `engine`)."""
    for scan in _page_numbers(folder, "json")[:3]:
        try:
            record = json.loads((folder / f"page-{scan:04d}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(record, dict) and isinstance(record.get("engine"), str) and _page_numbers(folder, "txt"):
            return record["engine"]
    return None


def _subfolders(book: Path) -> list[Path]:
    try:
        return sorted(p for p in book.iterdir() if p.is_dir() and not p.name.startswith("."))
    except OSError:
        return []


def _one(found: Sequence[Path], what: str, switch: str) -> Path:
    if len(found) == 1:
        return found[0]
    if not found:
        raise FinishError(EXIT_USAGE, f"no {what} found in the book's folder - name it with {switch}")
    raise FinishError(EXIT_USAGE, f"more than one folder holds {what} ({', '.join(p.name for p in found)}) - "
                                  f"name the one phase 3 used with {switch}")


def _given(path: Path | None) -> Path | None:
    return Path(os.path.realpath(os.path.expanduser(str(path)))) if path is not None else None


def resolve_inputs(book: Path, arguments: argparse.Namespace) -> Inputs:
    """Where each input is: as given, else the book's layout, else what the
    profile and the page manifest name, else the one folder that holds it."""
    book = _given(book)
    assert book is not None
    if not book.is_dir():
        raise FinishError(EXIT_USAGE, f"{book} is not a folder")
    from jyut_ocr.ocr.engines import read_book_engine_record
    try:
        read_book_engine_record(book)
    except ValueError as exc:
        raise FinishError(EXIT_USAGE, str(exc)) from exc
    notes: list[str] = []
    single_engine = bool(getattr(arguments, "single_engine", False))
    if single_engine:
        if arguments.ocr_b is not None:
            raise FinishError(EXIT_USAGE, "--single-engine cannot be combined with --ocr-b")
        if arguments.ocr_a is None:
            raise FinishError(EXIT_USAGE, "--single-engine requires --ocr-a naming the one actual draft folder")
        if getattr(arguments, "extract_figures", False):
            raise FinishError(EXIT_USAGE, "--single-engine preserves full-page transcription; --extract-figures is unsupported")

    proofread = _given(arguments.proofread)
    if proofread is None:
        if _is_sealed_folder(book / "proofread"):
            proofread = book / "proofread"
        else:
            proofread = _one([p for p in _subfolders(book) if _is_sealed_folder(p)], "phase 3's sealed pages",
                             "--proofread")
    if not _page_numbers(proofread, "md"):
        raise FinishError(EXIT_USAGE, f"no sealed pages in {proofread}")

    profile = _given(arguments.profile)
    if profile is None and (book / "book-profile.json").is_file():
        profile = book / "book-profile.json"
    sources: dict[str, Any] = {}
    if profile is not None:
        try:
            data = json.loads(profile.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise FinishError(EXIT_USAGE, f"{profile}: unreadable: {error}") from error
        sources = (data.get("sources") or {}) if isinstance(data, dict) else {}
    elif not single_engine:
        notes.append("no book-profile.json found: the repair runs without the book profile")

    def named(key: str) -> Path | None:
        """What the profile's `sources` names (where the profile was made)."""
        value = sources.get(key)
        return Path(os.path.realpath(value)) if isinstance(value, str) and value else None

    def inside(path: Path | None) -> bool:
        return path is not None and (path == book or book in path.parents)

    def drafts(given: Path | None, key: str, default: str, engine: str, switch: str) -> Path:
        """Explicit inputs, then the OCR run record checked against the
        profile; without a record, preserve legacy profile/default discovery.
        A copied book relocates the profile's old paths by folder name."""
        if given is not None:
            return given
        source = named(key)
        from jyut_ocr.ocr.engines import recorded_draft_directory
        recorded = recorded_draft_directory(book, key[-1])
        if recorded is not None:
            if not _page_numbers(recorded, "txt"):
                raise FinishError(EXIT_USAGE, f"the book's OCR run records {key} in {recorded}, but its drafts "
                                              "are missing; finish that OCR run first")
            profile_source = source
            if source is not None and not inside(source) and _page_numbers(book / source.name, "txt"):
                profile_source = book / source.name
            if profile_source is not None and profile_source.resolve() != recorded.resolve():
                raise FinishError(EXIT_USAGE, f"the book's OCR run records {key} in {recorded}, but the profile "
                                              f"names {profile_source}; re-run book_profile.py for the current "
                                              f"drafts, or explicitly name the intended inputs with {switch} and --profile")
            return recorded
        if inside(source) and _page_numbers(source, "txt"):
            return source
        if source is not None and not inside(source) and _page_numbers(book / source.name, "txt"):
            return book / source.name
        if _page_numbers(book / default, "txt"):
            return book / default
        found = [p for p in _subfolders(book) if _draft_engine(p) == engine]
        if not found and source is not None and _page_numbers(source, "txt"):
            return source
        return _one(found, f"{engine}'s drafts", switch)

    ocr_a = drafts(_given(arguments.ocr_a), "draftA", "ocr-paddle", ENGINE_A_NAME, "--ocr-a")
    ocr_b = (None if single_engine else
             drafts(_given(arguments.ocr_b), "draftB", "ocr-hunyuan", ENGINE_B_NAME, "--ocr-b"))
    if single_engine and not _page_numbers(ocr_a, "txt"):
        raise FinishError(EXIT_USAGE, f"no actual OCR drafts found in --ocr-a {ocr_a}")
    if single_engine:
        import proofread_pages as pp
        contract_errors = pp.draft_engine_evidence(ocr_a).get("contractErrors") or []
        if contract_errors:
            raise FinishError(EXIT_USAGE, "invalid layout contract: " + "; ".join(contract_errors))
    if ocr_a == ocr_b:
        raise FinishError(EXIT_USAGE, f"engine A's and engine B's drafts are the same folder {ocr_a}")
    if ocr_b is not None:
        # The repair reads engine A's layout and engine B's text: swapped or
        # other engines' drafts are refused, not repaired against.
        import proofread_pages as pp
        problem = pp.engine_roles_problem(ocr_a, ocr_b, "--ocr-a", "--ocr-b")
        if problem:
            raise FinishError(EXIT_USAGE, problem)

    manifest = _given(arguments.page_manifest)
    if manifest is None:
        candidates = [book / "page-manifest.json", book / "renders" / "page-manifest.json"]
        if inside(named("renders")):
            candidates.append(named("renders").parent / "page-manifest.json")
        manifest = next((Path(os.path.realpath(c)) for c in candidates if c.is_file()), None)
        if manifest is None:
            raise FinishError(EXIT_USAGE, "no page-manifest.json (survey_pdf.py's) found - name it with "
                                          "--page-manifest")

    renders = _given(arguments.renders)
    if renders is None:
        candidates = []
        try:
            from jyut_ocr.core.ocr_markdown import load_page_manifest
            first = load_page_manifest(manifest).pages[0]
            candidates.append(first.render_path.parent)
        except Exception:  # noqa: BLE001 - verified with its own message below
            pass
        if inside(named("renders")):
            candidates.append(named("renders"))
        candidates += [book / "renders", book / "renders" / "renders"]
        renders = next((Path(os.path.realpath(c)) for c in candidates if _page_numbers(c, "png")), None)
        if renders is None:
            if (book / CLEANED_NAME).is_file():
                # clean_book.py removed them (cleaned.json says when); the line is the
                # command to run, with the manifest's PDF when it can be read.
                pdf = "PDF"
                with contextlib.suppress(OSError, ValueError, AttributeError, TypeError):
                    named = json.loads(manifest.read_text(encoding="utf-8")).get("source_pdf")
                    if isinstance(named, str) and named:
                        path = Path(named).expanduser()
                        pdf = shlex.quote(str(path if path.is_absolute() else manifest.parent / path))
                raise FinishError(EXIT_USAGE, f"no folder of page renders (page-NNNN.png): they were removed after "
                                              f"the book was finished ({CLEANED_NAME}) - put them back with `python3 "
                                              f"scripts/survey_pdf.py {pdf} {shlex.quote(str(manifest.parent))} "
                                              "--renders-only` (the page manifest's source_pdf and folder; it "
                                              "renders the missing pages and verifies them against the manifest), "
                                              "then run this command again")
            raise FinishError(EXIT_USAGE, "no folder of page renders (page-NNNN.png) found - name it with --renders")
    # assembled/ is moved aside whole when it no longer matches the sealed
    # pages (and .assembled.partial/ is deleted): an input there would go
    # with it.
    for switch, path in (("--proofread", proofread), ("--renders", renders), ("--ocr-a", ocr_a),
                         ("--ocr-b", ocr_b), ("--profile", profile), ("--page-manifest", manifest)):
        for own in (book / ASSEMBLED, book / PARTIAL):
            if path is not None and (path == own or own in path.parents):
                raise FinishError(EXIT_USAGE, f"{switch} {path} is in {own.name}/, which {TOOL} writes and moves "
                                              f"aside - move it out (or rename {own.name}/) and name it with {switch}")
    return Inputs(book, proofread, renders, ocr_a, ocr_b, profile, manifest, notes, single_engine)


# --- the sealed pages -------------------------------------------------------------------------

@dataclass
class Sealed:
    """The book as phase 3 sealed it: the manifest's bytes, marker policy and
    render hashes; each sealed page's text, record and page-list row."""
    manifest_bytes: bytes
    expected: int
    marker: dict[int, bool]
    texts: dict[int, str]
    records: dict[int, dict[str, Any]]
    rows: list[dict[str, Any]]
    source_pdf: str | None

    def marker_pages(self) -> list[int]:
        return [scan for scan in sorted(self.marker) if self.marker[scan]]


def _compress(pages: Sequence[int], comma: str = ", ", dash: str = "-") -> str:
    """1, 2, 3, 5 -> "1-3, 5" (doubts.md: "1–3、5")."""
    pages = sorted(set(pages))
    runs: list[str] = []
    start = previous = None
    for page in pages + [None]:  # type: ignore[list-item]
        if page is not None and previous is not None and page == previous + 1:
            previous = page
            continue
        if start is not None:
            runs.append(str(start) if start == previous else f"{start}{dash}{previous}")
        start = previous = page
    return comma.join(runs)


def _pages(pages: Sequence[int]) -> str:
    return _compress(pages, "、", "–")


def read_sealed(inputs: Inputs, log: "Log") -> Sealed:
    """Verify phase 3's sealed pages against their seals and the page
    manifest.  NOT READY (exit 3) when a page the manifest expects is missing,
    incomplete or sealed on another render; exit 2 when a seal is broken,
    content-fidelity-v2 evidence a page carries is invalid (a page without
    any, proofread with the switch off, needs none), or a sealed page is not
    the manifest's.  These checks also run before reusing an earlier assembly."""
    import proofread_pages as pp
    from jyut_ocr.repair import inputs as ri
    from jyut_ocr.core import content_fidelity as fidelity
    from jyut_ocr.core.ocr_markdown import load_page_manifest

    try:
        manifest_bytes = inputs.page_manifest.read_bytes()
        manifest = load_page_manifest(inputs.page_manifest)
        source_pdf = json.loads(manifest_bytes.decode("utf-8")).get("source_pdf")
    except (OSError, ValueError) as error:
        raise FinishError(EXIT_USAGE, f"{inputs.page_manifest}: {error}") from error
    marker = {record.scan_page: record.marker_expected for record in manifest.pages}
    render_sha = {record.scan_page: record.render_sha256 for record in manifest.pages}
    if sorted(marker) != list(range(1, manifest.expected_scan_pages + 1)):
        raise FinishError(EXIT_USAGE, f"{inputs.page_manifest}: its pages are not 1-{manifest.expected_scan_pages}")
    sealed = _page_numbers(inputs.proofread, "md")
    stray = [scan for scan in sealed if scan not in marker]
    if stray:
        raise FinishError(EXIT_USAGE, f"sealed pages {_compress(stray)} in {inputs.proofread} are not in the page "
                                      f"manifest's {manifest.expected_scan_pages} pages - move them out, or name "
                                      "the manifest they belong to (--page-manifest)")
    missing, incomplete, other_render, broken = [], [], [], []
    texts: dict[int, str] = {}
    records: dict[int, dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []
    for scan in sorted(marker):
        md_path = inputs.proofread / f"page-{scan:04d}.md"
        json_path = inputs.proofread / f"page-{scan:04d}.json"
        if not md_path.is_file():
            if marker[scan]:
                missing.append(scan)
            continue
        if not json_path.is_file():
            incomplete.append(scan)         # repair_book.py reads every page-NNNN.md it finds
            continue
        md_bytes, json_bytes = md_path.read_bytes(), json_path.read_bytes()
        try:
            record = json.loads(json_bytes.decode("utf-8"))
        except (UnicodeError, ValueError):
            broken.append(f"page {scan}: sealed JSON unreadable")
            continue
        if not isinstance(record, dict) or record.get("status") != "complete":
            incomplete.append(scan)
            continue
        problems = ri.seal_problems(scan, md_bytes, json_bytes)
        from jyut_ocr.core import draft_contract as _draft_contract
        provenance = record.get("provenance") or {}
        for key, directory in zip(_draft_contract.SEMANTIC_KEYS, (inputs.ocr_a, inputs.ocr_b)):
            # The missing-A fallback transcribes B's TXT and deliberately
            # consumes neither engine's layout JSON (PageJob.draft_json=None).
            has_a = (inputs.ocr_a / f"page-{scan:04d}.txt").is_file()
            source = (directory / f"page-{scan:04d}.json"
                      if has_a and directory and (directory / f"page-{scan:04d}.txt").is_file() else None)
            required = _draft_contract.requires_semantics(_draft_contract.read_record(source))
            if (key in provenance or required) and provenance.get(key) != _draft_contract.semantic_digest(source):
                problems.append(f"page {scan}: actual OCR layout/identity differs from sealed input ({key})")
        if inputs.single_engine:
            provenance = record.get("provenance") or {}
            if record.get("mode") not in ("transcribe", "image-recovery", "blank-page"):
                problems.append(f"page {scan}: --single-engine requires an image-reviewed single-engine seal")
            for label, path, expected in (
                ("draft", inputs.ocr_a / f"page-{scan:04d}.txt", provenance.get("draftSha256")),
                ("render", inputs.renders / f"page-{scan:04d}.png", render_sha[scan]),
            ):
                if not path.is_file() or not expected or pp.sha256_file(path) != expected:
                    problems.append(f"page {scan}: actual {label} differs from sealed input")
        if problems:
            broken.extend(problems)
            continue
        if marker[scan] and (record.get("provenance") or {}).get("renderSha256") != render_sha[scan]:
            other_render.append(scan)
            continue
        # Content-fidelity v2 evidence is verified where a page carries it;
        # a page proofread with the switch off (the default), or sealed
        # before it existed, carries none and needs none.
        has_fidelity = fidelity.carries_record(record)
        try:
            text = md_bytes.decode("utf-8")
            if has_fidelity:
                fidelity.validate_completed_record(record, text, render_sha[scan])
        except (UnicodeError, fidelity.FidelityError) as error:
            broken.append(f"page {scan}: content-fidelity-v2 verification failed: {error}")
            continue
        texts[scan], records[scan] = text, record
        rows.append({
            "scanPage": scan,
            "markdownPath": _relative(md_path, inputs.book),
            "markdownSha256": pp.sha256_bytes(md_bytes),
            "jsonSha256": pp.sha256_bytes(json_bytes),
            "sealChecks": {"canonicalJson": True, "markdownSeal": True, "payloadSeal": True,
                           "renderMatchesPageManifest": True, "statusComplete": True, "scanPage": True,
                           # True: verified; None: the page carries no such evidence.
                           "contentFidelityV2": True if has_fidelity else None},
            "markerExpected": marker[scan],
            "includedInAssembly": marker[scan],
            "excludedText": None if marker[scan] else text,
            "auditorClean": record.get("auditorClean"),
            "doubts": record.get("doubts") or [],
            "needsResearch": record.get("needsResearch") or [],
            "mode": record.get("mode"),
            "generatedAt": record.get("generatedAt"),
            "chars": len(text),
        })
    if broken:
        raise FinishError(EXIT_USAGE, "sealed pages fail their seals (edited after sealing?): "
                                      + "; ".join(broken[:10]) + (f"; and {len(broken) - 10} more" if len(broken) > 10
                                                                  else ""))
    not_ready = sorted(set(missing + incomplete + other_render))
    if not_ready:
        parts = []
        if missing:
            parts.append(f"not sealed: {_compress(missing)}")
        if incomplete:
            parts.append(f"not complete: {_compress(incomplete)}")
        if other_render:
            parts.append(f"sealed on another render than the manifest's: {_compress(other_render)}")
        raise FinishError(EXIT_NOT_READY, f"{len(not_ready)} of {manifest.expected_scan_pages} pages are not ready "
                                          f"({'; '.join(parts)}) - run proofread_pages.py on them first "
                                          "(--overwrite for pages sealed on another render)")
    # The drafts phase 3 read: engine A's text is sealed in each page's
    # provenance (draftSha256).  Other drafts would repair against the wrong
    # readings; said, not refused (a draft rewritten byte for byte elsewhere
    # still matches).
    checked = [scan for scan in sorted(records) if (records[scan].get("provenance") or {}).get("draftSha256")][:5]
    differing = []
    for scan in checked:
        try:
            if pp.sha256_file(inputs.ocr_a / f"page-{scan:04d}.txt") != records[scan]["provenance"]["draftSha256"]:
                differing.append(scan)
        except OSError:
            differing.append(scan)
    if checked and len(differing) == len(checked):
        log.warning(f"engine A's drafts in {inputs.ocr_a} are not the ones phase 3 sealed pages "
                    f"{_compress(differing)} against (draftSha256) - name the right folder with --ocr-a")
        inputs.notes.append(f"engine A's drafts differ from the sealed pages' draftSha256 ({inputs.ocr_a})")
    # survey_pdf.py writes source_pdf "" for a folder of images: no PDF.
    return Sealed(manifest_bytes, manifest.expected_scan_pages, marker, texts, records, rows,
                  source_pdf if isinstance(source_pdf, str) and source_pdf.strip() else None)


def _relative(path: Path, base: Path) -> str:
    try:
        return str(path.resolve().relative_to(base.resolve()))
    except ValueError:
        return str(path.resolve())


# --- step 1: the assembly -----------------------------------------------------------------------

def segment_text(sealed: Sealed) -> str:
    """The annotated book as one segment: each marker page as a canonical
    `<!-- page_NNN -->` line, a blank line, the sealed text as sealed but for
    its outer whitespace, and a blank line (the frame repair_book.py builds
    and reads back)."""
    order = sealed.marker_pages()
    parts = [f"<!-- page_{scan:03d} -->\n\n{sealed.texts[scan].strip()}\n\n" for scan in order]
    text = "".join(parts)
    return text[:-1] if text.endswith("\n\n") else text


def write_assembly_inputs(folder: Path, sealed: Sealed, book: Path) -> dict[str, Any]:
    """What assemble_ocr_segments.py assembles, written into FOLDER (which
    must not exist): segments/ (the whole book as one segment), a byte copy of
    the page manifest, ordered-segments.json and page-sources.json (every
    sealed page with its hashes, the checks it passed, whether it is in the
    assembly, and its doubts).  Returns the ordered segment manifest."""
    import proofread_pages as pp

    (folder / "segments").mkdir(parents=True)
    (folder / "page-manifest.json").write_bytes(sealed.manifest_bytes)
    body = segment_text(sealed).encode("utf-8")
    relative = SEGMENT_NAME.format(start=1, end=sealed.expected)
    (folder / relative).write_bytes(body)
    ordered = {
        "schema_version": 1,
        "separator_utf8": "\n",
        "scan_start": 1,
        "scan_end": sealed.expected,
        "page_manifest": {"path": "page-manifest.json", "sha256": pp.sha256_bytes(sealed.manifest_bytes)},
        "segments": [{"path": relative, "sha256": pp.sha256_bytes(body), "scan_start": 1,
                      "scan_end": sealed.expected}],
    }
    (folder / "ordered-segments.json").write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
                                                  encoding="utf-8")
    sources = {"tool": TOOL, "schemaVersion": 1, "book": str(book), "pages": sealed.rows}
    (folder / "page-sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2) + "\n",
                                              encoding="utf-8")
    return ordered


def assembly_problems(folder: Path, sealed: Sealed, log: "Log") -> list[str]:
    """Why the assembly in FOLDER is not the sealed pages' (empty: it is):
    its page manifest copy, its page list's hashes, a replay of its segments
    against combined-annotated.md, and each assembled page's text."""
    from jyut_ocr.repair import inputs as ri

    problems = []
    try:
        if (folder / "page-manifest.json").read_bytes() != sealed.manifest_bytes:
            problems.append("its page manifest is not the book's")
        listed = json.loads((folder / "page-sources.json").read_text(encoding="utf-8"))
        rows = {row.get("scanPage"): row for row in listed.get("pages") or [] if isinstance(row, dict)}
    except (OSError, ValueError, AttributeError) as error:
        return [f"unreadable: {error}"]
    current = {row["scanPage"]: row for row in sealed.rows}
    if sorted(rows) != sorted(current):
        problems.append("its page list is not the sealed pages")
    changed = [scan for scan, row in current.items() if scan in rows and any(
        rows[scan].get(key) != row[key] for key in ("markdownSha256", "jsonSha256", "markerExpected"))]
    if changed:
        problems.append(f"pages sealed again since: {_compress(changed)}")
    if problems:
        return problems
    code, said = _call(log, _module("assemble_ocr_segments").main,
                       [str(folder / "ordered-segments.json"), "--output", str(folder / "combined-annotated.md")])
    if code != 0:
        return [f"its segments do not replay to combined-annotated.md: {said}"]
    try:
        assembly = ri.parse_assembly((folder / "combined-annotated.md").read_text(encoding="utf-8"))
    except (OSError, ri.InputError) as error:
        return [f"combined-annotated.md: {error}"]
    if assembly.order != sealed.marker_pages():
        return ["its page markers are not the marker pages"]
    differing = [scan for scan in assembly.order if assembly.bodies[scan] != sealed.texts[scan].strip()]
    if differing:
        return [f"assembled text differs from the sealed page on pages {_compress(differing)}"]
    return []


def assemble(book: Path, sealed: Sealed, log: "Log") -> dict[str, Any]:
    folder = book / ASSEMBLED
    if folder.exists():
        problems = assembly_problems(folder, sealed, log)
        if not problems:
            return {"status": "kept", "why": "the assembly matches the sealed pages"}
        stamp = _dt.datetime.now().strftime('%Y%m%dT%H%M%S')
        aside = book / f"{ASSEMBLED}.stale-{stamp}"
        number = 1
        while aside.exists():
            number += 1
            aside = book / f"{ASSEMBLED}.stale-{stamp}-{number}"
        folder.rename(aside)
        log.line(f"the assembly is stale ({'; '.join(problems)}): moved to {aside.name}")
    partial = book / PARTIAL
    if partial.exists():
        shutil.rmtree(partial)
    write_assembly_inputs(partial, sealed, book)
    code, said = _call(log, _module("assemble_ocr_segments").main,
                       [str(partial / "ordered-segments.json"), "--output", str(partial / "combined-annotated.md"),
                        "--write", "--receipt", str(partial / "segment-assembly-receipt.json")])
    if code != 0:
        raise FinishError(EXIT_FAILED, f"assemble_ocr_segments.py exit {code}: {said}")
    problems = assembly_problems(partial, sealed, log)
    if problems:
        raise FinishError(EXIT_FAILED, f"the new assembly does not verify: {'; '.join(problems)}")
    partial.rename(folder)
    return {"status": "written", "pages": len(sealed.marker_pages())}


# --- step 2: the repair -----------------------------------------------------------------------

def repair_argv(book: Path, inputs: Inputs, arguments: argparse.Namespace, resume: bool) -> list[str]:
    assembled = book / ASSEMBLED
    argv = [str(book), "--output", str(book / REPAIRED),
            "--assembled", str(assembled / "combined-annotated.md"),
            "--page-sources", str(assembled / "page-sources.json"),
            "--page-manifest", str(assembled / "page-manifest.json"),
            "--proofread", str(inputs.proofread), "--renders", str(inputs.renders),
            "--ocr-a", str(inputs.ocr_a), "--ocr-b", str(inputs.ocr_b),
            "--workers", str(max(1, arguments.workers))]
    if inputs.profile is not None:
        argv += ["--profile", str(inputs.profile)]
    if resume:
        argv.append("--resume")
    return argv


def repair_current(book: Path) -> tuple[bool, str]:
    """Whether BOOK/repaired is a finished repair of the inputs as they are
    now, by this code, with no stage off and no page subset (then it is
    kept)."""
    import proofread_pages as pp
    import repair_book

    folder = book / REPAIRED
    try:
        report = json.loads((folder / "repair-report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, "no finished repair"
    run = report.get("arguments") or {}
    if report.get("status") != "finished" or report.get("exitStatus") != 0:
        return False, f"the last repair did not finish (status {report.get('status')}, exit {report.get('exitStatus')})"
    if run.get("pages") or run.get("off"):
        return False, "the last repair ran with other options"
    if (report.get("code") or {}).get("sha256") != repair_book.code_identity()["sha256"]:
        return False, "the repair code changed since"
    digests = (report.get("inputs") or {}).get("sha256") or {}
    # The report names the files it read: a folder copied from another book is
    # a repair of that book's files, however unchanged those are.
    if str((book / ASSEMBLED / "combined-annotated.md").resolve()) not in {str(Path(path).resolve()) for path in digests}:
        return False, "the repair in the folder is of other files"
    for path, digest in digests.items():
        try:
            if pp.sha256_file(Path(path)) != digest:
                return False, f"an input changed since: {path}"
        except OSError:
            return False, f"an input is gone: {path}"
    for name in ("combined-repaired.md", "boundaries.json"):
        try:
            if pp.sha256_file(folder / name) != (report.get("outputs") or {}).get(name):
                return False, f"{name} is not the one the repair wrote"
        except OSError:
            return False, f"no {name}"
    return True, "the repair is current"


REPAIR_EXITS = {2: "its inputs failed verification", 3: "its output folder exists and is not a repair's",
                4: "boundaries.json fails the finalize contract", 5: "its log replay differs from its output"}


def repair(book: Path, inputs: Inputs, arguments: argparse.Namespace, log: "Log") -> dict[str, Any]:
    folder = book / REPAIRED
    current, why = repair_current(book)
    if current:
        return {"status": "kept", "why": why}
    resume = folder.exists()
    if resume:
        log.line(f"the earlier repair is resumed ({why})")
    import repair_book
    code, said = _call(log, repair_book.main, repair_argv(book, inputs, arguments, resume))
    if code != 0:
        raise FinishError(EXIT_FAILED if code in (4, 5) else EXIT_USAGE,
                          f"repair_book.py exit {code}: {REPAIR_EXITS.get(code, 'failed')} ({said})")
    return {"status": "resumed" if resume else "written"}


# --- step 3: the final text -------------------------------------------------------------------

def finalize(book: Path, sealed: Sealed, inputs: Inputs, arguments: argparse.Namespace, log: "Log") -> dict[str, Any]:
    """final.md from the repaired book, optionally extracting figures when
    --extract-figures is set (scripts/_figures.py), converting paired notes
    into Markdown footnotes (scripts/_footnotes.py), removing page markers,
    and running the final audit."""
    from jyut_ocr.core.ocr_markdown import find_page_markers, load_boundary_manifest, split_lines

    repaired = book / REPAIRED
    finish = book / FINISH_DIR
    temporary = finish / f".{FINAL}.tmp"
    temporary.unlink(missing_ok=True)
    if inputs.single_engine:
        source = book / ASSEMBLED / "combined-annotated.md"
        # A paragraph boundary preserves both pages without claiming the print
        # proves a cross-page join.  The doubt list retains this limitation.
        boundaries = {scan: ("start" if index == 0 else "paragraph")
                      for index, scan in enumerate(sealed.marker_pages())}
        manifest = finish / "single-engine-boundaries.json"
        _write_if_changed(manifest, json.dumps({"boundaries": {str(k): v for k, v in boundaries.items()}},
                                               indent=1) + "\n")
    else:
        source = repaired / "combined-repaired.md"
        manifest = repaired / "boundaries.json"
        boundaries = load_boundary_manifest(manifest)
    book_text = source.read_bytes().decode("utf-8")
    if getattr(arguments, "extract_figures", False):
        figures = _figures.find(inputs.ocr_a, sealed.marker_pages(), inputs.ocr_b)
        _figures.cut(figures, inputs.renders, book / _figures.FOLDER)
        pictures = [figure for figure in figures if figure.picture]
        placed, joins = _figures.take_out(book_text, pictures, boundaries)
        placed = _figures.place(placed, pictures, joins) if pictures else book_text
    else:
        figures = []
        pictures = []
        placed = book_text
        joins = boundaries
    if joins != boundaries:
        manifest = finish / BOUNDARIES_NAME
        _write_if_changed(manifest, json.dumps({"boundaries": {str(page): label for page, label in sorted(joins.items())}},
                                               indent=1) + "\n")
    else:
        (finish / BOUNDARIES_NAME).unlink(missing_ok=True)
    renumber_fn = bool(getattr(arguments, "renumber_footnotes", False))
    relocate_fn = bool(getattr(arguments, "relocate_footnotes", False))
    placed, notes = _footnotes.convert(placed, renumber=renumber_fn)
    _write_if_changed(finish / FOOTNOTES_JSON, json.dumps(notes, ensure_ascii=False, indent=1) + "\n")
    # What the delivered text must not carry: an OCR loop that got past
    # phase 3, a digitising library's watermark and stamps.  Taken out of
    # this copy, before the page markers go, so that final.md and X.md are
    # both made from it; each cut a doubt (residue_items).
    placed, residue = _residue.clean(placed)
    _write_if_changed(finish / RESIDUE_JSON, json.dumps(residue, ensure_ascii=False, indent=1) + "\n")
    if placed != book_text:
        source = finish / FIGURES_SOURCE
        _write_if_changed(source, placed)
    else:
        (finish / FIGURES_SOURCE).unlink(missing_ok=True)
    _write_if_changed(finish / FIGURES_JSON,
                      json.dumps([figure.as_dict() for figure in figures], ensure_ascii=False, indent=1) + "\n")
    left_out = [scan for scan in sorted(sealed.marker) if not sealed.marker[scan]]
    skip = ["--skip-pages", ",".join(map(str, left_out))] if left_out else []
    relocate_arg = ["--relocate-footnotes"] if relocate_fn else []
    code, said = _call(log, _module("finalize_page_markers").main,
                       [str(source), "--boundary-manifest",
                        str(manifest), "--output", str(temporary), "--write", "--summary-only",
                        *skip, *relocate_arg])
    if code != 0 or not temporary.is_file():
        raise FinishError(EXIT_FAILED, f"finalize_page_markers.py exit {code}: {said}")
    text = temporary.read_text(encoding="utf-8")
    markers, malformed = find_page_markers(split_lines(text))
    if markers or malformed or "<!-- page_" in text:
        raise FinishError(EXIT_FAILED, f"page markers are left in the final text ({len(markers)} markers, "
                                       f"{len(malformed)} malformed)")
    # A note at a page's foot that holds no number and found no call (the
    # repair's B4 mark, read as a foot note by the boundary contract, which
    # carried it past a paragraph split at the page break): a blockquote, out
    # of the sentence and marked as a note (issue #8).
    text, unpaired = UNPAIRED_NOTE_LINE.subn(r"\1> ", text)
    if unpaired:
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            handle.write(text)
    new = temporary.read_bytes()
    edited = keep_edited(book, FINAL, new, log)
    remember_written(book, FINAL, new)
    changed = _replace_if_changed(temporary, book / FINAL)
    audit = finish / AUDIT_NAME
    audit.unlink(missing_ok=True)
    code, _ = _call(log, _module("audit_ocr_markdown").main,
                    [str(book / FINAL), "--mode", "final", "--boundary-manifest", str(manifest),
                     "--annotated-source", str(source), "--summary-only",
                     "--json-report", str(audit), *relocate_arg])
    try:
        errors = int(json.loads(audit.read_text(encoding="utf-8"))["counts"]["errors"])
    except (OSError, ValueError, KeyError, TypeError):
        errors = None
        log.warning(f"the final audit wrote no report (exit {code})")
    scan = book / FINISH_DIR / SCAN_FINAL
    if getattr(arguments, "no_scan_marks", False):
        scan.unlink(missing_ok=True)
        marks: dict[str, Any] = {"scanMarks": 0, "scanMarksWhy": "--no-scan-marks"}
    else:
        marked, why = scan_marked(source, manifest, relocate_fn, sorted(sealed.marker), text)
        if marked is None:
            scan.unlink(missing_ok=True)
            log.warning(f"X.md goes without page marks: {why}")
            marks = {"scanMarks": 0, "scanMarksWhy": why}
        else:
            _write_if_changed(scan, marked)
            marks = {"scanMarks": len(SCAN_MARK_RE.findall(marked))}
    folios = folio_table(book, inputs, len(sealed.marker))
    if folios is None:
        (finish / FOLIO_NAME).unlink(missing_ok=True)
    else:
        _write_if_changed(finish / FOLIO_NAME, json.dumps(folios, ensure_ascii=False, indent=1) + "\n")
    marks["folioPages"] = 0 if folios is None else sum(run["scans"][1] - run["scans"][0] + 1 for run in folios["runs"])
    return {"status": "written" if changed else "unchanged", "characters": len(text), "auditErrors": errors, **marks,
            "auditExit": code, "figures": len(figures), "pictures": len(pictures), "footnotes": notes["footnotes"],
            "footnotesRelabelled": notes["relabelled"], "footnotesAcrossPages": len(notes["crossPage"]),
            "notePagesLeft": len(notes["left"]), "unpairedNotes": unpaired,
            "loopsCut": len(residue["loops"]), "loopCharactersCut": sum(c["cutCharacters"] for c in residue["loops"]),
            "stampsCut": len(residue["stamps"]),
            "extractFigures": bool(getattr(arguments, "extract_figures", False)),
            "renumberFootnotes": renumber_fn,
            "relocateFootnotes": relocate_fn,
            **({"keptAs": edited} if edited else {})}


def scan_marked(source: Path, manifest: Path, relocate: bool, pages: list[int],
                final: str) -> tuple[str | None, str | None]:
    """FINAL (final.md's text) with a <!-- scan N --> where each of PAGES (every
    scan of the page manifest) starts, made from the same annotated SOURCE and
    boundary MANIFEST, or None and why.  Removing the marks must give FINAL
    byte for byte, and the marks must pass scan_mark_problems."""
    from jyut_ocr.core.ocr_markdown import (apply_boundary_contract, load_boundary_manifest, scan_mark_problems,
                                            strip_scan_marks)
    try:
        marked = apply_boundary_contract(source.read_bytes().decode("utf-8"), load_boundary_manifest(manifest),
                                         relocate_footnotes=relocate, scan_marks=True, scan_pages=pages)
    except (OSError, UnicodeError, ValueError) as error:
        return None, f"the page marks could not be placed ({_clip(str(error), 160)})"
    marked = UNPAIRED_NOTE_LINE.sub(r"\1> ", marked)
    if strip_scan_marks(marked) != final:
        return None, "removing the page marks would not give final.md back"
    problems = scan_mark_problems(marked, pages)
    if problems:
        return None, f"the page marks fail their check ({_clip(problems[0], 160)})"
    return marked, None


def folio_table(book: Path, inputs: "Inputs", pdf_pages: int) -> dict[str, Any] | None:
    """The printed page numbers the repair's book model settled, keyed by the
    page manifest's PDF (scripts/jyut_ocr/finish/folio.py), or None (no
    model: single engine; or no folio settled)."""
    if inputs.single_engine:
        return None
    try:
        model = json.loads((book / REPAIRED / "book-model.json").read_text(encoding="utf-8"))
        manifest = json.loads(Path(inputs.page_manifest).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError, TypeError):
        return None
    if not isinstance(model, dict):
        return None
    sha = manifest.get("source_sha256") if isinstance(manifest, dict) else None
    return _folio.table(model, sha if isinstance(sha, str) else None, pdf_pages)


def final_copy(book: Path) -> tuple[str, list[int] | None]:
    """The text that goes beside the PDF as X.md (before its image lines are
    pointed at X-圖/): finish/final-scan.md when removing its page marks gives
    final.md as it is now, else final.md itself (marks off, or final.md
    edited since); with the line of the copy that each final.md line became,
    when the copy holds the marks."""
    from jyut_ocr.core.ocr_markdown import scan_mark_line_map, strip_scan_marks
    final = (book / FINAL).read_bytes().decode("utf-8")
    try:
        marked = (book / FINISH_DIR / SCAN_FINAL).read_bytes().decode("utf-8")
    except (OSError, UnicodeError):
        return final, None
    if strip_scan_marks(marked) != final:
        return final, None
    return marked, scan_mark_line_map(marked)


def _replace_if_changed(source: Path, target: Path) -> bool:
    """Move SOURCE onto TARGET unless TARGET already holds the same bytes."""
    if target.is_file() and target.read_bytes() == source.read_bytes():
        source.unlink()
        return False
    os.replace(source, target)
    return True


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def written_before(book: Path) -> dict[str, list[str]]:
    """finish/written.json: for final.md and doubts.md, the SHA-256 of each
    version this command wrote (the last WRITTEN_KEPT)."""
    try:
        data = json.loads((book / FINISH_DIR / WRITTEN_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {name: [s for s in shas if isinstance(s, str)] for name, shas in data.items() if isinstance(shas, list)}


def remember_written(book: Path, name: str, data: bytes) -> None:
    written = written_before(book)
    digest = _sha256(data)
    written[name] = ([s for s in written.get(name, []) if s != digest] + [digest])[-WRITTEN_KEPT:]
    _write_if_changed(book / FINISH_DIR / WRITTEN_NAME, json.dumps(written, indent=1, sort_keys=True) + "\n")


def keep_edited(book: Path, name: str, new: bytes, log: "Log") -> str | None:
    """Before BOOK/NAME is written with NEW: a NAME that holds bytes this
    command did not write there (the user's corrections or ticks after the
    run, or a file it never wrote) is moved aside to <stem>.edited-<time>
    <suffix> beside it, never overwritten.  Returns the copy's name, or None
    when there is nothing to keep."""
    path = book / name
    try:
        current = path.read_bytes()
    except FileNotFoundError:
        return None
    if current == new or _sha256(current) in written_before(book).get(name, []):
        return None
    stem, suffix = os.path.splitext(name)
    stamp = _dt.datetime.now().strftime("%Y%m%dT%H%M%S")
    aside = book / f"{stem}.edited-{stamp}{suffix}"
    number = 1
    while aside.exists():
        number += 1
        aside = book / f"{stem}.edited-{stamp}-{number}{suffix}"
    path.rename(aside)
    log.warning(f"{name} was not the one {TOOL} last wrote (edited after the run, or not its own): kept as "
                f"{aside.name}; the new {name} does not hold those changes")
    return aside.name


# --- step 4: the doubt list ------------------------------------------------------------------

@dataclass
class Item:
    section: str
    kind: str
    page: int | None
    detail: str
    source: str
    noise: bool = False
    # The detail as its step wrote it, before _clip: what band_noise reads
    # (a doubt of several spots can name body text past the clipped part).
    full: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"section": self.section, "kind": self.kind, "page": self.page, "detail": self.detail,
                "source": self.source, "noise": self.noise}


# The sections of doubts.md, in order: what most likely changes the text
# first (the research queue, then the characters), then the marks, the
# structure, the tables, the format; the running head's and the folios'
# noise folded last.
SECTIONS = (
    ("research", "要查資料嘅專名"),
    ("text", "字：最可能要改"),
    ("marks", "標點"),
    ("structure", "分頁、標題同目錄"),
    ("tables", "表格同圖"),
    ("figures", "圖：淨係留咗圖片"),
    ("format", "格式同步驟"),
    ("noise", "書眉、頁碼嘅雜訊（摺埋）"),
)
# Each kind: its section and what it means, in a few words - in each
# section in the order doubts.md lists them, what most likely changes the
# text first (a character both engines read and the text lost before a
# character only one engine read).
KINDS: dict[str, tuple[str, str]] = {
    # the research queue
    "research-front-matter": ("research", "題名頁、題字頁嘅專名（題字者、書名、印章）"),
    "research-glyph": ("research", "淨靠字形定唔到嘅專名（人名、地名、官職）"),
    # characters
    "repeated-passage-cut": ("text", "同一段字前後相連重複咗三次或以上（OCR 迴圈），淨係留咗第一次：要對圖核嗰度有冇漏字"),
    "TEXT-LOST": ("text", "兩個引擎都讀到嘅字唔見咗"),
    "table-characters-lost": ("text", "表格有兩個引擎都讀到嘅字唔見咗"),
    "reading-dropped": ("text", "一個引擎讀到嘅幾個字喺輸出冇咗"),
    "same-reading-written-differently": ("text", "同一個讀法（同一個引擎讀到同一個字，旁邊同一個字）全書寫成幾樣：最少一處可能錯咗，要對圖"),
    "conflict": ("text", "兩個改動撞埋同一段字，淨係做咗先嗰個"),
    "MARK-STANDIN": ("text", "可能係引擎 B 代標點嘅字"),
    "MARK-FIGURE-LOST": ("text", "引擎 A 讀到嘅數字唔見咗"),
    "run-one-engine": ("text", "數字、拉丁字、假名或者「□」淨係一個引擎讀到，頁面冇（冇寫入）"),
    "run-engines-differ": ("text", "兩個引擎喺同一個位讀到唔同嘅數字、拉丁字或者「□」，頁面冇（冇寫入；西文差少少嘅照 engine A 寫咗，要對圖）"),
    "run-no-place": ("text", "兩個引擎都讀到嘅數字、拉丁字、「□」，或者表格格仔嘅標點，頁面冇，但擺唔落（標點、結構、格線對唔上）"),
    "arabic-figure-unwritten": ("text", "引擎 A 讀到嘅數字（或者括號入面嘅符號）頁面冇：定咗要寫但寫唔落佢個位，或者合併冇留"),
    "HEAD-NUMBER-LOST": ("text", "標題冇咗編號"),
    "TOC-NUMBER-LOST": ("text", "目錄項冇咗編號或者頁碼"),
    "TEXT-TRADITIONAL": ("text", "簡體書入面淨係繁體先有嘅字（括號入面係簡體寫法）：兩個引擎冇一齊讀到，可能讀錯，亦可能真係咁印（例如人名），要對圖"),
    "FURN-HEAD": ("text", "可能仲有書眉留喺正文"),
    "FURN-SUFFIX": ("text", "可能仲有卷次後綴留喺正文"),
    "FURN-FOLIO": ("text", "可能仲有頁碼留喺正文"),
    "FURN-ANSWER": ("text", "書眉位嘅裁決答案"),
    "HEAD-FURNITURE": ("text", "標題其實係書眉或者頁碼"),
    "ANSWER-PROSE": ("text", "裁決答案似係一段話"),
    "nothing-unconfirmed": ("text", "裁決話冇字，但證實唔到，留咗引擎讀到嘅字"),
    "insertion-unjudged": ("text", "一兩個字淨係一個引擎讀到，冇裁決，留咗"),
    "insertion-partial": ("text", "裁決讀到嘅字少過引擎讀到嘅，留咗引擎讀法"),
    "deletion-refused": ("text", "裁決嘅答案會刪走幾個引擎讀到嘅字，冇收，留咗引擎讀法"),
    "neighbour-copy": ("text", "裁決嘅答案似係抄咗隔籬嘅字，冇收，留咗引擎讀法"),
    "answer-script-converted": ("text", "簡體書：裁決答咗繁體字，寫咗簡體：引擎 A 讀嘅寫法（引擎 B 喺嗰度讀到另一個字），或者兩個引擎都冇讀到嘅 OpenCC 唯一簡體寫法，要對圖"),
    "extra-copy": ("text", "一段字可能放多咗一次"),
    "moved-placed-once": ("text", "兩個引擎喺唔同位置讀到嘅同一段字，淨係放咗一次"),
    "unsupported-reading": ("text", "一段淨係一個引擎讀到、自己重複嘅字丟咗"),
    "non-cjk-text-not-transcribed": ("text", "冇漢字嘅一頁（西文、數字、算式），引擎讀到字，但轉錄係空，要對圖"),
    "heads-only-page": ("text", "成頁淨係讀到版心（同頁碼），版心刪走之後封做空白頁，要對圖睇係咪真係冇其他字"),
    "transcribed-without-hint": ("text", "成頁得一份底稿，用佢做提示模型答唔出；改為淨係對頁圖轉錄，冇引擎讀法對照，要對圖"),
    "vision-sentinel-unresolved": ("text", "Vision 哨兵標記嘅重複喺原圖轉錄之後仲未消除；冇自動刪字，要對圖定案"),
    "engine-draft-missing": ("text", "呢頁缺咗一個 OCR 引擎嘅底稿，淨係用另一個引擎嘅底稿轉錄，冇第二個讀法互證，要對圖"),
    "single-engine-review": ("text", "成本書得一個 OCR 引擎嘅底稿：冇第二個引擎互證，亦冇做雙引擎修補"),
    "engine-a-loop-dropped": ("text", "引擎 A 一段讀法係循環，嗰度淨係用咗引擎 B"),
    "engine-b-truncated": ("text", "引擎 B 嗰頁嘅回覆截斷咗：截斷之後嘅字淨係引擎 A 讀到（截完冇字就由頁圖轉錄），要對圖"),
    "sealed-report": ("text", "舊版封存嘅頁，有未分類嘅疑問"),
    # marks
    "punctuation-partial": ("marks", "標點可能漏咗"),
    "punctuation-count-mismatch": ("marks", "標點數目同頁上數到嘅唔一致"),
    "doubled-count-mismatch": ("marks", "雙圈數目同頁上數到嘅唔一致"),
    "punctuation-unread": ("marks", "有幾個字之間嘅標點冇讀過"),
    "punctuation-left-bare": ("marks", "頁上有標點，但嗰段一個都冇加"),
    "punctuation-whole-page": ("marks", "成頁一次過加標點，冇逐段核對"),
    "MARK-UNBALANCED": ("marks", "括號或者引號唔成對"),
    "MARK-REVERSED": ("marks", "倒轉咗嘅括號「）（」"),
    "MARK-SHAPE": ("marks", "括號形狀可疑"),
    "retry-marks-unverified": ("marks", "重試過嘅標點段：第一次答案同引擎 A 一樣，但寫唔返（引擎 B 唔同，或者嗰度有模型答案）"),
    "heading-mark-unread": ("marks", "標題入面有兩個引擎都冇讀到嘅標點，要對圖睇有冇印"),
    "run-mark-dropped": ("marks", "寫入兩個引擎都讀到嘅數字嗰陣，刪咗或者換咗頁面兩個引擎都冇讀到嘅標點（要對圖睇有冇印）"),
    "note-markers-unverified": ("marks", "註號：引擎讀到嘅註號頁面冇，或者數值唔同（冇改）"),
    "note-unpaired": ("marks", "頁底嘅註冇註號，配唔到正文：寫做未配對嘅註（final.md 入面係引用段 `> `，唔會切開句子），要對圖補返註號"),
    "note-unmatched": ("marks", "呢版嘅註號同註唔係一個對一個：配唔上嘅冇寫成腳註，照印咗嘅樣留低，要對圖"),
    # structure
    "unit-not-in-scan": ("structure", "目錄有、正文搵唔到嘅篇"),
    "leaves-missing": ("structure", "頁碼跳咗，可能漏咗頁"),
    "HEAD-FRAGMENT": ("structure", "頁頂標題可能係上一頁未完嘅句"),
    "TOC-UNMATCHED": ("structure", "目錄項喺正文搵唔到"),
    "heading-kind-unknown": ("structure", "認唔到係乜嘅標題，級數照舊"),
    "JOIN-UNRESOLVED": ("structure", "分頁位冇 label"),
    # tables
    "table-marks-unread": ("tables", "表入面印咗嘅符號冇讀過"),
    "table-missing": ("tables", "表格唔見咗"),
    "table-disputed": ("tables", "表格版面有爭議"),
    "table-text-left-out": ("tables", "表格有字冇寫入"),
    "table-edge-text": ("tables", "表前後嘅字（可能係標題、附註，或者讀多咗）"),
    "table-grids-misaligned": ("tables", "兩個引擎嘅表格格仔唔對行，定唔到跟邊個"),
    "table-unread-confirmed": ("tables", "表入面有兩個引擎都冇讀到、淨係裁決讀到嘅字"),
    "table-orientation-undecided": ("tables", "表嘅方向定唔到"),
    "table-orientation-turned": ("tables", "結構步自己寫嘅表，淨係憑引擎 B 嘅讀法轉咗方向（引擎 B 逐條橫行讀直排表都會咁數），要對圖核有冇轉錯"),
    "table-note-marker-unverified": ("tables", "表格格仔入面嘅註號係引擎 A 讀嘅，冇核過（大過二十嘅圈碼成日讀錯）"),
    "table-rebuild-refused": ("tables", "表重建唔收"),
    "table-not-built": ("tables", "引擎讀到表格，但結構步問咗兩次都冇寫成表：表入面嘅數字唔喺頁上面，要對圖補"),
    "table-rebuilt-unvouched": ("tables", "重建嘅表冇第二個讀法證實"),
    "cell-direction-undecided": ("tables", "表格一格字嘅讀向定唔到"),
    "table-continuation-merged": ("tables", "跨頁表併咗做一張（接口要核）"),
    "table-continuation-undecided": ("tables", "似係跨頁表，但定唔到係咪同一張，冇併"),
    "table-continuation-unaligned": ("tables", "跨頁表欄數唔同、對唔到格，冇併"),
    "table-continuation-cell-joined": ("tables", "被頁切斷嘅一格字駁返埋"),
    "table-continuation-blocked": ("tables", "跨頁表接唔到（其中一頁冇寫成表）"),
    # figures (scripts/_figures.py): every one listed
    "figure-kept": ("figures", "書入面嘅圖（地圖、圖表、相、題字、印、影印嘅原件）：淨係留咗圖片，入面嘅字冇轉寫，要對住原書睇"),
    # format and the steps' own
    "formatter-rejected": ("format", "格式化步驟被拒，嗰頁用咗退返嘅版本"),
    "structure-rejected": ("format", "結構步驟被拒，嗰頁用咗退返嘅版本"),
    "final-audit": ("format", "final.md 結構檢查錯誤"),
    "library-stamp-cut": ("format", "掃描來源圖書館嘅數位化浮水印、館藏章、購買日期章同借書條（唔係原書內容），已經刪走"),
    "single-engine-boundary": ("format", "單引擎：同前一頁嘅接駁冇核實，留咗段落分隔，要對圖"),
    "AUDIT-ANNOTATED": ("format", "拼書稿結構檢查錯誤"),
    "gate-failed": ("format", "本書量唔到，一類修書規則冇做"),
    "detector-unmatched": ("format", "自動檢查見到問題，但冇規則處理到"),
}
# Counters that are said elsewhere, or only report a distribution.
COUNTERS_LEFT_OUT = {"HEAD-LEVELS", "AUDIT-FINAL"}
# What the running head's band may hold besides its stems and suffixes: the
# folio's numerals (a zero read as a square).
BAND_NUMERALS = frozenset("〇一二三四五六七八九十百廿卅口")


@dataclass
class Band:
    """The running head as the repair's book model measured it: its stems,
    its run suffixes, and each page's folio - what a doubt's flagged text
    is when it is only noise."""
    stems: list[str] = field(default_factory=list)
    suffixes: list[str] = field(default_factory=list)
    folios: dict[int, int] = field(default_factory=dict)

    @classmethod
    def of(cls, book: Path) -> "Band":
        try:
            model = json.loads((book / REPAIRED / "book-model.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        folios = {}
        for key, entry in (model.get("pages") or {}).items():
            if isinstance(entry, dict) and isinstance(entry.get("folio"), int):
                folios[int(key)] = entry["folio"]
        return cls(stems=[s for s in model.get("stems") or [] if isinstance(s, str)],
                   suffixes=sorted({r.get("suffix") for r in model.get("suffixRuns") or [] if r.get("suffix")}),
                   folios=folios)

    def holds(self, text: str, page: int | None) -> bool:
        """Whether TEXT is the band's: copies of a stem (the model's
        positional match), run suffixes and numerals - with a stem copy or
        a suffix among them, or the numerals the page's folio."""
        from jyut_ocr.repair import model as rm
        rest = _cjk(text)
        if not rest:
            return False
        found = False
        for stem in self.stems:
            for a, b in reversed(rm.stem_matches(rest, stem)):
                rest = rest[:a] + rest[b:]
                found = True
        for suffix in sorted(self.suffixes, key=len, reverse=True):
            if suffix in rest:
                rest = rest.replace(suffix, "")
                found = True
        if not all(c in BAND_NUMERALS for c in rest):
            return False
        if found:
            return True
        folio = self.folios.get(page) if page is not None else None
        return folio is not None and rm.numeral_value(rest.replace("口", "〇")) == folio

    def inside_stem(self, before: str, spot: str, after: str) -> bool:
        """Whether SPOT, between BEFORE and AFTER, lies inside a copy of a
        stem (an answer read at a character of the running head)."""
        from jyut_ocr.repair import model as rm
        before, spot, after = _cjk(before), _cjk(spot) or "？", _cjk(after)
        probe = before + spot + after
        lo, hi = len(before), len(before) + len(spot)
        return any(a <= lo and hi <= b for stem in self.stems for a, b in rm.stem_matches(probe, stem))


# Where a doubt's detail names the text it is about (the forms the runner
# and the repair write).
FLAGGED = {
    "moved-placed-once": re.compile(r"PLACED ONCE: (\S+?) \("),
    "extra-copy": re.compile(r"(?:READ IT: |\| )(\S+?) \("),
    "deletion-refused": re.compile(r"\[A (.*?) / B (.*?)\]"),
    "structure-rejected": re.compile(r"deleted \d+ characters \(([^)…]*)|still deleted (\S+)"),
    "formatter-rejected": re.compile(r"deleted \d+ characters \(([^)…]*)|still deleted (\S+)"),
}
RESEARCH_SPOT = re.compile(r"「…(.*?)［？］(.*?)…」：引擎讀「(.*?)」／「(.*?)」")


def band_noise(item: Item, band: Band) -> bool:
    """Whether ITEM is the running head's noise: the text it flags is the
    band's (a head copy, a suffix, the page's folio - read into the body
    and settled by the repair's furniture rules, or never the body's), or,
    for a proper name, its place lies inside a copy of the head or both
    engines' readings there are the band's.  Evidence, not the kind: a
    reading-kept doubt about body text is never noise.  Read on the detail
    as its step wrote it, not the clipped one doubts.md shows: a doubt of
    several spots is noise only when every spot is."""
    detail = " ".join((item.full or item.detail).split())
    if item.kind == "research-glyph":
        found = RESEARCH_SPOT.search(detail)
        if not found:
            return False
        before, after, a, b = found.groups()
        readings = [r for r in (a, b) if _cjk(r)]
        return band.inside_stem(before, a or b, after) or (bool(readings) and all(band.holds(r, item.page)
                                                                                 for r in readings))
    pattern = FLAGGED.get(item.kind)
    if pattern is None:
        return False
    texts = [t for match in pattern.finditer(detail) for t in match.groups() if t and t.strip() != "-"]
    return bool(texts) and all(band.holds(t, item.page) for t in texts)


def _clip(text: str, size: int = DETAIL_CHARS) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= size else text[:size - 1] + "…"


IMAGE_NAME = re.compile(r"[^\s()（）\[\]'\"`,;]*\.(?:png|jpe?g|webp|tiff?)\b", re.I)
FIGURE_PICTURE = re.compile(rf"{_figures.FOLDER}/{_figures.PICTURE.pattern}")


def _no_images(text: str) -> str:
    """TEXT with every image file name said as 裁圖 but the pictures of
    figures/ (the person reads them): doubts.md names no crop
    (finish/doubts.json keeps the detail as written)."""
    return IMAGE_NAME.sub(lambda m: m.group(0) if FIGURE_PICTURE.fullmatch(m.group(0)) else "裁圖", text)


def _listed(detail: str) -> str:
    """DETAIL as doubts.md lists it: crops said as 裁圖 (_no_images), & and <
    as entities, so an engine's HTML (a table's tags) reads as text and
    cannot take the rest of the list into a table in a preview."""
    return _no_images(detail).replace("&", "&amp;").replace("<", "&lt;")


def _cjk(text: str) -> str:
    import proofread_pages as pp
    return pp.CJK(text)


def research_items(scan: int, record: Mapping[str, Any], final_cjk: str) -> list[Item]:
    items = []
    for flag in record.get("needsResearch") or []:
        if not isinstance(flag, dict):
            continue
        items.append(Item("research", "research-front-matter", scan,
                          _clip(f"「{flag.get('text', '')}」：{flag.get('why', '')}"), "phase3"))
    for a in record.get("adjudications") or []:
        if not isinstance(a, dict) or not a.get("needs_research"):
            continue
        before, after = a.get("context_before") or "", a.get("context_after") or ""
        resolved = a.get("resolved") or ""
        probe = _cjk(before)[-3:] + _cjk(resolved) + _cjk(after)[:3]
        gone = ("；final.md 搵唔返呢段上下文（可能已經當書眉、頁碼刪咗，或者連圖攞走咗）"
                if probe and probe not in final_cjk else "")
        detail = (f"「…{before}［？］{after}…」：引擎讀「{a.get('draft_reading', '')}」／"
                  f"「{a.get('writer_reading', '')}」，流程寫咗「{resolved}」{gone}")
        items.append(Item("research", "research-glyph", scan, _clip(detail), "phase3", full=detail))
    return items


# Said after a doubt on text take_out removed with a plate's picture.
TAKEN_WITH_FIGURE = "（呢行已經連圖攞走，見〈圖〉）"


def _runs(text: str) -> list[str]:
    """TEXT's runs of CJK (_cjk), each of two characters or more; a spot
    written ［…］ in its context is read with it."""
    return [run for run in "".join(_cjk(c) or " " for c in text.replace("［", "").replace("］", "")).split()
            if len(run) >= 2]


def collect_items(book: Path, sealed: Sealed, *, single_engine: bool = False) -> list[Item]:
    """Every doubt the pipeline left, research first, by page.  One on text
    a figure's picture took out of final.md (finish/figures.json `removed`,
    _figures.take_out) is kept, and says so (TAKEN_WITH_FIGURE): a run of
    its detail's CJK (_runs) that final.md does not hold lies in the lines
    taken out on its page (_figures.fold: in either script, a variant as
    its character - the repair may have written it since), which the
    figure's own doubt quotes.  Measured on a multi-volume archival compilation 1 (2026-10-26): 27
    doubts the plates' lines took with them, 14 of them the traditional
    characters lint found in their transcription."""
    final = (book / FINAL).read_text(encoding="utf-8") if (book / FINAL).is_file() else ""
    final_cjk = _cjk(final)
    removed: dict[Any, str] = {}
    for figure in _figures_listed(book):
        removed[figure.get("page")] = removed.get(figure.get("page"), "") + "".join(
            _figures.fold(str(line)) for line in figure.get("removed") or [])
    items: list[Item] = []
    for scan in sorted(sealed.records):
        record = sealed.records[scan]
        if not sealed.marker.get(scan, True):
            continue
        items.extend(research_items(scan, record, final_cjk))
        for doubt in record.get("doubts") or []:
            if not isinstance(doubt, dict):
                continue
            kind = str(doubt.get("kind") or "sealed-report")
            detail = str(doubt.get("detail", ""))
            items.append(Item(KINDS.get(kind, ("text", ""))[0], kind, scan, _clip(detail), "phase3", full=detail))
    if not single_engine:
        repaired = book / REPAIRED
        try:
            doubts = json.loads((repaired / "doubts.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            doubts = []
        for doubt in doubts if isinstance(doubts, list) else []:
            kind = str(doubt.get("kind"))
            detail = str(doubt.get("detail", ""))
            items.append(Item(KINDS.get(kind, ("format", ""))[0], kind, doubt.get("page"), _clip(detail), "repair",
                              full=detail))
        try:
            after = (json.loads((repaired / "lint.json").read_text(encoding="utf-8")).get("after") or {})
        except (OSError, ValueError, AttributeError):
            after = {}
        for name, hits in sorted((after.get("hits") or {}).items()):
            counter = (after.get("counters") or {}).get(name) or {}
            if name in COUNTERS_LEFT_OUT or counter.get("reportOnly") or not counter.get("count"):
                continue
            for hit in hits:
                text = hit.get("text") or hit.get("code") or ""
                items.append(Item(KINDS.get(name, ("format", ""))[0], name, hit.get("page"), _clip(text), "lint", full=text))
    try:
        audit = json.loads((book / FINISH_DIR / AUDIT_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        audit = {}
    for error in audit.get("errors") or []:
        items.append(Item("format", "final-audit", None,
                          _clip(f"final.md 第 {error.get('line')} 行：{error.get('code')} {error.get('token') or ''}"),
                          "audit"))
    items.extend(figure_items(book))
    items.extend(residue_items(book))
    # A page whose note numbers phase 3 already doubts (note-markers-unverified:
    # numbers the engines read and the page lacks) has its doubt already: 352 of
    # the 375 pages a historical monograph leaves as printed, 3 of 5 on a multi-volume archival compilation 2-5 (2026-10-24).
    doubted = {item.page for item in items if item.kind == "note-markers-unverified"}
    items.extend(note_items(book, doubted))
    if single_engine:
        items.append(Item("text", "single-engine-review", None,
                          "只有一個 OCR 引擎底稿，經當前 agent 核圖；未有第二個獨立引擎互證，亦冇執行雙引擎修補。",
                          "single-engine"))
        for scan in sealed.marker_pages()[1:]:
            items.append(Item("format", "single-engine-boundary", scan,
                              "同前一掃描頁嘅接合未核實，保留段落分隔；跨頁正文、表格同註文須對圖確認。",
                              "single-engine"))
    band = Band() if single_engine else Band.of(book)
    for item in items:
        if band_noise(item, band):
            item.section, item.noise = "noise", True
        if item.kind != "figure-kept" and removed.get(item.page) and any(
                run not in final_cjk and _figures.fold(run) in removed[item.page]
                for run in _runs(item.full or item.detail)):
            item.detail += TAKEN_WITH_FIGURE
    return items


NOTE_WHY = {"call": "註號 {number}（「…{text}…」）冇同號嘅註", "note": "註「{text}」喺本版搵唔到叫佢嘅註號",
            "count": "{number} 號有 {calls} 個註號、{notes} 條註", "html": "註號 {number} 喺 HTML 入面（「…{text}…」）",
            "math": "註號 {number} 喺數式 `$…$` 入面（「…{text}…」）",
            "inside": "註入面有註號 {number}（「…{text}…」）", "unread": "註號 {number} 讀唔到係幾號（「…{text}…」）",
            # Written by an earlier _footnotes.py, which left a reused number as printed.
            "duplicate_label": "註號 {number}（「…{text}…」）同前頁腳註重號，留返原印註號"}


class _Why(dict):
    """A reason from finish/footnotes.json: a field it lacks reads "?", so a
    reason without one is still a doubt, not a KeyError."""

    def __missing__(self, name: str) -> str:
        return "?"


def note_items(book: Path, doubted: set[int | None] = frozenset()) -> list[Item]:
    """One doubt for each page whose notes finalize left as printed
    (finish/footnotes.json, scripts/_footnotes.py), saying why, but those
    DOUBTED already."""
    try:
        left = json.loads((book / FINISH_DIR / FOOTNOTES_JSON).read_text(encoding="utf-8")).get("left") or []
    except (OSError, ValueError, AttributeError):
        left = []
    return [Item(KINDS["note-unmatched"][0], "note-unmatched", page.get("page"),
                 _clip("；".join(NOTE_WHY[why["kind"]].format_map(_Why(why)) for why in page.get("why") or []
                                if isinstance(why, dict) and why.get("kind") in NOTE_WHY)), "finish")
            for page in left if isinstance(page, dict) and page.get("page") not in doubted]


def _figures_listed(book: Path) -> list[dict[str, Any]]:
    """The figures finalize kept (finish/figures.json, scripts/_figures.py)."""
    try:
        figures = json.loads((book / FINISH_DIR / FIGURES_JSON).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [figure for figure in figures if isinstance(figure, dict)] if isinstance(figures, list) else []


def figure_items(book: Path) -> list[Item]:
    """One doubt for each figure finalize kept (finish/figures.json): a link
    to its picture (the kind says the text inside it is not transcribed), or
    that it has none, and every line of the repaired text taken out for it
    (_figures.take_out), as it was: nothing leaves the text unlisted, and
    the copy beside the PDF is all the cleanup leaves.  A figure whose
    lines of engine A's go (`drop`) but took none out (`removed`) quotes
    them and says its transcription may still be in the text: phase 3
    rewrote every letter of a plate's line (measured on a multi-volume archival compilation 4,
    2026-10-26: the seal-script title stays beside its picture), or the
    page has no render."""
    items = []
    for figure in _figures_listed(book):
        what = f"一幅{_figures.LABELS.get(figure.get('label'), '圖')}"
        removed = [str(line) for line in figure.get("removed") or []]
        drop = [str(line) for line in figure.get("drop") or []]
        items.append(Item("figures", "figure-kept", figure.get("page"),
                          (f"[{what}]({_figures.FOLDER}/{figure.get('name')})" if figure.get("picture")
                           else f"{what}，搵唔到嗰頁嘅 render，冇留到圖片")
                          + ("；圖入面嘅字之前轉寫咗做正文，而家攞走咗：" + "".join(f"「{line}」" for line in removed)
                             if removed else
                             "；引擎 A 喺圖入面讀到" + "".join(f"「{' '.join(line.split())}」" for line in drop)
                             + "，正文冇攞走任何一行：佢嘅轉寫可能仲留喺正文，要對圖" if drop else ""), "finish"))
    return items


def residue_items(book: Path) -> list[Item]:
    """One doubt for each OCR loop and each library stamp finalize took out
    of the text (finish/residue.json, jyut_ocr/finish/residue.py): what went
    is listed, so the person can put it back."""
    try:
        residue = json.loads((book / FINISH_DIR / RESIDUE_JSON).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(residue, dict):
        return []
    items = []
    for loop in residue.get("loops") or []:
        items.append(Item("text", "repeated-passage-cut", loop.get("page"),
                          f"「{loop.get('passage')}…」（每次 {loop.get('unitCharacters')} 字）連續寫咗 "
                          f"{loop.get('copies')} 次，刪走第一次之後嘅 {loop.get('cutCharacters')} 字", "finish"))
    for stamp in residue.get("stamps") or []:
        what = "浮水印" if stamp.get("kind") == "watermark" else "館藏章"
        items.append(Item("format", "library-stamp-cut", stamp.get("page"), f"{what}「{stamp.get('text')}」", "finish"))
    return items


# Doubts that say a page went another way than the merge it is built for -
# a step undone, a reading cut or set aside, a page from one engine alone -
# and so most likely carries what nobody checked: listed first in doubts.md
# (要先核嘅頁) and named in a WARNING line, so that an agent that reads no
# doubt list still passes them on.  On a 1946 periodical (2026-12) a loop of
# eleven copies reached the text on such a page, its doubt one of 276 lines.
FIRST_CHECKS = {
    "repeated-passage-cut": "OCR 迴圈：同一段字重複，剪走咗",
    "engine-b-truncated": "引擎 B 回覆截斷",
    "engine-a-loop-dropped": "引擎 A 一段讀法係迴圈，嗰度淨係用引擎 B",
    "unsupported-reading": "一個引擎嘅讀法自己重複，丟咗",
    "vision-sentinel-unresolved": "Vision 哨兵標記嘅重複，原圖轉錄之後仲未消除",
    "engine-draft-missing": "缺一個引擎嘅底稿",
    "formatter-rejected": "格式化步驟被拒，用咗退返嘅版本",
    "structure-rejected": "結構步驟被拒，用咗退返嘅版本",
}
# A page phase 3 took whole from one engine, the two readings' order not
# matching (proofread_pages: merge-order-conflict): no doubt says so.
ORDER_CONFLICT_CHECK = "兩個引擎讀序對唔上，成頁淨係用一個引擎嘅讀法"


def first_checks(sealed: Sealed, items: Sequence[Item]) -> dict[int, list[str]]:
    """The pages to check first (FIRST_CHECKS, ORDER_CONFLICT_CHECK), each
    with why, in page order."""
    found: dict[int, list[str]] = {}
    for scan in sorted(sealed.records):
        if sealed.marker.get(scan, True) and str(sealed.records[scan].get("mode") or "").startswith(
                "merge-order-conflict"):
            found.setdefault(scan, []).append(ORDER_CONFLICT_CHECK)
    for item in items:
        why = FIRST_CHECKS.get(item.kind)
        if why and item.page is not None and why not in found.get(item.page, []):
            found.setdefault(item.page, []).append(why)
    return dict(sorted(found.items()))


def doubts_markdown(book: Path, sealed: Sealed, items: Sequence[Item], *, single_engine: bool = False) -> str:
    """doubts.md: what the pipeline could not settle, for the person who reads
    the book against the PDF - what most likely changes the text first: a
    count of every kind, then by section and kind (SECTIONS, KINDS: in
    their order), with scan page numbers, every item's detail: the first
    SHOWN_PER_KIND of a kind shown, the rest in a <details> block (a line a
    page, its items' details joined) under a line that counts them and names
    their pages (the copy beside the PDF is all that stays: the cleanup
    deletes the work folder, finish/doubts.json with it); the running head's
    and the folios' noise (band_noise) folded last, counted by kind and page,
    no detail."""
    title = Path(sealed.source_pdf).stem if sealed.source_pdf else book.name
    pages_in = sealed.marker_pages()
    left_out = [scan for scan in sorted(sealed.marker) if not sealed.marker[scan]]
    with_pages = sorted({item.page for item in items if item.page is not None})
    order = {kind: n for n, kind in enumerate(KINDS)}

    def ranked(chosen: Sequence[Item]) -> list[str]:
        return sorted(dict.fromkeys(item.kind for item in chosen), key=lambda k: (order.get(k, len(order)), k))
    noise = [item for item in items if item.noise]
    out = [f"# 疑問清單：{title}", "",
           "呢份係 `final.md` 嘅疑問清單，由 `finish_book.py` 寫。頁碼係掃描頁，即係 PDF 第幾頁。",
           "",
           ("字由一個 OCR 引擎起稿，再由當前 agent 對整頁圖核讀；未經獨立第二引擎互證或人工逐頁確認。"
            if single_engine else
            "冇人逐頁睇過 PDF：字由兩個 OCR 引擎讀、本機模型對住裁圖定；下面係流程自己定唔到、要人對住原書核嘅位。")
           + ("冇列出嚟嘅字唔代表一定啱。" if single_engine else
              "冇列出嚟嘅字唔代表一定啱（兩個引擎一齊讀錯嘅位冇任何訊號）。"),
           "",
           "次序：最可能要改字嘅排先（要查資料嘅專名、字），跟住係標點、分頁同標題、表格、圖、格式；"
           "每一段入面，最可能改到字嘅類排先。疑問講緊嘅字其實係書眉、卷次或者頁碼（修書已經當書眉處理，或者唔係正文）嘅，"
           "摺埋喺最尾，淨係寫數目同頁碼。",
           "",
           f"- 入書 {len(pages_in)} 頁（PDF 共 {sealed.expected} 頁）；疑問 {len(items)} 項，喺 {len(with_pages)} 頁"
           + (f"；其中 {len(noise)} 項係書眉、頁碼嘅雜訊，摺埋。" if noise else "。")]
    if left_out:
        out.append(f"- 冇入書嘅頁（page manifest 標咗唔要，例如空白頁、重複掃描）：第 {_pages(left_out)} 頁。")
    if not items:
        out += ["", "流程冇留低疑問。"]
        return "\n".join(out) + "\n"
    first = first_checks(sealed, items)
    if first:
        out += ["", "## 要先核嘅頁", "",
                "呢幾頁流程有大改動、退返舊版本，或者淨係得一個引擎嘅讀法，最可能有冇人核過嘅錯：請先對住原書核。",
                "", "| 頁 | 點解 |", "|---|---|"]
        out += [f"| {scan} | {'；'.join(why)} |" for scan, why in first.items()]
    # Every kind with its count, in the list's order.
    out += ["", "## 每類幾多項", "", "| 段 | 類 | 項 | 頁 |", "|---|---|---|---|"]
    for section, heading in SECTIONS:
        chosen = [item for item in items if item.section == section]
        for kind in ranked(chosen):
            group = [item for item in chosen if item.kind == kind]
            pages = {item.page for item in group if item.page is not None}
            label = KINDS.get(kind, ("", ""))[1] or kind
            out.append(f"| {heading} | {label} | {len(group)} | {len(pages)} |")
    for section, heading in SECTIONS:
        chosen = [item for item in items if item.section == section]
        if not chosen:
            continue
        out += ["", f"## {heading}（{len(chosen)} 項）"]
        if section == "noise":
            out += ["", "疑問講緊嘅字（引擎讀法、搬咗位或者刪咗嘅字）全部係書眉嘅主幹、卷次或者頁碼數字，"
                    "或者個位喺書眉副本入面：唔影響正文，淨係照類同頁碼列。", ""]
            for kind in ranked(chosen):
                group = [item for item in chosen if item.kind == kind]
                pages = sorted({item.page for item in group if item.page is not None})
                where = f"，第 {_pages(pages)} 頁" if pages else ""
                out.append(f"- {KINDS.get(kind, ('', ''))[1] or kind}：{len(group)} 項{where}")
            continue
        for kind in ranked(chosen):
            group = [item for item in chosen if item.kind == kind]
            label = KINDS.get(kind, ("", ""))[1] or kind
            pages = sorted({item.page for item in group if item.page is not None})
            where = f"，第 {_pages(pages)} 頁" if pages else ""
            out += ["", f"### {label}（{len(group)} 項{where}）", ""]
            shown = len(group) if section == "figures" else SHOWN_PER_KIND
            for item in group[:shown]:
                page = f"第 {item.page} 頁：" if item.page is not None else ""
                out.append(f"- {page}{_listed(item.detail)}")
            if len(group) > shown:
                # The rest folded, a line a page: its items' details in a row.
                folded: dict[int | None, list[str]] = {}
                for item in group[shown:]:
                    folded.setdefault(item.page, []).append(_listed(item.detail))
                rest = sorted(page for page in folded if page is not None)
                on = f"，第 {_pages(rest)} 頁" if rest else ""
                out += ["", "<details>", f"<summary>仲有 {len(group) - shown} 項{on}</summary>", ""]
                out += [f"- {'' if page is None else f'第 {page} 頁：'}{'；'.join(details)}"
                        for page, details in folded.items()]
                out += ["", "</details>"]
    return "\n".join(out) + "\n"


def write_doubts(book: Path, sealed: Sealed, log: "Log", *, single_engine: bool = False) -> dict[str, Any]:
    items = collect_items(book, sealed, single_engine=single_engine)
    finish = book / FINISH_DIR
    data = json.dumps([item.as_dict() for item in items], ensure_ascii=False, indent=1) + "\n"
    _write_if_changed(finish / DOUBTS_JSON, data)
    text = doubts_markdown(book, sealed, items, single_engine=single_engine)
    kept = keep_edited(book, DOUBTS, text.encode("utf-8"), log)
    remember_written(book, DOUBTS, text.encode("utf-8"))
    _write_if_changed(book / DOUBTS, text)
    pages = sorted({item.page for item in items if item.page is not None})
    first = first_checks(sealed, items)
    return {"items": len(items), "pages": len(pages), "noise": sum(1 for i in items if i.noise),
            "firstChecks": {str(scan): why for scan, why in first.items()},
            "bySection": {section: sum(1 for i in items if i.section == section) for section, _ in SECTIONS},
            **({"keptAs": kept} if kept else {})}


def _write_if_changed(path: Path, text: str) -> None:
    data = text.encode("utf-8")
    if path.is_file() and path.read_bytes() == data:
        return
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)


# --- running the tools quietly ---------------------------------------------------------------

def _module(name: str) -> Any:
    import importlib
    return importlib.import_module(name)


class Log:
    """The book's log (finish/finish-book.log): the progress lines and every
    tool's output."""

    def __init__(self, handle: Any):
        self.handle = handle
        self.warnings = 0

    def line(self, text: str) -> None:
        self.handle.write(f"[finish] {text}\n")
        self.handle.flush()

    def warning(self, text: str) -> None:
        """A `WARNING ...` line as the tools write theirs, which
        wait_for_run.py shows (a `[finish] ` prefix would hide it); counted
        for the RESULT line."""
        self.warnings += 1
        self.handle.write(f"WARNING {text}\n")
        self.handle.flush()


def _call(log: Log, main: Callable[[list[str]], int], argv: list[str]) -> tuple[int, str]:
    """A tool's main() with ARGV, what it prints into the log; its exit code
    and the last line it printed."""
    import io
    kept = io.StringIO()

    class Tee(io.TextIOBase):
        def write(self, text: str) -> int:
            kept.write(text)
            log.handle.write(text)
            return len(text)

        def flush(self) -> None:
            log.handle.flush()
    tee = Tee()
    try:
        with contextlib.redirect_stdout(tee), contextlib.redirect_stderr(tee):
            code = main(argv)
    except SystemExit as exit_:
        code = exit_.code if isinstance(exit_.code, int) else 1
    log.handle.flush()
    lines = [line.strip() for line in kept.getvalue().splitlines() if line.strip()]
    return int(code or 0), _clip(lines[-1] if lines else "", 300)


@contextlib.contextmanager
def logging_to(path: Path) -> Iterator[tuple[Log, Any]]:
    """The log at PATH (appended), and where the RESULT line goes.  While the
    steps run, fd 1 and 2 - what the tools' own child processes print - go to
    the log too, and the RESULT line goes to the stdout this command was given
    (sys.stdout itself when that is no file, as in the offline checks).  When
    stdout already is PATH, nothing is moved."""
    sys.stdout.flush()
    sys.stderr.flush()
    handle = open(path, "a", encoding="utf-8")
    try:
        backed = sys.stdout.fileno() == 1
    except (AttributeError, OSError, ValueError):
        backed = False
    try:
        same = os.path.sameopenfile(1, handle.fileno())
    except OSError:
        same = False
    if same:
        try:
            yield Log(handle), sys.stdout
        finally:
            handle.close()
        return
    saved = os.dup(1), os.dup(2)
    result = os.fdopen(os.dup(saved[0]), "w", encoding="utf-8", buffering=1) if backed else sys.stdout
    os.dup2(handle.fileno(), 1)
    os.dup2(handle.fileno(), 2)
    try:
        yield Log(handle), result
    finally:
        with contextlib.suppress(Exception):
            sys.stdout.flush()
            sys.stderr.flush()
        os.dup2(saved[0], 1)
        os.dup2(saved[1], 2)
        os.close(saved[0])
        os.close(saved[1])
        handle.close()
        if result is not sys.stdout:
            result.close()


@contextlib.contextmanager
def stop_on_signals() -> Iterator[None]:
    def stop(signum: int, _frame: Any) -> None:
        raise Stopped(signal.Signals(signum).name)
    previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGTERM, signal.SIGINT)}
    try:
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


@contextlib.contextmanager
def book_lock(folder: Path) -> Iterator[None]:
    """One finish_book.py at a time on a book.  Taken before anything is
    written into FOLDER: a refused run leaves the running one's log (where
    the wait reads its step) and report alone."""
    handle = open(folder / LOCK_NAME, "a")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as error:
        handle.close()
        raise FinishError(EXIT_USAGE, "another finish_book.py runs on this book - wait for it with "
                                      "wait_for_run.py, do not start another") from error
    try:
        yield
    finally:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


# --- the command -------------------------------------------------------------------------------

def main(argv: Sequence[str] | None = None) -> int:
    """The command line."""
    arguments = build_parser().parse_args(argv)
    book = Path(os.path.realpath(os.path.expanduser(str(arguments.book))))
    if not book.is_dir():
        print(f"{RESULT_PREFIX} exit={EXIT_USAGE} FAILED {TOOL}: {book} is not a folder", flush=True)
        return EXIT_USAGE
    finish = book / FINISH_DIR
    finish.mkdir(exist_ok=True)
    lock = contextlib.ExitStack()
    try:
        lock.enter_context(book_lock(finish))
    except FinishError as error:
        print(f"{RESULT_PREFIX} exit={error.code} {STATE[error.code]} {TOOL}: {error}", flush=True)
        return error.code
    started = time.monotonic()
    report: dict[str, Any] = {"tool": TOOL, "schemaVersion": 1, "book": str(book), "startedAt": _now(),
                              "steps": {}}
    code, line, outputs = EXIT_DONE, "", []
    with lock, logging_to(finish / LOG_NAME) as (log, result_stream):
        log.line(f"{_now()} {TOOL} {' '.join(str(a) for a in (argv if argv is not None else sys.argv[1:]))}")
        try:
            with stop_on_signals():
                code, line, outputs = run(book, arguments, report, log)
        except FinishError as error:
            code, line = error.code, str(error)
        except Stopped as error:
            code, line = EXIT_STOPPED, f"stopped by {error} - run the same command again; nothing done is lost"
        except Exception as error:  # noqa: BLE001 - one line for the agent, the traceback in the log
            import traceback
            traceback.print_exc(file=log.handle)
            code, line = EXIT_FAILED, f"crashed: {type(error).__name__}: {_clip(str(error), 160)}"
        if code == EXIT_FAILED:
            line += f" - read {finish / LOG_NAME}"
        if log.warnings:
            line += f"; {log.warnings} WARNING line(s): grep -n WARNING {finish / LOG_NAME}"
        report.update(exitStatus=code, result=line, seconds=round(time.monotonic() - started, 1), finishedAt=_now())
        with contextlib.suppress(OSError):
            _write_if_changed(finish / REPORT_NAME, json.dumps(report, ensure_ascii=False, indent=1) + "\n")
        result = f"{RESULT_PREFIX} exit={code} {STATE.get(code, 'FAILED')} {TOOL}: {line}"
        log.line(result[len("[finish] "):])
        print(result, file=result_stream, flush=True)
        for output in outputs:
            print(output, file=result_stream, flush=True)
    return code


def run(book: Path, arguments: argparse.Namespace, report: dict[str, Any],
        log: Log) -> tuple[int, str, list[str]]:
    inputs = resolve_inputs(book, arguments)
    report["inputs"] = inputs.as_dict()
    log.line(f"inputs: {json.dumps(inputs.as_dict(), ensure_ascii=False)}")
    for note in inputs.notes:
        log.warning(note)

    def step(number: int, key: str, what: str, action: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        log.line(f"step {number} of {STEPS}: {what}")
        mark = time.monotonic()
        result = action()
        result["seconds"] = round(time.monotonic() - mark, 1)
        report["steps"][key] = result
        log.line(f"step {number} of {STEPS} done: {json.dumps(result, ensure_ascii=False)}")
        return result

    sealed = read_sealed(inputs, log)
    report["options"] = {
        "singleEngine": inputs.single_engine,
        "extractFigures": bool(getattr(arguments, "extract_figures", False)),
        "renumberFootnotes": bool(getattr(arguments, "renumber_footnotes", False)),
        "relocateFootnotes": bool(getattr(arguments, "relocate_footnotes", False)),
    }
    step(1, "assemble", "assemble the sealed pages", lambda: assemble(book, sealed, log))
    if inputs.single_engine:
        step(2, "repair", "preserve single-engine image-reviewed pages",
             lambda: {"status": "skipped", "why": "no independent second OCR witness; sealed text preserved",
                      "edits": 0})
    else:
        step(2, "repair", "repair the book (repair_book.py)", lambda: repair(book, inputs, arguments, log))
    finalized = step(3, "finalize", "final.md without page markers, and its audit",
                     lambda: finalize(book, sealed, inputs, arguments, log))
    doubts = step(4, "doubts", "the doubt list, doubts.md",
                  lambda: write_doubts(book, sealed, log, single_engine=inputs.single_engine))
    repair_report = ({} if inputs.single_engine else
                     json.loads((book / REPAIRED / "repair-report.json").read_text(encoding="utf-8")))
    counts = repair_report.get("counts") or {}
    line = (f"{len(sealed.marker_pages())} pages in {FINAL} ({finalized['characters']} characters); "
            f"{doubts['items']} doubts on {doubts['pages']} pages in {DOUBTS}; repair {counts.get('edits', 0)} "
            "edits")
    if finalized.get("loopsCut"):
        line += (f"; {finalized['loopsCut']} OCR loop(s) cut ({finalized['loopCharactersCut']} characters of "
                 "repeated copies)")
    if finalized.get("stampsCut"):
        line += f"; {finalized['stampsCut']} library stamp(s) taken out"
    if doubts.get("firstChecks"):
        checks = doubts["firstChecks"]
        log.warning(f"{len(checks)} page(s) to check first against the PDF (要先核嘅頁 at the top of {DOUBTS}): "
                    + "; ".join(f"p.{scan} {'、'.join(why)}" for scan, why in list(checks.items())[:20])
                    + (f"; and {len(checks) - 20} more" if len(checks) > 20 else ""))
    if inputs.single_engine:
        line += "; single OCR engine; two-engine repair skipped; page joins unverified"
    if finalized["figures"]:
        line += f"; {finalized['pictures']} of {finalized['figures']} figures kept as pictures in {_figures.FOLDER}/"
    kept = [f"{name} as {result['keptAs']}" for name, result in ((FINAL, finalized), (DOUBTS, doubts))
            if result.get("keptAs")]
    if kept:
        line += f"; the edited {' and '.join(kept)} kept (not in the new files)"
    outputs = [f"{FINAL}: {book / FINAL}", f"{DOUBTS}: {book / DOUBTS}"]
    both = False
    # The final audit's errors are doubts on both routes (doubts.md lists
    # them): the book is delivered, and the RESULT line counts them.
    if finalized["auditErrors"]:
        line += f"; {finalized['auditErrors']} final-audit error(s) listed in {DOUBTS}"
    elif finalized["auditErrors"] is None:
        line += "; the final audit wrote no report"
    if not arguments.no_deliver:
        if sealed.source_pdf is None:
            log.line("source_kind is images-dir (no source PDF): skipping beside-PDF copy")
            report["delivered"] = []
        else:
            copies, both = deliver_beside_pdf(book, inputs, report, log)
            outputs += copies
    cleaned = step(5, "clean", "clean up the working files (clean_book.py)",
                   lambda: clean_work(book, inputs, arguments, both, log, has_pdf=sealed.source_pdf is not None))
    if cleaned["status"] == "cleaned":
        line += f"; freed {cleaned['freed']}"
    elif cleaned["status"] == "stopped":
        line += "; cleanup stopped"
    else:
        line += "; work kept"
    return EXIT_DONE, line, outputs


def deliver_beside_pdf(book: Path, inputs: Inputs, report: dict[str, Any], log: Log) -> tuple[list[str], bool]:
    """final.md and doubts.md copied beside the book's PDF as X.md and
    X-doubts.md, and the pictures of figures/ into X-圖/ before them
    (scripts/_deliver.py), each `final.md` in the doubt list reading X.md and
    each picture read from X-圖/.  A copy that cannot be written is a WARNING
    line (the agent passes it on) and never a failure: the book's own files
    stand.  Returns the lines for stdout and whether every copy was written."""
    final, line_map = final_copy(book)
    if line_map is None and (book / FINISH_DIR / SCAN_FINAL).is_file():
        log.warning(f"{FINAL} changed after finish/{SCAN_FINAL} was made: the copy beside the PDF goes without page marks")
    doubts = (book / DOUBTS).read_bytes().decode("utf-8")
    pdf, _why = _deliver.source_pdf(book, inputs.page_manifest)
    if pdf is not None:
        final = _deliver.figures_for_copy(final, pdf)
        doubts = _deliver.doubts_for_copy(_deliver.figures_for_copy(doubts, pdf), _deliver.copy_name(pdf, "final"),
                                          line_map)
    pictures = [] if inputs.single_engine else _figures.pictures(book / _figures.FOLDER)
    # Always: a picture of an earlier delivery the book no longer has goes.
    figures = _deliver.deliver_figures(book, pictures, inputs.page_manifest)
    copies = ([figures] if pictures else []) + [
        _deliver.deliver(book, "final", final.encode("utf-8"), inputs.page_manifest),
        _deliver.deliver(book, "doubts", doubts.encode("utf-8"), inputs.page_manifest)]
    folios = book / FINISH_DIR / FOLIO_NAME
    if folios.is_file():
        copies.append(_deliver.deliver(book, "folio", folios.read_bytes(), inputs.page_manifest))
    report["delivered"] = [{"kind": c.kind, "path": str(c.path) if c.path else None, "written": c.written,
                            **({"pictures": len(pictures)} if c.kind == "figures" else {}),
                            **({"reason": c.reason} if c.reason else {}), **({"keptAs": c.kept_as} if c.kept_as else {})}
                           for c in copies]
    lines = []
    for copy in copies:
        if copy.kind == "figures":
            if copy.written:
                lines.append(f"figures beside the PDF: {copy.path} ({len(pictures)} pictures)")
                log.line(f"delivered {len(pictures)} pictures into {copy.path}")
                if copy.kept_as:
                    log.warning(f"pictures in {copy.path.name}/ had been changed: kept as {copy.kept_as}")
            else:
                log.warning(f"the figures' pictures were {copy.line()}")
            continue
        name = {"final": FINAL, "doubts": DOUBTS, "folio": FOLIO_NAME}[copy.kind]
        if copy.written:
            lines.append(f"{name} beside the PDF: {copy.path}")
            log.line(f"delivered {name} as {copy.path}")
            if copy.kept_as:
                log.warning(f"{copy.path.name} beside the PDF had been edited: kept as {copy.kept_as}; the new "
                            f"{copy.path.name} does not hold those changes")
        else:
            log.warning(f"{name} {copy.line()}")
    return lines, all(copy.written for copy in copies)


# --- step 5: the working files ----------------------------------------------------------------

def clean_work(book: Path, inputs: Inputs, arguments: argparse.Namespace, delivered: bool, log: Log,
               *, has_pdf: bool = True) -> dict[str, Any]:
    """clean_book.py's default cleanup with the renders kept (--clean-renders:
    removed too), only once the copies are beside the PDF (its checks read
    them there: X.md, X-doubts.md, and final.md the version copied).  Never
    --all: wait_for_run.py and the agent read finish/ after the RESULT line."""
    if inputs.single_engine:
        return {"status": "kept", "why": "single-engine evidence and unverified page joins retained"}
    if arguments.keep_work:
        return {"status": "kept", "why": "--keep-work"}
    if not has_pdf:
        return {"status": "kept", "why": "no source PDF"}
    if arguments.no_deliver:
        return {"status": "kept", "why": "--no-deliver: the cleanup checks the copies beside the PDF"}
    if not delivered:
        return {"status": "kept", "why": "not every copy was written beside the PDF"}
    import clean_book
    renders = "removed" if arguments.clean_renders else "kept"
    again = f"python3 scripts/clean_book.py {shlex.quote(str(book))}" + ("" if arguments.clean_renders else " --keep-renders")
    try:
        result = clean_book.clean(book, after_finish=True, inputs=inputs.as_dict(),
                                  keep_renders=not arguments.clean_renders)
    except Exception as error:  # noqa: BLE001 - never a failed finish
        import traceback
        traceback.print_exc(file=log.handle)
        log.warning(f"the cleanup crashed ({type(error).__name__}: {_clip(str(error), 160)}); the working files are "
                    f"kept - {again}")
        return {"status": "kept", "why": f"crashed: {type(error).__name__}", "renders": "kept"}
    for text in result.lines:
        log.line(text)
    # Not with the word RESULT: wait_for_run.py reads this command's RESULT line from the log.
    log.line(f"clean_book.py exit={result.code}: {result.why}")
    if result.code == clean_book.EXIT_STOPPED:
        why = result.why.removesuffix(" - run the same command again")
        log.warning(f"the cleanup stopped part way: {why}; the rest goes with {again}")
        return {"status": "stopped", "why": result.why, "bytesFreed": result.bytes_freed,
                "items": len(result.removed), "renders": renders}
    if result.code != clean_book.EXIT_DONE:
        log.warning(f"the cleanup did not run: {result.why}; the working files are kept - {again} says the same")
        return {"status": "kept", "why": result.why, "renders": "kept"}
    return {"status": "cleaned", "bytesFreed": result.bytes_freed, "freed": clean_book.mb(result.bytes_freed),
            "items": len(result.removed), "renders": renders, "cleanedJson": str(book / CLEANED_NAME)}


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


if __name__ == "__main__":
    sys.exit(main())
