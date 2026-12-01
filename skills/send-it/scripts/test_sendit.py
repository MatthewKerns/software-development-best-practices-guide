"""Tests for sendit.py. Run: python3 -m unittest discover -s skills/send-it/scripts -p 'test_*.py'"""
import datetime as dt
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import sendit  # noqa: E402

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
RESET = "2026-12-02T16:00Z"


def reading(hour, used, account="a", resets=RESET):
    return {"at": sendit.stamp(T0 + dt.timedelta(hours=hour)), "account": account, "used": used, "resets": resets}


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = pathlib.Path(self.tmp.name)
        self.repo = root / "repo"
        self.repo.mkdir()
        os.environ["SENDIT_STATE"] = str(root / "state")
        self.addCleanup(os.environ.pop, "SENDIT_STATE")
        self.git("init", "-q")
        (self.repo / "rule.js").write_text("// a lint rule\n")
        (self.repo / "AGENTS.md").write_text("rules\n")
        self.commit("first")

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       check=True, capture_output=True)

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def register(self, gates):
        registry = {"review_hours_per_day": 12, "projects": [{"name": "p", "path": str(self.repo), "gates": gates}]}
        sendit.save("projects.json", registry)
        return registry


class StateTest(Sandbox):
    """Each project keeps its registry in its own repo; nothing project-specific sits in the shared default."""

    def setUp(self):
        super().setUp()
        del os.environ["SENDIT_STATE"]
        self.addCleanup(os.environ.__setitem__, "SENDIT_STATE", "")  # the base cleanup pops it
        self.addCleanup(os.chdir, os.getcwd())
        self.home = self.repo / ".claude" / "send-it"
        self.home.mkdir(parents=True)
        (self.repo.parent / "sibling").mkdir()
        (self.home / "projects.json").write_text(json.dumps({"projects": [
            {"name": "here", "path": ".", "gates": {}}, {"name": "next-door", "path": "../sibling", "gates": {}},
            {"name": "elsewhere", "path": "/somewhere/absolute", "gates": {}}]}))

    def test_a_repo_registry_is_found_from_any_folder_inside_the_repo(self):
        deep = self.repo / "src" / "deep"
        deep.mkdir(parents=True)
        os.chdir(deep)
        self.assertEqual(sendit.state_dir(), self.home.resolve())
        paths = {p["name"]: p["path"] for p in sendit.load_registry()["projects"]}
        self.assertEqual(paths, {"here": str(self.repo.resolve()), "next-door": str((self.repo.parent / "sibling").resolve()),
                                 "elsewhere": "/somewhere/absolute"})
        self.assertIn(f"state: {self.home.resolve()}", sendit.render_status(T0))

    def test_from_a_worktree_a_path_that_leaves_the_repo_still_means_the_same(self):
        self.commit("registry")
        worktree = self.repo / ".worktrees" / "feature"
        self.git("worktree", "add", "-q", str(worktree), "-b", "feature")
        os.chdir(worktree)
        self.assertEqual(sendit.state_dir(), (worktree / ".claude" / "send-it").resolve())
        paths = {p["name"]: p["path"] for p in sendit.load_registry()["projects"]}
        self.assertEqual(paths["here"], str(worktree.resolve()))  # "." is the checkout you are working in
        self.assertEqual(paths["next-door"], str((self.repo.parent / "sibling").resolve()))  # not .worktrees/sibling

    def test_another_project_sees_nothing_of_this_one(self):
        other = pathlib.Path(self.tmp.name) / "other-project"
        other.mkdir()
        os.chdir(other)
        self.assertEqual(sendit.state_dir(), pathlib.Path("~/.claude/team/send-it").expanduser())
        with mock.patch.object(sendit, "state_dir", lambda: other / "empty-shared-state"):
            text = sendit.render_status(T0)
        self.assertIn("none registered for this folder", text)
        self.assertNotIn("next-door", text)

    def test_the_environment_variable_wins_and_a_link_is_followed(self):
        os.chdir(self.repo)
        os.environ["SENDIT_STATE"] = str(self.repo.parent / "forced")
        self.assertEqual(sendit.state_dir(), self.repo.parent / "forced")
        del os.environ["SENDIT_STATE"]
        workspace = pathlib.Path(self.tmp.name) / "workspace"
        (workspace / ".claude").mkdir(parents=True)
        (workspace / ".claude" / "send-it").symlink_to(self.home)  # a folder above the repo may point at it
        os.chdir(workspace)
        self.assertEqual(sendit.state_dir(), self.home.resolve())
        self.assertEqual(sendit.load_registry()["projects"][0]["path"], str(self.repo.resolve()))

    def test_machine_state_in_a_repo_is_kept_out_of_git(self):
        os.chdir(self.repo)
        sendit.add_reading(10, RESET, "a", T0)
        sendit.later_add("write the release script", "here", T0)
        self.assertEqual((self.home / ".gitignore").read_text().split(), ["readings.jsonl", "gates.json", "lean.json", "logs/"])
        self.commit("registry")
        tracked = subprocess.run(["git", "-C", str(self.repo), "ls-files", ".claude"], capture_output=True, text=True).stdout.split()
        self.assertEqual(sorted(tracked), [".claude/send-it/.gitignore", ".claude/send-it/later.json", ".claude/send-it/projects.json"])


