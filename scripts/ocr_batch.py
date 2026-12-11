#!/usr/bin/env python3
"""Several books in one run: one OCR window for all of them, and one round of answerers for all.

    python3 scripts/ocr_batch.py A.pdf B.pdf ...      1. the batch: one book folder for every PDF
    python3 scripts/ocr_batch.py --ocr BATCH          2. the OCR phase of every book, one after another
    python3 scripts/ocr_batch.py --round BATCH        3. one round for every book, until all are delivered
    python3 scripts/ocr_batch.py --status BATCH       where every book stands, and nothing else
    python3 scripts/ocr_batch.py --pause BATCH        hand out no more questions (--resume BATCH: go on)

BATCH is the folder call 1 prints.  Every call can be run again: it carries on where the books are.

Why
---
Run one after another, each book takes its whole run alone: the local model that holds the GPU is
stopped and started for every book (and at every chunk boundary of a budgeted hand-over), and the
agent sits through one book's OCR before it may answer another's questions.  Measured on one
639-page book (2026-11-17): the OCR took 66 minutes and the proofreading 39, and nothing of the
second needs the GPU.  So here:

- call 2 is ONE command for every book's OCR.  Under run_ocr_phase.py it is one hand-over window:
  the local model is stopped once and started once for the whole batch.  The engines' models load
  in a few seconds (3 to 5 measured), so the books are read one after another with the plain
  one-book command, ocr_book.py, and a book that fails does not stop the next;
- call 3 does not wait for call 2.  A book is proofread as soon as its own OCR is done, while the
  GPU reads the next one: start call 2 in the background, then run call 3 again and again;
- with the packet backend (the agent answers) the questions of every book that has any are
  handed out together, so the same answerers serve all the books.

Each book is an ordinary book folder (the one-book commands of SKILL.md work on it at any time);
the batch only keeps a list of them, its own marks and logs.  A book that fails is marked failed
with the reason, and the others go on.

Call 1: the batch
-----------------
Each PDF gets a folder under --work-root (JYUT_OCR_WORK_ROOT, else ~/jyut-ocr-books).  A book
folder there whose page-manifest.json names the same PDF is taken as it is; otherwise the folder
is named after the PDF's file name, or the folder that holds it when the file name has no Latin
letter.  BATCH is --batch, else a folder under WORK_ROOT/batches named after the PDFs, so the same
command names the same batch again.  The call returns at once: the pages are rendered in the
background (survey_pdf.py, one book after another; 0.12 s a page measured on 16 cores), and it
prints the two commands that follow.

Call 2: --ocr BATCH
-------------------
For every book whose OCR is not done: waits for its render (or renders it), runs ocr_book.py
(output appended to BOOK/ocr.log), then build_draft.py.  Under a time budget (OCR_PHASE_DEADLINE,
set by run_ocr_phase.py) it stops with the book that ran out of time and exits 75: run the same
command again.  Exit 0 every book read; 1 a book failed (the others were still read; the round
says which); 75 not finished.

Call 3: --round BATCH
---------------------
One call waits at most --wait seconds (default 540, under the 600 s cap of a shell call) and
prints a few lines; every step it starts (the book profile, the proofreading, finish_book.py -
the same commands SKILL.md gives, one book's steps in order) runs detached and outlives the call.
For every book whose OCR is done it hands in the answers of a wave that is answered in full
(--answered-by MODEL, the answering model's exact id), starts the step the book is at, and once
finish_book.py has delivered it removes the book folder (clean_book.py --all; --keep-work: not).

- exit 10: questions to hand out.  BATCH/plans/round-NNNN/ holds one worker-KK.txt per new
  answerer.  Start them all at once, each told only to read its file and do what it says, and
  run the round again at once, without waiting for them (in the same message, where the
  platform takes several calls in one).  At most --max-workers answerers are at work at a time
  (default 20): the call keeps count of what it handed out, takes an answerer as done when its
  answers files are written (or --answer-grace seconds have passed, default 600), and hands out
  the next share the moment a place is free.  While every place is taken it waits.  See "No
  place stands empty".  An answerer the platform refused to start (too many at once) is named
  with --not-started FILE at the next call, once for each: its share goes out again at once;
- exit 75: nothing to hand out yet - books are still being read or worked on, or the answerers
  are still at work: run it again.  When the answerers failed (the platform says so) or were
  started by a session that is gone, say so once with --answerers-gone: their unanswered shares
  are handed out again at once, not only when their time is over;
  Several sessions may answer one batch at the same time, each running the round with its own
  --caller NAME: each has its own --max-workers places, and no bundle goes to two of them;
- exit 4: books wait for the OCR and call 2 is not running: the line says how it ended.  Start
  call 2 again (SKILL.md 五 for a hand-over's exit code);
- exit 3: the batch is paused (--pause BATCH [--reason TEXT]): complete answers were handed
  in, nothing new is handed out, and the agent stops until the person says to go on (--resume
  BATCH, then the round as before).  The pause is the person's: an agent does not pause a batch
  because of what it costs (see "The estimate").  Why there is a pause at all: on eight books
  (2026-11-18) the only way to hold a batch was to stop the session that ran the round, and
  with it the answerers at work;
- exit 0: every book is delivered; 1: every book is delivered or failed, and at least one failed
  (--retry-failed tries those again); 2: wrong arguments.

Answerers the script starts itself
----------------------------------
--answerer-command CMD (or OCR_BATCH_ANSWERER_COMMAND in the machine's env.sh, which only its
owner sets): the round does not end with exit 10.  It runs CMD once for every share, as a
process of its own, and goes on handing out as their answers come in; the agent only runs the
round again while it ends with 75.  In CMD, {prompt} is the answerer's whole instruction ("Read
FILE and do exactly what it says."), {file} that file, {work} the folder the books are in (the
process's working directory) and {batch} the batch folder; an answerer needs to read its file,
the bundles and their crops, and to write the answers files.  A share whose process has ended
without its answers is handed out again at once; ANSWERER_FAILURES of them in a row with none
answered in between end the call with exit 5 and the last lines the command wrote
(BATCH/plans/round-NNNN/worker-KK.log).  A process still running when --answer-grace seconds
are over is stopped, with whatever it started, before its share goes out again - it counts as
one that ended without answers, and its log says so.  One that wrote its answers and has not
ended ENDING_SECONDS later is stopped too, and at once when the batch is over; its answers
count and its place was free from the moment they were written.  Found with a command-line
agent (2026-11-19): of 288 answerers of the 28-case evaluation one stood for 13 minutes, and
of 201 of a sample batch 5 had written their answers and their result and did not end - the
rest ended within 15 seconds of their last answers file.

Why: measured on eight sample books (2026-11-19, 384 answerers), a main agent that starts the
answerers makes about one request for every answerer, each reading its whole context again -
0.45 million tokens on average, over the size where that model's price is five times higher
from its seventh request on.  It cost 1.9 cents an answerer, half of what the answerers cost.
Started by the script, an answerer costs the main agent nothing, there is no platform limit of
20 at once but --max-workers, and no wait for the agent's turn.

With --backend http (the local model proofreads) there are no questions: the round starts each
book's steps one book at a time on the model, once every book's OCR is over (the OCR window has
the model stopped), and exits 75 until all are done.

How many questions an answerer is given
---------------------------------------
As many as give the most for the money with the model that answers (--answered-by), by
packet_dispatch.py's rule ("How much one answerer is given" there): ten for a model with one
price, and for a model whose price steps up above a prompt size as many as its prompt is
expected to hold under the step.  --items-per-worker N and --share-tokens N set either by hand.
A bundle is never split between two answerers, so the proofreading call is given
--max-items-per-bundle to match: the share's size for a model with one price, one question a
bundle where the share is filled by tokens.

Why: an answerer pays for its start whatever it is given - its platform's prompt, its
instruction, its return - and reads its whole context again on every turn, while the context
grows with every question (the crop, the question, its own answer).  Measured on eight books
with a small vision model (2026-11-18): an answerer began at 48 thousand tokens; with ten
questions (1,505 answerers) it ended at 141 thousand after 8 turns and 203 s, with four (2,122)
at 96 thousand after 6.5 turns and 110 s.  At that model's plain prices a question costs 0.43
cents with ten and 0.60 with four, and one session's 20 places answered 47 and 28 a minute.
But that model's price is five times higher for a prompt of more than 100 thousand tokens: with
ten, every answerer crossed the step and a question cost 1.52 cents; with four, 38 in 100 did
and it cost 0.82.  A model with no such step (the price pages of 2026-11-18 list it for one
model in ten) is simply cheaper and faster with ten.

No place stands empty
---------------------
A free place with a question waiting is filled at once.  Measured on eight books (2026-11-18),
with questions always waiting, 14 to 16 of one session's 20 places were at work on average:
the rest of the time was this script's.  Where it went, and what is done about each part:

- an answerer kept its place for 30 s after its last answers file (--settle), so that it had
  returned before another was started in its place: but it returns 2 s after that file (the
  median of 279 answerers; 6 s for 99 in 100, 18 s the longest).  Now 6 s.  The rare answerer
  the platform then refuses is named with --not-started and its share goes out again at once;
  without that it goes out when its time is over;
- a free place waited until a quarter of the places were free, or 30 s: now it does not wait
  (--top-up-wait SECONDS brings a wait back: each hand-out costs the main agent a turn, and a
  wait of a few seconds lets several places share one);
- with nobody at work, questions waited up to 90 s for a step about to ask more: no longer;
- the call looked at the books every 5 s: now every second, and it reads a bundle or an
  answers file once, not on every look (packet_dispatch.py keeps what it read);
- an answerer read its own file and then the instruction that file named: the instruction is
  in its file now, one turn less of about six.

What is left is the answerers' own: about 48 s to start and return, 15 s a question.

The estimate
------------
The first call counts the pages (pdfinfo) and prints one line, `[batch] ESTIMATE ...`: about
how many questions, input tokens and output tokens the answering is likely to take, as a range,
from what the books measured so far needed.  It is for the person's information.  The agent
says it in one line and goes on at once: the cost, the number of questions, the time or its own
token budget are no reason to stop, to pause, to ask, or to change the route.  A rate limit or
an API error is waited out and the same command run again.  The pause (--pause) is the
person's.

The last line is always `[batch] RESULT exit=N ...`.  BATCH/batch-status.json holds the same
state for a program to read - per book its stage, pages read by each engine, pages sealed,
questions waiting, and the error of a failed one - and BATCH/timeline.jsonl one line for every
step that started or ended, with its seconds.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import time
from typing import Any, Iterator

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
from jyut_ocr.ocr import engines as _ocr_engines  # noqa: E402
import packet_dispatch  # noqa: E402
from jyut_ocr.ocr.phase_budget import DEADLINE_ENV, EXIT_INCOMPLETE  # noqa: E402

PY = sys.executable
SCHEMA = 1
EXIT_QUESTIONS = 10
EXIT_OCR_STOPPED = 4
EXIT_PAUSED = 3
EXIT_ANSWERERS_FAIL = 5
ANSWERER_FAILURES = 3               # answerer processes ended without answers, in a row, that stop a round
PAUSE_NAME = "PAUSED"               # BATCH/PAUSED: no question is handed out while it is there (--pause, --resume)
PENDING = (10, 11)
DEFAULT_WAIT = 540
DEFAULT_MAX_WORKERS = 20
# What a batch is likely to need, for the estimate the first call prints.  Measured with a small
# vision model answering (2026-11-17 and -18): one 639-page book asked 2.6 questions a page, the
# eight volumes of one set 6.3 to 8.8 (32,969 questions on 4,244 pages); a question took 85 to
# 107 thousand input tokens (nine tenths of them cache reads, the main agent's included) and 2.3
# to 5.2 thousand output tokens.
QUESTIONS_A_PAGE = (2.6, 8.8)
INPUT_TOKENS_A_QUESTION = (60_000, 110_000)
OUTPUT_TOKENS_A_QUESTION = (2_300, 5_200)
DEFAULT_JOBS = 4                    # steps of different books that run at once (packet backend)
TOP_UP_SECONDS = 0                  # how long a free place waits for more places to come free ("No place stands empty")
SETTLE_SECONDS = 6                  # an answerer keeps its place this long after its last answers file is written
DEFAULT_POLL = 1.0                  # how often a waiting round looks again
STARTING_SECONDS = 20               # a detached step counts as running for this long before it holds its lock
MAX_HANDOUTS = 4                    # a bundle handed out this often and never answered fails its book
SPELL_OUT_EVERY = 25                # a hand-out's instruction is printed in full the first time and every so often
MAX_LOST = 3                        # a step killed this often before it ended fails its book
DEFAULT_ANSWER_GRACE = 600          # how long an answerer is given before its unwritten bundles are handed out again
PROFILE_MIN_PAGES = 5               # book_profile.py is left out for a file of four pages or fewer (SKILL.md, step 3)
SINGLE_DRAFTS = {"apple-vision": "ocr-vision", "hunyuan": "ocr-hunyuan",
                 "paddle-vision": "ocr-paddle"}
OVER = ("delivered", "failed")
# What proofread_pages.py is given for a book with no sealed page under the packet backend (SKILL.md, step 4).
NEW_BOOK_SWITCHES = ["--same-print-marks", "--unmarked-page-sample", "--same-marks-any-form",
                     "--build-refused-tables"]
RESULT_LINE = re.compile(r"RESULT exit=(\d+)")


def say(text: str) -> None:
    print(text, flush=True)


def script(name: str) -> str:
    return str(SCRIPTS / name)


def this(*arguments: str) -> list[str]:
    return [PY, script("ocr_batch.py"), *arguments]


# --- the batch record, its marks and its timeline ---------------------------------------------

def load(batch: Path) -> dict[str, Any]:
    try:
        record = json.loads((batch / "batch.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SystemExit(f"ERROR {batch} is not a batch folder (no readable batch.json: {error}); "
                         "it is the folder the first call printed as BATCH")
    if not isinstance(record.get("books"), list) or record.get("route") not in _ocr_engines.ROUTES:
        raise SystemExit(f"ERROR {batch / 'batch.json'} lists no books or no OCR route")
    return record


def write_json(path: Path, value: Any) -> None:
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(temp, path)


def mark(batch: Path, name: str) -> Path:
    folder = batch / "marks"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / name


def event(batch: Path, **fields: Any) -> None:
    """One line of BATCH/timeline.jsonl (appended whole: several processes write it)."""
    line = json.dumps({"t": round(time.time(), 1), **fields}, ensure_ascii=False) + "\n"
    with contextlib.suppress(OSError):
        with open(batch / "timeline.jsonl", "a", encoding="utf-8") as handle:
            handle.write(line)


@contextlib.contextmanager
def held(path: Path) -> Iterator[bool]:
    """Hold the lock file PATH for the block; yields False, at once, when another process has it.
    The lock goes with the process, so one that was killed holds nothing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


