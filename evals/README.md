# Benchmarks

[Home](../README.md) · [简体中文](README.zh-CN.md) · [Architecture](../docs/ARCHITECTURE.md)

The built-in suite covers return deadlines, free shipping at a price threshold, and quantity handling across two Java classes. The cases below use real defects from FastCSV.

## FastCSV cases

Each case carries FastCSV's full `lib/src/main/java` at the commit before the fix. A small Maven project compiles that snapshot. The JUnit checks in this directory are written for these cases. The published upstream fixes passed the same checks in a separate control run.

| Case | What went wrong | Before the fix | Upstream fix |
| --- | --- | --- | --- |
| [`fastcsv-quote-eof`](fastcsv-quote-eof/case.json) | An escaped quote at the end of a tolerated unclosed field could disappear. | [914d6ed](https://github.com/osiegmar/FastCSV/tree/914d6ed1836223a028d8ba3e726bf5460b23a2d2/lib/src/main/java) | [35fc587](https://github.com/osiegmar/FastCSV/commit/35fc5875cd3dfd716dd45bca079b81cf622cb153) |
| [`fastcsv-skip-eof`](fastcsv-skip-eof/case.json) | A skipped final line without a newline could be returned again. | [efc1633](https://github.com/osiegmar/FastCSV/tree/efc163346b09ed5fafc7b958d19d220f403b485a/lib/src/main/java) | [be02dab](https://github.com/osiegmar/FastCSV/commit/be02dabe7bade7d83257be93370d5cb4d285a53d) |

Each case has two defect checks and three regression checks. The final suite includes the hidden files. The model sees the pre-fix snapshot, editable paths, task description, and visible test results.

## Recorded runs

Model `deepseek-flash`. Each row reports a single run or one pass through the suite.

| Run | Turn limit | Result | FAIL_TO_PASS | PASS_TO_PASS |
| --- | ---: | --- | ---: | ---: |
| Built-in suite | 8 | 3/3 tasks | 6/6 | 13/13 |
| FastCSV quote at EOF | 12 | Passed on turn 9 | 2/2 | 3/3 |
| FastCSV skip at EOF | 12 | Turn limit reached before a patch was produced | — | — |
| FastCSV skip at EOF, separate retry | 16 | Passed on turn 13 | 2/2 | 3/3 |

Under a shared 12-turn budget the FastCSV result is **1/2 tasks**. Test-level ratios cover runs that reached candidate scoring. These five tasks are a small evaluation set.

## Reproduce

Build the test image and configure a compatible model provider as described in the [main README](../README.md). From the repository root:

```sh
python -m java_patchgate_harness benchmark --provider openai
python -m java_patchgate_harness benchmark --task evals/fastcsv-quote-eof/case.json --task evals/fastcsv-skip-eof/case.json --provider openai --max-turns 12 --out runs/fastcsv
python -m java_patchgate_harness run --task evals/fastcsv-skip-eof/case.json --provider openai --max-turns 16 --out runs/fastcsv-retry
```

The CLI prints the report location. Keep the per-case `report.md`, Maven logs, and `patch.diff` together when reviewing a run.