class PaceTest(unittest.TestCase):
    def test_no_reading_gives_nothing(self):
        self.assertIsNone(sendit.pace([], T0))

    def test_one_reading_gives_the_needed_rate_only(self):
        result = sendit.pace([reading(0, 60)], T0, review_hours_per_day=12)
        self.assertEqual(result["verdict"], "ONE READING")
        self.assertAlmostEqual(result["need_per_h"], 1.0)
        self.assertNotIn("projected", result)
        self.assertAlmostEqual(result["unattended_h"], 20.0)

    def test_slow_burn_is_under(self):
        result = sendit.pace([reading(0, 60), reading(10, 62)], T0 + dt.timedelta(hours=10))
        self.assertEqual(result["verdict"], "UNDER")
        self.assertAlmostEqual(result["projected"], 68.0)

    def test_fast_burn_is_over_and_names_the_hour(self):
        result = sendit.pace([reading(0, 60), reading(10, 80)], T0 + dt.timedelta(hours=10))
        self.assertEqual(result["verdict"], "OVER")
        self.assertEqual(result["limit_at"], T0 + dt.timedelta(hours=20))

    def test_matching_burn_is_on_pace(self):
        result = sendit.pace([reading(0, 60), reading(10, 70)], T0 + dt.timedelta(hours=10))
        self.assertEqual(result["verdict"], "ON PACE")

    def test_a_reading_from_another_account_or_week_is_not_compared(self):
        mixed = [reading(0, 10, account="b"), reading(1, 5, resets="2026-11-25T16:00Z"), reading(10, 70)]
        self.assertEqual(sendit.pace(mixed, T0 + dt.timedelta(hours=10))["verdict"], "ONE READING")

    def test_after_the_reset_it_says_so(self):
        self.assertEqual(sendit.pace([reading(0, 60)], T0 + dt.timedelta(hours=41))["verdict"], "RESET PASSED")


class ReadingTest(Sandbox):
    def test_refuses_bad_input(self):
        for used, resets in ((120, RESET), (50, "2026-11-30T00:00Z"), (50, "2026-12-02T16:00")):
            with self.assertRaises(sendit.Refused):
                sendit.add_reading(used, resets, "a", T0)
        self.assertEqual(sendit.load_readings(), [])

    def test_stores_what_was_read(self):
        sendit.add_reading(41.5, RESET, "a", T0)
        self.assertEqual(sendit.load_readings()[0]["used"], 41.5)


class ModeTest(unittest.TestCase):
    GREEN = dict.fromkeys(sendit.GATES, "green")

    def test_any_undeclared_gate_means_foundations_first(self):
        self.assertEqual(sendit.mode({**self.GREEN, "verify": "undeclared"}, 0), "foundations-first")

    def test_all_green_and_nothing_open_is_unattended(self):
        self.assertEqual(sendit.mode(self.GREEN, 0), "unattended")

    def test_a_red_or_stale_gate_or_an_open_correction_is_attended(self):
        self.assertEqual(sendit.mode({**self.GREEN, "test": "red"}, 0), "attended")
        self.assertEqual(sendit.mode({**self.GREEN, "lint": "stale"}, 0), "attended")
        self.assertEqual(sendit.mode(self.GREEN, 1), "attended")