@contextlib.contextmanager
def locked(path: Path, wait: float = 60.0) -> Iterator[bool]:
    """Hold the lock file PATH for the block, waiting up to WAIT seconds for another process to
    let go of it; yields False when it did not."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as handle:
        end = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= end:
                    yield False
                    return
                time.sleep(0.05)
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def is_held(path: Path) -> bool:
    with held(path) as mine:
        return not mine


def work_root(value: str | None) -> Path:
    return Path(value or os.environ.get("JYUT_OCR_WORK_ROOT") or Path.home() / "jyut-ocr-books").expanduser().resolve()


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48].strip("-")


def book_name(pdf: Path, taken: set[str]) -> str:
    """A folder name for PDF's book, in plain Latin letters: the file's own name, else the name of
    the folder that holds it (a file named in Chinese in a folder named by a shelf mark), else
    book-<hash>; with -2, -3 ... when TAKEN has it."""
    name = next((candidate for candidate in (slug(pdf.stem), slug(pdf.parent.name))
                 if len(candidate) >= 3 and re.search(r"[a-z]", candidate)), "")
    name = name or "book-" + hashlib.sha256(str(pdf).encode()).hexdigest()[:8]
    chosen, number = name, 2
    while chosen in taken:
        chosen, number = f"{name}-{number}", number + 1
    return chosen


def existing_book(root: Path, pdf: Path) -> Path | None:
    """The book folder under ROOT whose page-manifest.json names PDF as its source, if any."""
    for manifest in sorted(root.glob("*/page-manifest.json")):
        try:
            source = json.loads(manifest.read_text(encoding="utf-8")).get("source_pdf")
        except (OSError, ValueError, AttributeError):
            continue
        if source and Path(source).expanduser().resolve() == pdf:
            return manifest.parent
    return None


def pdf_pages(pdf: Path) -> int:
    """The pages of PDF by pdfinfo (poppler, which the render needs anyway); 0 when it cannot say."""
    try:
        out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return 0
    found = re.search(r"^Pages:\s+(\d+)", out, re.M)
    return int(found.group(1)) if found else 0


def estimate(pages: int) -> str:
    """What answering the questions of PAGES pages is likely to take, as a range (the constants above)."""
    low, high = pages * QUESTIONS_A_PAGE[0], pages * QUESTIONS_A_PAGE[1]

    def amount(value: float) -> str:
        return f"{value / 1e9:.1f} billion" if value >= 1e9 else f"{value / 1e6:.0f} million"

    def questions(value: float) -> str:
        return f"{value / 1000:.0f} thousand" if value >= 1000 else f"{max(1, round(value)):d}"

    return (f"about {questions(low)} to {questions(high)} questions for the answerers, "
            f"{amount(low * INPUT_TOKENS_A_QUESTION[0])} to {amount(high * INPUT_TOKENS_A_QUESTION[1])} input tokens "
            f"(nine tenths of them cache reads) and {amount(low * OUTPUT_TOKENS_A_QUESTION[0])} to "
            f"{amount(high * OUTPUT_TOKENS_A_QUESTION[1])} output tokens")


def rendered(book: Path) -> bool:
    return (book / "page-manifest.json").is_file()


def page_count(book: Path) -> int:
    try:
        pages = json.loads((book / "page-manifest.json").read_text(encoding="utf-8")).get("pages")
    except (OSError, ValueError, AttributeError):
        return 0
    return len(pages) if isinstance(pages, list) else 0


def count(folder: Path) -> int:
    return len(list(folder.glob("page-*.json"))) if folder.is_dir() else 0


def tail(path: Path, lines: int = 3) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
    except OSError:
        return ""
    return " | ".join(line.strip() for line in text[-lines:] if line.strip())[-500:]


def last_result(path: Path) -> tuple[int, str] | None:
    """The last `RESULT exit=N` line of the log at PATH: (N, the line)."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for line in reversed(lines):
        found = RESULT_LINE.search(line)
        if found:
            return int(found.group(1)), line.strip()[:400]
    return None


