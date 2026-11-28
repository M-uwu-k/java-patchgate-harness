import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import replace
from threading import Thread
import unittest
from unittest.mock import patch

from java_patchgate_harness.agent import OpenAIModel
from java_patchgate_harness.cases import Edit, HarnessError, built_in_cases
from java_patchgate_harness.config import MODEL_KEYS, model_settings
from java_patchgate_harness.maven import Maven, Suite, read_surefire
from java_patchgate_harness.runner import run_case
from java_patchgate_harness.reports import write_benchmark
from java_patchgate_harness.verify import validate_baseline, verify
from java_patchgate_harness.workspace import Workspace

CASE = next(case for case in built_in_cases() if case.id == "return-window")
EDIT = CASE.scripted_edit
FAILED = CASE.expected_failures[0]
PASSING = "demo.ReturnWindowTest#beyondDeadline"
BASELINE = Suite({FAILED: "failed", PASSING: "passed"}, 1, 10)
HIDDEN_FAILURE = CASE.hidden_expected_failures[0]
HIDDEN_PASS = "demo.ReturnWindowHiddenTest#deliveryDayStillQualifies"


class WorkspaceTests(unittest.TestCase):
    def test_applies_patch_without_mutating_input(self):
        workspace = Workspace(CASE)
        original = (CASE.project / EDIT.path).read_bytes()
        workspace.replace(EDIT)
        with TemporaryDirectory() as temp:
            workspace.materialize(Path(temp) / "baseline", baseline=True)
            workspace.materialize(Path(temp) / "candidate")
            self.assertEqual((Path(temp) / "baseline" / EDIT.path).read_bytes(), original)
            self.assertIn(EDIT.after.encode(), (Path(temp) / "candidate" / EDIT.path).read_bytes())
        self.assertEqual((CASE.project / EDIT.path).read_bytes(), original)
        self.assertIn(f"diff --git a/{EDIT.path}".encode(), workspace.patch())

    def test_denies_edits_to_tests_and_paths_outside_workspace(self):
        workspace = Workspace(CASE)
        for path in ("../Escape.java", "src/test/java/demo/ReturnWindowTest.java", "pom.xml"):
            with self.subTest(path=path), self.assertRaises(HarnessError):
                workspace.replace(Edit(path, "old", "new"))
        self.assertEqual(workspace.patch(), b"")

    def test_hidden_files_are_only_materialized_for_verification(self):
        workspace = Workspace(CASE)
        hidden = CASE.hidden_tests[0]
        self.assertNotIn(hidden, workspace.list_sources())
        self.assertEqual(workspace.search("middleOfExtendedWindowStillQualifies")["matches"], [])
        with self.assertRaises(HarnessError):
            workspace.read(hidden, 1, 20)
        hits = workspace.search("canReturn")["matches"]
        self.assertTrue(any(item["path"] == EDIT.path and item["line"] > 1 for item in hits))
        with TemporaryDirectory() as temp:
            visible = Path(temp) / "visible"
            final = Path(temp) / "final"
            workspace.materialize(visible)
            workspace.materialize(final, include_hidden=True)
            self.assertFalse((visible / hidden).exists())
            self.assertTrue((final / hidden).is_file())

    def test_probe_replacement_cannot_skip_missing_text(self):
        workspace = Workspace(CASE)
        with self.assertRaisesRegex(HarnessError, "exactly once"):
            workspace.replace(Edit(EDIT.path, "imaginary source", "some code"))


class VerificationTests(unittest.TestCase):
    def test_rejects_disappearing_skipped_and_failing_regression_tests(self):
        validate_baseline(BASELINE, CASE.expected_failures)
        for tests in ({FAILED: "passed"}, {FAILED: "passed", PASSING: "skipped"},
                      {FAILED: "passed", PASSING: "failed"}):
            with self.subTest(tests=tests):
                self.assertFalse(verify(BASELINE, Suite(tests, 0, 10), CASE.expected_failures).passed)

    def test_accepts_required_transition(self):
        result = verify(BASELINE, Suite({FAILED: "passed", PASSING: "passed"}, 0, 10), CASE.expected_failures)
        self.assertTrue(result.passed)
        self.assertEqual(result.fail_to_pass, [FAILED])
        self.assertEqual(result.pass_to_pass, [PASSING])

    def test_rejects_baseline_that_did_not_reproduce_the_issue(self):
        with self.assertRaisesRegex(HarnessError, "Baseline failures differ"):
            validate_baseline(Suite({FAILED: "passed", PASSING: "passed"}, 0, 10), CASE.expected_failures)

    def test_parses_surefire_failure_error_and_skip(self):
        with TemporaryDirectory() as temp:
            report = Path(temp) / "TEST-Examples.xml"
            report.write_text("""
            <testsuite><testcase classname="Examples" name="pass"/>
              <testcase classname="Examples" name="fail"><failure/></testcase>
              <testcase classname="Examples" name="error"><error/></testcase>
              <testcase classname="Examples" name="skip"><skipped/></testcase></testsuite>
            """, encoding="utf-8")
            self.assertEqual(read_surefire(Path(temp)), {
                "Examples#pass": "passed", "Examples#fail": "failed",
                "Examples#error": "error", "Examples#skip": "skipped",
            })


class StubMaven:
    runner = "docker"

    def test(self, workspace, log_path, *, baseline=False, include_hidden=False):
        log_path.write_text("Stub Maven response.\n", encoding="utf-8")
        tests = dict(BASELINE.tests) if baseline else {FAILED: "passed", PASSING: "passed"}
        if not baseline:
            assert EDIT.after.encode() in workspace.patch()
        if include_hidden:
            tests.update({HIDDEN_FAILURE: "failed" if baseline else "passed", HIDDEN_PASS: "passed"})
        return Suite(tests, 1 if baseline else 0, 10)