class GateTest(Sandbox):
    ALL = {"lint": "true", "types": "true", "test": "true", "verify": "test -f rule.js"}

    def row(self):
        registry = sendit.load("projects.json", {})
        return sendit.project_rows(registry, sendit.load("gates.json", {}), sendit.load("corrections.json", []))[0]

    def test_green_gates_on_a_clean_commit_earn_unattended_until_the_code_moves(self):
        registry = self.register(self.ALL)
        self.assertEqual(self.row()["mode"], "attended")
        sendit.run_gates(registry["projects"][0], list(sendit.GATES), 30)
        self.assertEqual(self.row()["mode"], "unattended")
        (self.repo / "new.js").write_text("x\n")
        self.assertEqual(self.row()["states"]["lint"], "stale")
        self.commit("second")
        self.assertEqual(self.row()["mode"], "attended")

    def test_a_failing_gate_is_red_and_its_output_is_kept(self):
        registry = self.register({**self.ALL, "test": "echo boom; exit 3"})
        lines = sendit.run_gates(registry["projects"][0], ["test"], 30)
        self.assertIn("exit 3", lines[0])
        self.assertIn("boom", "\n".join(lines))
        self.assertEqual(self.row()["states"]["test"], "red")

    def test_a_run_on_uncommitted_changes_does_not_count(self):
        registry = self.register(self.ALL)
        (self.repo / "wip.js").write_text("x\n")
        sendit.run_gates(registry["projects"][0], ["lint"], 30)
        self.commit("wip")
        self.assertEqual(self.row()["states"]["lint"], "stale")

    def test_an_undeclared_gate_cannot_be_run(self):
        registry = self.register({"lint": "true"})
        with self.assertRaises(sendit.Refused):
            sendit.run_gates(registry["projects"][0], ["test"], 30)
        self.assertEqual(self.row()["mode"], "foundations-first")


