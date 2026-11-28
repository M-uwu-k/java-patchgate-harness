from dataclasses import asdict
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from time import monotonic
from uuid import uuid4

from .agent import OpenAIModel, scripted_repair
from .cases import Case, Edit, HarnessError
from .maven import Maven, Suite
from .reports import write_run_report
from .verify import validate_baseline, verify
from .workspace import Workspace


def _json(data) -> str:
    return json.dumps(data, ensure_ascii=False)


class Journal:
    def __init__(self, folder: Path):
        self.folder = folder
        self.sequence = 0
        self.tokens = {"input_tokens": 0, "output_tokens": 0}

    def log(self, event: str, **data) -> None:
        self.sequence += 1
        if event == "model_turn":
            for key in self.tokens:
                value = data.get(key)
                if type(value) is int and value >= 0:
                    self.tokens[key] += value
        row = {"seq": self.sequence, "type": event, "at": datetime.now(timezone.utc).isoformat(), **data}
        with (self.folder / "trace.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(_json(row) + "\n")
            stream.flush()
            os.fsync(stream.fileno())


class Toolset:
    def __init__(self, workspace: Workspace, journal: Journal, maven: Maven, baseline: Suite, case: Case):
        self.workspace = workspace
        self.journal = journal
        self.maven = maven
        self.baseline = baseline
        self.case = case
        self.probes = 0

    def log(self, event: str, **data) -> None:
        self.journal.log(event, **data)

    def invoke(self, name: str, args: object, *, call_id: str | None = None) -> dict:
        supported = {"list_sources", "read_source", "search_source", "replace_source", "check_candidate"}
        tool = name if isinstance(name, str) and name in supported else "unknown"
        data = args if isinstance(args, dict) else {}
        source = data.get("path")
        started = monotonic()
        self.log("tool_requested", tool=tool, call_id=call_id,
                 path=source[:240] if isinstance(source, str) else None)
        try:
            if not isinstance(args, dict):
                raise HarnessError("Tool arguments must be a JSON object.")
            if tool == "list_sources" and not args:
                result = {"sources": self.workspace.list_sources(), "editable": sorted(self.workspace.editable)}
            elif tool == "read_source" and args.keys() == {"path", "first_line", "last_line"}:
                result = self.workspace.read(**args)
            elif tool == "search_source" and args.keys() == {"query"}:
                result = self.workspace.search(args["query"])
            elif tool == "replace_source" and args.keys() == {"path", "before", "after"}:
                self.workspace.replace(Edit(**args))
                result = {"updated": args["path"]}
            elif tool == "check_candidate" and not args:
                result = self._check_candidate()
            else:
                raise HarnessError("Unknown tool or invalid argument keys.")
        except (HarnessError, UnicodeError) as exc:
            result = {"error": str(exc)}
        self.log("tool_finished", tool=tool, call_id=call_id, ok="error" not in result,
                 elapsed_ms=round((monotonic() - started) * 1000))
        return result

    def _check_candidate(self) -> dict:
        if self.probes >= 3:
            raise HarnessError("The run can request at most three candidate checks.")
        if not self.workspace.patch():
            raise HarnessError("Submit a source change before testing the candidate.")
        self.probes += 1
        suite = self.maven.test(self.workspace, self.journal.folder / f"probe-{self.probes}.log")
        result = verify(self.baseline, suite, self.case.expected_failures)
        self.log("candidate_probe", number=self.probes, **suite.trace_data())
        return {"passed": result.passed, "problems": result.problems[:30]}


def run_case(case: Case, output: Path, maven: Maven, provider: OpenAIModel | None, max_turns: int,
             *, round_number: int = 1) -> dict:
    if maven.runner == "host" and (not case.built_in or provider is not None):
        raise HarnessError("Use the Docker runner for custom tasks and model-generated edits.")
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = output / f"{now}-{case.id}-{uuid4().hex[:8]}"
    folder.mkdir(parents=True, exist_ok=False)
    journal = Journal(folder)
    start = monotonic()
    hidden = bool(case.hidden_tests)
    summary = {"case": case.id, "title": case.title, "runner": maven.runner, "round": round_number,
               "provider": "openai" if provider else "scripted",
               "model": provider.model if provider else "scripted",
               "model_status": "not_started", "hidden_test_files": len(case.hidden_tests),
               "artifact_dir": str(folder.resolve()), "expected_failures": list(case.all_expected_failures)}
    journal.log("run_started", case=case.id, runner=maven.runner, provider=summary["provider"], round=round_number)
    outcome = "workspace_error"
    try:
        workspace = Workspace(case)
        summary["snapshot_sha256"] = workspace.fingerprint()
        outcome = "invalid_baseline"
        visible = maven.test(workspace, folder / ("baseline-visible.log" if hidden else "baseline.log"),
                             baseline=True)
        summary["visible_baseline"] = visible.trace_data()
        journal.log("visible_baseline_tested", **visible.trace_data())
        validate_baseline(visible, case.expected_failures)
        baseline = maven.test(workspace, folder / "baseline.log", baseline=True, include_hidden=True) if hidden else visible
        summary["baseline"] = baseline.trace_data()
        journal.log("baseline_tested", **baseline.trace_data())
        validate_baseline(baseline, case.all_expected_failures)
        if hidden and (not (baseline.tests.keys() - visible.tests.keys()) or
                       any(baseline.tests.get(name) != status for name, status in visible.tests.items())):
            raise HarnessError("Hidden baseline must add tests and preserve all visible test results.")

        tools = Toolset(workspace, journal, maven, visible, case)
        outcome = "model_error"
        try:
            if provider:
                provider.repair(case, visible, tools, max_turns)
            else:
                scripted_repair(case, tools)
            summary["model_status"] = "completed"
        except HarnessError as exc:
            summary.update(model_status="error", model_error=str(exc))
            journal.log("model_incomplete", error=str(exc))
        patch = workspace.patch()
        if not patch:
            outcome = "model_error" if summary["model_status"] == "error" else "no_patch"
            raise HarnessError(summary.get("model_error", "The agent did not produce a source change."))
        outcome = "verification_error"
        candidate = maven.test(workspace, folder / "candidate.log", include_hidden=hidden)
        journal.log("candidate_tested", **candidate.trace_data())
        result = verify(baseline, candidate, case.all_expected_failures)
        filename = "patch.diff" if result.passed else "candidate.diff"
        (folder / filename).write_bytes(patch)
        outcome = "passed" if result.passed else ("build_or_runner_failure" if candidate.error else "tests_failed")
        summary.update(status="verified" if result.passed else "rejected", outcome=outcome, diff=filename,
                       candidate=candidate.trace_data(), verification=asdict(result))
    except (HarnessError, OSError) as exc:
        summary.update(status="error", outcome=outcome, error=str(exc))
    summary.update(duration_ms=round((monotonic() - start) * 1000), **journal.tokens)
    journal.log("run_finished", status=summary["status"], duration_ms=summary["duration_ms"],
                error=summary.get("error"))
    (folder / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_run_report(folder, summary)
    return summary
