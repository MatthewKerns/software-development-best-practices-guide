#!/usr/bin/env python3
"""send-it core: weekly-limit pace, project readiness, corrections ledger. Stdlib only.

State is per project. It is looked for in this order:
  1. $SENDIT_STATE, when set;
  2. the nearest .claude/send-it/ holding a projects.json, from the current folder upward (a project's own repo);
  3. ~/.claude/team/send-it (nothing project-specific belongs there).
Relative project paths in a repo's registry are read from the folder that holds .claude; a path that leaves the
repo ("../other") is read from the repo's main checkout, so it means the same from every git worktree.

  projects.json     registry: {"review_hours_per_day": 11, "projects": [{name, path, account, gates, feature_map,
                    decisions, queue, review}]}
  readings.jsonl    one line per reading of the weekly limit: typed from /usage, or from the status line JSON
  gates.json        last result of each gate, tied to the commit it ran on
  corrections.json  every operator correction, and the check that now enforces it
  later.json        the never-get-to list: work worth doing that nobody has had time for
  lean.json         the last size of the standing setup, to show growth
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import signal
import subprocess
import sys

GATES = ("lint", "types", "test", "verify")
LEVELS = ("architecture", "types", "lint", "test", "prose")
PROSE_SUFFIXES = {".md", ".mdc", ".txt"}
ON_PACE_FLOOR = 95.0
STALE_READING_HOURS = 6.0
BRIEF = ("job", "why", "guardrails", "done when")
REPORT = ("needs you", "goal met", "how", "went wrong")
SHOUTING = re.compile(r"\b(?:CRITICAL|IMPORTANT|MUST|NEVER|ALWAYS)\b|\b[Yy]ou must\b")
REPORT_WORDS = 300
PROOF_TIMEOUT = 300
LIVE_TIMEOUT = 20


class Refused(Exception):
    """An input the tool will not accept. The message says what to give instead."""


MACHINE_STATE = ("readings.jsonl", "gates.json", "lean.json", "logs/")  # never committed with a repo's registry


def in_repo(state: pathlib.Path) -> bool:
    return state.name == "send-it" and state.parent.name == ".claude"


def state_dir() -> pathlib.Path:
    if os.environ.get("SENDIT_STATE"):
        return pathlib.Path(os.environ["SENDIT_STATE"]).expanduser()
    here = pathlib.Path.cwd()
    for folder in (here, *here.parents):
        if (folder / ".claude" / "send-it" / "projects.json").is_file():
            return (folder / ".claude" / "send-it").resolve()
    return pathlib.Path("~/.claude/team/send-it").expanduser()


def ensure_state_dir() -> pathlib.Path:
    state = state_dir()
    state.mkdir(parents=True, exist_ok=True)
    if in_repo(state) and not (state / ".gitignore").exists():
        (state / ".gitignore").write_text("\n".join(MACHINE_STATE) + "\n")
    return state


def main_checkout(folder: pathlib.Path) -> pathlib.Path:
    """The repo's main checkout, also when asked from a linked worktree; the folder itself outside git."""
    common = git(str(folder), "rev-parse", "--path-format=absolute", "--git-common-dir")
    return pathlib.Path(common).parent if common and pathlib.Path(common).name == ".git" else folder


def load_registry() -> dict:
    """The registry, with each project's path made absolute.

    A path inside the repo is read from the checkout that holds the registry, so "." is the worktree you are in.
    A path that leaves the repo ("../other") is read from the main checkout, so it means the same in every worktree.
    """
    data = load("projects.json", {})
    state = state_dir()
    base = state.parent.parent if in_repo(state) else state
    for project in data.get("projects", []):
        path = pathlib.Path(project["path"]).expanduser()
        if not path.is_absolute():
            start = main_checkout(base) if in_repo(state) and path.parts[:1] == ("..",) else base
            path = (start / path).resolve()
        project["path"] = str(path)
    return data


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def parse_time(text: str) -> dt.datetime:
    moment = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise Refused(f"{text}: give the time zone, for example 2026-12-02T19:00Z")
    return moment.astimezone(dt.timezone.utc)


