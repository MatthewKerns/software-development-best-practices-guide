---
name: send-it
description: |
  Spend a Claude usage window as productively as possible across several established codebases, without shipping slop.
  One script says whether the weekly limit is on pace, which projects have earned unattended work, which operator
  corrections still have no check behind them, and whether a brief or a report is fit to hand over. Use for
  "/send-it", "use up the weekly limit", "what should the agents run while I sleep", "are we on pace", "check this
  brief", or whenever the operator corrects an agent ("log that correction").
allowed-tools: [Read, Bash, Write, Edit]
---

# /send-it

The script decides; this file only says what to do with its answer. Why it is built this way: `FOUNDATIONS.md`.

```bash
S=~/.claude/skills/send-it/scripts/sendit.py
python3 $S status
```

**Each project keeps its own registry, in its own repo:** `<repo>/.claude/send-it/projects.json` (start from
`projects.example.json`; paths may be relative to the repo, and `../other-repo` means the same from every git
worktree). The script finds it from any folder inside that repo, and `status` prints which one it is using. Corrections and the never-get-to list sit beside it and are committed with the
repo; readings and gate results are kept out of git. Run from another project and you see that project's registry, or
none. This skill and the shared default state hold nothing about any one project. `SENDIT_STATE=<folder>` overrides.

## 1. Budget

`status` works only from readings of the limit itself. Nothing converts tokens to percent.

- **No reading, or one over 6 hours old:** ask the operator for the weekly percent used and the reset time from
  `/usage`, then `python3 $S reading --used <n> --resets <ISO time with zone> --account <label>`. Limits are per
  account: one reading per account.
- **From the status line:** Claude Code hands a status line command the weekly figures as JSON on stdin
  (`rate_limits.seven_day`). `python3 $S reading --from-statusline --account <label>` records them from that JSON. A
  missing window is refused as unknown, never stored as 0, and an unchanged figure is stored at most once in 15
  minutes. Only a status line gets this JSON, so calling the command from one is the operator's setting. The label
  is whatever `--account` says: after an account change, change the label.
- **One reading:** you have the rate needed, not the rate observed. Take a second reading at least 15 minutes later.
- **UNDER:** more work may start, but only where step 2 allows it. Tokens go to verification on trusted projects
  first, then to the never-get-to list (step 6), and last to new work on untrusted projects.
- **OVER:** the limit lands before the reset. Stop the least-verified work first.

## 2. What each project may run

| Mode | Means | Run |
|---|---|---|
| `foundations-first` | A gate (lint, types, test, verify) is undeclared | Find out whether the repo has it. If yes, declare its command in `projects.json`. If no, building it is the work. No feature fan-out |
| `attended` | Gates exist, but one is red, unrun or stale, or a correction is open | Work the operator reviews as it lands. Get the gates green first: `python3 $S gate <project> lint types test verify` |
| `unattended` | Every gate green on the clean current commit, nothing open | May run with nobody watching. The mode ends when the code moves, so re-run the gates on each new commit |

`verify` means driving the real thing the way a user does and keeping the proof (screenshot, recording, run record).
"It compiles" and a self-report do not count. A project with no feature map (what exists, how a user reaches it, what
proves it works) cannot say what `verify` covers: name that as the next foundation.

Heavy gates do not belong on a laptop under memory pressure. Declare the command that runs them where they run.

Dispatching the work is each project's own job (its board, its scheduler). This skill says how much, and where.

**Queue and review load:** a project may declare `queue` and `review` in `projects.json`: commands that each print one
whole number (work ready to start; items waiting on the operator). `python3 $S status --live` runs them, 20 seconds
each. A failure shows `unknown`. An unattended project with an empty queue is flagged: it has nothing to run.

**Verification share:** `python3 $S verify-share --root <transcripts folder> --since <ISO time>` gives, per project,
the share of assistant turns that ran a declared gate. It is a proxy by turn count, not tokens.

## 3. Brief before any work starts

Every piece of work handed to an agent gets a brief with four parts, and `python3 $S check brief <file>` passes first.

| Part | Holds |
|---|---|
| `Job:` | The whole task. Decide what; leave how to the agent |
| `Why:` | The reason, so the small choices along the way go the operator's way |
| `Guardrails:` | The few limits that matter, each with its reason, in plain words. `none` is allowed |
| `Done when:` | Checks the agent can run on its own work. It does not stop until they pass |

If the four parts will not come, the operator does not yet know what they want: ask questions until they do.

## 4. When a result is wrong

1. Treat it first as a gap in the brief. Fix the brief and run again from there, rather than correcting in a long
   thread that fills with wrong output. If the cause is unclear, ask the agent why it went that way.
2. Feedback says what is off, why, and what good looks like. Asking for a few variations finds the target faster.
3. Only then raise the effort one level. Only after that change the model, in a new session with a handoff note,
   because a model change mid-session re-reads the whole session uncached.
4. A mistake the operator had to point out is a correction: `python3 $S correct add <project> "<what>" --class <slug>`.
   `REPEAT` means the last fix did not hold. Fix it at the highest level that works: architecture (the mistake cannot
   be written), then types, then a lint whose error names the fix, then a test. Prose is last. Then close it with
   `python3 $S correct close <id> --level <level> --check <file in the project> --proof-cmd "<command>"`. The command
   runs the new check against the past mistake, in the project, and has to fail. A proof that passes, was not found,
   or was killed is refused. The command is stored, so keep secrets out of it. Only the prose level takes typed
   `--proof "<why no check can hold it>"`. A closed correction stays closed: if the fix did not hold, add a new one.

## 5. What the operator reviews

The operator has about `review_hours_per_day` hours, and agents wait idle for them. Every hand-back passes
`python3 $S check report <file>`: `Needs you:`, `Goal met:` (yes, no or partly), `How:`, `Went wrong:`, in that order,
within 300 words. Hand over proof, not diffs. Anything longer than a screen goes on a page, a chart or a board and is
linked. Order hand-backs by what unblocks the most unattended hours.

## 6. Work that never gets done, and decisions

- **Never-get-to list:** `python3 $S later add "<job>" [--project <p>]`. When pace is UNDER, go through the list with
  the operator: which can run now, and which should become a skill or a scheduled task.
- **Decisions:** agents know only what they can read. Each project names where its decisions are written
  (`decisions` in `projects.json`); `status` shows its age. A decision made in a call or a chat gets written there.

## 7. Keep the setup lean

`python3 $S lean` counts what every session loads (instruction lines, skills, memory) and shows growth since the last
run. Run it at the end of each usage window. Cut before adding: a rule that a check now enforces is deleted, and a
broken link is fixed or removed. Deleting anything is the operator's call.

## Rules

- Read-only apart from its own state (the folder `status` names) and the checks you add to a project.
- Nothing about one project goes in this skill's folder or in the shared default state.
- Never start work only to raise the burn rate.
- Production, sends, money, access and deletions stay with the operator, in every mode.
- Never answer a usage, sign-in or permission prompt for the operator.

## Not built yet

- Turning meeting action items into drafts in a review queue.
- Calling `reading --from-statusline` from the operator's status line. The command is built; the setting is theirs.
