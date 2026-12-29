# CLAUDE.md -- bsd8000

Port of 2.11BSD PL500 to the Z8001 (robotron A5120.16, EM1024 with mapper).  Plan, milestones, tests and way of working: `doc/plan.md`.

## Rules

* Code, comments, documentation and commit messages: English.  ASCII only in code.
* Branch `211bsd` holds original sources only.  Shared 2.11BSD files on `main` change as little as possible, under `#ifdef z8001` where
  behaviour differs; Z8001 code goes next to the PDP-11 code (`sys/z8001`, `lib/ccom/z8001`, ...).  Each changed original file is listed in
  `doc/changed_files.txt` (a test compares the list with the tag `pl500`).
* The tool chain stays as close as possible to PL500 in text and behaviour (owner, 2026-12-29): start from the PL500 program, add what the
  Z8000 needs; do not start from the MUTOS one where PL500 has its own.  Table in `doc/plan.md`, section 4.
* Parts from mutos8k are copied once, with source path and commit in `doc/from_mutos8k.md`.  The emulator project (`$K1520EMU`, default
  `../a5120emu`) is called, never copied and never modified.
* Target C is K&R C as the 2.11BSD compiler understands it.  Host tools: Python 3, standard library only, run with `python3 -I`.
* Facts in the documentation are *measured* (with the command) or marked *assumed*.

## Tests

* No change without a test that fails without it.  Never adjust an expected value to a wrong result.  Skipped is not passed: report number and reason.
* `./mk test` = stage R0, `./mk regress` = highest existing stage (plan section 7.2).  Every merge into `main` needs a green `./mk regress`
  on the branch with the current `main` merged in; merge with `--no-ff`.
* Tests must run in parallel safely (own temporary directories) and be quick; split long ones.

## Agents

* Work only in the worktree and on the files named in the task.  No commit, push, stash, reset, checkout, `git add`; no changes to `*.md`
  (texts for the documentation go into the report).
* Never touch `../mutos8k*` or `../a5120emu` (read only).  Other sessions use this machine: at most 6 processes at a time, stop only your own.
  Little disk space: delete your own temporary data.
* Long runs in the background with `timeout` (twice the expected time); wait for the notification, no polling, no `pgrep -f` loops.
* Report briefly: files, what was done, command and result of every check, counter-checks, deviations from the task, open points.