def stamp(moment: dt.datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%MZ")


def hours(delta: dt.timedelta) -> float:
    return delta.total_seconds() / 3600


def load(name: str, default):
    path = state_dir() / name
    return json.loads(path.read_text()) if path.exists() else default


def save(name: str, data) -> None:
    (ensure_state_dir() / name).write_text(json.dumps(data, indent=1) + "\n")


def load_readings() -> list:
    path = state_dir() / "readings.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def add_reading(used: float, resets: str, account: str, at: dt.datetime) -> dict:
    if not 0 <= used <= 100:
        raise Refused(f"--used {used}: give the weekly percent used, 0 to 100, as /usage shows it")
    if parse_time(resets) <= at:
        raise Refused(f"--resets {resets} is not after the reading time {stamp(at)}")
    reading = {"at": stamp(at), "account": account, "used": used, "resets": stamp(parse_time(resets))}
    with (ensure_state_dir() / "readings.jsonl").open("a") as handle:
        handle.write(json.dumps(reading) + "\n")
    return reading


def statusline_reading(text: str) -> tuple[float, str]:
    """Weekly percent used and reset time, from the JSON Claude Code gives a status line command on stdin."""
    try:
        data = json.loads(text)
    except ValueError:
        raise Refused("the status line input is not JSON, so nothing was recorded") from None
    try:
        week = data["rate_limits"]["seven_day"]
        used, epoch = week["used_percentage"], week["resets_at"]
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in (used, epoch)):
            raise TypeError  # the docs give both as numbers; any other shape is not the documented one
        return float(used), stamp(dt.datetime.fromtimestamp(float(epoch), dt.timezone.utc))
    except (ValueError, KeyError, TypeError, OverflowError, OSError):
        raise Refused("no rate_limits.seven_day.used_percentage and resets_at in the status line JSON. It is absent "
                      "before the first reply, after the reset passes, and without a subscription: that is unknown, "
                      "not 0, so nothing was recorded") from None


def same_as_last(used: float, resets: str, account: str, at: dt.datetime) -> bool:
    """A status line fires on every reply: an unchanged figure within 15 minutes is not a new reading."""
    last = next((r for r in reversed(load_readings()) if r["account"] == account), None)
    return bool(last) and (last["used"], last["resets"]) == (used, resets) and hours(at - parse_time(last["at"])) < 0.25


def pace(readings: list, now: dt.datetime, review_hours_per_day: float | None = None) -> dict | None:
    """Arithmetic on the operator's own readings. No estimate of tokens-to-percent is made."""
    if not readings:
        return None
    last = readings[-1]
    taken, resets = parse_time(last["at"]), parse_time(last["resets"])
    left = hours(resets - now)
    out = {"account": last["account"], "used": last["used"], "resets": resets, "reading_age_h": hours(now - taken),
           "hours_left": left, "verdict": "ONE READING"}
    if left <= 0:
        out["verdict"] = "RESET PASSED"
        return out
    out["need_per_h"] = (100 - last["used"]) / hours(resets - taken)
    if review_hours_per_day is not None:
        out["review_h"] = left * review_hours_per_day / 24
        out["unattended_h"] = left - out["review_h"]
    earlier = [r for r in readings[:-1] if r["account"] == last["account"] and r["resets"] == last["resets"]
               and hours(taken - parse_time(r["at"])) >= 0.25]
    if not earlier:
        return out
    first = earlier[-1]
    rate = (last["used"] - first["used"]) / hours(taken - parse_time(first["at"]))
    projected = last["used"] + rate * hours(resets - taken)
    out.update(observed_per_h=rate, projected=projected)
    if projected > 100:
        out["verdict"] = "OVER"
        out["limit_at"] = taken + dt.timedelta(hours=(100 - last["used"]) / rate)
    elif projected >= ON_PACE_FLOOR:
        out["verdict"] = "ON PACE"
    else:
        out["verdict"] = "UNDER"
    return out


def git(path: str, *args: str) -> str | None:
    done = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return done.stdout.strip() if done.returncode == 0 else None


def head_of(path: str) -> tuple[str | None, bool]:
    head = git(path, "rev-parse", "HEAD")
    return head, bool(head and git(path, "status", "--porcelain"))