class CorrectionTest(Sandbox):
    def test_closes_only_on_a_check_that_exists_and_is_not_prose(self):
        registry = self.register({})
        entry, repeat = sendit.add_correction("p", "used a timer as a quick fix", "timer-fix", T0)
        self.assertFalse(repeat)
        for check in ("missing.js", "AGENTS.md", None):
            with self.assertRaises(sendit.Refused):
                sendit.close_correction(entry["id"], "lint", check, None, "exit 1", registry, T0)
        closed = sendit.close_correction(entry["id"], "lint", "rule.js", None, "exit 1", registry, T0)
        self.assertEqual(closed["level"], "lint")
        self.assertEqual(json.loads((sendit.state_dir() / "corrections.json").read_text())[0]["check"], "rule.js")

    def test_below_prose_the_proof_is_run_and_must_fail(self):
        registry = self.register({})
        entry, _ = sendit.add_correction("p", "used a timer as a quick fix", "timer-fix", T0)
        with self.assertRaisesRegex(sendit.Refused, "run, not typed"):
            sendit.close_correction(entry["id"], "lint", "rule.js", "it failed, trust me", None, registry, T0)
        self.assertIsNone(sendit.load("corrections.json", [])[0]["closed_at"])
        closed = sendit.close_correction(entry["id"], "lint", "rule.js", None, "test -f rule.js && exit 3", registry, T0)
        self.assertEqual((closed["proof_cmd"], closed["proof_exit"]), ("test -f rule.js && exit 3", 3))
        self.assertEqual(sendit.load("corrections.json", [])[0]["proof_exit"], 3)

    def test_a_proof_that_passes_proves_nothing(self):
        registry = self.register({})
        entry, _ = sendit.add_correction("p", "used a timer as a quick fix", "timer-fix", T0)
        with self.assertRaisesRegex(sendit.Refused, "exited 0"):
            sendit.close_correction(entry["id"], "lint", "rule.js", None, "true", registry, T0)
        self.assertIsNone(sendit.load("corrections.json", [])[0]["closed_at"])
        with mock.patch.object(sendit, "PROOF_TIMEOUT", 0.2), self.assertRaisesRegex(sendit.Refused, "ran over"):
            sendit.close_correction(entry["id"], "lint", "rule.js", None, "sleep 3", registry, T0)
        self.assertIsNone(sendit.load("corrections.json", [])[0]["closed_at"])

    def test_a_proof_that_never_ran_proves_nothing(self):
        registry = self.register({})
        entry, _ = sendit.add_correction("p", "used a timer as a quick fix", "timer-fix", T0)
        for never_ran, code in (("no-such-command-xyz rule.js", 127), ("./rule.js", 126), ("kill -9 $$", -9)):
            with self.assertRaisesRegex(sendit.Refused, f"exited {code}:", msg=never_ran):
                sendit.close_correction(entry["id"], "lint", "rule.js", None, never_ran, registry, T0)
        with self.assertRaisesRegex(sendit.Refused, "Give only the command"):  # typed text beside a command
            sendit.close_correction(entry["id"], "lint", "rule.js", "typed", "exit 1", registry, T0)
        self.assertIsNone(sendit.load("corrections.json", [])[0]["closed_at"])
        closed = sendit.close_correction(entry["id"], "lint", "rule.js", None, "printf 'caf\\351 timer found\\n'; exit 1",
                                         registry, T0)
        self.assertIn("timer found", closed["proof_output"])  # output that is not UTF-8 is kept readable, not a crash

    def test_the_check_lives_in_the_project_and_a_closed_correction_stays_closed(self):
        registry = self.register({})
        entry, _ = sendit.add_correction("p", "used a timer as a quick fix", "timer-fix", T0)
        outside = pathlib.Path(self.tmp.name) / "outside.js"
        outside.write_text("// not in the project\n")
        for check in (str(outside), "../outside.js"):
            with self.assertRaisesRegex(sendit.Refused, "outside the project"):
                sendit.close_correction(entry["id"], "lint", check, None, "exit 1", registry, T0)
        sendit.close_correction(entry["id"], "lint", "rule.js", None, "exit 1", registry, T0)
        with self.assertRaisesRegex(sendit.Refused, "already closed"):
            sendit.close_correction(entry["id"], "prose", None, "never mind", None, registry, T0)
        self.assertEqual(sendit.load("corrections.json", [])[0]["level"], "lint")

    def test_a_correction_added_while_the_proof_runs_is_not_lost(self):
        registry = self.register({})
        entry, _ = sendit.add_correction("p", "used a timer as a quick fix", "timer-fix", T0)
        meanwhile = f"{sys.executable} {sendit.__file__} correct add p 'added while the proof ran' >/dev/null; exit 1"
        sendit.close_correction(entry["id"], "lint", "rule.js", None, meanwhile, registry, T0)
        ledger = sendit.load("corrections.json", [])
        self.assertEqual([(c["what"], bool(c["closed_at"])) for c in ledger],
                         [("used a timer as a quick fix", True), ("added while the proof ran", False)])

    def test_prose_needs_a_reason_and_stays_counted(self):
        registry = self.register({})
        entry, _ = sendit.add_correction("p", "tone of release notes", None, T0)
        for proof, proof_cmd in ((None, None), ("a judgment call", "exit 1")):
            with self.assertRaises(sendit.Refused):
                sendit.close_correction(entry["id"], "prose", None, proof, proof_cmd, registry, T0)
        closed = sendit.close_correction(entry["id"], "prose", None, "a judgment call, nothing to assert on", None,
                                         registry, T0)
        self.assertEqual((closed["proof_cmd"], closed["proof_exit"]), (None, None))
        row = sendit.project_rows(registry, {}, sendit.load("corrections.json", []))[0]
        self.assertEqual((row["open"], row["prose"]), (0, 1))

    def test_the_same_class_twice_is_a_repeat(self):
        self.register({})
        sendit.add_correction("p", "first", "timer-fix", T0)
        _, repeat = sendit.add_correction("p", "again", "timer-fix", T0)
        self.assertTrue(repeat)


