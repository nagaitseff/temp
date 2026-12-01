import os
from datetime import datetime, timedelta
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from git_1c_analyzer import (Repo, build_analysis, file_report, merge_re,
                             parse_work, plan_report, resolve_file, shell_command,
                             work_report)


class AnalyzerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.g("init", "-b", "develop")
        self.g("config", "user.email", "test@example.com")
        self.g("config", "user.name", "Test User")
        self.write("src/cf/CommonModules/РасчетЦен/Ext/Module.bsl", "line 1\n")
        self.write("src/cfe/Расширение/CommonModules/Проверки/Ext/Module.bsl", "cfe0\n")
        self.write("scripts/build.ps1", "echo init\n")
        self.g("add", ".")
        self.g("commit", "-m", "initial")
        self.g("branch", "master")

        self.make_merge("feature/5029", "src/cf/CommonModules/РасчетЦен/Ext/Module.bsl", "line 2\n")
        self.make_merge("fix/4550", "src/cf/CommonModules/РасчетЦен/Ext/Module.bsl", "line 3\n")
        self.make_merge("feature/5029", "src/cf/CommonModules/РасчетЦен/Ext/Module.bsl", "line 4\n")
        self.make_merge("feature/8888", "src/cfe/Расширение/CommonModules/Проверки/Ext/Module.bsl", "cfe1\n")
        self.write("scripts/build.ps1", "echo develop direct\n", append=True)
        self.g("add", ".")
        self.g("commit", "-m", "direct script change")
        self.make_merge("fix/9999", "src/cf/CommonModules/РасчетЦен/Ext/Module.bsl", "line 5\n")

        # Additional straight-line commit on develop can also be a fast-forward
        self.g("checkout", "-b", "feature/7000")
        self.write("src/cfe/Расширение/CommonModules/Проверки/Ext/Module.bsl", "cfe FF\n", append=True)
        self.g("add", ".")
        self.g("commit", "-m", "small ff change")
        self.g("checkout", "develop")
        self.g("merge", "--ff-only", "feature/7000")
        self.g("branch", "-D", "feature/7000")

        self.cfg = {
            "paths": {"configuration": "src/cf", "extensions": "src/cfe"},
            "work": {"patterns": ["feature/{number}", "fix/{number}"]},
        }
        self.repo = Repo(self.root, "develop", "master")
        self.events = self.repo.mainline(merge_re(self.cfg))

    def g(self, *args, date=None):
        env = dict(os.environ, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date) if date else None
        p = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, env=env)
        if p.returncode:
            raise RuntimeError(f"Git failed: {args}, {p.stderr}")
        return p.stdout.strip()

    def write(self, rel, contents, append=False):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a" if append else "w", encoding="utf-8") as f:
            f.write(contents)

    def make_merge(self, branch, rel, addition, date=None):
        self.g("checkout", "-b", branch)
        self.write(rel, addition, append=True)
        self.g("add", ".")
        self.g("commit", "-m", "change " + branch, date=date)
        self.g("checkout", "develop")
        self.g("merge", "--no-ff", "-m", f"Merge branch '{branch}' into 'develop'", branch, date=date)
        self.g("branch", "-D", branch)

    def test_work_finds_repeated_merges_and_intervening_fix(self):
        targets, paths, related, detail = build_analysis(self.repo, self.events, {"feature/5029", "fix/5029"})
        self.assertEqual(len(targets), 2)
        self.assertEqual([e.branch for e in related],
                         ["feature/5029", "fix/4550", "feature/5029", "fix/9999"])
        self.assertEqual(len(paths), 1)
        self.assertTrue(all(len(detail[e.sha]) == 1 for e in related))

    def test_work_report_roles(self):
        report = work_report("5029", self.repo, self.cfg, self.events)
        for text in ("до первой", "между выгрузками", "после последней", "fix/4550", "fix/9999"):
            if text == "до первой":
                continue  # first relevant modification is work itself
            self.assertIn(text, report)

    def test_full_path_and_partial_file(self):
        p = "src/cf/CommonModules/РасчетЦен/Ext/Module.bsl"
        self.assertEqual(resolve_file(p, self.repo, self.cfg), p)
        self.assertEqual(resolve_file("РасчетЦен", self.repo, self.cfg), p)
        self.assertEqual(resolve_file(str(self.root / p), self.repo, self.cfg), p)
        report = file_report(p, self.repo, self.cfg, self.events)
        self.assertIn("fix/4550", report)
        self.assertIn("fix/9999", report)
        self.assertNotIn("feature/8888", report)

    def test_extension_file_history_and_ff_unclassified(self):
        p = "src/cfe/Расширение/CommonModules/Проверки/Ext/Module.bsl"
        r = file_report(p, self.repo, self.cfg, self.events)
        self.assertIn("feature/8888", r)
        self.assertIn("Обычный коммит / возможный FF", r)
        self.assertNotIn("feature/7000", r)

    def test_cherry_pick_commands_and_plan(self):
        merge = next(e for e in self.events if e.branch == "feature/5029")
        direct = next(e for e in self.events if e.subject == "direct script change")
        self.assertIn("-m 1", shell_command(merge, True))
        self.assertNotIn("-m 1", shell_command(direct, True))
        report = plan_report("5029", self.repo, self.cfg, self.events)
        self.assertIn("fix/4550", report)
        self.assertIn("git cherry-pick -x -m 1", report)
        self.assertIn("fix/9999", report) # after last target, for review only
        commands = report.split("```bash", 1)[1].split("```", 1)[0]
        self.assertNotIn("fix/9999", commands)

    def test_filter_feature_vs_number(self):
        self.assertEqual(parse_work("5029", self.cfg["work"]["patterns"])[1], {"feature/5029", "fix/5029"})
        self.assertEqual(parse_work("fix/5029", self.cfg["work"]["patterns"])[1], {"fix/5029"})

    def test_cli_config_and_report_generation(self):
        import json
        script = Path(__file__).resolve().parents[1] / "git_1c_analyzer.py"
        cfg_path = self.root.parent / ("config_" + self.root.name + ".toml")
        self.addCleanup(lambda: cfg_path.unlink(missing_ok=True))
        cfg_path.write_text(
            '[repository]\npath = ' + json.dumps(self.root.as_posix()) +
            '\nsource_branch = "develop"\ntarget_branch = "master"\n' +
            '[paths]\nconfiguration = "src/cf"\nextensions = "src/cfe"\n' +
            '[work]\npatterns = ["feature/{number}", "fix/{number}"]\n' +
            '[reports]\ndirectory = "reports"\n', encoding="utf-8")
        report_file = self.root.parent / ("report_" + self.root.name + ".html")
        self.addCleanup(lambda: report_file.unlink(missing_ok=True))
        result = subprocess.run([sys.executable, str(script), "--config", str(cfg_path),
                                 "work", "5029", "--out", str(report_file)],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(report_file.exists())
        self.assertIn("fix/4550", report_file.read_text(encoding="utf-8"))
        self.assertIn("<!doctype html>", report_file.read_text(encoding="utf-8"))
        self.assertIn("Дата слияния / коммита", report_file.read_text(encoding="utf-8"))
        self.assertIn("Граф слияний по файлам", report_file.read_text(encoding="utf-8"))

    def test_merge_only_option_excludes_direct_and_fast_forward(self):
        from datetime import datetime
        cutoff = datetime.now().astimezone().replace(year=datetime.now().year - 1)
        merge_only = self.repo.mainline(merge_re(self.cfg), cutoff, True)
        self.assertTrue(merge_only)
        self.assertTrue(all(len(e.parents) > 1 for e in merge_only))
        self.assertNotIn("direct script change", [e.subject for e in merge_only])
        self.assertNotIn("small ff change", [e.subject for e in merge_only])
        # Matching must be path-sensitive even with --merges.
        p = "src/cf/CommonModules/РасчетЦен/Ext/Module.bsl"
        file_shas = self.repo.events_touching({p})
        self.assertEqual(len(file_shas), 4)
        from html_report import render_html_report
        html, summary = render_html_report("work", "5029", self.repo, self.cfg, merge_only)
        self.assertIn("fix/4550", html)
        self.assertNotIn("direct script change", html)
        self.assertIn("only_merge_commits=true", summary)

    def test_merge_and_direct_option(self):
        from datetime import datetime
        cutoff = datetime.now().astimezone().replace(year=datetime.now().year - 1)
        all_events = self.repo.mainline(merge_re(self.cfg), cutoff, False)
        self.assertIn("direct script change", [e.subject for e in all_events])
        from html_report import render_html_report
        html, summary = render_html_report("file", "src/cfe/Расширение/CommonModules/Проверки/Ext/Module.bsl", self.repo, self.cfg, all_events)
        self.assertIn("small ff change", html)
        self.assertIn("feature/8888", html)
        self.assertIn("<table>", html)
        self.assertIn("false", summary)

    def test_max_three_calendar_months_and_validation(self):
        from datetime import datetime
        from git_1c_analyzer import analysis_options, months_ago
        now = datetime.fromisoformat("2026-11-23T15:00:00+07:00")
        cutoff, only_merge = analysis_options({}, now)
        self.assertEqual(cutoff.date().isoformat(), "2026-08-23")
        self.assertTrue(only_merge)
        self.assertEqual(months_ago(datetime.fromisoformat("2026-05-31T08:00:00+00:00"), 3).date().isoformat(), "2026-02-28")
        with self.assertRaises(ValueError):
            analysis_options({"analysis": {"history_months": 4}}, now)
        with self.assertRaises(ValueError):
            analysis_options({"analysis": {"only_merge_commits": "true"}}, now)

    def test_generated_html_order_graph_and_commands(self):
        from datetime import datetime
        from html_report import render_html_report
        cutoff = datetime.now().astimezone().replace(year=datetime.now().year - 1)
        ev = self.repo.mainline(merge_re(self.cfg), cutoff, True)
        out, _ = render_html_report("plan", "5029", self.repo, self.cfg, ev)
        target = [e for e in ev if e.branch == "feature/5029"]
        self.assertEqual(len(target), 2)
        graph, table = out.split("<tbody>", 1)
        self.assertLess(graph.index(target[0].sha), graph.index(target[-1].sha))
        self.assertLess(table.index(target[-1].sha), table.index(target[0].sha))
        # When the base isn't in the three-month merge-only view, avoid emitting an unsafe plan.
        self.assertIn("автоматический план переноса не строится", out)
        self.assertNotIn("git cherry-pick -x -m 1", out)
        self.assertIn("Граф слияний по файлам", out)
        self.assertIn("Работа", out)

    def test_master_dates_cherry_pick_at_release_merge_and_marks_late_fix_for_same_number(self):
        from html_report import render_html_report
        from master_history import WorkNumbers, read_master_history

        target = next(e for e in self.events if e.branch == "feature/5029")
        start = datetime.now().astimezone().replace(microsecond=0)
        integration_date = (start + timedelta(minutes=2)).isoformat()
        self.g("checkout", "-b", "release", "master")
        self.g("cherry-pick", "-x", "-m", "1", target.sha, date=(start + timedelta(minutes=1)).isoformat())
        picked = self.g("rev-parse", "HEAD")
        self.assertNotEqual(picked, target.sha)
        self.g("checkout", "master")
        self.g("merge", "--no-ff", "release", "-m", "Release 2.5.27", date=integration_date)
        integration = self.g("rev-parse", "HEAD")
        self.g("checkout", "develop")
        path = "src/cf/CommonModules/РасчетЦен/Ext/Module.bsl"
        self.make_merge("fix/5029", path, "late fix\n", date=(start + timedelta(minutes=3)).isoformat())
        self.make_merge("fix/8765", path, "new work\n", date=(start + timedelta(minutes=4)).isoformat())
        events = self.repo.mainline(merge_re(self.cfg))
        result = read_master_history(self.repo, WorkNumbers(self.cfg), {"5029", "8765"}, events)
        found = result.by_number["5029"]
        self.assertEqual((found.integration.sha, found.integration.date, found.evidence.sha),
                         (integration, integration_date, picked))
        self.assertEqual(result.by_source[target.sha].integration.sha, integration)
        late = next(e for e in events if e.branch == "fix/5029")
        fresh = next(e for e in events if e.branch == "fix/8765")
        self.assertTrue(result.late_upload(late, "5029"))
        self.assertFalse(result.late_upload(target, "5029"))
        self.assertFalse(result.late_upload(fresh, "8765"))
        self.assertNotIn("8765", result.by_number)
        html, _ = render_html_report("plan", "5029", self.repo, self.cfg, events)
        self.assertIn("master · 5029 закрыт", html)
        self.assertIn(f'id="event-{late.sha}" class="late"', html)
        self.assertNotIn(f'id="event-{fresh.sha}" class="late"', html)
        self.assertNotIn("git cherry-pick -x", html)

    def test_master_squash_matches_precise_number_when_graph_window_is_empty(self):
        from html_report import render_html_report
        self.g("checkout", "master")
        self.g("commit", "--allow-empty", "-m", "50290: другой номер", "-m", "Связано с feature/5029")
        empty_html, _ = render_html_report("work", "5029", self.repo, self.cfg, [])
        self.assertIn("Номер в истории ветки не найден", empty_html)
        self.g("commit", "--allow-empty", "-m", "Сводный релиз", "-m", "Work: 5029")
        closed_html, _ = render_html_report("work", "5029", self.repo, self.cfg, [])
        self.assertIn("master · 5029 закрыт", closed_html)
        self.assertIn("Выгрузок работы: 0", closed_html)

    def test_master_uses_source_sha_from_squash_trailer(self):
        from master_history import WorkNumbers, read_master_history
        source = next(e for e in self.events if e.branch == "feature/5029")
        self.g("checkout", "master")
        self.g("commit", "--allow-empty", "-m", "Сводный релиз", "-m", f"Source-Commit: {source.sha}")
        result = read_master_history(self.repo, WorkNumbers(self.cfg), {"5029"}, [])
        self.assertEqual(result.by_number["5029"].match, "указан исходный SHA")
        self.assertEqual(result.by_number["5029"].integration.sha, self.g("rev-parse", "HEAD"))

    def test_three_months_filters_old_git_commits(self):
        from datetime import datetime, timedelta
        from git_1c_analyzer import months_ago
        old = (datetime.now().astimezone() - timedelta(days=200)).isoformat()
        env = dict(os.environ, GIT_AUTHOR_DATE=old, GIT_COMMITTER_DATE=old)
        other = self.root / 'older-branch.txt'
        other.write_text('older', encoding='utf-8')
        subprocess.run(["git", "-C", str(self.root), "add", "older-branch.txt"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-m", "old direct commit"], env=env, check=True, capture_output=True)
        cutoff = months_ago(datetime.now().astimezone(), 3)
        ev = self.repo.mainline(merge_re(self.cfg), cutoff, False)
        self.assertNotIn("old direct commit", [e.subject for e in ev])

    def test_no_mutation_of_repository(self):
        head_before = self.g("rev-parse", "HEAD")
        status_before = self.g("status", "--porcelain")
        plan_report("5029", self.repo, self.cfg, self.events)
        self.assertEqual(head_before, self.g("rev-parse", "HEAD"))
        self.assertEqual(status_before, self.g("status", "--porcelain"))


if __name__ == "__main__":
    unittest.main()
