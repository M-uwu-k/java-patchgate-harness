import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
from uuid import uuid4

from .agent import OpenAIModel
from .cases import HarnessError, built_in_cases, load_case
from .maven import Maven
from .reports import test_counts, write_benchmark
from .runner import run_case

DEFAULT_IMAGE = "java-patchgate-harness-maven:local"


def run_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--runner", choices=["host", "docker"], default="docker")
    parser.add_argument("--image", default=DEFAULT_IMAGE)
    parser.add_argument("--timeout", type=int, default=90, help="Seconds per Maven invocation")
    parser.add_argument("--out", type=Path, default=Path("runs"), help="Run artifact directory")
    parser.add_argument("--provider", choices=["scripted", "openai"], default="scripted")
    parser.add_argument("--model", help="Responses model override (otherwise OPENAI_MODEL or gpt-5-mini)")
    parser.add_argument("--env-file", type=Path, help="Model configuration file (defaults to .env)")
    parser.add_argument("--max-turns", type=int, default=8)


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="Java/Maven functional repair and patch verification.")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="List built-in defect cases")
    run = commands.add_parser("run", help="Repair one case and validate its patch")
    target = run.add_mutually_exclusive_group(required=True)
    target.add_argument("--case", help="Built-in case id")
    target.add_argument("--task", type=Path, help="Local task descriptor JSON")
    run_options(run)

    benchmark = commands.add_parser("benchmark", help="Evaluate a case suite and aggregate results")
    selection = benchmark.add_mutually_exclusive_group()
    selection.add_argument("--case", action="append", help="Choose a built-in case (repeatable)")
    selection.add_argument("--task", type=Path, action="append", help="Local JSON task descriptor (repeatable)")
    benchmark.add_argument("--repeat", type=int, default=1, help="Number of independent rounds (1–5)")
    run_options(benchmark)
    return cli


def display(summary: dict) -> None:
    print(f"[{summary['status'].upper()}] {summary['case']} (round {summary['round']})")
    if counts := test_counts(summary):
        print(f"  FAIL_TO_PASS: {counts[0][0]}/{counts[0][1]}")
        print(f"  PASS_TO_PASS: {counts[1][0]}/{counts[1][1]}")
        for problem in summary["verification"]["problems"][:5]:
            print(f"  {problem}")
    if error := summary.get("error") or summary.get("model_error"):
        print(f"  {error}")
    print(f"  {Path(summary['artifact_dir']) / 'report.md'}")


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        cases = {case.id: case for case in built_in_cases()}
        if args.command == "list":
            for case in cases.values():
                print(f"{case.id:16} {case.title}")
            return 0
        if not 5 <= args.timeout <= 600:
            raise HarnessError("--timeout must be between 5 and 600 seconds.")
        if not 1 <= args.max_turns <= 16:
            raise HarnessError("--max-turns must be between 1 and 16.")
        if args.task and args.provider != "openai":
            raise HarnessError("Use --provider openai for custom tasks.")
        if args.provider == "openai" and args.runner != "docker":
            raise HarnessError("Use the Docker runner for custom tasks and model-generated edits.")

        benchmark = args.command == "benchmark"
        task_paths = (args.task if benchmark else [args.task]) if args.task else []
        ids = (args.case if benchmark else [args.case]) if args.case else []
        missing = [name for name in ids if name not in cases]
        if missing:
            raise HarnessError(f"Unknown case: {', '.join(missing)}. Use the list command.")
        if task_paths:
            chosen = [load_case(path) for path in task_paths]
        else:
            chosen = [cases[name] for name in ids] if ids else list(cases.values())
        if not chosen or len({item.id for item in chosen}) != len(chosen):
            raise HarnessError("Select at least one case and use unique task IDs.")

        repeat = args.repeat if benchmark else 1
        if not 1 <= repeat <= 5:
            raise HarnessError("--repeat must be between 1 and 5.")
        provider = OpenAIModel(args.model, args.env_file) if args.provider == "openai" else None
        maven = Maven(args.runner, args.timeout, args.image)
        if not benchmark:
            result = run_case(chosen[0], args.out, maven, provider, args.max_turns)
            display(result)
            return 0 if result["status"] == "verified" else 1

        results = []
        for round_number in range(1, repeat + 1):
            for case in chosen:
                result = run_case(case, args.out, maven, provider, args.max_turns, round_number=round_number)
                display(result)
                results.append(result)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        destination = args.out / f"benchmark-{stamp}-{uuid4().hex[:8]}.json"
        report = write_benchmark(destination, results, repeat)
        print(f"Verified {report['verified']}/{report['total']} | {destination.with_suffix('.md').resolve()}")
        return 0 if report["verified"] == report["total"] else 1
    except (HarnessError, OSError) as exc:
        print(f"JavaPatchGate Harness: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