def gate_states(project: dict, results: dict, head: str | None, dirty: bool) -> dict:
    states = {}
    for gate in GATES:
        if not (project.get("gates") or {}).get(gate):
            states[gate] = "undeclared"
            continue
        result = results.get(project["name"], {}).get(gate)
        if not result:
            states[gate] = "unrun"
        elif result["sha"] != head or result.get("dirty") or dirty:
            states[gate] = "stale"
        else:
            states[gate] = "green" if result["rc"] == 0 else "red"
    return states


def mode(states: dict, open_corrections: int) -> str:
    """unattended: every gate green on the clean current commit and no correction left open."""
    if "undeclared" in states.values():
        return "foundations-first"
    if open_corrections == 0 and all(state == "green" for state in states.values()):
        return "unattended"
    return "attended"


def find_project(registry: dict, name: str) -> dict:
    for project in registry.get("projects", []):
        if project["name"] == name:
            return project
    known = ", ".join(p["name"] for p in registry.get("projects", [])) or "none"
    raise Refused(f"{name}: not in {state_dir() / 'projects.json'} (registered: {known})")


def run_gates(project: dict, gates: list, timeout: int) -> list:
    path = str(pathlib.Path(project["path"]).expanduser())
    head, dirty = head_of(path)
    if head is None:
        raise Refused(f"{path}: not a git checkout")
    results, lines = load("gates.json", {}), []
    logs = ensure_state_dir() / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    for gate in gates:
        command = (project.get("gates") or {}).get(gate)
        if not command:
            raise Refused(f"{project['name']}: gate '{gate}' is undeclared; add its command to projects.json")
        try:
            done = subprocess.run(command, shell=True, cwd=path, capture_output=True, text=True, timeout=timeout,
                                  stdin=subprocess.DEVNULL)
            code, output = done.returncode, done.stdout + done.stderr
        except subprocess.TimeoutExpired:
            code, output = 124, f"timed out after {timeout}s\n"
        (logs / f"{project['name']}-{gate}.log").write_text(output)
        results.setdefault(project["name"], {})[gate] = {"sha": head, "rc": code, "dirty": dirty, "at": stamp(utcnow())}
        note = " on uncommitted changes, so it does not count" if dirty else ""
        lines.append(f"{gate}: exit {code} at {head[:8]}{note}")
        if code:
            lines.extend("    " + row for row in output.splitlines()[-12:])
    save("gates.json", results)
    return lines


def add_correction(project: str, what: str, klass: str | None, now: dt.datetime) -> tuple[dict, bool]:
    ledger = load("corrections.json", [])
    repeat = bool(klass) and any(c["project"] == project and c.get("class") == klass for c in ledger)
    entry = {"id": max((c["id"] for c in ledger), default=0) + 1, "project": project, "what": what, "class": klass,
             "at": stamp(now), "level": None, "check": None, "proof": None, "closed_at": None}
    save("corrections.json", ledger + [entry])
    return entry, repeat


def shell(command: str, root: pathlib.Path, timeout: float, argv: tuple = ("sh", "-c")) -> tuple[int, str, str] | None:
    """Exit code, stdout and stderr of a command run in root. None when it could not start or ran over time."""
    try:
        proc = subprocess.Popen([*argv, command], cwd=str(root), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, start_new_session=True)
    except OSError:
        return None
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # the whole group: a killed shell must not leave its children running
        except ProcessLookupError:
            pass
        proc.communicate()
        return None
    return proc.returncode, out.decode(errors="replace"), err.decode(errors="replace")


def run_proof(command: str, root: pathlib.Path) -> tuple[int, str]:
    """Run the proof in the project. It must exit non-zero: the check failing on the past mistake."""
    done = shell(command, root, PROOF_TIMEOUT)
    if done is None:
        raise Refused(f"--proof-cmd could not be started in {root}, or ran over {PROOF_TIMEOUT}s: that proves nothing")
    code, out, err = done
    if code == 0:
        raise Refused("--proof-cmd exited 0: the check did not fail on the past mistake, so nothing is proven. "
                      "Give a command that runs the check against the mistake and fails")
    if code in (126, 127) or code < 0:
        raise Refused(f"--proof-cmd exited {code}: the command was not found, could not be run, or was killed. "
                      "A check that never ran proves nothing")
    return code, "\n".join((out + err).strip().splitlines()[-5:])