GOOD_BRIEF = """Job: build a one-page summary of last month's support calls.
Why: we want to see where customers get stuck, to pick the next fix.
Guardrails:
- read only; send nothing
Done when:
- every reason links to a call
- it fits on one page
"""
GOOD_REPORT = """**Needs you:** pick option A or B for the export format.
**Goal met:** partly, 4 of 5 checks pass.
**How:** read 42 calls, grouped the reasons, linked each one.
**Went wrong:** two recordings would not open; they are not counted.
"""


class BriefTest(unittest.TestCase):
    def test_a_brief_with_all_four_parts_passes(self):
        self.assertEqual(sendit.check_brief(GOOD_BRIEF), [])
        self.assertEqual(sendit.check_brief("## Job\nx\n## Why\ny\n## Guardrails\nnone\n## Done when\nz\n"), [])

    def test_a_missing_or_empty_part_is_named(self):
        without_why = GOOD_BRIEF.replace("Why: we want to see where customers get stuck, to pick the next fix.\n", "")
        self.assertEqual(sendit.check_brief(without_why), ["missing section: why"])
        no_checks = GOOD_BRIEF.split("Done when:")[0] + "Done when:\n"
        self.assertIn("empty section: done when", sendit.check_brief(no_checks)[0])

    def test_shouting_is_asked_to_soften_but_acronyms_are_left_alone(self):
        self.assertEqual(sendit.check_brief(GOOD_BRIEF + "Use the JSON export from the API.\n"), [])
        findings = sendit.check_brief(GOOD_BRIEF.replace("read only", "CRITICAL: you must stay read only"))
        self.assertEqual(len(findings), 2)
        self.assertTrue(all(finding.startswith("soften") for finding in findings))


class ReportTest(unittest.TestCase):
    def test_a_report_in_order_passes(self):
        self.assertEqual(sendit.check_report(GOOD_REPORT), [])

    def test_order_goal_and_length_are_checked(self):
        lines = GOOD_REPORT.splitlines()
        swapped = "\n".join([lines[1], lines[0], lines[2], lines[3]])
        self.assertIn("out of order", sendit.check_report(swapped)[0])
        self.assertIn("goal met", sendit.check_report(GOOD_REPORT.replace("partly, 4", "mostly, 4"))[0])
        self.assertIn("missing section: went wrong", sendit.check_report("\n".join(lines[:3])))
        self.assertIn("the limit is 20", sendit.check_report(GOOD_REPORT, max_words=20)[0])


class LaterAndLeanTest(Sandbox):
    def test_the_never_get_to_list_feeds_the_status_when_under_pace(self):
        self.register({})
        first = sendit.later_add("follow up the leads nobody answered", None, T0)
        sendit.later_add("turn the release steps into a script", "p", T0)
        sendit.later_done(first["id"], T0)
        with (sendit.state_dir() / "readings.jsonl").open("w") as handle:
            handle.write(json.dumps(reading(0, 60)) + "\n" + json.dumps(reading(10, 62)) + "\n")
        text = sendit.render_status(T0 + dt.timedelta(hours=10))
        self.assertIn("NEVER-GET-TO  1 open", text)
        self.assertIn("under pace with 1 never-get-to items open", text)
        with self.assertRaises(sendit.Refused):
            sendit.later_done(99, T0)

    def test_decisions_are_reported_by_age(self):
        (self.repo / "DECISIONS.md").write_text("x\n")
        old = (T0 - dt.timedelta(days=9)).timestamp()
        os.utime(self.repo / "DECISIONS.md", (old, old))
        ages = [sendit.decisions_age(self.repo, declared, T0) for declared in (None, "nope.md", "DECISIONS.md")]
        self.assertEqual(ages, ["none declared", "missing", "9 d old"])

    def test_lean_counts_the_setup_and_shows_growth(self):
        config = pathlib.Path(self.tmp.name) / "config"
        (config / "skills" / "real").mkdir(parents=True)
        (config / "skills" / "dangling").symlink_to(config / "gone")
        (config / "CLAUDE.md").write_text("a\nb\n")
        registry = {**self.register({}), "config_dirs": [str(config)]}
        first = sendit.render_lean(registry, T0)
        self.assertIn(f"     2  {config}: skills", first)
        self.assertIn(f"     1  {config}: broken skill links", first)
        self.assertIn("     1  p: instruction lines", first)
        (self.repo / "AGENTS.md").write_text("rules\nmore\nand more\n")
        self.assertIn("     3  p: instruction lines  (+2)", sendit.render_lean(registry, T0))


