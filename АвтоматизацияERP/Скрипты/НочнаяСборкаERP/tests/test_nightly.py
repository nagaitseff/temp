"""Exercise the nightly scripts without Jenkins or a live information base."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlsplit


def verify_bundles(run, scripts, agent):
    share = agent / "share"
    output = agent / "output"
    output.mkdir()
    settings = agent / "erp-automation.json"
    settings.write_text(json.dumps({"artifactsRoot": str(share)}), encoding="utf-8")
    script = scripts / "ПодготовитьФайлыОбновления.os"
    context = {
        "MECHEL_SETTINGS_FILE": str(settings),
        "MECHEL_CONFIG_DIR": str(output),
        "MECHEL_BUILD_SELECTION": "both",
        "MECHEL_ARTIFACT_ID": "a" * 32,
        "NIGHTLY_TEST_SHARE": str(share),
    }
    result = run(script, "publish", context, success=False)
    assert "UNC" in result
    # The copied script uses a temp directory for the SMB share in this test.
    script.write_text(
        script.read_text(encoding="utf-8").replace(
            "Не ФорматUNC.Совпадает(Корень)", 'Корень <> ПолучитьПеременнуюСреды("NIGHTLY_TEST_SHARE")'
        ),
        encoding="utf-8",
    )
    (output / "1Cv8.cf").write_bytes(b"first CF")
    (output / "Mechel.cfe").write_bytes(b"first CFE")
    draft_epf = agent / "draft.epf"
    draft_epf.write_bytes(b"first EPF")
    run(script, "publish", context | {"MECHEL_DRAFT_EPF_SOURCE": str(draft_epf)})
    develop = share / "develop"
    assert (develop / "1Cv8.cf").read_bytes() == b"first CF"
    assert (develop / "Mechel.cfe").read_bytes() == b"first CFE"
    run(script, "publish", context, success=False)

    second = context | {"MECHEL_ARTIFACT_ID": "b" * 32}
    (output / "1Cv8.cf").write_bytes(b"second CF")
    (output / "Mechel.cfe").unlink()
    run(script, "publish", second, success=False)
    partial = share / "develop" / "nightly" / second["MECHEL_ARTIFACT_ID"]
    assert not (partial / "ready.txt").exists()
    assert (develop / "1Cv8.cf").read_bytes() == b"first CF"
    run(script, "fetch", second, success=False)

    third = context | {"MECHEL_ARTIFACT_ID": "c" * 32, "MECHEL_BUILD_SELECTION": "cf", "MECHEL_BUNDLE_POLICY": "mt,extra-05"}
    run(script, "publish", third)
    assert (develop / "1Cv8.cf").read_bytes() == b"second CF"
    assert (develop / "Mechel.cfe").read_bytes() == b"first CFE"
    assert not list(develop.glob(".nightly-*.tmp"))
    assert run(script, "bundle-policy", third).strip() == "mt,extra-05"

    receiver = agent / "receiver"
    receiver.mkdir()
    run(script, "fetch", context | {"MECHEL_CONFIG_DIR": str(receiver), "MECHEL_FETCH_DRAFT_EPF": "true"})
    assert (receiver / "1Cv8.cf").read_bytes() == b"first CF"
    assert (receiver / "Mechel.cfe").read_bytes() == b"first CFE"
    assert (receiver / "fm_release_draft.epf").read_bytes() == b"first EPF"
    print("PASS nightly bundles: immutable version and stable developer copies, interrupted and CF-only publishing")
    verify_cleanup(run, script, context, partial, third, share)

    draft_set = context | {
        "MECHEL_ARTIFACT_ID": "1a" * 16,
        "MECHEL_BUILD_SELECTION": "none",
        "MECHEL_BUNDLE_DRAFT_FILES": "true",
        "MECHEL_BUNDLE_POLICY": "draft-1",
    }
    stable_cf, stable_cfe = develop / "1Cv8.cf", develop / "Mechel.cfe"
    published = develop / "nightly" / draft_set["MECHEL_ARTIFACT_ID"]
    original_extension = stable_cfe.read_bytes()
    stable_cfe.write_bytes(b"")
    assert "Mechel.cfe" in run(script, "check-develop", draft_set, success=False)
    run(script, "publish", draft_set, success=False)
    assert not published.exists()
    stable_cfe.write_bytes(original_extension)
    run(script, "check-develop", draft_set)
    run(script, "publish", draft_set)
    assert (published / "1Cv8.cf").read_bytes() == b"second CF"
    assert (published / "Mechel.cfe").read_bytes() == original_extension
    assert stable_cf.read_bytes() == b"second CF"
    assert stable_cfe.read_bytes() == original_extension

    network_work = develop / "nightly-work" / ("2b" * 16)
    draft_fetch = draft_set | {
        "MECHEL_BUILD_SELECTION": "both",
        "MECHEL_FILES_DIR": str(network_work),
        "MECHEL_DRAFT_CF_NAME": "ERP_DRAFT_1.cf",
    }
    run(script, "check-bundle", draft_fetch)
    assert not network_work.exists()
    run(script, "fetch", draft_fetch | {"MECHEL_BUILD_SELECTION": "cf"})
    assert (network_work / "ERP_DRAFT_1.cf").read_bytes() == b"second CF"
    assert not (network_work / "Mechel.cfe").exists()
    assert not (network_work / "1Cv8.cf").exists()
    assert not (output / "ERP_DRAFT_1.cf").exists()

    (network_work / "1Cv8.cf").write_bytes(b"network CF")
    partial_new = draft_set | {
        "MECHEL_ARTIFACT_ID": "3c" * 16,
        "MECHEL_BUILD_SELECTION": "cf",
        "MECHEL_FILES_DIR": str(network_work),
    }
    run(script, "check-develop", partial_new)
    run(script, "publish", partial_new)
    assert stable_cf.read_bytes() == b"network CF"
    assert stable_cfe.read_bytes() == original_extension
    assert (published / "1Cv8.cf").read_bytes() == b"second CF"
    new_bundle = develop / "nightly" / partial_new["MECHEL_ARTIFACT_ID"]
    assert (new_bundle / "1Cv8.cf").read_bytes() == b"network CF"
    assert (new_bundle / "Mechel.cfe").read_bytes() == original_extension
    # Independent MT update snapshots the same two files, without rewriting developer copies.
    ready_mt = draft_set | {"MECHEL_ARTIFACT_ID": "4d" * 16, "MECHEL_BUNDLE_POLICY": "mt"}
    run(script, "publish", ready_mt)
    mt_bundle = develop / "nightly" / ready_mt["MECHEL_ARTIFACT_ID"]
    assert (mt_bundle / "1Cv8.cf").read_bytes() == stable_cf.read_bytes()
    assert (mt_bundle / "Mechel.cfe").read_bytes() == stable_cfe.read_bytes()
    assert run(script, "bundle-policy", ready_mt).strip() == "mt"
    run(script, "check-bundle", ready_mt | {"MECHEL_BUILD_SELECTION": "both"})
    assert not list(develop.glob(".nightly-*.tmp"))
    print("PASS draft bundles: require both files, reuse stable files, snapshot partial builds, and name network CF copies")


def verify_cleanup(run, script, context, partial, completed, share):
    develop = share / "develop"
    nightly = develop / "nightly"

    def age(path, days):
        modified = time.time() - days * 86400
        os.utime(path, (modified, modified))

    def make_file(path, days, content=b"artifact"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        age(path, days)
        return path

    def put_status(bundle, participant, status):
        run(script, "bundle-status", bundle | {"MECHEL_BUNDLE_CONSUMER": participant, "MECHEL_BUNDLE_STATUS": status})

    def fixture(identifier, policy, statuses, days):
        bundle = nightly / (identifier * 32)
        make_file(bundle / "ready.txt", days)
        make_file(bundle / "retention.txt", days, policy.encode("utf-8"))
        make_file(bundle / "Mechel.cfe", days)
        for participant, status in statuses.items():
            make_file(bundle / "state" / (participant + ".txt"), days, status.encode("utf-8"))
        return bundle

    put_status(completed, "mt", "active")
    done = nightly / completed["MECHEL_ARTIFACT_ID"]
    assert (done / "state" / "mt.txt").read_text(encoding="utf-8") == "active"
    put_status(completed, "mt", "success")
    assert (done / "state" / "mt.txt").read_text(encoding="utf-8") == "success"
    put_status(completed, "extra-05", "success")
    age(done / "ready.txt", 4)
    age(done / "state" / "mt.txt", 4)
    age(done / "state" / "extra-05.txt", 4)
    age(partial / "1Cv8.cf", 3)
    age(partial, 3)
    old_staging = make_file(develop / (".nightly-" + "b" * 32 + "-1Cv8.cf.tmp"), 3)
    pending = fixture("d", "mt,ykuz,yu,kgok", {"mt": "success", "ykuz": "success", "yu": "success"}, 20)
    active = fixture("e", "mt", {"mt": "active"}, 20)
    failed_recently = fixture("f", "mt", {"mt": "failed"}, 10)
    failed = fixture("1", "mt,ykuz,yu,kgok", {"mt": "failed", "ykuz": "success", "yu": "success", "kgok": "success"}, 15)
    all_successful = {name: "success" for name in ("mt", "ykuz", "yu", "kgok", "kniga")}
    drafts_complete = fixture("2", "mt,ykuz,yu,kgok,kniga", all_successful, 4)
    mt_failed_drafts_queued = fixture("3", "mt,ykuz,yu,kgok", {"mt": "failed"}, 18)
    mt_failed_without_drafts = fixture("4", "mt", {"mt": "failed"}, 15)
    kniga_queued = fixture("5", "mt,ykuz,yu,kgok,kniga", {name: "success" for name in ("mt", "ykuz", "yu", "kgok")}, 18)
    extra_queued = fixture("6", "mt,extra-05", {"mt": "success"}, 18)
    extra_manual_active = fixture("7", "mt", {"mt": "success", "extra-05": "active"}, 18)
    protected = make_file(develop / "legacy.cf", 100)
    mixed_old = make_file(share / "feature" / "ERP-124" / "mechel & ! %.cfe", 8)
    mixed_fresh = make_file(share / "feature" / "ERP-124" / "new.cfe", 2)
    obsolete = make_file(share / "fix" / "42" / "копии" / "obsolete.cf", 8)
    root_file = make_file(share / "fix" / "README.txt", 20)
    unrelated = make_file(share / "elsewhere" / "old.cfe", 100)
    junction = share / "feature" / "outside"
    subprocess.run([os.environ["ComSpec"], "/d", "/c", "mklink", "/J", str(junction), str(unrelated.parent)],
                   check=True, capture_output=True, timeout=15)

    to_delete = (done, partial, old_staging, failed, drafts_complete, mt_failed_without_drafts, mixed_old, obsolete.parent.parent)
    to_keep = (pending, active, failed_recently, mt_failed_drafts_queued, kniga_queued, extra_queued,
               extra_manual_active, protected, mixed_fresh, root_file, unrelated)
    report = run(script, "cleanup-report", context)
    assert all(path.exists() for path in to_delete + to_keep), report
    assert "старше 7 суток" in report and "14 суток" in report and "3 суток" in report, report
    assert "Пропущена ссылка" in report
    custom_settings = share.parent / "cleanup-settings.json"
    settings = json.loads(Path(context["MECHEL_SETTINGS_FILE"]).read_text(encoding="utf-8"))
    settings["cleanup"] = {"workArtifactsDays": 5, "failedBundlesDays": 9}
    custom_settings.write_text(json.dumps(settings), encoding="utf-8")
    custom_report = run(script, "cleanup-report", context | {"MECHEL_SETTINGS_FILE": str(custom_settings)})
    assert "старше 5 суток" in custom_report and "прошло 9 суток с ошибки" in custom_report, custom_report
    run(script, "cleanup-apply", context)
    assert all(not path.exists() for path in to_delete), [path for path in to_delete if path.exists()]
    assert all(path.exists() for path in to_keep)
    assert (develop / "1Cv8.cf").read_bytes() == b"second CF"
    assert (develop / "Mechel.cfe").read_bytes() == b"first CFE"
    assert (share / "fix").is_dir() and (share / "feature").is_dir()
    assert junction.is_dir()
    assert (nightly / ("a" * 32) / "ready.txt").is_file()
    run(script, "fetch", completed, success=False)
    print("PASS cleanup: preview, TTLs, pending/active protection, latest copies and mixed work directories")


def verify_locks(run, scripts):
    block = {"SessionsLockEnabled": False, "LockScheduledJobs": False}
    ignore_job_flag = False
    posts = []
    code = "fixture-session-code"
    token = "fixture-api-token"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            return

        def reply(self, result):
            body = json.dumps({"code": 0, "result": result}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            assert self.path.startswith("/hs/Objects1C/GetInfobaseBlock?")
            self.reply(block)

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            action = self.path.rsplit("/", 1)[1]
            assert data["token"] == token
            posts.append(action)
            if action == "SetInfobaseBlock":
                if ignore_job_flag:
                    data.pop("LockScheduledJobs", None)
                block.update(data)
            else:
                assert action == "KillAllSessionsAndConnections"
                assert data["timeout"] == 30
                assert block["SessionsLockEnabled"].lower() == "true"
                assert block["LockScheduledJobs"].lower() == "true"
            self.reply(True)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            context = {
                "MECHEL_API_URL": f"http://127.0.0.1:{server.server_port}/hs/",
                "MECHEL_API_TOKEN": token,
                "MECHEL_RESTORE_TARGET": "local:1541|TEST_NIGHTLY",
                "MECHEL_SESSION_PERMISSION_CODE": code,
                "JOB_NAME": "nightly-test",
                "BUILD_NUMBER": "42",
                "JENKINS_URL": "http://jenkins.invalid/",
            }
            script = scripts / "БлокировкаИБ.os"
            run(script, "lock-and-kick", context | {"MECHEL_SESSION_PERMISSION_CODE": ""}, success=False)
            assert not posts
            output = run(script, "lock-and-kick", context)
            assert token not in output and code not in output
            assert posts == ["SetInfobaseBlock", "KillAllSessionsAndConnections"]
            assert block["SessionStartPermissionCode"] == code
            foreign = run(script, "unlock-with-jobs", context | {"BUILD_NUMBER": "43"}, success=False)
            assert "блокировка другой операции" in foreign
            same_job = run(script, "lock", context | {"BUILD_NUMBER": "43"}, success=False)
            assert "RESUME_BUILD=42" in same_job
            other_job = run(script, "lock", context | {"JOB_NAME": "other-job"}, success=False)
            assert "RESUME_BUILD=" not in other_job
            resumed = context | {"BUILD_NUMBER": "43", "MECHEL_LOCK_BUILD_NUMBER": "42", "MECHEL_REQUIRE_OWN_LOCK": "true"}
            output = run(script, "lock", resumed)
            assert "Подтверждена действующая блокировка сборки #42" in output
            assert len(posts) == 2
            wrong_code = resumed | {"MECHEL_SESSION_PERMISSION_CODE": "changed-fixture-code"}
            run(script, "lock", wrong_code)
            assert posts[2:] == ["SetInfobaseBlock"]
            assert block["SessionStartPermissionCode"] == "changed-fixture-code"
            next_build = context | {"BUILD_NUMBER": "43", "MECHEL_TARGET_GUARDED": "true"}
            start = len(posts)
            run(script, "lock-and-kick", next_build | {"MECHEL_REQUIRE_OWN_LOCK": "true"}, success=False)
            assert len(posts) == start
            takeover = run(script, "lock-and-kick", next_build)
            assert "Переназначаем блокировку" in takeover
            assert posts[start:] == ["SetInfobaseBlock", "KillAllSessionsAndConnections"]
            assert block["SessionStartPermissionCode"] == code
            run(script, "unlock-with-jobs", resumed, success=False)
            run(script, "unlock-with-jobs", next_build)
            assert block["SessionsLockEnabled"].lower() == "false"
            run(script, "lock-and-kick", context | {"MECHEL_TARGET_GUARDED": "true"}, success=True)
            run(script, "unlock", resumed)
            assert block["SessionsLockEnabled"].lower() == "false"
            assert block["LockScheduledJobs"].lower() == "true"
            run(script, "lock-and-kick", context)
            run(script, "unlock-with-jobs", context)
            assert block["LockScheduledJobs"].lower() == "false"

            ignore_job_flag = True
            start = len(posts)
            failure = run(script, "lock-and-kick", context, success=False)
            assert "не подтвердил установку блокировки регламентных заданий" in failure
            assert posts[start:] == ["SetInfobaseBlock"]
            ignore_job_flag = False
            resumed_output = run(script, "lock-and-kick", resumed)
            assert "Блокировка регламентных заданий подтверждена" in resumed_output
            ignore_job_flag = True
            failure = run(script, "unlock-with-jobs", resumed, success=False)
            assert "не подтвердил снятие блокировки регламентных заданий" in failure
            assert block["SessionsLockEnabled"].lower() == "false"
            assert block["LockScheduledJobs"].lower() == "true"
            start = len(posts)
            run(script, "unlock-with-jobs", resumed | {"MECHEL_LOCK_BUILD_NUMBER": "99"}, success=False)
            assert len(posts) == start
            ignore_job_flag = False
            run(script, "unlock-with-jobs", resumed)
            assert block["LockScheduledJobs"].lower() == "false"
        finally:
            server.shutdown()
            thread.join()
    print("PASS locks: resume, ownership, job lock confirmed before kill, partial unlock recovery")


def verify_backup(run, scripts, agent):
    base = "local:1541|TEST_DRAFT"
    token = "fixture-backup-token"
    filename = "Драфт 42.bak"
    comment = "Jenkins: job=draft-test #42"
    directory = r"D:\DO_NOT_DELETE"
    filename_result = filename
    status_results = iter(((8, None), (0, 0), (0, 1)))
    posts = []
    queries = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, code, result):
            body = json.dumps({"code": code, "result": result}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            assert self.path == "/hs/backup/new"
            posts.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.reply(0, filename_result)

        def do_GET(self):
            url = urlsplit(self.path)
            assert url.path == "/hs/backup/status"
            queries.append(parse_qs(url.query))
            self.reply(*next(status_results))

    settings = agent / "draft-settings.json"
    settings.write_text(json.dumps({"drafts": [{"address": base}], "draftBackup": {"directory": directory}}),
                        encoding="utf-8")
    script = scripts / "АрхивироватьДрафт.os"
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            context = {
                "MECHEL_API_URL": f"http://127.0.0.1:{server.server_port}/hs/",
                "MECHEL_API_TRANSPORT": "http",
                "MECHEL_API_TOKEN": token,
                "MECHEL_RESTORE_TARGET": base,
                "MECHEL_SETTINGS_FILE": str(settings),
                "MECHEL_LOCK_BUILD_NUMBER": "42",
                "BUILD_NUMBER": "43",
                "JOB_NAME": "draft-test",
                "MECHEL_LOG_LEVEL": "DEBUG",
            }
            run(script, "check", context | {"MECHEL_RESTORE_TARGET": "local:1541|OTHER_DRAFT"}, success=False)
            run(script, "check", context)
            assert not posts and not queries

            failure = run(script, "backup", context, success=False)
            assert "API code=8" in failure
            request = agent / "backup-request.json"
            saved = json.loads(request.read_text(encoding="utf-8"))
            assert saved["filename"] == filename
            assert posts == [{"token": token, "infobase": base, "path": directory, "comment": comment}]
            resumed = run(script, "backup", context, timeout=50)
            assert "Бэкап еще выполняется" in resumed and "подтвердил готовность" in resumed
            assert len(posts) == 1
            assert queries == [{"token": [token], "infobase": [base], "filename": [filename], "comment": [comment]}] * 3
            assert token not in failure + resumed + (agent / "backup-draft.log").read_text(encoding="utf-8-sig")

            request.rename(agent / "completed-backup.json")
            marker = agent / "backup-request.json.pending"
            marker.unlink()
            filename_result = ""
            run(script, "backup", context, success=False)
            assert marker.is_file() and len(posts) == 2
            blocked = run(script, "backup", context, success=False)
            assert "Исход отправки заявки" in blocked and len(posts) == 2
        finally:
            server.shutdown()
            thread.join()
    print("PASS draft backup: allowlist, one POST, polling 0/1, resume, lost response and masking")


def verify_work_report(run, scripts, agent):
    def git(*args, environment=None):
        return subprocess.run(["git", *args], cwd=agent, check=True, capture_output=True,
                              encoding="utf-8", env=os.environ | (environment or {})).stdout.strip()

    git("init", "-q", "-b", "develop")
    git("config", "user.name", "Автор")
    git("config", "user.email", "author@example.test")
    git("config", "merge.log", "false")
    git("commit", "-q", "--allow-empty", "-m", "Начало")
    baseline = git("rev-parse", "HEAD")
    git("switch", "-q", "-c", "feature")
    (agent / "feature.txt").write_text("work", encoding="utf-8")
    git("add", "feature.txt")
    git("commit", "-qm", "Работа внутри ветки")
    git("switch", "-q", "develop")
    title = 'Согласовать "Договор" & проверить сумму'
    git("merge", "--no-ff", "feature", "-m", "Merge branch 'feature' into 'develop'",
        "-m", f"{title}\n\ne1cib/data/Work\nhttps://example.test/mr/124\nCo-authored-by: Соавтор <coauthor@example.test>")
    merged = git("rev-parse", "HEAD")
    git("commit", "-q", "--allow-empty", "-m", "Прямой коммит в develop")
    message = agent / "direct-message.txt"
    message.write_text("Еще один прямой коммит\n\n" + "Описание изменения\n" * 10000, encoding="utf-8")
    git("commit", "-q", "--allow-empty", "-F", str(message))
    git("revert", "--no-edit", "-m", "1", merged)
    head = git("rev-parse", "HEAD")
    expected = [
        {"title": "**Работа отменена: feature**",
         "sppr": "", "author": "Автор", "gitlab": ""},
        {"title": f"**{title}**", "sppr": "e1cib/data/Work", "author": "Соавтор", "gitlab": "https://example.test/mr/124"},
    ]
    report = agent / "reports & archived %" / "commits.json"
    artifact = agent / "jenkins-artifacts" / "commits.json"
    script = scripts / "ПодготовитьСообщениеОСборке.os"
    context = {"MECHEL_ERP_COMMIT": head, "MECHEL_REPORT_BASELINE": baseline, "MECHEL_REPORT_FILE": str(report),
               "MECHEL_REPORT_ARTIFACT": str(artifact)}
    run(script, "", context)
    actual = json.loads(report.read_text(encoding="utf-8"))
    assert actual == expected, actual
    assert artifact.read_bytes() == report.read_bytes()
    old_report = report.read_bytes()
    run(script, "", context | {"MECHEL_REPORT_BASELINE": "a" * 40}, success=False)
    assert report.read_bytes() == old_report
    first_date = str(int(time.time()) - 3600)
    run(script, "", context | {"MECHEL_REPORT_BASELINE": "", "MECHEL_REPORT_SINCE": first_date})
    assert json.loads(report.read_text(encoding="utf-8")) == expected
    # Jenkins withEnv removes variables assigned empty strings. Exercise an absent baseline as well.
    original = os.environ.pop("MECHEL_REPORT_BASELINE", None)
    try:
        fallback = {key: value for key, value in context.items() if key != "MECHEL_REPORT_BASELINE"}
        run(script, "", fallback | {"MECHEL_REPORT_SINCE": first_date})
        assert json.loads(report.read_text(encoding="utf-8")) == expected
        old_report = report.read_bytes()
        failure = run(script, "", fallback | {"MECHEL_REPORT_SINCE": ""}, success=False)
        assert "MECHEL_REPORT_SINCE" in failure
        assert report.read_bytes() == old_report
    finally:
        if original is not None:
            os.environ["MECHEL_REPORT_BASELINE"] = original
    run(script, "", context | {"MECHEL_REPORT_BASELINE": head})
    assert json.loads(report.read_text(encoding="utf-8")) == []
    assert sorted(path.name for path in report.parent.iterdir()) == ["commits.json"]

    git("branch", "-D", "feature")
    samples = """
