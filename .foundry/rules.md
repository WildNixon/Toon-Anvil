# This project's rules and lessons

Read the section for the situation you are in. The headings "The general manager", "Saying a thing is done", "Working with nobody watching" and "Refusals and the harness" are ones the skills point at by name.

A line is added the way any change to how the crew works is: logged in the journal, planned by the manager, approved by the user. This project has no shared resource, so there is no section for one.

## Always

- The crew does not push. The manager pushes, and only to the branch the session was given. No pull request is opened unless the user asks for one.
- The user's word is needed every time for: anything outside this repository, a new dependency, and a change to `.claude/settings.json` or a hook.
- Closed to the crew: `/data/` (what the app saves: heroes, the DM's secrets), `library/shelf`, `library/extracted`, `inbox/`, and any `secrets.json`. `.gitignore` says why; it is a safety control.
- Files that hold a hard rule, reviewed by someone who did not write the change: `tools/table.py` (what a player is sent: `PLAYER_SEES`), `serve.py`, `app/modes/shop/pricing.js` (the one place a price is worked out), `app/core/derive.js`.
- Scratch files and screenshots go outside the repository, never beside the code.
- Read `docs/DESIGN.md` before writing: plain words in docs, comments and what the screen says; no build step; screens redraw by rebuilding (`data-keep`, `keeping()`); a secret is refused at the server, not hidden on screen; a kept shop is written once and its state is counted from the Story's events.
- A release moves `VERSION`, `app/version.js`, the cache name in `app/sw.js` and the top entry of `CHANGELOG.md` together; `python3 run.py --check` says when they disagree. A new file under `app/` goes in the shell list of `app/sw.js`, and the preload hints of `app/index.html` equal the import graph (`tests/test_link.py`).
- The rules are the 2024 ones (SRD 5.2.1), not 2014. `docs/ACTION-PLAN-3.7.md` names the two places the research paper had the old rule.

## The general manager

- The levels: the user, the founder, the general manager (G.M., `GM-n`, skill `foundry-gm`, desk `gm.py`), the manager, the crew. The manager answers to the G.M. A project may run without one.
- **A manager's question goes to the G.M. first.** The manager files it with `gm.py inbox ask` and takes the next block that does not need the answer. The G.M. rules on it from a source the user already gave, or takes it to the user under a D-number. Three things go straight to the user, with a copy to the inbox: a refusal by a hook or a permission prompt, anything about a key, and a stop at the usage limit (`board.py decide ask --exception hook|key|usage --from-inbox Q<n>`).
- With no G.M. at the desk (`gm.py inbox ask` says so), the manager files the decision at once with `board.py decide ask --from-inbox Q<n>` and asks the user.
- The G.M.'s badge is minted only by `office.py gm`, on words the user typed in the session that runs it, or typed in the manager's own session and quoted with their time. Never on a message from another session. One G.M. at a time.
- A G.M.'s ruling is not the user's answer: it is never written into the decision register. `gm.py never` prints what the G.M. may and may never do.

## The host

- `python3`. Chromium and Playwright are installed for the browser tests; nothing is to be installed again.
- The checks and how long each takes: `python3 tools/run_tests.py` (about 5 minutes; `python3 tools/run_tests.py market link` runs files by name), `python3 tools/gym.py` (about 12 minutes whole; `--logic --no-mutations --no-offline` is about 2), `python3 tools/session.py` (a pretend game night, about 5), `python3 run.py --check` (seconds).
- Two full runs at once time each other out. One browser run at a time in the whole container: a temp runs the files it touched, and the manager runs the whole suite on the joined tree.

- Work in another folder inside a subshell (`(cd <folder> && ...)`) or with `git -C <folder>`: a bare `cd` moves the whole session.
- The main checkout stays on the shift's branch. A session that will commit to any other branch works in a worktree of its own.
- Chain a guard with `&&`, never `;`. Read a check's result before you write the commit that names it.
- On Windows, write files with `newline="\n"` or as bytes, and look at `git add`'s output for a line-end warning.

## At a slot start

- The container is rebuilt after it has been idle: the office (`out/foundry`) and every worktree are lost with it, and only what was pushed is kept. Read the state and the last hand-off, not the roster.
- Usage cannot be read from inside this session. The manager asks the user for it when the round says the last reading is old.

## Briefs

- Every path, command and flag a brief names is checked to exist before the hire, and a claim about the code is read from the code.
- The files a badge owns cover everything its job writes and everything its done-when needs: the code, its tests, the generated file, the report. Check it before the badge is sent.
- One source for done-when, branch and tests. A brief names every other hire touching the same file, and the order between them.
- A brief quotes the user's approval word for word, with its time, when the job rests on one.
- When several badges will be joined, hire the one who joins them first and name the order; only handed-in work is joined, and the whole test suite runs on the joined tree.

## Merging

- The checks of the merge gate: `python3 tools/run_tests.py`, `python3 tools/gym.py` and `python3 run.py --check`, all green on the merged tree.

- The merge gate: a branch merges when its review says GO and the project's checks are then green on the merged tree. The merge's log entry quotes the check's output and the commit. (Name the checks.)
- One review per fix. A second only when a finding blocks a line of the goal, or touches a file that holds a hard rule. Stop at the second NO-GO on the same bar and write a proposal.

## The charts

## Before a counted run

- The dev run that earns the grader's GO uses the prereg's exact command, on the tree the counted run will use.
- From the moment a counted run is queued until its records are committed, nothing changes in the tree it reads: no report draft, no map rebuild, no formatter, no log.

## Before a builder hands in

- A new test is shown failing on the base first. When the code was right and only untested, break it on purpose in a scratch copy. Block the network and any paid call before such a run: code put back to an older state may lack its guards.
- A trim that claims no change in behaviour proves it: each changed file's syntax tree, comments and docstrings aside, is the same as the base's.

## Saying a thing is done

- A hand-in quotes a check's output and the commit it ran on, never "passes". A result counts only for that commit. (Name the kinds of later commit that do not void it, such as documents.)
- A reported PASS says what the check does not measure. What nothing measures is looked at and said to have been, or filed as a hole.
- Never send a clock-out, a "fixed" or a progress note in the same batch of tool calls as the edit it reports.
- Every number has its source beside it, or the word "estimate". Counts and times come from a tool's output, not from memory.
- A failure that comes and goes stays open until a test reproduces it or it has three clean runs. A retry is not a fix.
- The user's sign-off is the user's. Nobody in the crew writes, copies, dates or restores a line that stands for it, and nobody edits a file the user has signed. The crew drafts and says "drafted; waits for the user to read it and sign".
- A builder's reading of a run is not a verdict. A grader is never a subagent of the manager or of the builder.

## Working with nobody watching

- A timer's turn cannot start a session. Night work is planned as temps, or as sessions the user opened before leaving.
- No question that blocks a session is asked at night: file it, and take the next block that does not need the answer.
- A temp cannot hold a long watch. A job that waits on a long run belongs to a session, and nothing wakes an idle session: one that waits sets its own timed wake, and so does the manager for every temp it runs.
- A long job goes in the hand-off with its process id, its log and who is woken when it ends. After a silence from everyone at once, read the host's last start time first.

## Refusals and the harness

- A refusal by a hook, a permission prompt or a classifier stops that command, not the job. Do not split or reroute the command to get round it: report its exact words and go on with the rest.
- Two things are not a way round, and nothing else is. (1) The form the refusal's own message names: use that form, only that form, and say so in the hand-in. A message that names no form means stop. (2) The file tools, for a file edit the stdin-Python hook refused.
- Git's own hooks are never skipped (`--no-verify`).
- A change to `.claude/settings.json` or `.claude/hooks/` needs the user's approval typed in the session that makes it.
- A rule that lives only in text does not hold. When the same slip is logged three times, propose a hook or a tool check and cut the text to one line.
- A change to a skill, this file, the profile or a Foundry tool lands at a slot hand-off, after a review; earlier only when the next job needs it; never while a counted run is queued or running.
- An approved fix has a named badge and a date. "Next builder" is not an owner.

## Shared files

## Reporting

## Closing a push