def close_correction(ident: int, level: str, check: str | None, proof: str | None, proof_cmd: str | None,
                     registry: dict, now: dt.datetime) -> dict:
    def open_entry() -> tuple[list, dict]:
        ledger = load("corrections.json", [])
        entry = next((c for c in ledger if c["id"] == ident), None)
        if entry is None:
            raise Refused(f"correction {ident}: no such entry")
        if entry["closed_at"]:
            raise Refused(f"correction {ident} is already closed at the {entry['level']} level. If that fix did not "
                          "hold, add a new correction in the same class")
        return ledger, entry

    _, entry = open_entry()
    code = tail = None
    if level == "prose":
        if proof_cmd:
            raise Refused("--proof-cmd belongs to a check; at the prose level give --proof text instead")
        if not proof:
            raise Refused("--proof: say why no check can hold this rule")
    else:
        if not check:
            raise Refused(f"--check: name the file that enforces this at the {level} level")
        if proof or not proof_cmd:
            raise Refused(f"--proof-cmd: at the {level} level the proof is run, not typed. Give only the command "
                          "that runs the check against the past mistake; it must fail")
        root = pathlib.Path(find_project(registry, entry["project"])["path"]).expanduser().resolve()
        target = (root / check).resolve()
        if root not in target.parents:
            raise Refused(f"{check} is outside the project: the check has to live in {root}")
        if not target.is_file():
            raise Refused(f"{target}: no such file; a correction closes only on a check that exists")
        if target.suffix in PROSE_SUFFIXES:
            raise Refused(f"{check} is prose; close with --level prose, or put the rule in code")
        code, tail = run_proof(proof_cmd, root)
    ledger, entry = open_entry()  # a proof can run for minutes: read again, so nothing added meanwhile is lost
    entry.update(level=level, check=check, proof=proof, proof_cmd=proof_cmd, proof_exit=code, closed_at=stamp(now))
    save("corrections.json", ledger)
    return {**entry, "proof_output": tail}


def live_count(command: str | None, root: pathlib.Path) -> int | None | str:
    """One whole number from a declared command, run in the project. Anything else is unknown (None), never 0."""
    if not command:
        return "none declared"
    done = shell(command, root, LIVE_TIMEOUT, ("bash", "-o", "pipefail", "-c"))  # a failed stage must not read as 0
    text = done[1].strip() if done else ""
    return int(text) if done and done[0] == 0 and text.isdigit() else None


def transcript_turns(root: pathlib.Path, since: dt.datetime) -> list:
    """One (cwd, bash commands) pair per assistant message, from Claude Code transcripts under root."""
    turns: dict = {}
    for path in sorted(root.rglob("*.jsonl")):
        if path.stat().st_mtime < since.timestamp():
            continue
        with path.open(errors="replace") as handle:
            for line in handle:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict) or row.get("type") != "assistant" or not row.get("timestamp"):
                    continue
                try:
                    if parse_time(row["timestamp"]) < since:
                        continue
                except (ValueError, AttributeError, Refused):
                    continue
                message = row.get("message") or {}
                turn = turns.setdefault((str(path), message.get("id") or row.get("uuid")), [row.get("cwd") or "", []])
                content = message.get("content")
                for block in content if isinstance(content, list) else []:
                    if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Bash":
                        turn[1].append(" ".join(str((block.get("input") or {}).get("command", "")).split()))
    return list(turns.values())


