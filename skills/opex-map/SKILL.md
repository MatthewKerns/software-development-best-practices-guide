---
name: opex-map
description: |
  Before a software project launches, map every piece of it for the team that will run it afterwards: where the
  infrastructure lives, the data model with every relationship and delete rule, the business logic and the order its
  functions must be called in, the abstractions that exist or should, every metric the product can report and how
  each is made and stored, what is monitored and alarmed, the dashboards and fix loop it should have, and the
  runbooks kept beside the code. Opens with a short interview about who is asking, how the project was built and
  how it is run today, then pitches the map to that level, from a first product built with AI tools to an engineered
  system with a team. Read-only. Findings first, with file:line evidence, and proposals marked as proposals. Use for "/opex-map", "opex map", "operational excellence map", "map the platform", "launch readiness map", "handover map",
  "what do we need to operate this", "are we ready to launch", or before a launch, a handover or a retainer.
allowed-tools: [Agent, Bash, Read, Glob, Grep, Write, Edit, AskUserQuestion]
---

# Opex map (launch readiness map)

Goal: one navigable map of a system that is about to launch, written for the people who will keep it running. It
answers nine questions with evidence, says plainly what is missing, and ends in an ordered build list and the
decisions that belong to the owner.

It maps and reports. It never deploys, applies infrastructure, runs a migration, commits or pushes. To gate one
change before it ships, use `prod-deploy-review`. To see what is deployed where, use `release-state`.

## Run it on the strongest model

Suggested: Claude Fable, or whichever model is the most capable one available, at high effort. The work is
cross-referencing four or more bodies of evidence and noticing where they disagree, and a weaker pass produces a
confident map with wrong joins. If the session is on a smaller model or a lower effort, say so in one line before
starting.

The read-only traces in step 4 may run on a cheaper model, and only because step 5 treats every claim they return
as a hypothesis. The interview in step 1 stays with the main session.

## Reference Resolution

This skill cites files in the best-practices guide by relative path, such as
`09-production-readiness/MONITORING_AND_OBSERVABILITY.md`. To open them, find the guide repo root:

- **Project-install:** the guide is a git submodule at `.feature-factory/guide/` from the project root.
- **Personal-install:** this SKILL.md is a symlink. The guide root is two directories above this skill's
  directory. Use `realpath` on this SKILL.md for the absolute path.

If neither resolves, carry on without the citations and say so in the report.

## The request this answers

The skill is a generalization of one request. Read it as the definition of done:

> Show me, for each piece of the system, including where all the infrastructure lives:
>
> 1. the data model, including every cascading table, with the relationships and dependencies between tables;
> 2. the functions and business logic: which methods exist, the order they must be called in to satisfy the key
>    requirements, and the dependencies that order creates;
> 3. how the architecture and its key abstractions exist, or should exist, to support the requirements, full
>    functionality, observability and maintainability for the team that will run it;
> 4. the ideal monitoring dashboards for uptime and correct behavior, and a fix loop that finds faults faster
>    than end users or internal users report them;
> 5. every metric we can read or infer along the end-user journey, how each is created in code, and where it is
>    stored down to the table and column, in enough detail for the reports our customers, partners, funders or
>    regulators will ask for: where end users struggle, how we notice, what internal users do about it, and
>    whether it worked;
> 6. how we monitor the system and alarm on latency and error rate so an engineer hears about a problem in time;
> 7. the runbooks used to maintain the software, kept up to date next to the code.

## Two kinds of user

Every system about to launch has both, and the map keeps them apart in every view.

- **End users** are the people the product exists to serve: customers, members, students, patients, the public.
  They are outside the organization that runs it, and they are who the launch is for.
- **Internal users** are the people who use the system to run it: staff, administrators, support, reviewers,
  and content or data operators. Staff of a partner or vendor who work in a back-office screen count as
  internal users; say which organization each role belongs to.

Never write "users" alone where the kind changes the meaning: a user count, user data, users affected, a user
report. The two differ in what the map must record:

| | End users | Internal users |
|---|---|---|
| Identity | how they sign up and sign in | how access is granted and removed, by whom, and which roles exist |
| Journey | first contact to the product's main outcome | the back-office work that makes that outcome possible |
| Data | theirs is the protected data: privacy, consent, retention | what each role can see or change of an end user's data, and the audit trail of it |
| Metrics | progress, struggle, outcome | queue length, time to act, actions taken per role |
| Outage | they cannot use the product | the product stays up while work behind it silently stops |
| Reporting a fault | a path that works in production, with no access to the team | a direct line to the team, and usually the only one in use |

A person can be both, such as a staff member with a customer account. Record how the system tells the two
apart, and whether an internal role can act as an end user.