STATUSLINE = {"model": {"display_name": "x"}, "rate_limits": {
    "five_hour": {"used_percentage": 23.5, "resets_at": 1738425600},
    "seven_day": {"used_percentage": 41.2, "resets_at": 1796227200}}}  # 2026-12-02T16:00Z


class StatuslineTest(Sandbox):
    def feed(self, payload, *extra):
        with mock.patch("sys.stdin", io.StringIO(json.dumps(payload))):
            return sendit.main(["reading", "--from-statusline", "--account", "a", "--at", "2026-12-01T00:00Z", *extra])

    def test_the_weekly_figures_are_read_from_the_status_line_json(self):
        self.assertEqual(sendit.statusline_reading(json.dumps(STATUSLINE)), (41.2, RESET))
        self.assertEqual(self.feed(STATUSLINE), 0)
        self.assertEqual(sendit.load_readings(),
                         [{"at": "2026-12-01T00:00Z", "account": "a", "used": 41.2, "resets": RESET}])

    def test_an_absent_window_is_unknown_and_records_nothing(self):
        for payload in ({}, {"rate_limits": {}}, {"rate_limits": {"five_hour": STATUSLINE["rate_limits"]["five_hour"]}},
                        {"rate_limits": {"seven_day": {"used_percentage": 41.2}}},
                        {"rate_limits": {"seven_day": {"used_percentage": None, "resets_at": 1796227200}}}):
            self.assertEqual(self.feed(payload), 2)
        with mock.patch("sys.stdin", io.StringIO("not json")):
            self.assertEqual(sendit.main(["reading", "--from-statusline"]), 2)
        self.assertEqual(sendit.load_readings(), [])

    def test_a_passed_reset_or_mixed_flags_are_refused(self):
        past = {"rate_limits": {"seven_day": {"used_percentage": 99, "resets_at": 1738857600}}}
        self.assertEqual(self.feed(past), 2)
        self.assertEqual(self.feed(STATUSLINE, "--used", "5"), 2)
        self.assertEqual(sendit.main(["reading", "--used", "5"]), 2)
        self.assertEqual(sendit.load_readings(), [])

    def test_an_unchanged_figure_within_15_minutes_is_not_stored_again(self):
        self.feed(STATUSLINE)
        self.feed(STATUSLINE)
        self.assertEqual(len(sendit.load_readings()), 1)
        moved = {"rate_limits": {"seven_day": {"used_percentage": 41.9, "resets_at": 1796227200}}}
        self.feed(moved)
        with mock.patch("sys.stdin", io.StringIO(json.dumps(moved))):
            sendit.main(["reading", "--from-statusline", "--account", "a", "--at", "2026-12-01T00:20Z"])
        self.assertEqual([r["used"] for r in sendit.load_readings()], [41.2, 41.9, 41.9])

    def test_readings_in_the_same_minute_do_not_break_the_pace(self):
        self.register({})
        self.feed(STATUSLINE)
        self.feed({"rate_limits": {"seven_day": {"used_percentage": 41.9, "resets_at": 1796227200}}})
        self.assertEqual([r["at"] for r in sendit.load_readings()], ["2026-12-01T00:00Z"] * 2)
        text = sendit.render_status(T0 + dt.timedelta(minutes=1))
        self.assertIn("41.9% used", text)
        self.assertIn("ONE READING", text)  # readings under 15 minutes apart give no rate

    def test_odd_values_are_refused_not_stored(self):
        for used, epoch in ((True, 1796227200), (41.2, True), ("41.2", 1796227200), (float("nan"), 1796227200),
                            (141.2, 1796227200), (41.2, 1796227200000)):
            payload = {"rate_limits": {"seven_day": {"used_percentage": used, "resets_at": epoch}}}
            self.assertEqual(self.feed(payload), 2, (used, epoch))
        self.assertEqual(sendit.load_readings(), [])
        with self.assertRaisesRegex(sendit.Refused, "not JSON"):
            sendit.statusline_reading("{")
        tty = mock.Mock(isatty=lambda: True, read=lambda: self.fail("stdin was read from a terminal"))
        with mock.patch("sys.stdin", tty):
            self.assertEqual(sendit.main(["reading", "--from-statusline"]), 2)


