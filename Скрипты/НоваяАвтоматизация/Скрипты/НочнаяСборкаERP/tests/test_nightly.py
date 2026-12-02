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
    run(script, "publish", context, success=False)

    second = context | {"MECHEL_ARTIFACT_ID": "b" * 32}
    (output / "1Cv8.cf").write_bytes(b"second CF")
    (output / "Mechel.cfe").unlink()
    run(script, "publish", second, success=False)
    partial = share / "develop" / "nightly" / second["MECHEL_ARTIFACT_ID"]
    assert not (partial / "ready.txt").exists()
    run(script, "fetch", second, success=False)

    receiver = agent / "receiver"
    receiver.mkdir()
    run(script, "fetch", context | {"MECHEL_CONFIG_DIR": str(receiver), "MECHEL_FETCH_DRAFT_EPF": "true"})
    assert (receiver / "1Cv8.cf").read_bytes() == b"first CF"
    assert (receiver / "Mechel.cfe").read_bytes() == b"first CFE"
    assert (receiver / "fm_release_draft.epf").read_bytes() == b"first EPF"
    print("PASS nightly bundles: publish, collision, interrupted copy, fetch by exact identifier")


def verify_locks(run, scripts):
    block = {"SessionsLockEnabled": False, "LockScheduledJobs": False}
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
                block.update(data)
            else:
                assert action == "KillAllSessionsAndConnections"
                assert data["timeout"] == 30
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
            run(script, "unlock-with-jobs", context | {"BUILD_NUMBER": "43"})
            assert len(posts) == 2
            run(script, "unlock", context)
            assert block["SessionsLockEnabled"].lower() == "false"
            assert block["LockScheduledJobs"].lower() == "true"
            run(script, "lock-and-kick", context)
            run(script, "unlock-with-jobs", context)
            assert block["LockScheduledJobs"].lower() == "false"
        finally:
            server.shutdown()
            thread.join()
    print("PASS nightly locks: new session code, ownership, kill, two unlock modes")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oscript", default="oscript")
    args = parser.parse_args()
    base = Path(__file__).resolve().parents[3]
    with tempfile.TemporaryDirectory(prefix="mechel-nightly-test-") as folder:
        agent = Path(folder)
        scripts = agent / "api"
        scripts.mkdir()
        for name in ("api", "src"):
            shutil.copytree(base / "Библиотека" / "mechel" / name, agent / "lib" / "mechel" / name)
        shutil.copy2(base / "Скрипты" / "ПодготовкаИБ" / "БлокировкаИБ.os", scripts)
        shutil.copy2(base / "Скрипты" / "НочнаяСборкаERP" / "ПодготовитьФайлыОбновления.os", scripts)

        def run(script, action, values, success=True):
            result = subprocess.run(
                [args.oscript, "-encoding=utf-8", str(script), action],
                env=os.environ | values,
                cwd=agent,
                capture_output=True,
                encoding="utf-8",
                timeout=20,
            )
            output = result.stdout + result.stderr
            assert (result.returncode == 0) == success, output
            return output

        verify_bundles(run, scripts, agent)
        verify_locks(run, scripts)


if __name__ == "__main__":
    main()
