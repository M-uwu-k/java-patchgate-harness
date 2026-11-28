# JavaPatchGate Harness

English · [简体中文](README.zh-CN.md) · [Architecture](docs/ARCHITECTURE.md) · [Benchmarks](evals/README.md)

A repair run starts with a failing JUnit test and ends with a patch you can inspect. Give JavaPatchGate a small Java/Maven project, a defect description, and the tests that reproduce it. The agent searches and edits a local snapshot. A fresh Docker run decides whether the patch fixed the defect and preserved the existing behavior.

One of the included cases comes from FastCSV. After an unsuccessful search with `skipLines`, a final line without a newline could appear again as a record. The evaluation checks that case alongside normal skipping and successful matches. [Source snapshots and results](evals/README.md)

## Run the demo

From the repository root, with Python 3.10+ and Docker running. The image bundles JDK 21 and caches the Maven dependencies used by the demo.

```sh
docker build -t java-patchgate-harness-maven:local .
python -m java_patchgate_harness run --case cart-total
```

The default provider applies a scripted edit. Maven and JUnit run normally, so this is a quick way to check the harness with no API key. Use `python -m java_patchgate_harness list` to see the available cases, or run `benchmark` to run all three.

<details>
<summary>Alternative base image</summary>

If Docker Hub is unreachable, build from the public ECR mirror.

```sh
docker build --build-arg MAVEN_BASE=public.ecr.aws/docker/library/maven:3.9.11-eclipse-temurin-21 -t java-patchgate-harness-maven:local .
```

</details>

## Run with a model

Copy [`.env.example`](.env.example) to `.env` and set `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `OPENAI_MODEL`. The URL points to the provider's API base. The provider must support the Responses API and function calling. Shell variables take precedence over the file. `--model` and `--env-file` let you override the model or choose a different file.

```sh
python -m java_patchgate_harness run --case cart-total --provider openai
python -m java_patchgate_harness benchmark --provider openai --repeat 2
```

The Python process sends the task and tool output to the model provider. Maven runs in a network-disabled container. The repository ignores `.env` and writes run output under `runs/` by default.

## Read the result

The CLI prints the path to `report.md`. That directory also holds the Maven logs, `trace.jsonl`, and a machine-readable `summary.json`.

| Check | What it measures |
| --- | --- |
| `FAIL_TO_PASS` | The tests that reproduced the defect now pass. |
| `PASS_TO_PASS` | The tests that passed before the change still pass. |
| `patch.diff` | The accepted patch, available after the full suite passes. |

In the recorded DeepSeek Flash run, the three built-in tasks passed. On the two FastCSV cases, one passed within 12 model turns. The other passed in a separate run on turn 13 with a 16-turn budget. The [benchmark notes](evals/README.md) give the individual outcomes and the commands to reproduce them.

## Bring a case

Start from [a built-in case file](java_patchgate_harness/fixtures/cart-total/case.json). Set `project` relative to the case file and list the failing JUnit IDs as `package.Class#method`. Use `editable_files` to tell the agent which production files it may edit. The current workspace format covers a single Maven module with a root `pom.xml` and standard Java source and test trees.

```sh
python -m java_patchgate_harness run --task path/to/case.json --provider openai
```

See [Architecture](docs/ARCHITECTURE.md) for the test layout, tool limits, and Docker runner. Run the Python tests with `python -m unittest discover -s tests -v`.

## References

- Evaluation design and run evidence. [duchenyang-stu/repoharness](https://github.com/duchenyang-stu/repoharness/blob/main/docs/eval-design.md) · [Conradgui/repo-harness](https://github.com/Conradgui/repo-harness#readme)
- The two FastCSV source snapshots retain their upstream MIT license. [Provenance](evals/README.md)