class ResponsesFlowTests(unittest.TestCase):
    def test_tool_round_trip_and_independent_verification(self):
        requests: list[dict] = []
        responses = [
            _call("check", "list_sources", {}),
            _call("outside", "replace_source",
                  {"path": "src/test/java/demo/ReturnWindowTest.java", "before": "old", "after": "new"}),
            _call("change", "replace_source", {"path": EDIT.path, "before": EDIT.before, "after": EDIT.after}),
            _call("test", "check_candidate", {}),
            {"type": "message", "content": [{"type": "output_text", "text": "Candidate ready."}]},
        ]

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                index = len(requests)
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append({"path": self.path, "body": data})
                content = json.dumps({"status": "completed", "usage": {"input_tokens": 10, "output_tokens": 5},
                                      "output": [responses[index]]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *args):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server, TemporaryDirectory() as output:
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                env_path = Path(output) / ".env"
                env_path.write_text(f"OPENAI_API_KEY=test-key\nOPENAI_MODEL=test-model\n"
                                    f"OPENAI_BASE_URL=http://127.0.0.1:{server.server_port}/v1\n",
                                    encoding="utf-8")
                runner = Maven("docker", 90, "java-patchgate-harness-maven:local") if os.getenv(
                    "JAVA_PATCHGATE_TEST_DOCKER") == "1" else StubMaven()
                with patch.dict(os.environ):
                    for key in MODEL_KEYS:
                        os.environ.pop(key, None)
                    result = run_case(CASE, Path(output), runner, OpenAIModel(env_file=env_path), 6)
            finally:
                server.shutdown()
                thread.join(timeout=5)
            self.assertEqual(result["status"], "verified", result)
            self.assertEqual(result["input_tokens"], 50)
            self.assertEqual(result["output_tokens"], 25)
            self.assertEqual(requests[0]["path"], "/v1/responses")
            self.assertFalse(requests[0]["body"]["store"])
            self.assertEqual(requests[0]["body"]["model"], "test-model")
            self.assertNotIn("test-key", json.dumps(result))
            self.assertIn(HIDDEN_FAILURE, result["verification"]["fail_to_pass"])
            for request in requests:
                self.assertNotIn("ReturnWindowHiddenTest", json.dumps(request["body"]))
            previous = requests[2]["body"]["input"][-1]
            self.assertEqual(previous["call_id"], "outside")
            self.assertIn("error", json.loads(previous["output"]))
            self.assertEqual(requests[-1]["body"]["input"][-1]["call_id"], "test")
            self.assertTrue(json.loads(requests[-1]["body"]["input"][-1]["output"])["passed"])
            folder = Path(result["artifact_dir"])
            self.assertTrue((folder / "patch.diff").is_file())
            self.assertTrue((folder / "report.md").is_file())
            self.assertTrue((folder / "probe-1.log").is_file())
            events = [json.loads(line) for line in (folder / "trace.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([row["seq"] for row in events], list(range(1, len(events) + 1)))


class ConfigAndReportsTests(unittest.TestCase):
    def test_shell_and_cli_override_file(self):
        with TemporaryDirectory() as temp:
            config = Path(temp) / ".env"
            config.write_text("# no real credentials\nOPENAI_API_KEY='file-key'\nOPENAI_MODEL=file-model\n",
                              encoding="utf-8-sig")
            with patch.dict(os.environ, {"OPENAI_MODEL": "env-model", "OPENAI_API_KEY": "env-key"}, clear=True):
                self.assertEqual(model_settings(config)["OPENAI_API_KEY"], "env-key")
                self.assertEqual(OpenAIModel(env_file=config).model, "env-model")
                self.assertEqual(OpenAIModel("cli-model", config).model, "cli-model")

    def test_final_verification_scores_a_patch_even_if_model_disconnects(self):
        class Interrupted:
            model = "test-model"

            def repair(self, case, baseline, tools, max_turns):
                outcome = tools.invoke("replace_source", EDIT.__dict__)
                if "error" in outcome:
                    raise AssertionError(outcome)
                raise HarnessError("Simulated connection failure.")

        with TemporaryDirectory() as temp:
            path = Path(temp)
            result = run_case(CASE, path, StubMaven(), Interrupted(), 6, round_number=2)
            self.assertEqual(result["status"], "verified")
            self.assertEqual(result["model_status"], "error")
            self.assertEqual(result["round"], 2)
            stats = write_benchmark(path / "benchmark.json", [result], 1)
            self.assertEqual(stats["model_incomplete"], 1)
            self.assertEqual(stats["fail_to_pass"], {"passed": 2, "total": 2})
            self.assertTrue((path / "benchmark.md").is_file())

    def test_hidden_failure_blocks_patch_that_passes_visible_tests(self):
        class MissesHidden(StubMaven):
            def test(self, workspace, log_path, *, baseline=False, include_hidden=False):
                suite = super().test(workspace, log_path, baseline=baseline, include_hidden=include_hidden)
                if include_hidden and not baseline:
                    return replace(suite, tests=suite.tests | {HIDDEN_FAILURE: "failed"}, exit_code=1)
                return suite

        with TemporaryDirectory() as temp:
            result = run_case(CASE, Path(temp), MissesHidden(), None, 1)
            self.assertEqual(result["status"], "rejected")
            self.assertEqual(result["verification"]["fail_to_pass"], [FAILED])
            self.assertFalse((Path(result["artifact_dir"]) / "patch.diff").exists())


def _call(identifier: str, name: str, arguments: dict) -> dict:
    return {"type": "function_call", "name": name, "call_id": identifier,
            "arguments": json.dumps(arguments)}