## What to find in the project (find it, do not ask)

| Input | Where it usually is |
|---|---|
| The pieces: every repository, service and database | the workspace, the infrastructure code, the release manifest (`docs/RELEASE_PIPELINE.md`) |
| The key requirements and their acceptance criteria | a PRD, a statement of work, a contract, an epics file |
| The end users, their journey and its end state | the requirements; the routes of the end-user app |
| The internal users, their roles, and the back-office or supply journeys that feed the end-user journey | the admin or partner app, the role and permission code, the ingestion or publishing code |
| Who receives reports, and about what | the requirements, the contract, a metrics or reporting spec |
| Schema source | migrations, an ORM schema file, a schema dump |
| Infrastructure code, per environment | Terraform, CloudFormation, CDK, Pulumi, platform config files |
| Existing operating documents | `RUNBOOK`, `docs/ops`, release and incident docs |

These are facts the project holds, so they are found, never asked. The interview in step 1 is for what the
project cannot say. If the requirements or the report audience cannot be found anywhere, add that one question to
the interview.

## Rules

- **Read-only.** Cloud calls are `describe`, `list` and `get` only. Never print a secret or a credential-bearing
  URL. Follow the project's own rule for logging an administrative session.
- **Work from a clean snapshot.** `git fetch`, then `git archive origin/<default-branch>` of each repository into
  a scratch folder, and record each commit id. Other people's uncommitted work and unmerged branches are out of
  scope: say so.
- **Three levels of confidence, kept apart everywhere:** verified (read in code, or read live with a timestamp),
  inferred (reasoned), not found (with what was searched).
- **Proposals are labelled as proposals.** A dashboard wireframe carries no numbers. A proposed target is the
  owner's to set.
- **Nothing personal, secret or licensed goes in the map.** It stays private until the owner shares it.
- **Extract by script before reading.** Counts come from a program, never from reading and tallying.
- **Never report a finding as new without checking** the project's issue tracker or board for it.
- **What is said is a claim until it is seen.** "We have backups" stands only when a setting, a job or a restore
  record is found. Record both, and report the gap.
- **Say which kind of user.** End user or internal user, in every count, metric, finding and runbook entry.
- **Assess the project, never the person.** No names in anything written, only roles. No label for the person's
  skill, in conversation or on the page.

## Steps

**1. Look, then interview.** Read the repository for five minutes, then hold a short conversation: who is asking
and what they need, how the project was built, who runs it now, what they have in place to keep track of what
matters, and what the launch is. Place each aspect of the project on four levels (in someone's head, by hand,
written and repeatable, enforced), once from what was said and once from what was seen. The signals to read, how
to ask, the question bank and what each placement changes are in
[`references/interview.md`](references/interview.md). If the person says to skip it, place the project from the
reading alone and state the assumptions. The placement decides the language of every view, how the extraction in
step 3 is done when there are no migrations or infrastructure code, and the order of the build list.

**2. Scope and snapshot.** List the pieces and what each owns. Snapshot the default branch of each. Note which
environments exist as running, as code only, or as an empty account.

**3. Extract by script.** Write small throwaway programs for this project's dialects and keep them with the
output. Three artefacts:

- *Schema model:* per table, the columns, types, keys, declared foreign keys with their delete rule, triggers,
  the migration that created it and those that changed it. Add the links the database does not enforce (a column
  with the same name as another table's key and no constraint) and the keys that point into another service's
  database.
- *Function index:* per module, the exported functions with file and line, and the tables named in its queries.
- *Infrastructure inventory:* per environment root, the resources, every alarm with its metric, threshold and
  period, every log filter, every dashboard, every outside check, log retention, and each switch that gates them
  with its default.

No generic extractor ships with this skill on purpose: migrations, ORMs and infrastructure languages differ too
much for one script to be right, and a wrong one would be trusted.

**4. Trace in parallel.** Start one read-only subagent per trace, all in one message, each on the snapshot, each
returning file:line citations marked verified, inferred or not found. Briefs are in
[`references/trace-briefs.md`](references/trace-briefs.md):

1. the end-user journey, end to end;
2. the internal-user journeys (back office and supply), roles and access, and every contract between services;
3. the metrics inventory;
4. observability, alarms, health checks, jobs, switches, runbooks, deploy and rollback.

Do not trace the same thing yourself while they run. Draft the infrastructure and data model views instead.

**5. Verify.** For each trace, check at least ten claims against the code, choosing the ones a finding will rest
on. Where two traces disagree, the disagreement is a finding to settle in the code, never to average. Correct the
draft, and keep the traces as evidence with a note that they are model output.

**6. Compare with live state, if a read-only session exists.** What is running, what is switched on, who an alarm
tells. Timestamp it. Without a session, say that the map describes what the code would create.

**7. Write the nine views,** pitched at the level found in step 1. The required content of each is in
[`references/views.md`](references/views.md): overview, infrastructure, data model, logic and call order,
architecture, metrics, monitoring, runbooks, build next. A view about something that does not exist is one honest
line, never a page of proposals. For monitoring standards cite `09-production-readiness/MONITORING_AND_OBSERVABILITY.md`; for recovery,
`09-production-readiness/ROLLBACK_AND_RECOVERY.md`.

**8. Report.** See Output.

## Hard-won rules

Each of these was a wrong or nearly wrong statement in a real map before it was caught.

- **Count alarm instances, not resource blocks.** One block with `for_each` or `count` can create twelve alarms. A
  count of blocks reported 4 where 15 existed.
- **Defined is not on, and on is not heard.** For every alarm record four things separately: it is defined; it is
  created in each environment given that environment's switch defaults; it has a recipient (a topic, and a
  confirmed subscription); it names a runbook entry. Staging can have 30 alarms while production, as written, has
  6 and tells nobody.
