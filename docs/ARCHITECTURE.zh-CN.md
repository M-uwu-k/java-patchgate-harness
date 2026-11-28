# 架构

[首页](../README.zh-CN.md) · [English](ARCHITECTURE.md) · [评测](../evals/README.zh-CN.md)

## 一次修复怎么跑

```mermaid
flowchart LR
    C["任务文件和源码"] --> S["保存工作区快照"]
    S --> B["运行 Maven 基线"]
    B --> A["Agent 读代码、修改和试跑"]
    A --> V["新副本运行完整套件"]
    V --> G{"要求的测试全部通过？"}
    G -->|通过| P["patch.diff"]
    G -->|拒绝| R["candidate.diff 和报告"]
```

Runner 在请求模型前先跑基线。已声明的缺陷要能复现，基线至少要有一个通过的回归测试。加入隐藏测试后，可见测试的结果也要一致。基线不符合这些条件，任务会停在修复前。

修复过程中，模型可以列出 Java 文件、按字面字符串搜索、按行读取、替换一处精确文本，以及试跑可见测试。可修改范围来自任务文件，只能改已有的生产源码，单个 diff 最多增删 80 行。每次 Maven 调用都会生成一个新副本，最终验收也一样。

验证器读取 Surefire XML，按类名和方法名核对用例。测试缺失、跳过、失败或出现意外用例，都会阻止补丁通过。如果模型写出补丁后中断，Runner 仍可独立验收，并在报告中记录模型中断。

## 代码从哪里读

| 文件 | 职责 |
| --- | --- |
| [`cases.py`](../java_patchgate_harness/cases.py) | 读取任务配置，检查路径和 JUnit 测试 ID。 |
| [`workspace.py`](../java_patchgate_harness/workspace.py) | 保存源码快照、隔离隐藏测试、导出 diff。 |
| [`agent.py`](../java_patchgate_harness/agent.py) | 脚本模式和带预算的 Responses API 工具调用。 |
| [`runner.py`](../java_patchgate_harness/runner.py) | 串起基线、工具、文件修改和独立验收。 |
| [`maven.py`](../java_patchgate_harness/maven.py) · [`verify.py`](../java_patchgate_harness/verify.py) | 执行 Maven、解析 Surefire XML、判定结果。 |
| [`reports.py`](../java_patchgate_harness/reports.py) | 生成单题报告和批量统计。 |

## 工作区和测试布局

快照包含根目录的 `pom.xml`，以及 `src/main/java`、`src/test/java` 下的 Java 文件。总上限为 150 个文件和 512 KiB。新增任务时，可以先选一个小型、可独立构建的 Maven 模块。

- `expected_failures` 声明可见的缺陷复现测试。
- `hidden_tests` 填验收工作区中的相对路径，例如 `src/test/java/demo/ExampleHiddenTest.java`。实际文件放在 `case.json` 旁的 `hidden/` 下，保留这段路径。它们只出现在完整基线和最终验收里，模型的读取、搜索和试跑工具都访问不到。
- `hidden_expected_failures` 声明修复前应该失败的隐藏测试。如果隐藏测试都用于检查回归，可以省略。

模型请求由宿主机发出。Docker 以非 root 身份运行 Maven，使用关闭的网络、只读输入挂载、临时工作区和资源限制。镜像构建时预热依赖。如果任务有额外依赖，可以在自定义镜像的 `/opt/m2` 里准备好，同时保留测试入口，再通过 `--image` 指定镜像。

只演示内置脚本用例时也可以用 `host`。先在任一用例目录运行 `mvn -B -ntp test` 预热本地依赖，预期有一个断言失败。然后回到仓库根目录运行 `python -m java_patchgate_harness benchmark --runner host`。

## 运行项目测试

```powershell
python -m unittest discover -s tests -v
```

要验证 Docker 集成链路，先设置 `$env:JAVA_PATCHGATE_TEST_DOCKER = '1'`，再运行同一条命令。这个测试使用本地 HTTP 桩模拟模型回包，并实际执行 Maven 验收。
