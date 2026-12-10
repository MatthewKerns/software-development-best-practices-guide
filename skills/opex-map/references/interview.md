# The interview

The same map is useless at the wrong level. A solo founder who built the product with AI tools over a weekend and
an engineering team with CI, staging and an on-call rota both ask "are we ready to launch", and they need
different maps. The interview finds out which one is being written, and for whom.

It covers what the repository cannot say: who is asking, how the project came to be, who runs it today, and what
they have put in place to keep track of the things that matter. It assesses the project, never the person.

## Look first

Before the first question, spend five minutes reading. Run nothing. Each signal is a guess to confirm in the
conversation, never a verdict.

| Look at | What it suggests |
|---|---|
| Commit history: how many authors, how large the commits, what the messages say, over how long | one builder or a team; steady work or bursts |
| Files written for AI coding tools, AI co-author lines in commits | how much was generated, and how closely it was directed |
| Tests: none, present, or run automatically on every change | whether a change can be trusted |
| A CI configuration, and what it checks | whether anything is enforced |
| Schema: migration files, an ORM schema, or nothing (changes made in a dashboard) | whether the database can be rebuilt |
| Infrastructure: code, a hosting platform's config file, or nothing in the repository | whether the environment can be rebuilt |
| Environment files: an example file, or real values committed | how secrets are handled |
| More than one environment | whether anything is tried before end users see it |
| Documents: a README only, a runbook, decision records | what is written down |
| Error-reporting or monitoring libraries and config | how a failure would be noticed |

## How to ask

- **One topic at a time.** Ask, wait, then choose the next question from the answer. Never send the list.
- **Plain words first.** Use a technical term only after the person has used it.
- **Ask how, never whether.** "Do you have backups?" gets a yes. "If the database were deleted right now, what
  would you do?" gets the truth. Prefer "how do you know", "what happens when" and "walk me through the last time".
- **Confirm what the reading showed** instead of asking it cold: "I see no tests that run automatically. Is that
  right, or do they run somewhere I cannot see?"
- **Use the person's own word for each kind of user** (customers, members, staff, reviewers) once they have said
  it. The questions below say "customer" and "staff" as stand-ins. The map says end user and internal user.
- **No names.** Ask for roles and counts. If a name is offered, record the role.
- **Change register by the second answer.** If the answers are precise, drop the basics and ask short engineer
  questions. If a question does not land, rephrase it as a situation.
- **Stop at about eight questions,** or sooner when the answers stop changing the plan.
- **If the person says to skip it,** skip it. Place the project from the reading alone and put the assumptions at
  the top of the map.
- **No verdict on the person, in conversation or in writing.** Words like "beginner" or "vibe coder" never appear
  in anything the skill writes.

## The five topics

Pick from these. Do not ask all of them.

**1. You, and what you need from this**
- What is your part in this project: did you build it, inherit it, manage the people who built it, or own the
  business it serves?
- When you open the code or the hosting dashboard, how much of it can you read and change yourself?
- What will you do with the map: decide whether to launch, hand the system to someone, or find out what you have?
- Who is the product for, and who inside your organization, or a partner's, uses it to do their job? Roughly how
  many of each? Do they sign in the same way?

**2. How it was built**
- How was most of it written: by engineers by hand, with AI coding tools, by an agency or contractor, from a
  template or a no-code tool, or a mix? Roughly what share of each?
- Over how long, and by how many people? Is whoever wrote the earliest parts still involved?
- Has it been rewritten or moved to a new framework, host or database? What was carried over?
- Which part do you trust least, or avoid touching?

**3. Who runs it now**
- When a change is finished, what happens between "done" and "users have it", and who can do that?
- If it stopped working at two in the morning, who would find out, and how?
- How many people can sign in to the hosting, the database and the domain? Is any of it held by one person, or by
  someone who has left?
- Are the people who run it the people who built it?

**4. What keeps track of what matters**

