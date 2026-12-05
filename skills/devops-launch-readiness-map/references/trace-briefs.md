# Trace briefs

Four read-only subagents, started together. Fill the placeholders and send each brief whole: a subagent knows only
what the brief says. Name both kinds of user in every brief: the end users (`<END_USER>`) and the internal roles
(`<INTERNAL_ROLES>`). Add one line from the interview to each brief when it applies, such as "largely written with
AI tools: report duplicate implementations and half-finished features" or "no migrations exist: the schema is the
dump at <PATH>".

Common to all four, at the top of every brief:

```
You are tracing code, read-only. Work only in <SNAPSHOT_ROOT>, a clean copy of the default branch of:
<REPO_LIST with commit ids>. Change nothing. Do not run the app, tests or any cloud command.

Return one Markdown report. Mark every claim V (read in code, with path:line), I (inferred) or NF (not found, with
what you searched). Open with "Read first": corrections to likely assumptions, and what you did not read. Prefer a
table to prose. Do not summarize the code's intent from its comments: when a comment and the code disagree, say so.
```

## 1. The end-user journey

```
Trace the path of <END_USER> from first contact to <END_STATE> in <MAIN_SERVICE>.

For each step, in order: the entry point (route or action), the functions called in order with path:line, what is
read, what is written (table names), the preconditions and the refusal codes, and who may call it.

Also report:
- how a transaction is opened and what is inside one; the lock order; how a retried request is kept from counting
  twice;
- how the end user is identified, and how an internal user (<INTERNAL_ROLES>) is identified differently; whether
  an internal user can act as an end user, and what records that;
- every switch and what it gates, with its default;
- every scheduled job and in-process timer: what it does, its schedule, where the schedule is defined;
- which orderings are enforced by a database trigger or constraint (name the migration), which by server code,
  which by a switch, and which only by the order of the screens;
- tables, events, states and functions that exist and are never written, emitted, set or called;
- a final "dependency order" list.
```

## 2. The internal-user journeys and the contracts

```
Trace the work internal users (<INTERNAL_ROLES>) do in <SERVICES>, starting with how <SUPPLY_THING> gets from
<SUPPLIER> to being visible to <END_USER>, then each other back-office task that the end-user journey waits on
(approvals, reviews, support, corrections).

For each stage: functions in call order with path:line, reads, writes, preconditions, the role required.

Also report:
- every contract between services: direction, who serves and who pulls, the endpoint and its authentication, the
  frequency, timeouts, and what each side does when the other is down;
- approval and sign-off rules, and separation of duties, with where each is enforced;
- where two services hold different ids for the same thing and how they are converted;
- internal-user identity and roles in each service, which is the source of truth, how access is granted and
  removed, and what each role can read or change of an end user's data;
- the audit trail: who writes it, and what makes it append-only;
- what a newer service replaces in an older one, and what it does not.
```

## 3. The metrics inventory

```
Inventory everything <SYSTEM> records or computes about <END_USER>'s progress toward <END_STATE>.

Part 1, stored facts: per table, the columns, the grain, the writer (path:line) and its trigger, whether rows are
appended or overwritten, the data class, the retention rule and whether a job enforces it.
Part 2, computed numbers: the definition as code states it, the source, when it is computed, whether it is stored,
who sees it.
Part 2b, what is recorded about internal users' work: actions on an end user's record, queue and review times.
Part 3, what each report audience (<AUDIENCES>) receives: the contract or page, the exact fields, suppression
rules, and what is never sent.
Part 4, struggle signals: for each of repeated failure, time spent, stalled progress, failed final step, help
asked, and any other you find, say whether it is stored, at what grain, in which columns. Then list what is NOT
captured, with what you searched.
Part 5, product analytics events: each event, where it is emitted, where it goes.
Part 6, privacy constraints that bind a report: age, consent, small numbers, retention, what leaves the service.

Read each upsert before naming a count. Check for guards that refuse a write outside a test store.
```

## 4. Observability and operations

```
Audit how <SYSTEM> is watched and maintained, across <SERVICES> and their infrastructure code.

Part 1, logging: per service, is there a line per request (route, status, duration); the line format; closed lists
of events or fields; where logs go and how long they are kept; whether a request id exists and whether it crosses
calls between services; tracing or error-reporting libraries.
Part 2, alarms as code: every alarm, with what it watches, the threshold and period, the switch that creates it and
that switch's default in each environment root, and who it notifies. Count instances, not resource blocks. State
what production would have as written.
Part 3, coverage, yes or no with evidence: load balancer errors, latency percentiles, edge errors, task count, CPU
and memory, database CPU, memory, storage and connections, firewall, mail bounces, scheduled job failure, an
outside check, dead-letter queues, dashboards, service targets, paging, AI or third-party spend.
Part 4, health endpoints and what each tests; startup guards; scheduled jobs and how a failure reaches a person;
kill switches and how each is flipped.
Part 5, operating documents: per document, its procedures and its date; for each alarm, whether it names a runbook
entry and whether the entry exists; stale statements.
Part 6, how an end user reports a problem, and how an internal user does; how an error in production is noticed;
deploy and rollback tooling and where
it lives; migration safety; what CI gates.

Files that are not in version control are invisible to you: say what you could not see.
```