feature/5704_5720_5717: Общее название

### Проверки выполнены по следующему списку полностью
- [x] Код отформатирован
- [ ] Выполнена проверка расширения

feature/5704: Документ
e1cib/data/Справочник.ЗадачиПроцесса?ref=1
*Исправлена форма
feature/5720: Отражение начисления
e1cib/data/Справочник.ТехническиеПроекты?ref=2
- Исправлены проводки
feature/5717: Движения документа
e1cib/data/Справочник.ЗадачиПроцесса?ref=3
e1cib/data/Справочник.ЗадачиПроцесса?ref=4
### Общие изменения
* Оптимизация
Co-authored-by: Первый Автор <first@example.test>
Co-authored-by: Второй Автор <second@example.test>
https://example.test/merge_requests/12280
"""
    git("switch", "-q", "-c", "feature/5704_5720_5717")
    git("commit", "-q", "--allow-empty", "-m", "Работы внутри ветки")
    git("switch", "-q", "develop")
    git("merge", "--no-ff", "feature/5704_5720_5717", "-m",
        "Merge branch 'feature/5704_5720_5717' into 'develop'", "-m", samples)
    group = git("rev-parse", "HEAD")
    run(script, "", context | {"MECHEL_REPORT_BASELINE": head, "MECHEL_ERP_COMMIT": group})
    actual = json.loads(report.read_text(encoding="utf-8"))
    assert [work["title"] for work in actual] == [
        "**feature/5704: Документ**", "**feature/5720: Отражение начисления**", "**feature/5717: Движения документа**"
    ], actual
    assert [work["sppr"][-1] for work in actual] == ["1", "2", "3"]
    assert [work["changes"] for work in actual] == [
        ["Исправлена форма", "Оптимизация"], ["Исправлены проводки", "Оптимизация"], ["Оптимизация"]
    ], actual
    assert actual[2]["spprLinks"] == ["e1cib/data/Справочник.ЗадачиПроцесса?ref=4"]
    assert all(work["author"] == "Первый Автор, Второй Автор" for work in actual)
    assert all(work["gitlab"] == "https://example.test/merge_requests/12280" for work in actual)
    git("switch", "-q", "-c", "fix/12001_12002")
    git("commit", "-q", "--allow-empty", "-m", "Работа без полного описания")
    git("switch", "-q", "develop")
    git("merge", "--no-ff", "fix/12001_12002", "-m", "Merge branch 'fix/12001_12002' into 'develop'",
        "-m", "fix/12001: Исправление без ссылки")
    run(script, "", context | {"MECHEL_REPORT_BASELINE": group, "MECHEL_ERP_COMMIT": git("rev-parse", "HEAD")})
    actual = json.loads(report.read_text(encoding="utf-8"))
    assert [work["title"] for work in actual] == ["**fix/12001: Исправление без ссылки**", "**fix/12002**"], actual
    assert all(work["sppr"] == "" and work["author"] == "Автор" for work in actual)
    assert sorted(path.name for path in report.parent.iterdir()) == ["commits.json"]

    # Old work commits can be merged today. Only integration into develop matters.
    before_daily_merges = git("rev-parse", "HEAD")
    old_date = "2020-01-01T10:00:00+00:00"
    old_dates = {"GIT_AUTHOR_DATE": old_date, "GIT_COMMITTER_DATE": old_date}
    for number in range(5581, 5591):
        branch = f"feature/{number}"
        git("switch", "-q", "-c", branch)
        git("commit", "-q", "--allow-empty", "-m", "Старая работа в ветке", environment=old_dates)
        git("switch", "-q", "develop")
        git("merge", "--no-ff", branch, "-m", f"Merge branch '{branch}' into 'develop'",
            "-m", f"{branch}: Работа {number}\nhttp://example.test/mechel/erp/-/merge_requests/{number}")
    git("commit", "-q", "--allow-empty", "-m", "feature/5599: Squash merge", "-m",
        "See merge request mechel/erp!12274")
    git("commit", "-q", "--allow-empty", "-m", "Прямой коммит со старой датой", environment=old_dates)
    daily_head = git("rev-parse", "HEAD")
    daily_context = context | {"MECHEL_ERP_COMMIT": daily_head, "MECHEL_GIT_URL": "http://example.test/mechel/erp.git"}
    run(script, "", daily_context | {"MECHEL_REPORT_BASELINE": before_daily_merges})
    actual = json.loads(report.read_text(encoding="utf-8"))
    assert len(actual) == 11, actual
    assert actual[0]["title"] == "**feature/5599: Squash merge**"
    assert actual[0]["gitlab"] == "http://example.test/mechel/erp/-/merge_requests/12274"
    assert [work["title"].split(":")[0] for work in actual[1:]] == [
        f"**feature/{number}" for number in reversed(range(5581, 5591))]
    assert all(work["gitlab"].endswith(str(number)) for work, number in zip(actual[1:], reversed(range(5581, 5591))))
    assert artifact.read_bytes() == report.read_bytes()
    run(script, "", daily_context | {"MECHEL_REPORT_BASELINE": "", "MECHEL_REPORT_SINCE": first_date})
    filtered = json.loads(report.read_text(encoding="utf-8"))
    assert filtered[:11] == actual
    failed_destination = agent / "blocked-publication"
    failed_destination.mkdir()
    run(script, "", daily_context | {"MECHEL_REPORT_BASELINE": before_daily_merges,
                                    "MECHEL_REPORT_FILE": str(failed_destination)}, success=False)
    assert json.loads(artifact.read_text(encoding="utf-8")) == actual
    print("PASS work report: merged works by integration, old branch commits, squash MR, legacy JSON, artifact on publishing failure")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oscript", default="oscript")
    parser.add_argument("--library-root", type=Path, help="System packages when testing a portable OneScript")
    args = parser.parse_args()
    base = Path(__file__).resolve().parents[3]
    with tempfile.TemporaryDirectory(prefix="mechel-nightly-test-") as folder:
        agent = Path(folder)
        scripts = agent / "installed scripts"
        scripts.mkdir()
        source_lib = base / "Библиотека" / "mechel"
        packages = agent / "relocated library"
        installed = packages / "mechel"
        for name in ("api", "src"):
            shutil.copytree(source_lib / name, installed / name)
        shutil.copy2(source_lib / "package-loader.os", installed)
        shutil.copy2(base / "Скрипты" / "ПодготовкаИБ" / "БлокировкаИБ.os", scripts)
        shutil.copy2(base / "Скрипты" / "НочнаяСборкаERP" / "ПодготовитьФайлыОбновления.os", scripts)
        shutil.copy2(base / "Скрипты" / "НочнаяСборкаERP" / "АрхивироватьДрафт.os", scripts)
        shutil.copy2(base / "Скрипты" / "НочнаяСборкаERP" / "ПодготовитьСообщениеОСборке.os", scripts)
        snapshot = agent / "settings snapshot"
        snapshot.mkdir()
        system_config = f"lib.system = {args.library_root.resolve()}\n" if args.library_root else ""
        (snapshot / "oscript.cfg").write_text(system_config + f"lib.additional = {packages}\n", encoding="utf-8")
        launcher = snapshot / "run.os"
        launcher.write_text('ЗагрузитьСценарий(ПолучитьПеременнуюСреды("MECHEL_ENTRY_SCRIPT"));\n', encoding="utf-8")

        def run(script, action, values, success=True, timeout=20):
            result = subprocess.run(
                [args.oscript, "-encoding=utf-8", str(launcher), action],
                env=os.environ | values | {"MECHEL_ENTRY_SCRIPT": str(script)},
                cwd=agent,
                capture_output=True,
                encoding="utf-8",
                timeout=timeout,
            )
            output = result.stdout + result.stderr
            assert (result.returncode == 0) == success, output
            return output

        verify_bundles(run, scripts, agent)
        verify_locks(run, scripts)
        verify_backup(run, scripts, agent)
        verify_work_report(run, scripts, agent)


if __name__ == "__main__":
    main()