def render_verify_share(registry: dict, root: pathlib.Path, since: dt.datetime) -> str:
    turns = transcript_turns(root, since)
    out = [f"VERIFY-SHARE  since {stamp(since)} · {root}",
           "  a proxy by turn count, not tokens: the share of assistant turns that ran a declared gate"]
    for project in registry.get("projects", []):
        home = os.path.realpath(pathlib.Path(project["path"]).expanduser())
        gates = [" ".join(command.split()) for command in (project.get("gates") or {}).values() if command]
        ran_as = re.compile("|".join(rf"(?<![\w-]){re.escape(text)}(?![\w:./-])"
                                     for text in gates + [f"sendit.py gate {project['name']}"]))
        mine = [commands for cwd, commands in turns if (os.path.realpath(cwd) + os.sep).startswith(home + os.sep)]
        if not gates:
            out.append(f"  {project['name']}  no gates declared")
        elif not mine:
            out.append(f"  {project['name']}  no assistant turns found in its folder")
        else:
            ran = sum(1 for commands in mine if any(ran_as.search(command) for command in commands))
            out.append(f"  {project['name']}  {ran} of {len(mine)} assistant turns ran a declared gate "
                       f"({100 * ran / len(mine):.0f}%)")
    return "\n".join(out)


def sections(text: str, labels: tuple) -> list:
    """Labelled parts in the order written: 'Job: ...', '## Done when', '**Why:** ...'."""
    found = []
    for line in text.splitlines():
        bare = line.strip().lstrip("#*- ").strip()
        low = bare.lower()
        label = next((name for name in labels if low.startswith(name + ":") or low.rstrip("*: ") == name), None)
        if label:
            found.append([label, bare[len(label):].lstrip(":* ").strip()])
        elif found and line.strip():
            found[-1][1] = (found[-1][1] + "\n" + line.strip()).strip()
    return found


def check_brief(text: str) -> list:
    """A brief says the whole job, why, the few limits that matter, and what done looks like."""
    parts = dict(reversed(sections(text, BRIEF)))
    findings = [f"missing section: {name}" for name in BRIEF if name not in parts]
    hints = {"job": "say the whole task, not a list of steps", "why": "give the reason, so small choices go your way",
             "guardrails": "write the limits that matter, or 'none'", "done when": "give at least one check it can run"}
    findings += [f"empty section: {name} ({hints[name]})" for name in BRIEF if name in parts and not parts[name]]
    findings += [f"soften '{word}': plain words with a reason work better than emphasis"
                 for word in sorted(set(SHOUTING.findall(text)))]
    return findings


def check_report(text: str, max_words: int = REPORT_WORDS) -> list:
    """A report leads with what needs the reader, then whether the goal was met, how, and what went wrong."""
    found = sections(text, REPORT)
    order = [label for label, _ in found]
    findings = [f"missing section: {name}" for name in REPORT if name not in order]
    if not findings and order != list(REPORT):
        findings.append(f"sections out of order: write them as {', '.join(REPORT)}")
    goal = dict(found).get("goal met", "").lower()
    if "goal met" in order and not goal.startswith(("yes", "no", "partly")):
        findings.append("goal met: start with yes, no or partly")
    findings += [f"empty section: {name} (write 'nothing' if so)" for name, body in found if not body]
    words = len(text.split())
    if words > max_words:
        findings.append(f"{words} words: the limit is {max_words}; move detail to a file or a page and link it")
    return findings


def later_add(what: str, project: str | None, now: dt.datetime) -> dict:
    items = load("later.json", [])
    entry = {"id": max((i["id"] for i in items), default=0) + 1, "what": what, "project": project,
             "at": stamp(now), "done_at": None}
    save("later.json", items + [entry])
    return entry


def later_done(ident: int, now: dt.datetime) -> dict:
    items = load("later.json", [])
    entry = next((i for i in items if i["id"] == ident), None)
    if entry is None:
        raise Refused(f"never-get-to item {ident}: no such entry")
    entry["done_at"] = stamp(now)
    save("later.json", items)
    return entry


def count_lines(path: pathlib.Path) -> int:
    return len(path.read_text(errors="replace").splitlines()) if path.is_file() else 0