- **Read the production root on its own.** Do not infer production from staging. Settings in variable files that
  are not in version control are unknown: write "unknown".
- **Process migrations in file order.** A table dropped and created again in one file is lost by a parser that
  collects statements by kind. A trigger list built from history includes triggers that were later dropped.
- **"Cascading" is three questions.** Which deletes cascade by a declared rule; which are refused by a trigger or
  a restrict rule, so that nothing cascades; and which are done by code, table by table, such as erasing an end user.
  Report all three, and the delete order the code relies on.
- **Say what holds each step in order:** a database constraint or trigger, server code, a feature switch, or only
  the order of the screens. A step held by a switch that defaults off, or by the screens alone, is a finding.
- **Look for what is built and never reached:** tables no code writes, events never emitted, states never set,
  functions with no caller, feeds with no reader, scheduled scripts with no schedule.
- **A write path that exists may still be refused.** Check for guards that allow a row only in a test or fixture
  store. "End users can ask for help" was false in live mode for that reason.
- **Read the upsert before naming a metric.** A table with one row per end user and item, overwritten on each try,
  holds the latest outcome, and a count of its rows is a count of items, not of tries.
- **A number computed on request has no history.** If "stalled" or "at risk" is derived at read time, last
  month's figure cannot be recovered. A period report needs a stored snapshot.
- **Follow the support chain link by link:** the signal that an end user is struggling, how the system notices, what
  was done, and what happened next. Mark each link stored, derived or not captured. The last link is usually
  missing.
- **A health endpoint that answers "ok" may test nothing.** Record whether it checks its dependencies and what
  the platform does when it fails.
- **Find the request line.** Per service: is there one log line per request with route, status and duration, and
  does a request id cross calls between services? Usually one service has it and the rest do not.
- **Compare stated retention with configured retention.** The privacy document and the log group setting are
  written by different people at different times.
- **Check where the deploy and rollback scripts live** and when rollback last ran. A script that depends on one
  machine's paths is not part of the repository.
- **Documentation contradicts code.** A comment says "always null" and a job fills the column. Trust the code and
  list the contradiction.

## Output

Write everything to one dated folder in the project, in its planning or operations docs
(`docs/ops/launch-map-YYYY-MM-DD/` if the project has no convention):

```
interview.md             roles (no names), answers, the placement said and seen, assumptions
index.html or index.md   the nine views, one navigable document
model.json               the schema model
functions.json           the function index
parts/                   one source file per view
evidence/                the extractor scripts and the four traces, as returned
```

A single static HTML page with a section list, a searchable table browser and a diagram per table group reads
best. Plain Markdown files are acceptable where no page tooling exists. If the environment can publish a private
page, publish it privately and give the link. Never publish it publicly. Leave the folder uncommitted unless
asked.

Then report, in this order and briefly:

1. **Where the project stands:** two or three sentences from the placement, with the gaps between said and seen.
2. **What the map found:** the five to seven findings that matter, each rated with the guide's severity
   (Critical, High, Medium, Low) as defined in `09-production-readiness/PRODUCTION_READINESS_FRAMEWORK.md`.
3. **Corrections:** anything said earlier in the session that the evidence overturned, with the old and new figure.
4. **Limits:** what was not read live, what was reported by a trace and not checked, what is unknown.
5. **Decisions for the owner:** only those that change what gets built.
6. **Where the files are,** and that nothing was committed or deployed.

## Refresh

The map is a snapshot of the default branch. Run it again before launch day, after a change to the schema, the
alarms or the runbooks, and at each handover. On a refresh, say which figures moved and by how much.