| Aspect | Ask |
|---|---|
| Work | Where is the list of what is left to do and what is broken? |
| Requirements | Where is it written what the product must do at launch, and who agreed to it? |
| Changes | How would you see what changed last week and why? Does anyone else look at a change before it goes live? |
| Correctness | How do you know a change did not break something that used to work? |
| Releases | Could you put back yesterday's version? Have you ever done it? |
| Data | If the database were lost now, what would you restore from, and when did someone last try? |
| Secrets and access | Where do the passwords and keys live? What happens when someone leaves? |
| Failures | How did you find out about the last problem a customer hit? And the last one a member of staff hit? |
| Usage | How do you know how many customers used it yesterday, and whether they finished what they came for? |
| Access | Who can see or change a customer's record, and how would you find out who did? |
| Cost | What did it cost to run last month, and would you hear if that doubled? |
| Decisions | Where is it written why it was built this way? |
| Obligations | Has anything been promised to a customer, funder or regulator about uptime, data or reports? |

**5. The launch**
- When is it, for how many end users, and who are they? How many internal users will work in it from day one?
- What does an hour of downtime cost? A day? Lost data?
- What becomes real on launch day that is not real today: end users, payments, personal data?
- Who is expected to maintain it afterwards, and for how many hours a week?

## Place the project

Place each aspect on four levels, twice: what was said, and what was seen in the repository or the live system.

| Level | Meaning |
|---|---|
| 0. In someone's head | Nothing written or automated. It depends on one person remembering. |
| 1. By hand | It happens, one person does it manually, and it is not written down. |
| 2. Written and repeatable | It is in the repository or a shared tool. A second person could do it from what is written. |
| 3. Enforced | It is automated and checked: a failed check blocks the change, or an alarm tells someone. |

Aspects: change control, tests, release and rollback, environments, data safety, secrets and access, seeing
failures, runbooks and response, requirements and work tracking, cost.

Where said and seen differ, that is a finding, stated without blame: "Backups: described as nightly. No backup
setting or job was found in the repository or in the hosting config that could be read."

## What the placement changes

**Mostly 0 and 1.**
- Write in plain words. Explain each term once, where it first appears. Open each finding with what could happen
  and to whom. Keep file and line references in a column, out of the sentences.
- Expect no migrations and no infrastructure code. Take the schema from a read-only dump or the platform's schema
  view, and the inventory from the host's dashboard or command line, with permission. Say what could not be read.
- Write all nine views, and keep a view short where nothing exists. "Monitoring: none exists" is a complete view.
  Do not fill it with proposals.
- Start the build list with the first five, before anything else:
  1. everything in version control, with a copy that is not on one laptop;
  2. a backup that has been restored once;
  3. secrets out of the code and out of chat, with a list of who holds which access;
  4. one check from outside that tells a person when the site is down;
  5. a way to put back the previous version, tried once.
  Then at most ten more items. Dashboards, service targets and build rules are listed as later.

**Mostly 2.** The standard run. The build list is about moving the aspects that matter most from written to
enforced.

**Mostly 3.** Be terse and skip explanation. Spend the effort where engineered systems still fail: joins across
services, documents that contradict code, switches that default off, and production as written against staging as
running.

**Mixed.** This is the usual case: careful code with operations in one person's head, or the reverse. Say which,
and pitch each view at its own level.

**Built largely with AI tools, at any level.** Add these checks and give the "built and never reached" pass more
weight: the same thing implemented twice in different places; half-finished features; tests that assert nothing;
documents that describe the intent and not the behavior; dependencies added and unused; secrets in the code or its
history; patterns that change between modules written at different times.

**The builders have gone.** Add a section on what only they knew: accounts, the domain, who pays the bills, manual
steps nobody wrote down. Ask the person to list any access they do not have.

## Record it

Write `interview.md` in the output folder: the roles involved (no names), the answers in a few lines each, the
placement table with both columns, and every assumption made where a topic was skipped. On a later run, read it
first and ask only what has changed.
