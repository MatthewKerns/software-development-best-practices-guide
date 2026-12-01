# Why send-it is built this way

Sources: Lauren Tan, "All Code Is Slop (Except Mine)" (AI Engineer Code Summit; slides viewed 2026-12-01), and her
`pstack` plugin (`github.com/cursor/plugins/tree/main/pstack`, MIT; read the same day: `correct`,
`create-verification-skill`, `show-me-your-work`, and the principle skills). Ideas are hers; wording and code are ours.

## The pyramid

Where to spend effort on an agent's environment, widest first. Cost rises as you go down.

| Layer | What it is | In send-it |
|---|---|---|
| Codebase | API design, architecture, one supported way to do each thing | Correction level `architecture` |
| Static analysis | Lints, types, compilers, tests, CI | Gates `lint`, `types`, `test`; levels `types`, `lint`, `test` |
| Verification | Runtime (drive the app) and formal (model the states) | Gate `verify`; the feature map |
| Prose | Rules, skills, AGENTS.md | Level `prose`, counted as "held only by prose" |
| Human review | The operator's hours | `review_hours_per_day` |

## What the talk claims, and what we took

1. **Code is memory.** An agent copies the nearest example, so a workaround becomes the pattern. Her example: one
   timer added as a quick fix on Sep 9 was 183 timers by Oct 17. So `foundations-first` blocks fan-out.
2. **Every correction becomes a check.** Lint against it, or remove the possibility. Her team's lint rules grew from 7
   to 167 in four months. So the ledger closes only on a file that exists, and a repeat is flagged.
3. **Prose is the escape hatch.** Comments and rules justify not doing the right thing, and nothing fails when they
   are skipped. So prose is a separate, visible count.
4. **Verification is the most important step.** Review becomes looking at proof. A feature map gives shared words:
   what features exist, how users reach them, what proves each works. A small CLI drives the real app.
5. **Do not automate a bad loop.** Low trust: agent writes, human verifies. High trust: agent writes, agent verifies.
   Automating the first only makes more to review. So `unattended` has to be earned per commit.
6. **Structure carries context.** One folder per feature, banned imports, names that state a rule.

Her numbers (3,000 pull requests in a month, about 0.5% reverted) are her team's report. We have not checked them, and
they describe one product with six months of this investment behind it.

## The second source: what the best users do

Source: a YouTube video by "Ben" (`youtube.com/watch?v=81Jg17dQz1A`), from the transcript the operator pasted on
2026-12-01. It reports two Anthropic studies of how people use Claude. **We have not read the studies.** Every figure
below is the video's account of them.

| Lesson | The video's claim | In send-it |
|---|---|---|
| Brief clearly | Precise briefs separated experts from beginners (a verified result 15% of the time for beginners, over twice that for experts). The best users made about 70% of plan decisions and 20% of execution decisions | `check brief`: job, why, guardrails, done when. Emphasis words are refused |
| Fix the brief, not the thread | Experts recovered a bad run four times as often; they treated bad output as feedback on their own prompt | Skill step 4, and the corrections ledger |
| Make work fast to review | Anthropic staff run agents for six times their own hours and could not read it all; agents sat idle about 80% of the time waiting for a person | `check report`: what needs you comes first, 300 words. `review_hours_per_day` |
| Do the work you never get to | Staff said 27% of Claude-assisted work would not have been done otherwise | `later`, shown when pace is UNDER |
| Put decisions where agents can read them | Deciding is what is left for people; it happens in meetings and chats | `decisions` per project, with its age |
| Keep the setup lean | Standing instructions at Anthropic grew from a few hundred lines to 8,500 in a year | `lean`: counts, and growth since the last run |

The 300-word limit and the list of emphasis words are our defaults, not figures from either source.

## The limit, read from Claude Code

Checked 2026-12-01 against the status line page of the Claude Code docs (`code.claude.com/docs/en/statusline`). The
JSON a status line command gets on stdin documents `rate_limits.seven_day.used_percentage` (0 to 100) and
`rate_limits.seven_day.resets_at` (Unix seconds). The docs say the object appears only for subscribers, only after the
first reply in a session, and that a window is dropped once its reset time passes. So `reading --from-statusline`
refuses a missing window as unknown. It is tested on a fixture shaped like the docs' example. It has not been run
against a live status line, and the figures are as of the status line's last run. The JSON does not name the account:
the label comes from `--account`, so after an account change a stale label files the new account's figures under the
old name.

## Where this scaffold is weaker than the source

- `--proof-cmd` is run and has to fail, and a command that was not found, could not run or was killed is refused.
  Only the exit code is read, though. Nothing checks that the command runs the named check against the real past
  mistake: `false` would close a correction, and so would a typo in an argument that makes the tool exit 2, or a
  pipe ending in a `grep` that finds nothing. `pstack`'s `correct` asks for the check failing on that mistake.
- A declared gate is trusted to be a real gate. `true` would pass. The same holds for `queue` and `review`: any
  command that prints a whole number is believed.
- `verify-share` is a proxy by turn count, not tokens. The share of tokens spent on verification is not built. A
  turn counts when one of its Bash commands contains a declared gate command, or `sendit.py gate <project>`.
  - It counts too much: a command that only mentions the gate (`grep "npm run lint" package.json`, a commit message,
    `which pytest`), and a call that was asked for but denied or failed, since only the request is read.
  - It counts too little: gates run through a wrapper, or in a worktree outside the project folder.
  - A turn that ran a gate counts the same as a turn that did nothing else.
- "Feature map present" checks that a path exists, not what is in it.
- `check brief` proves the four parts are there, not that the checks under "Done when" can be run.
- `lean` counts and compares. It finds nothing that is old, duplicated or unused.