# --- the commands of one book (the ones SKILL.md gives) -----------------------------------------

def step_command(step: str, entry: dict[str, Any], record: dict[str, Any], backend: str, bundles: int) -> list[str]:
    book, route = Path(entry["book"]), record["route"]
    single = route != _ocr_engines.DEFAULT_ROUTE
    asking = ["--backend", "http"] if backend == "http" else ["--max-bundles", str(bundles)]
    # A bundle is never split between answerers, so none may hold more than one answerer is given.
    # It only packs the questions of the wave this call writes: it may differ from call to call.
    sized = [] if backend == "http" else ["--max-items-per-bundle",
                                           str(entry.get("bundleItems") or packet_dispatch.DEFAULT_ITEMS_PER_WORKER)]
    if step == "render":
        return [PY, script("survey_pdf.py"), entry["pdf"], str(book)]
    if step == "ocr":
        return [PY, script("ocr_book.py"), str(book), *(["--engine", route] if single else [])]
    if step == "profile":
        return [PY, script("book_profile.py"), str(book / "renders"), str(book / "ocr-paddle"),
                str(book / "ocr-hunyuan"), str(book / "book-profile.json"), *asking]
    if step == "proofread":
        if single:
            return [PY, script("proofread_pages.py"), str(book / "renders"), str(book / SINGLE_DRAFTS[route]),
                    str(book / "proofread"), "--single-engine", *asking, *sized]
        return [PY, script("proofread_pages.py"), str(book / "renders"), str(book / "ocr-paddle"),
                str(book / "proofread"), "--draft2-directory", str(book / "ocr-hunyuan"), *asking, *sized,
                *(entry.get("switches") or [] if backend != "http" else [])]
    if step == "finish":
        return [PY, script("finish_book.py"), str(book),
                *(["--single-engine", "--ocr-a", str(book / SINGLE_DRAFTS[route])] if single else [])]
    raise ValueError(step)


def share_size(arguments: argparse.Namespace) -> tuple[int, int | None]:
    """(the most questions, about how many tokens of bundles or None) one answerer is given:
    packet_dispatch.py's rule for the model that answers, unless set by hand."""
    tokens = arguments.share_tokens
    if tokens is None:
        tokens = packet_dispatch.share_tokens(arguments.answered_by)
    return max(1, arguments.items_per_worker or packet_dispatch.DEFAULT_ITEMS_PER_WORKER), (tokens or None)


def needs_profile(book: Path, route: str) -> bool:
    return (route == _ocr_engines.DEFAULT_ROUTE and page_count(book) >= PROFILE_MIN_PAGES
            and not (book / "book-profile.json").is_file())


# --- a step of one book: run under its lock, by this call or detached -----------------------------

def run_step(batch: Path, name: str, step: str, command: list[str]) -> int | None:
    """Run COMMAND as STEP of the book NAME, its output in BATCH/logs/NAME-STEP-NN.log and its
    exit code in BATCH/marks/NAME.STEP.exit.  None, and nothing run, when the step runs already."""
    with held(mark(batch, f"{name}.{step}.lock")) as mine:
        if not mine:
            return None
        done = mark(batch, f"{name}.{step}.exit")
        done.unlink(missing_ok=True)
        logs = batch / "logs"
        logs.mkdir(exist_ok=True)
        log = logs / f"{name}-{step}-{len(list(logs.glob(f'{name}-{step}-*.log'))) + 1:02d}.log"
        mark(batch, f"{name}.{step}.log").write_text(str(log), encoding="utf-8")
        began = time.time()
        event(batch, book=name, step=step, event="start")
        with log.open("w", encoding="utf-8") as handle:
            code = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT,
                                  cwd=str(SCRIPTS.parent)).returncode
        temp = done.with_name(done.name + ".tmp")
        temp.write_text(str(code), encoding="utf-8")
        os.replace(temp, done)
        event(batch, book=name, step=step, event="end", exit=code, seconds=round(time.time() - began, 1))
        return code


def detach(batch: Path, *arguments: str) -> None:
    subprocess.Popen(this(*arguments), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True, cwd=str(SCRIPTS.parent))


def start_step(batch: Path, name: str, step: str, command: list[str]) -> None:
    """Start COMMAND detached as STEP of the book NAME (run_step in a process of its own)."""
    mark(batch, f"{name}.{step}.exit").unlink(missing_ok=True)
    write_json(mark(batch, f"{name}.{step}.command"), command)
    mark(batch, f"{name}.{step}.started").write_text(f"{time.time():.0f}", encoding="utf-8")
    detach(batch, "--run-step", str(batch), name, step)


def step_state(batch: Path, name: str, step: str) -> tuple[str, int | None]:
    """("none" | "running" | "ended" | "lost", exit code).  Lost: started, no longer running, and
    no exit code - killed with the session that started it."""
    if is_held(mark(batch, f"{name}.{step}.lock")):
        return "running", None
    with contextlib.suppress(OSError, ValueError):
        return "ended", int(mark(batch, f"{name}.{step}.exit").read_text().strip())
    try:
        began = float(mark(batch, f"{name}.{step}.started").read_text().strip())
    except (OSError, ValueError):
        return "none", None
    return ("running" if time.time() - began < STARTING_SECONDS else "lost"), None


def step_log(batch: Path, name: str, step: str) -> Path:
    try:
        return Path(mark(batch, f"{name}.{step}.log").read_text(encoding="utf-8").strip())
    except OSError:
        return batch / "logs" / f"{name}-{step}-01.log"