def lean_snapshot(registry: dict) -> dict:
    """Sizes of what every session loads or can trip over. Counts only; nothing is judged or changed."""
    sizes = {}
    for project in registry.get("projects", []):
        root = pathlib.Path(project["path"]).expanduser()
        sizes[f"{project['name']}: instruction lines"] = sum(count_lines(root / name) for name in ("AGENTS.md", "CLAUDE.md"))
    for raw in registry.get("config_dirs", ["~/.claude"]):
        root = pathlib.Path(raw).expanduser()
        skills = list((root / "skills").iterdir()) if (root / "skills").is_dir() else []
        sizes[f"{raw}: skills"] = len(skills)
        sizes[f"{raw}: broken skill links"] = sum(1 for skill in skills if skill.is_symlink() and not skill.exists())
        sizes[f"{raw}: instruction lines"] = count_lines(root / "CLAUDE.md")
        memory = list(root.glob("projects/*/memory/*.md"))
        sizes[f"{raw}: memory files"] = len(memory)
        sizes[f"{raw}: memory index lines"] = sum(count_lines(path) for path in memory if path.name == "MEMORY.md")
    return sizes


def render_lean(registry: dict, now: dt.datetime) -> str:
    previous, sizes = load("lean.json", {}), lean_snapshot(registry)
    since = f" (change since {previous['at']})" if previous else " (first run: nothing to compare)"
    out = [f"LEAN  {stamp(now)}{since}"]
    for key, value in sizes.items():
        delta = value - previous["sizes"][key] if previous and key in previous["sizes"] else None
        out.append(f"  {value:>6}  {key}" + (f"  ({delta:+d})" if delta else ""))
    save("lean.json", {"at": stamp(now), "sizes": sizes})
    return "\n".join(out)


def decisions_age(root: pathlib.Path, declared: str | None, now: dt.datetime) -> str:
    if not declared:
        return "none declared"
    target = pathlib.Path(declared).expanduser()
    target = target if target.is_absolute() else root / target
    if not target.exists():
        return "missing"
    files = [p for p in target.iterdir() if p.is_file()] if target.is_dir() else [target]
    newest = max((p.stat().st_mtime for p in files), default=target.stat().st_mtime)
    return f"{(now.timestamp() - newest) / 86400:.0f} d old"


def project_rows(registry: dict, results: dict, ledger: list, now: dt.datetime | None = None,
                 live: bool = False) -> list:
    rows = []
    for project in registry.get("projects", []):
        path = pathlib.Path(project["path"]).expanduser()
        head, dirty = head_of(str(path))
        mine = [c for c in ledger if c["project"] == project["name"]]
        open_count = sum(1 for c in mine if not c["closed_at"])
        states = gate_states(project, results, head, dirty)
        feature_map = project.get("feature_map")
        rows.append({
            "name": project["name"], "account": project.get("account", ""), "states": states,
            "mode": "missing" if head is None else mode(states, open_count),
            "head": (head or "")[:8] + ("+uncommitted" if dirty else ""),
            "open": open_count, "prose": sum(1 for c in mine if c["level"] == "prose"),
            "feature_map": "none declared" if not feature_map else "present" if (path / feature_map).exists() else "missing",
            "decisions": decisions_age(path, project.get("decisions"), now or utcnow()),
        })
        if live:
            rows[-1].update(queue=live_count(project.get("queue"), path), review=live_count(project.get("review"), path))
    return rows