class LiveTest(Sandbox):
    GREEN = {"lint": "true", "types": "true", "test": "true", "verify": "true"}

    def declare(self, gates, **commands):
        registry = self.register(gates)
        registry["projects"][0].update(commands)
        sendit.save("projects.json", registry)
        return registry

    def test_queue_and_review_run_only_under_live(self):
        self.declare({}, queue="touch ran-queue; echo 4", review="echo 2")
        self.assertNotIn("queue", sendit.render_status(T0))
        self.assertFalse((self.repo / "ran-queue").exists())
        self.assertIn("queue 4 · waiting on the operator 2", sendit.render_status(T0, live=True))
        self.assertTrue((self.repo / "ran-queue").exists())

    def test_a_failure_is_unknown_never_zero(self):
        for broken in ("exit 1", "echo 0; exit 1", "echo many", "echo -1", "echo 3 4", "true",
                       "false | echo 0", "no-such-command-xyz | wc -l", "printf '\\377'"):
            self.assertIsNone(sendit.live_count(broken, self.repo), broken)
        self.assertIsNone(sendit.live_count("echo 5", self.repo / "no-such-folder"))  # never the caller's folder
        self.assertEqual(sendit.live_count("printf 'a\\nb\\n' | wc -l", self.repo), 2)
        with mock.patch.object(sendit, "LIVE_TIMEOUT", 0.2):
            self.assertIsNone(sendit.live_count("sleep 3; echo 5", self.repo))
        self.assertEqual(sendit.live_count(None, self.repo), "none declared")
        self.assertEqual(sendit.live_count("echo 0", self.repo), 0)
        self.declare({}, queue="exit 1")
        self.assertIn("queue unknown · waiting on the operator none declared", sendit.render_status(T0, live=True))

    def test_an_unattended_project_with_an_empty_queue_is_flagged(self):
        flag = "p is unattended-ready and its queue is empty"
        project = self.declare(self.GREEN, queue="echo 0")["projects"][0]
        self.assertNotIn(flag, sendit.render_status(T0, live=True))  # gates unrun: not unattended yet
        sendit.run_gates(project, list(self.GREEN), 30)
        self.assertIn(flag, sendit.render_status(T0, live=True))
        for other in ("echo 3", "exit 1"):
            self.declare(self.GREEN, queue=other)
            text = sendit.render_status(T0, live=True)
            self.assertIn("p  [unattended]", text)
            self.assertNotIn(flag, text, other)

    def test_a_timed_out_command_leaves_nothing_running(self):
        marker = self.repo / "still-running"
        with mock.patch.object(sendit, "LIVE_TIMEOUT", 0.3):
            self.assertIsNone(sendit.live_count(f"(sleep 1; touch {marker}) | cat", self.repo))
        time.sleep(1.4)
        self.assertFalse(marker.exists())


