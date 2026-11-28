from collections import Counter
import json
from pathlib import Path


def test_counts(result: dict) -> tuple[tuple[int, int], tuple[int, int]] | None:
    verdict = result.get("verification")
    if verdict is None:
        return None
    return (
        (len(verdict["fail_to_pass"]), len(result["expected_failures"])),
        (len(verdict["pass_to_pass"]), sum(status == "passed" for status in result["baseline"]["tests"].values())),
    )


def write_run_report(folder: Path, result: dict) -> None:
    lines = [
        f'# {_text(result["title"])}',
        "",
        f'- Result: **{result["status"]}** ({result["outcome"]})',
        f'- Provider: {result["provider"]} / {_text(result["model"])}',
        f'- Model completion: {result["model_status"]}',
        f'- Runner: {result["runner"]}',
        f'- Snapshot SHA-256: {result.get("snapshot_sha256", "not captured")}',
        f'- Hidden test files: {result["hidden_test_files"]}',
        f'- Tokens: {result["input_tokens"]} input / {result["output_tokens"]} output',
        f'- Duration: {result["duration_ms"] / 1000:.2f} s',
    ]
    if counts := test_counts(result):
        lines.extend((f"- FAIL_TO_PASS: {_fraction(counts[0])}", f"- PASS_TO_PASS: {_fraction(counts[1])}"))
    problems = list(result.get("verification", {}).get("problems", []))
    for key in ("error", "model_error"):
        if result.get(key) and result[key] not in problems:
            problems.append(result[key])
    if problems:
        lines.extend(("", "## Diagnostics", "", *(f"- {_text(item)}" for item in problems)))
    lines.extend(("", "## Artifacts", ""))
    names = ("baseline-visible.log", "baseline.log", "candidate.log", "patch.diff",
             "candidate.diff", "trace.jsonl", "summary.json")
    lines.extend(f"- [{name}]({name})" for name in names if (folder / name).is_file())
    (folder / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_benchmark(destination: Path, results: list[dict], repeat: int) -> dict:
    counts = [pair for result in results if (pair := test_counts(result)) is not None]
    fail_to_pass = (sum(item[0][0] for item in counts), sum(item[0][1] for item in counts))
    pass_to_pass = (sum(item[1][0] for item in counts), sum(item[1][1] for item in counts))
    report = {
        "verified": sum(item["status"] == "verified" for item in results),
        "total": len(results),
        "scored_runs": len(counts),
        "repeat": repeat,
        "provider": results[0]["provider"],
        "model": results[0]["model"],
        "outcomes": dict(Counter(item["outcome"] for item in results)),
        "model_incomplete": sum(item["model_status"] == "error" for item in results),
        "fail_to_pass": dict(zip(("passed", "total"), fail_to_pass)),
        "pass_to_pass": dict(zip(("passed", "total"), pass_to_pass)),
        "input_tokens": sum(item["input_tokens"] for item in results),
        "output_tokens": sum(item["output_tokens"] for item in results),
        "duration_ms": sum(item["duration_ms"] for item in results),
        "cases": [
            {key: item[key] for key in ("case", "status", "outcome", "model_status", "artifact_dir", "round")}
            | {"id": item["case"]}
            for item in results
        ],
    }
    destination.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    lines = [
        "# Benchmark",
        "",
        f'- Provider: {report["provider"]} / {_text(report["model"])}',
        f'- Verified runs: {report["verified"]}/{report["total"]}',
        f'- Runs with baseline and candidate scores: {report["scored_runs"]}/{report["total"]}',
        f'- Model runs ending with errors: {report["model_incomplete"]}',
        f'- FAIL_TO_PASS: {_fraction(fail_to_pass)}',
        f'- PASS_TO_PASS: {_fraction(pass_to_pass)}',
        f'- Tokens: {report["input_tokens"]} input / {report["output_tokens"]} output',
        f'- Combined run time: {report["duration_ms"] / 1000:.2f} s',
        "",
        "| Round | Case | Result | Cause | Report |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in results:
        label = Path(item["artifact_dir"]).name
        lines.append(f'| {item["round"]} | {item["case"]} | {item["status"]} | {item["outcome"]} '
                     f'| [Evidence]({label}/report.md) |')
    destination.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def _text(value: str) -> str:
    return " ".join(value.splitlines()).replace("<", "&lt;").replace(">", "&gt;")


def _fraction(counts: tuple[int, int]) -> str:
    return f"{counts[0]}/{counts[1]}" if counts[1] else "N/A"