def run_detached_step(batch: Path, name: str, step: str) -> int:
    """--run-step BATCH NAME STEP: what start_step starts."""
    try:
        command = json.loads(mark(batch, f"{name}.{step}.command").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        say(f"ERROR no command for {name} {step}: {error}")
        return 2
    code = run_step(batch, name, step, command)
    return 0 if code is None else code


# --- call 1: the batch ------------------------------------------------------------------------------

def render_all(batch: Path) -> int:
    """--render BATCH: render every book that is not rendered, one after another."""
    record = load(batch)
    with held(mark(batch, "render-all.lock")) as mine:
        if not mine:
            return 0
        for entry in record["books"]:
            if not rendered(Path(entry["book"])) and step_state(batch, entry["name"], "render")[0] != "ended":
                run_step(batch, entry["name"], "render", step_command("render", entry, record, "packet", 1))
    return 0


def start_render(batch: Path) -> None:
    mark(batch, "render-all.started").write_text(f"{time.time():.0f}", encoding="utf-8")
    detach(batch, "--render", str(batch))


def renderer_running(batch: Path) -> bool:
    if is_held(mark(batch, "render-all.lock")):
        return True
    with contextlib.suppress(OSError, ValueError):
        return time.time() - float(mark(batch, "render-all.started").read_text().strip()) < STARTING_SECONDS
    return False


def start(arguments: argparse.Namespace) -> int:
    root = work_root(arguments.work_root)
    pdfs: list[Path] = []
    for item in arguments.inputs:
        path = Path(item).expanduser().resolve()
        if not path.is_file() or path.suffix.lower() != ".pdf":
            say(f"ERROR {item} is not a PDF file (a batch takes PDFs; a folder of scans is one book: SKILL.md 四)")
            return 2
        if path not in pdfs:
            pdfs.append(path)
    try:
        engines = _ocr_engines.resolve_engines(arguments.engine)
    except ValueError as error:
        say(f"ERROR {error}")
        return 2
    route = next(name for name, names in _ocr_engines.ROUTES.items() if names == engines)
    root.mkdir(parents=True, exist_ok=True)
    taken = {path.name for path in root.iterdir() if path.is_dir()}
    books = []
    for pdf in pdfs:
        folder = existing_book(root, pdf) or root / book_name(pdf, taken)
        taken.add(folder.name)
        books.append({"name": folder.name, "pdf": str(pdf), "book": str(folder), "state": "new"})
    key = hashlib.sha256("\n".join(sorted(map(str, pdfs))).encode()).hexdigest()[:6]
    batch = (Path(arguments.batch).expanduser().resolve() if arguments.batch
             else root / "batches" / f"{books[0]['name']}-{len(books)}-books-{key}")
    batch.mkdir(parents=True, exist_ok=True)
    if (batch / "batch.json").is_file():
        # The same command again: the batch as it stands, with what its books have reached.
        old = load(batch)
        if old["route"] != route:
            say(f"ERROR {batch} was started with the route {old['route']}, not {route}: give --batch another folder")
            return 2
        known = {entry["pdf"]: entry for entry in old["books"]}
        books = [known.get(entry["pdf"], entry) for entry in books]
    else:
        event(batch, event="batch", books=len(books), route=route)
    record = {"schema": SCHEMA, "route": route, "workRoot": str(root), "books": books}
    write_json(batch / "batch.json", record)
    if any(not rendered(Path(entry["book"])) for entry in books) and not renderer_running(batch):
        start_render(batch)
    for entry in books:
        say(f"[batch] {entry['name']}: {entry['pdf']}")
    say(f"[batch] BATCH {batch}")
    say(f"[batch] {len(books)} book(s), route {route}, work folders under {root}; the pages are being rendered "
        "in the background")
    ocr, log = shlex.join(this("--ocr", str(batch))), shlex.quote(str(batch / "ocr.log"))
    if route == "apple-vision" or not os.environ.get("OCR_PHASE_RELEASE_CMD"):
        say(f"[batch] NEXT 1, in the background: {ocr} > {log} 2>&1")
    else:
        phase = shlex.join([PY, script("run_ocr_phase.py")])
        say("[batch] NEXT 1, the OCR of every book in one hand-over window (SKILL.md 五):")
        say(f"[batch]   you do not think on the local model - in the background: {phase} --background -- {ocr} > {log} 2>&1")
        say(f"[batch]   you think on the local model - in the foreground, again while it ends with 75: "
            f"{phase} -- {ocr} > {log} 2>&1; echo \"exit=$?\"; tail -3 {log}")
    say(f"[batch] NEXT 2, again and again until its RESULT says exit=0 (or 1): "
        f"{shlex.join(this('--round', str(batch)))} --answered-by YOUR-MODEL-ID")
    counted = [pdf_pages(Path(entry["pdf"])) for entry in books]
    if counted and all(counted):
        say(f"[batch] ESTIMATE {sum(counted)} page(s): {estimate(sum(counted))} - a range from the books measured so "
            "far; it varies with the book. Say this to the person in ONE line and go on at once: it is for their "
            "information, not a question. Do not wait for an answer, and do not stop, pause or change the route "
            "because of the cost, the time or the number of questions: go on until every book is delivered")
    say(f"[batch] RESULT exit=0 STARTED - {len(books)} book(s) in {batch}")
    return 0


# --- call 2: every book's OCR, one after another -----------------------------------------------

def out_of_time() -> bool:
    try:
        return bool(os.environ.get(DEADLINE_ENV)) and float(os.environ[DEADLINE_ENV]) <= time.time()
    except ValueError:
        return False


def read_books(batch: Path) -> int:
    record = load(batch)
    with held(mark(batch, "ocr.lock")) as mine:
        if not mine:
            say("[ocr-batch] RESULT exit=2 another --ocr call is reading this batch: wait for it (the round says "
                "where the books are)")
            return 2
        return read_books_locked(batch, record)


def read_books_locked(batch: Path, record: dict[str, Any]) -> int:
    total = len(record["books"])
    failed: list[str] = []
    read = 0
    for entry in record["books"]:
        name, book = entry["name"], Path(entry["book"])
        if mark(batch, f"{name}.ocr.done").is_file():
            read += 1
            continue
        if mark(batch, f"{name}.ocr.failed").is_file():
            failed.append(name)
            continue
        while not rendered(book):
            state, code = step_state(batch, name, "render")
            if state == "ended":
                break
            if state != "running":
                run_step(batch, name, "render", step_command("render", entry, record, "packet", 1))
            else:
                time.sleep(2)
        if not rendered(book):
            mark(batch, f"{name}.ocr.failed").write_text("not rendered: " + tail(step_log(batch, name, "render")),
                                                         encoding="utf-8")
            failed.append(name)
            say(f"[ocr-batch] {name}: not rendered, left out")
            continue
        say(f"[ocr-batch] {name}: reading {page_count(book)} page(s)")
        began = time.time()
        event(batch, book=name, step="ocr", event="start")
        with (book / "ocr.log").open("a", encoding="utf-8") as handle:
            code = subprocess.run(step_command("ocr", entry, record, "packet", 1), stdin=subprocess.DEVNULL,
                                  stdout=handle, stderr=subprocess.STDOUT, cwd=str(SCRIPTS.parent)).returncode
        event(batch, book=name, step="ocr", event="end", exit=code, seconds=round(time.time() - began, 1))
        if code == EXIT_INCOMPLETE:
            why = (last_result(book / "ocr.log") or (0, "run the SAME command again"))[1]
            say(f"[ocr-batch] RESULT exit={EXIT_INCOMPLETE} INCOMPLETE - {read} of {total} book(s) read; {name}: {why}")
            return EXIT_INCOMPLETE
        if code != 0:
            mark(batch, f"{name}.ocr.failed").write_text(f"ocr_book.py exit {code}: {tail(book / 'ocr.log')}",
                                                         encoding="utf-8")
            failed.append(name)
            say(f"[ocr-batch] {name}: FAILED (ocr_book.py exit {code}, see {book / 'ocr.log'}); the next book is read")
            continue
        if record["route"] != "apple-vision":
            # The second look rewrote some of engine B's pages: the draft the person reads, once more.
            subprocess.run([PY, script("build_draft.py"), str(book)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        mark(batch, f"{name}.ocr.done").write_text(f"{time.time():.0f}", encoding="utf-8")
        read += 1
        say(f"[ocr-batch] {name}: read in {time.time() - began:.0f} s")
        if out_of_time() and read + len(failed) < total:
            say(f"[ocr-batch] RESULT exit={EXIT_INCOMPLETE} INCOMPLETE - {read} of {total} book(s) read; the time "
                "budget is spent: run the SAME command again")
            return EXIT_INCOMPLETE
    code = 1 if failed else 0
    say(f"[ocr-batch] RESULT exit={code} {'DONE' if not failed else 'FAILED for ' + ', '.join(failed)} - "
        f"{read} of {total} book(s) read")
    return code


# --- call 3: one round for every book ----------------------------------------------------------

class Round:
    """What one --round call knows while it advances the books."""

    def __init__(self, batch: Path, record: dict[str, Any], arguments: argparse.Namespace) -> None:
        self.batch, self.record, self.arguments = batch, record, arguments
        self.backend = arguments.backend
        self.bundles = max(1, arguments.max_workers)
        self.jobs = 1 if self.backend == "http" else max(1, arguments.jobs)
        self.running = 0

    def fail(self, entry: dict[str, Any], why: str) -> None:
        entry.update(state="failed", error=why[:600])
        event(self.batch, book=entry["name"], event="failed", why=why[:300])

    def launch(self, entry: dict[str, Any], step: str) -> None:
        """Start STEP of the book detached, or leave it queued when the round's steps are all taken."""
        entry["step"] = step
        if self.running >= self.jobs or (self.backend == "http" and self.ocr_pending):
            mark(self.batch, f"{entry['name']}.{step}.started").unlink(missing_ok=True)
            entry["state"] = "queued"
            return
        if step == "proofread" and "switches" not in entry:
            # Settled once, at the first proofreading call, and the same command from then on: a
            # book with sealed pages keeps the switches it was sealed with.
            fresh = self.backend != "http" and not count(Path(entry["book"]) / "proofread")
            entry["switches"] = list(NEW_BOOK_SWITCHES) if fresh else []
        if step == "proofread":
            # A bundle is never split: as large as a share where a share is so many questions,
            # one question each where a share is filled by tokens.
            items, tokens = share_size(self.arguments)
            entry["bundleItems"] = 1 if tokens else items
        start_step(self.batch, entry["name"], step, step_command(step, entry, self.record, self.backend, self.bundles))
        self.running += 1
        entry["state"] = "finishing" if step == "finish" else step

    def advance(self, entry: dict[str, Any]) -> None:
        """Carry one book as far as it goes now; ENTRY is updated."""
        batch, name, book, route = self.batch, entry["name"], Path(entry["book"]), self.record["route"]
        if entry.get("state") in OVER:
            return
        entry.pop("questions", None)
        if not mark(batch, f"{name}.ocr.done").is_file():
            failure = mark(batch, f"{name}.ocr.failed")
            if failure.is_file():
                return self.fail(entry, "OCR: " + failure.read_text(encoding="utf-8"))
            if rendered(book):
                entry["state"] = "ocr"
                return
            state, code = step_state(batch, name, "render")
            if state == "ended":
                return self.fail(entry, f"render: survey_pdf.py exit {code}: {tail(step_log(batch, name, 'render'))}")
            entry["state"] = "render"
            return

        for _ in range(6):                       # an ended step, then the next one: a few moves at most
            step = entry.get("step")
            if not step:
                done = entry.setdefault("done", [])
                if "profile" not in done and needs_profile(book, route):
                    return self.launch(entry, "profile")
                return self.launch(entry, "proofread" if "proofread" not in done else "finish")
            state, code = step_state(batch, name, step)
            if state == "running":
                self.running += 1
                entry["state"] = "finishing" if step == "finish" else step
                return
            log = step_log(batch, name, step)
            if state == "lost":
                entry["lost"] = entry.get("lost", 0) + 1
                if entry["lost"] > MAX_LOST:
                    return self.fail(entry, f"{step} was started {entry['lost']} times and never ended: {tail(log)}")
            if state in ("none", "lost"):
                return self.launch(entry, step)
            if step == "finish":
                if code == 0:
                    return self.delivered(entry, log)
                if code == 4:                    # stopped: the same command again (SKILL.md 七)
                    return self.launch(entry, "finish")
                if code == 3 and not entry.get("resealed"):
                    # Pages are not sealed after all: the proofreading once more, then the finish.
                    entry["resealed"] = True
                    entry["done"] = [item for item in entry.get("done", []) if item != "proofread"]
                    entry["step"] = None
                    continue
                return self.fail(entry, f"finish_book.py exit {code}: {(last_result(log) or (0, tail(log)))[1]}")
            if code in PENDING:
                if self.backend == "http":
                    return self.fail(entry, f"{step} asked packet questions under --backend http: {tail(log, 2)}")
                try:
                    found = packet_dispatch.plan([book / "packets"], 10 ** 6, share_size(self.arguments)[0])
                except packet_dispatch.DispatchError as error:
                    return self.fail(entry, f"{step} stopped for answers, but {error}")
                if found["assignments"]:
                    entry.update(state="waiting", questions=found["waiting"]["questions"])
                    return
                if found["apply"] and not packet_dispatch.run_apply(found, self.arguments.answered_by):
                    return self.fail(entry, "apply_packet_answers.py refused the answers: "
                                     + found["apply"][0].get("output", "")[-400:])
                if found["apply"]:
                    event(batch, book=name, event="applied", wave=found["apply"][0]["wave"])
                return self.launch(entry, step)
            if code != 0:
                return self.fail(entry, f"{step} exit {code}: {tail(log)}")
            entry.setdefault("done", []).append(step)
            entry["step"] = None
        self.fail(entry, "the steps did not settle: see BATCH/logs")

    def delivered(self, entry: dict[str, Any], log: Path) -> None:
        book = Path(entry["book"])
        try:
            lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            lines = []
        first = next((index for index, line in enumerate(lines) if "[finish] RESULT" in line), max(0, len(lines) - 3))
        entry.update(state="delivered", delivered=[line.strip() for line in lines[first:first + 8] if line.strip()])
        entry.pop("step", None)
        event(self.batch, book=entry["name"], event="delivered")
        if self.arguments.keep_work or self.record["route"] != _ocr_engines.DEFAULT_ROUTE:
            return
        cleaned = subprocess.run([PY, script("clean_book.py"), str(book), "--all"], capture_output=True, text=True)
        entry["cleaned"] = (last_result_text(cleaned.stdout + cleaned.stderr)
                            or f"clean_book.py exit {cleaned.returncode}")

    @property
    def ocr_pending(self) -> bool:
        return any(entry.get("state") in ("new", "render", "ocr") for entry in self.record["books"])

    def once(self) -> list[dict[str, Any]]:
        self.running = 0
        for entry in self.record["books"]:
            entry["pages"] = page_count(Path(entry["book"])) or entry.get("pages", 0)
        # The books already under way first, so a queued one never takes the place of a running one.
        for entry in sorted(self.record["books"], key=lambda item: item.get("state") in ("queued", "new", "render", "ocr")):
            self.advance(entry)
        write_json(self.batch / "batch.json", self.record)
        return write_status(self.batch, self.record)


def last_result_text(text: str) -> str:
    return next((line.strip()[:300] for line in reversed(text.splitlines()) if "RESULT" in line), "")


def describe(entry: dict[str, Any], route: str) -> dict[str, Any]:
    book = Path(entry["book"])
    row = {"name": entry["name"], "pdf": entry.get("pdf"), "book": entry["book"], "state": entry.get("state", "new"),
           "pages": page_count(book) or entry.get("pages", 0), "sealed": count(book / "proofread")}
    if route == _ocr_engines.DEFAULT_ROUTE:
        row["read"] = {"hunyuan": count(book / "ocr-hunyuan"), "paddle": count(book / "ocr-paddle")}
    else:
        row["read"] = {route: count(book / SINGLE_DRAFTS[route])}
    for key in ("questions", "error", "delivered", "cleaned"):
        if key in entry:
            row[key] = entry[key]
    return row


def status_line(rows: list[dict[str, Any]]) -> str:
    def named(*states: str) -> list[dict[str, Any]]:
        return [row for row in rows if row["state"] in states]
    parts = [f"{len(named('delivered'))}/{len(rows)} delivered"]
    if named("new", "render"):
        parts.append(f"rendering {len(named('new', 'render'))}")
    reading = named("ocr")
    if reading:
        first = reading[0]
        pages = ", ".join(f"{engine} {done}/{first['pages']}" for engine, done in first["read"].items())
        parts.append(f"OCR {len(reading)} to read ({first['name']}: {pages})")
    waiting = named("waiting")
    if waiting:
        parts.append(f"{sum(row.get('questions', 0) for row in waiting)} question(s) wait in {len(waiting)} book(s)")
    for state in ("profile", "proofread", "queued", "finishing"):
        if named(state):
            parts.append(f"{state} {len(named(state))}")
    if named("failed"):
        parts.append("FAILED " + ", ".join(row["name"] for row in named("failed")))
    return "; ".join(parts)


def write_status(batch: Path, record: dict[str, Any]) -> list[dict[str, Any]]:
    rows = [describe(entry, record["route"]) for entry in record["books"]]
    write_json(batch / "batch-status.json", {
        "schema": SCHEMA, "route": record["route"], "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "summary": status_line(rows), "books": rows})
    return rows


def answerer_argv(template: str, file: Path, batch: Path, work: str) -> list[str]:
    """--answerer-command's words with {prompt}, {file}, {batch} and {work} filled in."""
    values = {"{prompt}": f"Read {file} and do exactly what it says.", "{file}": str(file),
              "{batch}": str(batch), "{work}": work}
    words = []
    for word in shlex.split(template):
        for key, value in values.items():
            word = word.replace(key, value)
        words.append(word)
    return words


def start_answerer(template: str, file: Path, batch: Path, work: str) -> int:
    """Run the answerer command for the worker file FILE detached, its output in FILE's .log; its pid."""
    with open(file.with_suffix(".log"), "ab") as log:
        process = subprocess.Popen(answerer_argv(template, file, batch, work), stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True, cwd=work)
    STARTED.append(process)
    return process.pid


def process_mark(pid: int) -> str:
    """When the process PID started, as ps prints it: with the number, what tells an answerer
    from a later process that was given the same number."""
    try:
        done = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ""
    return " ".join(done.stdout.split())


def stop_answerer(flight: dict[str, Any], why: str) -> None:
    """End the answerer process of FLIGHT and whatever it started (it leads a session of its
    own), and write WHY at the end of its log.  A process a call before this one started is
    only stopped when it is still the one that was started then."""
    pid = int(flight["pid"])
    mine = next((process for process in STARTED if process.pid == pid), None)
    if mine is None and flight.get("mark") and process_mark(pid) != flight["mark"]:
        return
    if flight.get("log"):
        with contextlib.suppress(OSError), open(flight["log"], "a", encoding="utf-8") as log:
            log.write(f"\n[ocr_batch] {why}\n")
    for sign in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pid, sign)
        except OSError:
            return
        end = time.time() + STOP_SECONDS
        while time.time() < end:
            if not process_alive(pid):
                return
            time.sleep(0.05)


STOP_SECONDS = 3                    # how long a stopped answerer is given to end before it is killed
ENDING_SECONDS = 60                 # how long an answerer that wrote its answers is given to end by itself


STARTED: list[subprocess.Popen] = []     # this call's answerer processes: polled, so that none stays a zombie


def process_alive(pid: int) -> bool:
    for process in STARTED:
        if process.pid == pid:
            return process.poll() is None
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def answered(flight: dict[str, Any]) -> bool:
    """Whether every bundle of FLIGHT that still exists has its answers file."""
    return all(Path(answers).is_file() for bundle, answers in flight["bundles"] if Path(bundle).is_file())


def unsettled(flight: dict[str, Any], now: float, settle: float) -> bool:
    """Whether the answerer of FLIGHT still has its place: a bundle of it has no answers file, or
    its last answers file was written less than SETTLE seconds ago."""
    newest = 0.0
    for bundle, answers in flight["bundles"]:
        if not Path(bundle).is_file():
            continue                     # its book was delivered and removed since: not waited for
        try:
            newest = max(newest, Path(answers).stat().st_mtime)
        except OSError:
            return True
    return now - newest < settle


def at_work(record: dict[str, Any], grace: float, settle: float = 0.0) -> list[dict[str, Any]]:
    """The answerers still at work: every hand-out (one answerer's bundles) with a bundle that has
    no answers file yet, while its time is not over.  One that has written every file is done; one
    whose time is over has its unwritten bundles handed out again; a bundle that is gone (its book
    was delivered and removed since) is not waited for.  The record keeps only those at work.

    SETTLE: an answerer writes its last file, then says so and returns; until it has returned
    the platform still counts it.  Found on eight books (2026-11-18): topped up the moment the
    files were written, the twentieth answerer of 20 was refused - `Concurrent subagent limit
    reached` - and its share stood unanswered until its time was over."""
    if "flights" not in record and record.get("lastRound"):
        # A batch a call before this one handed out as whole rounds: each bundle its own answerer.
        last = record.pop("lastRound")
        record["flights"] = [{"t": last.get("t"), "round": last.get("round"), "bundles": [pair]}
                             for pair in last.get("bundles") or []]
    now = time.time()
    kept = []
    ending = []
    allowed = min(grace, ENDING_SECONDS)
    for old in record.get("ending") or []:
        # Answered, its process not ended yet: given a moment more, then stopped.
        if not process_alive(int(old["pid"])):
            continue
        if now - float(old.get("since") or 0) < allowed:
            ending.append(old)
        else:
            stop_answerer(old, f"stopped: its answers were written, and it had not ended {allowed:g} seconds later")
    for flight in record.get("flights") or []:
        if "pid" in flight:
            # An answerer this script started: at work while its process runs and its answers
            # are not all written.  Ended without them, its share goes out again at once; still
            # running when its time is over, it is stopped first - two answerers are not left
            # writing one answers file, and a process that stands does not stay for good.
            if answered(flight):
                record["answererFailures"] = 0
                if process_alive(int(flight["pid"])):
                    ending.append({"since": now, **{key: flight.get(key) for key in ("pid", "mark", "log")}})
                continue
            if process_alive(int(flight["pid"])):
                if now - float(flight.get("t") or 0) < grace:
                    kept.append(flight)
                    continue
                stop_answerer(flight, f"stopped: no answers {grace:g} seconds (--answer-grace) after it was started")
            record["answererFailures"] = int(record.get("answererFailures") or 0) + 1
            record["answererLog"] = flight.get("log")
        elif now - float(flight.get("t") or 0) < grace and unsettled(flight, now, settle):
            kept.append(flight)
    record["flights"] = kept
    if ending or record.get("ending"):
        record["ending"] = ending
    return record["flights"]


def to_hand_out(record: dict[str, Any], arguments: argparse.Namespace) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """(the shares no answerer has yet; what waits in all, in numbers).  The book with the fewest
    questions left in its wave comes first: a wave that is answered in full lets its book take
    its next step, so a short wave - a book profile's two dozen questions, the last retries of a
    book - is not kept waiting behind another book's two thousand.  Found on eight books
    (2026-11-18): handed out in the books' order, the fourth and fifth book's profile questions
    stood for an hour behind the first three books' pages, and their proofreading with them."""
    waiting = sorted((entry for entry in record["books"] if entry.get("state") == "waiting"),
                     key=lambda entry: entry.get("questions") or 0)
    busy = [bundle for flight in record.get("flights") or [] for bundle, answers in flight["bundles"]
            if not Path(answers).is_file()]
    items, tokens = share_size(arguments)
    found = packet_dispatch.plan([Path(entry["book"]) / "packets" for entry in waiting], 10 ** 6,
                                 items, skip=busy, tokens_per_worker=tokens)
    return found["assignments"], found["waiting"]


def hand_out(batch: Path, record: dict[str, Any], arguments: argparse.Namespace, places: int,
             caller: str = "") -> tuple[Path, int, int, int]:
    """Write worker files for at most PLACES answerers: (their folder, answerers, questions handed
    out, questions no answerer has yet).  A bundle handed out MAX_HANDOUTS times and still
    unanswered fails its book: (folder, 0, 0, 0) then, and the caller advances the books again."""
    shares, waiting = to_hand_out(record, arguments)
    chosen = shares[:max(0, places)]
    plans = batch / "plans"
    if not chosen:
        return plans, 0, 0, 0
    handouts = record.setdefault("handouts", {})
    stuck = {bundle["bundle"] for assignment in chosen for bundle in assignment["bundles"]
             if handouts.get(bundle["bundle"], 0) >= MAX_HANDOUTS}
    if stuck:
        for entry in record["books"]:
            mine = sorted(path for path in stuck if Path(entry["book"]) in Path(path).parents)
            if mine and entry.get("state") == "waiting":
                entry.update(state="failed", error=f"a bundle was handed out {MAX_HANDOUTS} times and never answered "
                                                   f"in full: {mine[0]}")
        write_json(batch / "batch.json", record)
        return plans, 0, 0, 0
    out = plans / f"round-{len(list(plans.glob('round-*'))) + 1 if plans.is_dir() else 1:04d}"
    out.mkdir(parents=True)
    now = time.time()
    for number, assignment in enumerate(chosen, start=1):
        assignment["worker"] = number
        (out / f"worker-{number:02d}.txt").write_text(packet_dispatch.worker_file(assignment["bundles"]), encoding="utf-8")
        for bundle in assignment["bundles"]:
            handouts[bundle["bundle"]] = handouts.get(bundle["bundle"], 0) + 1
        record.setdefault("flights", []).append({
            "t": now, "round": out.name, "worker": number, "caller": caller,
            "bundles": [[bundle["bundle"], bundle["answers"]] for bundle in assignment["bundles"]]})
    handed = sum(assignment["questions"] for assignment in chosen)
    left = sum(assignment["questions"] for assignment in shares[len(chosen):])
    told = record.setdefault("handOuts", {})
    told[caller] = told.get(caller, 0) + 1
    write_json(out / "plan.json", {"schema": SCHEMA, "answerers": len(chosen), "questions": handed,
                                   "leftForLater": left, "assignments": chosen})
    write_json(batch / "batch.json", record)
    event(batch, event="round", round=out.name, answerers=len(chosen), questions=handed, left=left,
          atWork=len(record["flights"]), waiting=waiting["questions"], caller=caller)
    return out, len(chosen), handed, left


def ocr_stopped(batch: Path) -> str | None:
    """Why books wait for an OCR that is not running, when call 2's log says it has ended."""
    if is_held(mark(batch, "ocr.lock")):
        return None
    log = batch / "ocr.log"
    try:
        idle = time.time() - log.stat().st_mtime
    except OSError:
        return None
    ended = last_result(log)
    return ended[1] if ended and idle > 5 else None


def retry_failed(batch: Path, record: dict[str, Any]) -> None:
    for entry in record["books"]:
        if entry.get("state") == "failed":
            name = entry["name"]
            for stale in (f"{name}.ocr.failed", f"{name}.render.exit", f"{name}.{entry.get('step')}.exit"):
                mark(batch, stale).unlink(missing_ok=True)
            entry.pop("error", None)
            entry.pop("lost", None)
            entry["state"] = "new"


def one_pass(batch: Path, arguments: argparse.Namespace, deadline: float, again: str, memo: dict[str, Any]) -> int | None:
    """Advance every book once and hand out what there is room for: the call's exit code, or None
    to look again in a moment.  Run under the batch's round lock, on the record as it is on disk
    now: several --round calls (one per --caller) take their passes in turn."""
    record = load(batch)
    if arguments.retry_failed:
        retry_failed(batch, record)
        arguments.retry_failed = False
    caller, places = arguments.caller or "", max(1, arguments.max_workers)
    rows = Round(batch, record, arguments).once()
    states = [row["state"] for row in rows]
    if any(not rendered(Path(entry["book"])) and entry.get("state") in ("new", "render")
           for entry in record["books"]) and not renderer_running(batch):
        start_render(batch)
    if arguments.answerers_gone:
        # The agent says none of its answerers is running any more: their shares go out again.
        record["flights"] = [flight for flight in record.get("flights") or [] if (flight.get("caller") or "") != caller]
        arguments.answerers_gone = False
    if arguments.not_started:
        # The platform refused these answerers: their shares were never begun, and go out again now.
        named = {(found.group(1), int(found.group(2))) for found in
                 (re.search(r"(round-\d+)[/\\]worker-(\d+)", item) for item in arguments.not_started) if found}
        handouts = record.setdefault("handouts", {})
        kept = []
        for flight in record.get("flights") or []:
            mine = (flight.get("caller") or "") == caller and (flight.get("round"), flight.get("worker")) in named
            if mine and not any(Path(answers).is_file() for bundle, answers in flight["bundles"]):
                for bundle, answers in flight["bundles"]:
                    handouts[bundle] = max(0, handouts.get(bundle, 1) - 1)
            else:
                kept.append(flight)
        record["flights"] = kept
        arguments.not_started = None
    flights = at_work(record, arguments.answer_grace, arguments.settle)
    write_json(batch / "batch.json", record)
    if arguments.answerer_command and int(record.get("answererFailures") or 0) >= ANSWERER_FAILURES:
        log = record.get("answererLog")
        record["answererFailures"] = 0
        write_json(batch / "batch.json", record)
        say(f"[batch] RESULT exit={EXIT_ANSWERERS_FAIL} ANSWERERS FAIL - {ANSWERER_FAILURES} answerer processes in a row "
            f"ended without writing their answers (one stopped when its time was over is one of them); "
            f"the last one's output ({log}): "
            f"{tail(Path(log), 6) if log else '-'} - tell the person: the command is --answerer-command's "
            f"({arguments.answerer_command}); nothing is lost, and the same round command carries on once it works")
        return EXIT_ANSWERERS_FAIL
    working = sum(1 for flight in flights if (flight.get("caller") or "") == caller)
    others = len(flights) - working
    free = places - working
    pause = batch / PAUSE_NAME
    if pause.is_file() and not all(state in OVER for state in states):
        # Answers that were complete are handed in and the steps they free have started (above);
        # nothing new goes out.  The agent stops here: a pause is its owner's decision.
        why = " ".join(pause.read_text(encoding="utf-8", errors="replace").split())[:300]
        say(f"[batch] RESULT exit={EXIT_PAUSED} PAUSED - {status_line(rows)} - {len(flights)} answerer(s) still at work; "
            f"no question is handed out while the batch is paused ({why or 'no reason given'}). Do NOT run this "
            f"again until the person says to go on: then {shlex.join(this('--resume', str(batch)))} and the round "
            "command as before")
        return EXIT_PAUSED
    shares = to_hand_out(record, arguments)[0] if "waiting" in states and free > 0 else []
    if shares:
        memo["free_since"] = memo.get("free_since") or time.monotonic()
        held_for = time.monotonic() - memo["free_since"]
        # A free place is filled at once (--top-up-wait 0).  With a wait, answerers at work are
        # topped up once every free place has a share or the first has stood free that long.
        hold = bool(working) and len(shares) > free and held_for < arguments.top_up_wait
        if not hold or time.monotonic() >= deadline:
            out, answerers, handed, left = hand_out(batch, record, arguments, free, caller)
            if not answerers:
                return None
            if arguments.answerer_command:
                # The answerers are this script's to start: one process a share, and the call goes on.
                fresh = [flight for flight in record["flights"] if flight.get("round") == out.name
                         and (flight.get("caller") or "") == caller]
                try:
                    for flight in fresh:
                        file = out / f"worker-{flight['worker']:02d}.txt"
                        flight["pid"] = start_answerer(arguments.answerer_command, file, batch, record["workRoot"])
                        flight["mark"] = process_mark(flight["pid"])
                        flight["log"] = str(file.with_suffix(".log"))
                except OSError as error:
                    record["flights"] = [flight for flight in record["flights"] if flight not in fresh or "pid" in flight]
                    write_json(batch / "batch.json", record)
                    say(f"[batch] RESULT exit=2 the answerer command could not be started ({error}): "
                        f"{arguments.answerer_command}")
                    return 2
                write_json(batch / "batch.json", record)
                memo["started"] = memo.get("started", 0) + answerers
                memo["free_since"] = None
                return None
            say(f"[batch] {status_line(rows)}")
            count = (record.get("handOuts") or {}).get(caller, 1)
            if count % SPELL_OUT_EVERY != 1 and not memo.get("spelled"):
                # The agent has the instruction and the command from an earlier hand-out: two short
                # lines.  On eight sample books (2026-11-19) these lines, 1,300 characters a
                # hand-out, were 35% of what the main agent's context grew by, and every request
                # of its reads the whole context again.
                say(f"[batch] ANSWERERS {answerers}: {out}/worker-01.txt .. worker-{answerers:02d}.txt - start them "
                    "as before, one per file, and in the same message run the same command again")
                say(f"[batch] RESULT exit={EXIT_QUESTIONS} QUESTIONS - {handed} question(s) for {answerers} new "
                    f"answerer(s) in {out.name}; {working + answerers} of {places} at work"
                    + (f"; {left} more question(s) wait for a free place" if left else ""))
                return EXIT_QUESTIONS
            say(f"[batch] ANSWERERS {answerers}: start them now, all at once, one per file "
                f"{out}/worker-01.txt .. worker-{answerers:02d}.txt, each with only this prompt (its own "
                "file's path in it): Read FILE and do exactly what it says.")
            say(f"[batch] then run this command again AT ONCE, without waiting for the answerers - in the same "
                f"message as starting them, where your platform takes several calls in one: it waits by itself "
                f"while every place is taken, and names the next files as answers come in: {again}")
            say("[batch] an answerer the platform refuses to start (too many at once): add --not-started FILE to "
                "that command, once for each such file")
            say(f"[batch] RESULT exit={EXIT_QUESTIONS} QUESTIONS - {handed} question(s) for {answerers} new "
                f"answerer(s) in {out}; {working + answerers} of {places} at work"
                + (f"; {left} more question(s) wait for a free place" if left else ""))
            return EXIT_QUESTIONS
    else:
        memo["free_since"] = None
        if all(state in OVER for state in states):
            failed = [row for row in rows if row["state"] == "failed"]
            for row in rows:
                for line in row.get("delivered") or [f"{row['state']}: {row.get('error', '')}"]:
                    say(f"[batch] {row['name']}: {line}")
                if row.get("cleaned"):
                    say(f"[batch] {row['name']}: {row['cleaned']}")
            code = 1 if failed else 0
            for old in record.get("ending") or []:
                # The batch is over: an answerer that has not ended is not left behind.
                if process_alive(int(old["pid"])):
                    stop_answerer(old, "stopped: its answers were written, it had not ended, and the batch is over")
            if record.get("ending"):
                record["ending"] = []
                write_json(batch / "batch.json", record)
            say(f"[batch] RESULT exit={code} {'DONE' if not failed else 'DONE, ' + str(len(failed)) + ' FAILED'} - "
                f"{status_line(rows)}")
            return code
        if ("ocr" in states and not flights
                and not any(state in ("waiting", "profile", "proofread", "finishing", "queued") for state in states)):
            why = ocr_stopped(batch)
            if why:
                say(f"[batch] RESULT exit={EXIT_OCR_STOPPED} OCR STOPPED - {status_line(rows)} - call 2 is not "
                    f"running and ended with: {why} - start it again: {shlex.join(this('--ocr', str(batch)))} "
                    "(under run_ocr_phase.py as before)")
                return EXIT_OCR_STOPPED
    if time.monotonic() >= deadline:
        idle = "ocr" in states and not is_held(mark(batch, "ocr.lock"))
        at = (f"{working} answerer(s) at work" + (f" (and {others} of another caller)" if others else "")
              + ", no place free or nothing more to hand out") if working or others else "nothing to answer yet"
        if arguments.answerer_command:
            at += f"; the script starts the answerers itself ({memo.get('started', 0)} started in this call): start none"
        say(f"[batch] RESULT exit={EXIT_INCOMPLETE} RUNNING - {status_line(rows)} - {at}"
            + ("; no --ocr call is reading right now (call 2)" if idle else "")
            + f" - run this command again: {again}")
        return EXIT_INCOMPLETE
    return None


def round_(batch: Path, arguments: argparse.Namespace) -> int:
    load(batch)
    if arguments.backend == "packet" and not arguments.answered_by:
        say("[batch] RESULT exit=2 --round needs --answered-by MODEL: the exact id of the model that answers "
            "(what the platform shows when it does not tell you the id)")
        return 2
    deadline = time.monotonic() + max(0, arguments.wait)
    kept, skip = [], False
    for item in sys.argv[1:]:
        if skip or item in ("--retry-failed", "--answerers-gone", "--not-started") or item.startswith("--not-started="):
            skip = item == "--not-started"       # and the file it names
            continue
        kept.append(item)
    again = shlex.join(this(*kept))
    # A call with a one-off option is told the command to run next in full: it is not the one typed.
    memo: dict[str, Any] = {"spelled": len(kept) != len(sys.argv) - 1}
    while True:
        # The lock is held for one pass, not for the wait: another caller's round takes its
        # passes in between.
        with locked(mark(batch, "round.lock")) as mine:
            code = one_pass(batch, arguments, deadline, again, memo) if mine else None
        if code is not None:
            return code
        if not mine and time.monotonic() >= deadline:
            say(f"[batch] RESULT exit={EXIT_INCOMPLETE} RUNNING - another round call holds the batch - run this "
                f"command again: {again}")
            return EXIT_INCOMPLETE
        time.sleep(max(0.05, min(arguments.poll, deadline - time.monotonic())))


def pause(batch: Path, reason: str | None) -> int:
    load(batch)
    (batch / PAUSE_NAME).write_text(f"{reason or 'paused'} (since {time.strftime('%Y-%m-%d %H:%M')})\n", encoding="utf-8")
    event(batch, event="paused", reason=reason or "")
    say(f"[batch] RESULT exit=0 PAUSED - no question is handed out from now on; answerers at work finish what they "
        f"have. To go on: {shlex.join(this('--resume', str(batch)))}, then the round command")
    return 0


def resume(batch: Path) -> int:
    load(batch)
    was = (batch / PAUSE_NAME).is_file()
    (batch / PAUSE_NAME).unlink(missing_ok=True)
    if was:
        event(batch, event="resumed")
    say(f"[batch] RESULT exit=0 {'RESUMED' if was else 'NOT PAUSED'} - run the round command again "
        "(with --answerers-gone once when the answerers started before the pause are gone)")
    return 0


def status(batch: Path) -> int:
    record = load(batch)
    rows = [describe(entry, record["route"]) for entry in record["books"]]
    for row in rows:
        say(f"[batch] {row['name']}: {row['state']}; {row['pages']} page(s), read {row['read']}, sealed {row['sealed']}"
            + (f", {row['questions']} question(s) waiting" if row.get("questions") else "")
            + (f" - {row['error']}" if row.get("error") else ""))
    paused = "; PAUSED (" + " ".join((batch / PAUSE_NAME).read_text(encoding="utf-8").split())[:200] + ")" \
        if (batch / PAUSE_NAME).is_file() else ""
    say(f"[batch] RESULT exit=0 STATUS - {status_line(rows)}{paused}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("inputs", nargs="+", metavar="PDF_OR_BATCH",
                        help="the PDFs (first call), or the batch folder with --ocr, --round or --status")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--ocr", action="store_true", help="read every book of BATCH (the OCR phase), one after another")
    mode.add_argument("--round", action="store_true", help="one round for every book of BATCH")
    mode.add_argument("--status", action="store_true", help="print where every book of BATCH stands")
    mode.add_argument("--pause", action="store_true",
                      help="hand out no more questions of BATCH until --resume (the round then ends with exit 3)")
    mode.add_argument("--resume", action="store_true", help="end the pause of BATCH")
    mode.add_argument("--render", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--run-step", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--batch", help="first call: the batch folder (default: under WORK_ROOT/batches, named after the PDFs)")
    parser.add_argument("--work-root", help="first call: where the book folders go (default JYUT_OCR_WORK_ROOT, "
                                            "else ~/jyut-ocr-books)")
    parser.add_argument("--engine", choices=tuple(_ocr_engines.ROUTES),
                        help="first call: the OCR route (default: the saved one, as for ocr_book.py)")
    parser.add_argument("--backend", choices=("packet", "http"), default="packet",
                        help="--round: who proofreads - the agent by packets (default) or the local model over HTTP")
    parser.add_argument("--answered-by", metavar="MODEL",
                        help="--round, packet backend: the exact id of the model that answers, recorded with the answers")
    parser.add_argument("--max-workers", type=int, default=DEFAULT_MAX_WORKERS,
                        help=f"--round: the answerers the platform runs at once; no more than that many are at "
                             f"work at a time (default {DEFAULT_MAX_WORKERS})")
    parser.add_argument("--items-per-worker", type=int, metavar="N",
                        help="--round: the most questions one answerer is given (default "
                             f"{packet_dispatch.DEFAULT_ITEMS_PER_WORKER})")
    parser.add_argument("--share-tokens", type=int, metavar="N",
                        help="--round: about how many tokens of questions one answerer is given (default: by "
                             "--answered-by - a limit for a model whose price steps up above a prompt size, none "
                             "otherwise; 0: none)")
    parser.add_argument("--jobs", type=int, default=DEFAULT_JOBS,
                        help=f"--round: steps of different books that run at once (default {DEFAULT_JOBS}; "
                             "--backend http: always 1)")
    parser.add_argument("--wait", type=int, default=DEFAULT_WAIT, metavar="SECONDS",
                        help=f"--round: the longest one call waits for something to do (default {DEFAULT_WAIT})")
    parser.add_argument("--poll", type=float, default=DEFAULT_POLL, metavar="SECONDS",
                        help=f"--round: how often the call looks at the books again while it waits (default {DEFAULT_POLL:g})")
    parser.add_argument("--top-up-wait", type=float, default=TOP_UP_SECONDS, metavar="SECONDS",
                        help="--round: how long a free place may wait for more places to come free, so that one "
                             f"hand-out serves several (default {TOP_UP_SECONDS}: it is filled at once)")
    parser.add_argument("--answerer-command", metavar="CMD", default=os.environ.get("OCR_BATCH_ANSWERER_COMMAND") or None,
                        help="--round: a command the script runs itself for every share, in place of the agent "
                             "starting an answerer; {prompt} is the instruction, {file} the worker file, {work} the "
                             "books' folder, {batch} the batch folder (default: OCR_BATCH_ANSWERER_COMMAND; none: the "
                             "round ends with exit 10 and the agent starts the answerers)")
    parser.add_argument("--not-started", action="append", metavar="FILE",
                        help="--round: a worker file whose answerer the platform refused to start; its share is "
                             "handed out again now (repeat for each)")
    parser.add_argument("--answer-grace", type=float, default=DEFAULT_ANSWER_GRACE, metavar="SECONDS",
                        help="--round: how long an answerer is taken to be at work on what it was handed, while its "
                             f"answers files are not written; after that they are handed out again (default {DEFAULT_ANSWER_GRACE})")
    parser.add_argument("--settle", type=float, default=SETTLE_SECONDS, metavar="SECONDS",
                        help="--round: how long an answerer keeps its place after its last answers file is written, "
                             f"the time it takes to return (default {SETTLE_SECONDS})")
    parser.add_argument("--reason", help="--pause: why, shown by the round and by --status")
    parser.add_argument("--caller", default="", metavar="NAME",
                        help="--round: a name for this session when several sessions answer one batch at the same "
                             "time, each with its own --max-workers places (default: the one session)")
    parser.add_argument("--answerers-gone", action="store_true",
                        help="--round: none of the answerers started earlier is running any more (they failed, or the "
                             "session that started them ended): hand their unanswered shares out again now")
    parser.add_argument("--keep-work", action="store_true",
                        help="--round: keep each book's folder after delivery (default: clean_book.py --all)")
    parser.add_argument("--retry-failed", action="store_true", help="--round: try the failed books again")
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    if arguments.run_step:
        if len(arguments.inputs) != 3:
            return 2
        return run_detached_step(Path(arguments.inputs[0]), arguments.inputs[1], arguments.inputs[2])
    if not (arguments.ocr or arguments.round or arguments.status or arguments.render or arguments.pause
            or arguments.resume):
        return start(arguments)
    if len(arguments.inputs) != 1:
        say("ERROR --ocr, --round, --status, --pause and --resume take one argument: the batch folder")
        return 2
    batch = Path(arguments.inputs[0]).expanduser().resolve()
    if arguments.render:
        return render_all(batch)
    if arguments.pause or arguments.resume:
        return pause(batch, arguments.reason) if arguments.pause else resume(batch)
    return read_books(batch) if arguments.ocr else round_(batch, arguments) if arguments.round else status(batch)


if __name__ == "__main__":
    sys.exit(main())