def render_status(now: dt.datetime, live: bool = False) -> str:
    registry = load_registry() or None
    out = [f"SEND-IT  {stamp(now)}", f"state: {state_dir()}", ""]
    review = (registry or {}).get("review_hours_per_day")
    budget = pace(load_readings(), now, review)
    flags = []
    if budget is None:
        out.append("BUDGET  no reading. Take one: sendit.py reading --used <weekly %> --resets <ISO time>")
        flags.append("no usage reading: pace is unknown")
    else:
        out.append(f"BUDGET  {budget['account'] or 'account not named'} · {budget['used']:g}% used "
                   f"(reading {budget['reading_age_h']:.1f} h old) · resets {stamp(budget['resets'])}, "
                   f"{budget['hours_left']:.1f} h left")
        if budget["verdict"] == "RESET PASSED":
            out.append("  the reset has passed: take a new reading")
        else:
            line = f"  need {budget['need_per_h']:.2f} %/h"
            if "projected" in budget:
                line += f" · observed {budget['observed_per_h']:.2f} %/h, {budget['projected']:.0f}% at reset"
            out.append(f"{line} · {budget['verdict']}")
            if budget["verdict"] == "OVER":
                out.append(f"  limit reached about {stamp(budget['limit_at'])}, "
                           f"{hours(budget['resets'] - budget['limit_at']):.1f} h before the reset")
            if budget["verdict"] == "UNDER":
                out.append(f"  {100 - budget['projected']:.0f}% would go unused at this rate")
            if "review_h" in budget:
                out.append(f"  your review: about {budget['review_h']:.1f} h of those ({review:g} h a day) · "
                           f"{budget['unattended_h']:.1f} h run with nobody watching")
        if budget["reading_age_h"] > STALE_READING_HOURS:
            flags.append(f"the reading is {budget['reading_age_h']:.0f} h old: take a new one")
    out.append("")
    if registry is None:
        out.append("PROJECTS  none registered for this folder. A project keeps its own registry: copy "
                   "projects.example.json to <its repo>/.claude/send-it/projects.json, then run from inside that repo")
        return "\n".join(out)
    rows = project_rows(registry, load("gates.json", {}), load("corrections.json", []), now, live)
    out.append("PROJECTS")
    for row in rows:
        gates = " · ".join(f"{gate} {row['states'][gate]}" for gate in GATES)
        out.append(f"  {row['name']}  [{row['mode']}]  {row['head']}")
        out.append(f"      {gates}")
        out.append(f"      feature map {row['feature_map']} · decisions {row['decisions']} · "
                   f"corrections open {row['open']} · rules held only by prose {row['prose']}")
        if live:
            shown = {key: "unknown" if row[key] is None else row[key] for key in ("queue", "review")}
            out.append(f"      queue {shown['queue']} · waiting on the operator {shown['review']}")
            if row["mode"] == "unattended" and row["queue"] == 0:
                flags.append(f"{row['name']} is unattended-ready and its queue is empty: nothing for it to run")
    ready = [row["name"] for row in rows if row["mode"] == "unattended"]
    if budget and budget.get("unattended_h", 0) > 0 and not ready:
        flags.append(f"no project is unattended-ready, and {budget['unattended_h']:.1f} h will run with nobody watching")
    waiting = sum(1 for item in load("later.json", []) if not item["done_at"])
    out += ["", f"NEVER-GET-TO  {waiting} open"]
    if budget and budget["verdict"] == "UNDER":
        flags.append(f"under pace with {waiting} never-get-to items open" if waiting
                     else "under pace and the never-get-to list is empty: add to it before starting more of the same")
    out += ["", "FLAGS"] + [f"  - {flag}" for flag in flags or ["none"]]
    return "\n".join(out)


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sendit.py", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status", help="pace, each project's mode, open corrections (read-only without --live)")
    status.add_argument("--live", action="store_true",
                        help="also run each project's declared queue and review commands")
    reading = sub.add_parser("reading", help="record the weekly limit: typed from /usage, or from the status line JSON")
    reading.add_argument("--used", type=float, default=None)
    reading.add_argument("--resets", default=None)
    reading.add_argument("--from-statusline", action="store_true",
                         help="read the JSON Claude Code gives a status line command, on stdin")
    reading.add_argument("--account", default="")
    reading.add_argument("--at", default=None, help="when the reading was taken (default: now)")
    gate = sub.add_parser("gate", help="run declared gates and record the result against the current commit")
    gate.add_argument("project")
    gate.add_argument("gates", nargs="+", choices=GATES)
    gate.add_argument("--timeout", type=int, default=900)
    correct = sub.add_parser("correct", help="the corrections ledger").add_subparsers(dest="action", required=True)
    adding = correct.add_parser("add")
    adding.add_argument("project")
    adding.add_argument("what")
    adding.add_argument("--class", dest="klass", default=None, help="a slug naming the mistake class")
    closing = correct.add_parser("close")
    closing.add_argument("id", type=int)
    closing.add_argument("--level", choices=LEVELS, required=True)
    closing.add_argument("--check", default=None, help="file in the project that enforces it")
    closing.add_argument("--proof-cmd", default=None,
                         help="below the prose level: a command, run in the project, that must fail on the past mistake")
    closing.add_argument("--proof", default=None, help="prose level only: why no check can hold this rule")
    correct.add_parser("list")
    check = sub.add_parser("check", help="lint a brief before work starts, or a report before the operator reads it")
    check.add_argument("kind", choices=("brief", "report"))
    check.add_argument("file", help="path, or - for stdin")
    check.add_argument("--max-words", type=int, default=REPORT_WORDS)
    later = sub.add_parser("later", help="the never-get-to list").add_subparsers(dest="action", required=True)
    later_adding = later.add_parser("add")
    later_adding.add_argument("what")
    later_adding.add_argument("--project", default=None)
    later.add_parser("done").add_argument("id", type=int)
    later.add_parser("list")
    sub.add_parser("lean", help="size of the standing setup, and its growth since the last run")
    share = sub.add_parser("verify-share", help="share of assistant turns that ran a declared gate (a proxy)")
    share.add_argument("--root", required=True, help="folder of Claude Code transcripts (.jsonl), searched in depth")
    share.add_argument("--since", required=True, help="ISO time with zone")
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            print(render_status(utcnow(), args.live))
        elif args.command == "reading":
            at = parse_time(args.at) if args.at else utcnow()
            if args.from_statusline:
                if args.used is not None or args.resets:
                    raise Refused("--from-statusline replaces --used and --resets: give one or the other")
                if sys.stdin.isatty():
                    raise Refused("--from-statusline reads the status line JSON on stdin: pipe it in")
                used, resets = statusline_reading(sys.stdin.read())
                if same_as_last(used, resets, args.account, at):
                    print(f"unchanged: {used:g}% used, resets {resets}")
                else:
                    add_reading(used, resets, args.account, at)
                    print(f"reading recorded: {used:g}% used, resets {resets}")
            elif args.used is None or not args.resets:
                raise Refused("give --used and --resets, or --from-statusline with the status line JSON on stdin")
            else:
                add_reading(args.used, args.resets, args.account, at)
                print(render_status(utcnow()))
        elif args.command == "verify-share":
            root = pathlib.Path(args.root).expanduser()
            if not root.is_dir():
                raise Refused(f"--root {root}: no such folder")
            print(render_verify_share(load_registry(), root, parse_time(args.since)))
        elif args.command == "gate":
            registry = load_registry()
            print("\n".join(run_gates(find_project(registry, args.project), args.gates, args.timeout)))
        elif args.command == "check":
            text = sys.stdin.read() if args.file == "-" else pathlib.Path(args.file).expanduser().read_text()
            findings = check_brief(text) if args.kind == "brief" else check_report(text, args.max_words)
            print("\n".join(findings) if findings else f"{args.kind}: ok")
            return 1 if findings else 0
        elif args.command == "lean":
            print(render_lean(load_registry(), utcnow()))
        elif args.command == "later":
            if args.action == "add":
                print(f"never-get-to item {later_add(args.what, args.project, utcnow())['id']} added")
            elif args.action == "done":
                print(f"never-get-to item {later_done(args.id, utcnow())['id']} done")
            else:
                for item in load("later.json", []):
                    print(f"{item['id']:>3}  [{'done' if item['done_at'] else 'open'}]  {item['project'] or '-'}  {item['what']}")
        elif args.action == "add":
            find_project(load_registry(), args.project)
            entry, repeat = add_correction(args.project, args.what, args.klass, utcnow())
            print(f"correction {entry['id']} opened for {args.project}")
            if repeat:
                print(f"REPEAT of class '{args.klass}': the earlier fix did not hold. Fix it one level higher.")
        elif args.action == "close":
            entry = close_correction(args.id, args.level, args.check, args.proof, args.proof_cmd,
                                     load_registry(), utcnow())
            proven = f": proof exited {entry['proof_exit']}" if entry["proof_exit"] is not None else ""
            print(f"correction {entry['id']} closed at the {entry['level']} level{proven}")
            if entry["proof_output"]:
                print("last lines of the proof's output:\n  " + entry["proof_output"].replace("\n", "\n  "))
        else:
            for entry in load("corrections.json", []):
                state = f"{entry['level']}: {entry['check'] or 'no check'}" if entry["closed_at"] else "OPEN"
                print(f"{entry['id']:>3}  {entry['project']}  [{state}]  {entry['what']}")
    except Refused as refusal:
        print(f"refused: {refusal}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
