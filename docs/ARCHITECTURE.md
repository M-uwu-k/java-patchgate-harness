# Architecture

[Home](../README.md) · [简体中文](ARCHITECTURE.zh-CN.md) · [Benchmarks](../evals/README.md)

## A repair run

```mermaid
flowchart LR
    C["Case file and source"] --> S["Freeze the workspace"]
    S --> B["Run Maven baselines"]
    B --> A["Agent reads, edits and probes"]
    A --> V["Run the full suite in a fresh copy"]
    V --> G{"All required tests pass?"}
    G -->|Yes| P["patch.diff"]
    G -->|No| R["candidate.diff and report"]
```

The runner checks the baseline before it calls the model. It expects the declared failures, a passing regression test, and stable results for the visible tests when the hidden tests are added. A bad baseline ends the run before any repair attempt.

During repair the agent can list Java files, search for a literal string, read a line range, replace one exact occurrence, and probe the visible suite. The case limits edits to existing production files. A candidate may change up to 80 lines in the diff. The test runner materializes a new copy for every Maven invocation, including the final one.

The verifier reads Surefire XML and compares tests by class and method. A missing, skipped, failing, or unexpected test blocks acceptance. If the model stops after writing a candidate, the runner can still grade the patch and record the model error separately.

## Code map

| File | What to look for |
| --- | --- |
| [`cases.py`](../java_patchgate_harness/cases.py) | Load the case and validate source paths and JUnit IDs. |
| [`workspace.py`](../java_patchgate_harness/workspace.py) | Capture source, keep hidden tests separate, and export a unified diff. |
| [`agent.py`](../java_patchgate_harness/agent.py) | Scripted edits and the bounded Responses API tool loop. |
| [`runner.py`](../java_patchgate_harness/runner.py) | Baselines, dispatch, file edits, and the isolated final run. |
| [`maven.py`](../java_patchgate_harness/maven.py) · [`verify.py`](../java_patchgate_harness/verify.py) | Run Maven, parse Surefire XML, and decide the test outcome. |
| [`reports.py`](../java_patchgate_harness/reports.py) | Per-case reports and aggregate counts. |

## Workspace and test layout

The snapshot starts with `pom.xml` and the Java files under `src/main/java` and `src/test/java`. The limit is 150 files and 512 KiB. Pick a small, standalone Maven module for a new case.

- `expected_failures` lists the visible JUnit tests that reproduce the defect.
- `hidden_tests` lists paths relative to the test workspace, such as `src/test/java/demo/ExampleHiddenTest.java`. Put the actual file at that path under `hidden/` next to `case.json`. Hidden tests only enter the full baseline and the final candidate run. They are outside the agent's read, search, and probe tools.
- `hidden_expected_failures` lists any hidden tests that should fail before repair. Omit it when all hidden tests are regression checks.

The model runs on the host through the configured provider. Docker runs Maven as a non-root user with network disabled, a read-only input mount, a temporary workspace, and resource limits. The image build preloads Maven dependencies. For an additional dependency, prepare an image with the dependencies in `/opt/m2` and the same test entrypoint, then pass `--image`.

The `host` runner is available for the built-in scripted cases. Warm the dependencies with `mvn -B -ntp test` from a fixture directory, where one assertion is expected to fail. Then run `python -m java_patchgate_harness benchmark --runner host` from the repository root.

## Test the harness

```sh
python -m unittest discover -s tests -v
```

To run the integration path in Docker, set `JAVA_PATCHGATE_TEST_DOCKER=1` and run the same command. The test uses a local HTTP fixture for model replies and runs the actual Maven checks.
