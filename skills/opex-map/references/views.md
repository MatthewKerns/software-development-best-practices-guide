# The nine views

What each view of the map must contain. Every table row carries its state as words (built, partly, missing), not
only as a color. Every claim is verified, inferred or not found.

## 1. Overview

- "Who this map is for and where the project stands": the reader's role, how the project was built and is run,
  and the placement table from the interview with both columns, said and seen. No names.
- "Read first": the findings, most severe first, one or two sentences each.
- One card per piece: what it is, its size (tables, functions), whether it is running.
- A table from each thing that was asked for to the view that answers it and the state of the thing itself.
- How the contract deliverables or key requirements sit on the map, with their last known score if one exists.
- Sources: commit ids, the time of any live read, the traces.

## 2. Infrastructure

- One diagram of the running environment: end users and internal users (drawn apart, each with its way in), edge,
  load balancing, services, databases, shared services
  (sign-in, mail, storage, queues, schedulers, AI), monitoring, and what sits outside (source control, CI, build
  machines, third-party systems). Solid for running, dashed for code-only.
- A table per piece: repository, what it runs on, its data store, its infrastructure code, its state.
- Each environment's state: running, written and not applied, account only.
- The fixed cost of keeping it on, if readable.

## 3. Data model

- Per database: tables, enforced links, links held by convention only, delete rules, the most depended-on tables.
- The three delete answers: what cascades, what is refused, what code deletes by hand.
- Keys that cross into another service's data, and what keeps them consistent.
- A browser: tables grouped by purpose, a diagram per group with arrows from child to parent (solid for an
  enforced key, dashed for convention), and for every table its columns, types, data class if the schema records
  one, triggers, and the migrations that touched it. Searchable by table and column.

## 4. Logic and call order

- The roles: each kind of end user and each internal role, how it is identified, what it may do, and where that
  is enforced.
- For each journey, end-user first and then each internal-user journey, a numbered table: the requirement, the
  functions in call order with file:line, what each
  writes, what refuses it, and what holds the order (database, server, switch, screens).
- What runs without a person: every job and timer, its schedule, what it records, and where it runs.
- Every contract between services: who serves, who reads, how often, and what each side does when the other is
  down.
- Order gaps, listed first.
- What is built and never reached.
- A searchable function index by module.

## 5. Architecture

- One diagram of a request's path inside the main service.
- Abstractions that exist: what each is, where it lives, what it guarantees, which services have it.
- Abstractions that should exist: what is missing, why the operating team needs it, the smallest right form.
- Boundaries to keep, and the dependencies that make one service's outage everyone's.

## 6. Metrics

- Facts stored per end user, by step of the journey: table, grain, what it holds, the function that writes it,
  when.
- Facts stored about internal users' work: who did what to which end user's record and when, queue and review
  times. Say whether these can be reported per role without naming a person.
- Numbers the system computes: definition in code, where, when computed, where stored, who sees it.
- What each report audience actually receives today, and what they never receive.
- The questions an audience will ask (who stopped, where, why, what was done, did it work), each marked
  answerable, partly or not, with the source and what is missing.
- A proposed report set, each line with its definition, source and readiness.
- The rules that bind any report: privacy, age, small-number suppression, retention, consent.
- What to build, in order. The first item is almost always a stored daily snapshot.

## 7. Monitoring

- Alarms by service: defined, on in each environment, who is told.
- Latency and error rate today: the signal, the threshold and the period, per service.
- What is not watched, each with why it matters. Check at least: an outside check, a dashboard, edge and
  load-balancer errors, mail delivery, dead-letter queues, CPU and memory, database memory, request logs, a
  request id across services, access-log export, a service target, paging, cost alerts, alarms that never send an
  all-clear.
- Proposed service targets: the measure, the target, the alarm. Marked as proposals.
- Proposed dashboards as wireframes: is the platform up; health of the end-user journey; health of the
  internal-user journeys (queues, reviews, supply); jobs, mail and switches; end-user engagement and support.
- For every alarm and target, which kind of user it protects. An outage of an internal tool is rated by what it
  stops for end users, and how soon.
- A fix loop that stays ahead of reports: a reference on every error page that matches one log line; a report
  path for end users that works in production, and a separate one for internal users; every alarm and report
  becomes a ticket; a nightly pass over new failure lines;
  every fix adds a check; five numbers reviewed weekly (found by us against reported to us, opened against
  closed, age of the oldest, time to acknowledge, time to fix).
- Health checks, startup guards and kill switches that exist.

## 8. Runbooks

- Every operating document per repository: what it covers and whether it is current, tested or stale.
- For each service, how many alarms name a runbook entry, and what keeps that true (a test, or nothing).
- Runbook sections with no alarm behind them, and alarms with no entry.
- Missing runbooks. Check at least: production deploy and rollback, who is told and how fast, the site
  unreachable from outside, a failure that crosses services, a data correction, a data request.
- How to keep them current beside the code: one layout per repository, a build rule that fails when a failure
  event lacks an alarm and an entry, a fixed shape per entry (what the end user or the internal user sees, how to
  confirm, the fix, how to
  verify, when last exercised), a change to the runbook in the same change as the fix, and drills on a calendar.

## 9. Build next

- The work in order, each with why now, what it touches and what it needs from the owner. The order follows the
  placement: where most aspects sit at "in someone's head" or "by hand", the first five foundations in
  `interview.md` come before everything else and the rest is capped at ten.
- The decisions that are the owner's, each with a recommendation.
- What the map did not check.