class VerifyShareTest(Sandbox):
    def turn(self, ident, commands, cwd=None, at="2026-12-01T01:00:00.000Z", tool="Bash"):
        content = [{"type": "text", "text": "x"}] + [
            {"type": "tool_use", "name": tool, "input": {"command": command}} for command in commands]
        return json.dumps({"type": "assistant", "timestamp": at, "cwd": cwd or str(self.repo),
                           "message": {"id": ident, "content": content}})

    def test_counts_assistant_turns_that_ran_a_declared_gate(self):
        registry = self.register({"lint": "npm run lint", "test": "npm  test", "verify": None})
        registry["projects"].append({"name": "q", "path": str(self.repo.parent / "elsewhere"), "gates": {"lint": "x"}})
        registry["projects"].append({"name": "bare", "path": str(self.repo), "gates": {}})
        sendit.save("projects.json", registry)
        root = pathlib.Path(self.tmp.name) / "transcripts" / "nested"
        root.mkdir(parents=True)
        (root / "one.jsonl").write_text("\n".join([
            self.turn("m1", ["cd app && npm run lint && echo ok"]),
            self.turn("m2", ["ls -la", "git status"]),
            self.turn("m3", []),
            self.turn("m4", ["echo first"]),
            self.turn("m4", ["python3 ~/.claude/skills/send-it/scripts/sendit.py gate p test"]),  # same message, split
            self.turn("m5", ["npm run lint"], cwd="/somewhere/else"),
            self.turn("m6", ["npm run lint"], at="2026-11-01T00:00:00Z"),
            self.turn("m7", ["npm run lint"], tool="Read"),
            self.turn("m8", ["python3 sendit.py gate pp test", "npm run linting-docs", "npm run lint:fix",
                             "cat lint/npm test.log", "npm test:e2e"], cwd=str(self.repo / "sub")),
            self.turn("m9", ["npm   test -- --watch=false"]),  # the gate is declared as "npm  test": spacing is ignored
            self.turn("m10", ["npm run lint"], at="not a time"),
            self.turn("m11", ["npm run lint"], at="2026-12-01T01:00:00"),  # no zone: skipped, not a crash
            json.dumps({"type": "user", "timestamp": "2026-12-01T01:00:00Z", "cwd": str(self.repo),
                        "message": {"content": "npm run lint"}}),
            "not json", "[1, 2]",
        ]) + "\n")
        text = sendit.render_verify_share(registry, root.parent, T0)
        self.assertIn("a proxy by turn count, not tokens", text)
        self.assertIn("  p  3 of 7 assistant turns ran a declared gate (43%)", text)
        stale = root / "old.jsonl"
        stale.write_text(self.turn("m20", ["npm run lint"]) + "\n")
        os.utime(stale, ((T0 - dt.timedelta(days=2)).timestamp(),) * 2)  # not touched since: the file is skipped
        self.assertIn("  p  3 of 7 assistant turns", sendit.render_verify_share(registry, root.parent, T0))
        linked = pathlib.Path(self.tmp.name) / "linked"
        linked.symlink_to(self.repo)  # a project registered by another path to the same folder still matches
        registry["projects"][0]["path"] = str(linked)
        self.assertIn("  p  3 of 7 assistant turns", sendit.render_verify_share(registry, root.parent, T0))
        self.assertIn("  q  no assistant turns found in its folder", text)
        self.assertIn("  bare  no gates declared", text)
        self.assertEqual(sendit.main(["verify-share", "--root", str(root.parent / "nope"), "--since", "2026-12-01T00:00Z"]), 2)
        self.assertEqual(sendit.main(["verify-share", "--root", str(root), "--since", "2026-12-01T00:00Z"]), 0)


class CommandLineTest(Sandbox):
    def test_close_runs_the_proof_and_live_status_runs(self):
        self.register({})
        sendit.add_correction("p", "used a timer as a quick fix", None, T0)
        self.assertEqual(sendit.main(["correct", "close", "1", "--level", "lint", "--check", "rule.js", "--proof-cmd", "true"]), 2)
        self.assertEqual(sendit.main(["correct", "close", "1", "--level", "lint", "--check", "rule.js", "--proof", "typed"]), 2)
        self.assertEqual(sendit.main(["correct", "close", "1", "--level", "lint", "--check", "rule.js", "--proof-cmd", "false"]), 0)
        self.assertEqual(sendit.main(["status", "--live"]), 0)

    def test_check_exits_1_on_findings_and_0_when_clean(self):
        brief = pathlib.Path(self.tmp.name) / "brief.md"
        brief.write_text(GOOD_BRIEF)
        self.assertEqual(sendit.main(["check", "brief", str(brief)]), 0)
        brief.write_text("Job: fix it\n")
        self.assertEqual(sendit.main(["check", "brief", str(brief)]), 1)

    def test_status_runs_with_nothing_registered_and_refusals_exit_2(self):
        self.assertEqual(sendit.main(["status"]), 0)
        self.assertEqual(sendit.main(["reading", "--used", "500", "--resets", RESET]), 2)
        self.assertEqual(sendit.main(["correct", "add", "nope", "x"]), 2)


if __name__ == "__main__":
    unittest.main()
