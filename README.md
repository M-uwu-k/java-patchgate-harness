# JavaPatchGate Harness

JavaPatchGate Harness 接收可复现的 Java / Maven 功能缺陷，在独立副本中生成补丁，再用 JUnit 验收。只有预期失败的测试变为通过、原本通过的测试全部保留、且 Maven 测试命令成功时，才导出 `patch.diff`。

## 运行

需要 Python 3.10+ 和 Docker。使用 Docker Desktop 时请选择 Linux 容器。Python 侧只依赖标准库。以下命令在项目根目录运行。本机已有镜像时可以直接运行后面两条命令。

```powershell
docker build --tag java-patchgate-harness-maven:local .
python -m java_patchgate_harness list
python -m java_patchgate_harness benchmark
```

Docker Hub 连接失败时，可以用同一 Maven 基础镜像的 Amazon ECR Public 分发地址。

```powershell
docker build --build-arg MAVEN_BASE=public.ecr.aws/docker/library/maven:3.9.11-eclipse-temurin-21 --tag java-patchgate-harness-maven:local .
```

默认脚本模式固定生成候选补丁，使用真实离线 Maven/JUnit 测试，不需要 API Key。内置样例是退货期限、免邮金额门槛和购物车多件商品小计。其中购物车汇总委托给商品行，是一个多文件定位样例。

如果只想通过本机 JDK 21 和 Maven 演示，可以先在任一内置样例目录运行 `mvn -B -ntp test` 预热 Maven 缓存。此时业务断言应失败。再从项目根目录运行 `python -m java_patchgate_harness benchmark --runner host`。本机模式仅支持内置脚本用例。

## 配置真实模型

在项目根目录复制模板，再用编辑器填入自己的 API Key。

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

```dotenv
OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-5-mini
```

也可以直接设置 PowerShell 环境变量。环境变量优先于 `.env`，命令行的 `--model` 可以覆盖配置的模型名。`--env-file` 可指定显式路径。项目已忽略 `.env` 和 `.env.*`，模板可以一起提交。`OPENAI_BASE_URL` 填版本根路径，服务端须支持 OpenAI Responses API 及函数调用。

```powershell
python -m java_patchgate_harness run --case return-window --provider openai
python -m java_patchgate_harness benchmark --provider openai --repeat 2
python -m java_patchgate_harness benchmark --provider openai --case cart-total --repeat 2
```

真实模型模式由宿主机发送任务和模型请求读取的可见源码片段。密钥只由宿主机用来调用 API。Maven 仍在关闭网络的 Docker 容器运行，使用镜像内预热的依赖。

## 验收方式

1. **复现。** 先运行可见基线，再运行加入隐藏测试的完整基线。必须复现任务配置里的预期失败，也必须保留可见基线的测试结果。
2. **修复。** 模型能按关键词搜索可见源码（返回文件和行号）、读取片段、替换生产 Java 文件中的一处文本，以及试跑可见测试。所有修改限定在任务的可编辑文件清单，单个补丁最多增删 80 行。
3. **独立验收。** 在全新副本中运行完整套件。隐藏测试不进入模型可访问的文件列表、源码搜索、试跑和提示词。测试缺失、跳过或失败都会阻止导出通过补丁。
4. **记录。** 每题输出 `report.md`、`summary.json`、测试日志、`trace.jsonl` 和补丁。批量报告汇总任务通过数、FAIL_TO_PASS、PASS_TO_PASS、错误原因、模型中断数、Token 与耗时。模型中断后如果已有候选补丁，独立评分仍会验收该补丁，报告分别记录模型状态和补丁结果。

容器以非 root 身份运行，关闭网络，使用只读输入、临时工作区和资源限制。评测采用模型可见套件与最终验收套件分离的方式，并生成可审查的运行证据。 [评测设计参考](https://github.com/duchenyang-stu/repoharness/blob/main/docs/eval-design.md) · [运行证据参考](https://github.com/Conradgui/repo-harness#readme)

## 已验证的结果

- 无密钥演示覆盖 3 个内置 Java 样例，其中含多文件定位用例。
- 使用 DeepSeek Flash 实测内置集通过 3/3，FAIL_TO_PASS 6/6，PASS_TO_PASS 13/13。
- FastCSV 两条真实缺陷在每题 12 轮预算下通过 1/2。剩余任务在 16 轮上限的独立复跑中，于第 13 轮完成并通过验收。两题分别有 2 个修复测试和 3 个回归测试。
- FastCSV 的生产代码固定到修复前提交。评测采用自编 JUnit 测试与 Maven 包装，覆盖范围详见 [FastCSV 评测说明](evals/README.md)。

## 本地任务格式

参考 `java_patchgate_harness/fixtures/return-window/case.json`。`project` 相对于任务描述文件定位，测试 ID 使用 `包名.类名#方法名`。`expected_failures` 是可见的复现用例。`hidden_tests` 列出隐藏 Java 文件在验收项目里的 `src/test/java/...` 路径，实际文件存放在描述文件旁的 `hidden/` 目录下，同名文件不可覆盖可见测试。`hidden_expected_failures` 可列出额外预期失败的隐藏测试，也可省略以只加回归测试。

```powershell
python -m java_patchgate_harness run --task .\evals\my-case\case.json --provider openai
python -m java_patchgate_harness benchmark --task .\evals\my-case\case.json --provider openai --repeat 2
```

首版适用于单模块、使用 Maven 和 Java 源码的项目。额外依赖需预热到可信测试镜像的 `/opt/m2`，复用测试入口，通过 `--image` 指定。内置样例是自编任务，真实 Issue 评测应使用固定版本的源码和回归套件。

两个真实仓库用例的来源、固定提交和运行方式见 [FastCSV 评测说明](evals/README.md)。

## 项目测试

```powershell
python -m unittest discover -s tests -v
$env:JAVA_PATCHGATE_TEST_DOCKER = '1'
python -m unittest discover -s tests -v
Remove-Item Env:JAVA_PATCHGATE_TEST_DOCKER
```

第二组用本地 HTTP 桩模拟模型回包，并启动真实 Docker/Maven 流程。它验证模型配置读取、多轮调用、试跑可见测试和独立验收隐藏测试。
