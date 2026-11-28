from dataclasses import dataclass

from .cases import HarnessError
from .maven import Suite


@dataclass(frozen=True)
class Verification:
    passed: bool
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    problems: list[str]


def validate_baseline(baseline: Suite, expected: tuple[str, ...]) -> None:
    if baseline.error:
        raise HarnessError(baseline.error)
    failures = {name for name, status in baseline.tests.items() if status == "failed"}
    if failures != set(expected) or baseline.exit_code != 1:
        expected_text = ", ".join(sorted(expected))
        actual_text = ", ".join(sorted(failures)) or "none"
        raise HarnessError(f"Baseline failures differ. Expected {expected_text}; got {actual_text}.")
    if any(status in {"skipped", "error"} for status in baseline.tests.values()):
        raise HarnessError("Baseline contains skipped tests or runtime test errors.")
    if "passed" not in baseline.tests.values():
        raise HarnessError("Baseline must include at least one passing regression test.")


def verify(baseline: Suite, candidate: Suite, expected: tuple[str, ...]) -> Verification:
    failed = sorted(expected)
    passing = sorted(name for name, status in baseline.tests.items() if status == "passed")
    repaired = [name for name in failed if candidate.tests.get(name) == "passed"]
    preserved = [name for name in passing if candidate.tests.get(name) == "passed"]
    problems: list[str] = []
    if candidate.error:
        problems.append(candidate.error)
    if candidate.exit_code != 0:
        problems.append(f"Maven exited with code {candidate.exit_code}.")
    for name in sorted(baseline.tests.keys() - candidate.tests.keys()):
        problems.append(f"Baseline test disappeared: {name}")
    for name in sorted(candidate.tests.keys() - baseline.tests.keys()):
        problems.append(f"Unexpected test added to execution: {name}")
    for name, status in sorted(candidate.tests.items()):
        if status != "passed":
            problems.append(f"{name}: {status}")
    return Verification(not problems and repaired == failed and preserved == passing,
                        repaired, preserved, problems)
