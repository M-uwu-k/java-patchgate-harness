# JavaPatchGate Harness

[English](README.md) · 简体中文 · [架构](docs/ARCHITECTURE.zh-CN.md) · [评测](evals/README.zh-CN.md)

给 JavaPatchGate 一个小型 Java/Maven 项目、一段缺陷描述和能复现问题的 JUnit 测试。Agent 在源码副本里定位问题、生成补丁。最后由 Docker 里的 Maven 重新运行测试，检查缺陷是否修好，以及旧行为有没有被改坏。

仓库里有一个 FastCSV 的真实例子。用 `skipLines` 查找不存在的行时，如果最后一行没有换行符，搜索失败后继续读取，已经跳过的末行可能又出现。评测既检查这个问题，也检查正常跳行和成功匹配。 [源码版本与评测结果](evals/README.zh-CN.md)

## 跑一个例子

在仓库根目录运行。需要 Python 3.10+ 和 Docker，镜像里会准备好 JDK 21 和演示用例的 Maven 依赖。

```powershell
docker build -t java-patchgate-harness-maven:local .
python -m java_patchgate_harness run --case cart-total
```

默认是脚本模式，修改由脚本给出，Maven 和 JUnit 会实际执行，无需 API Key。用 `python -m java_patchgate_harness list` 查看用例，或用 `benchmark` 一次跑完三个。

<details>
<summary>Docker Hub 连接失败时</summary>

可以用 Amazon ECR Public 上的 Maven 基础镜像构建。

```powershell
docker build --build-arg MAVEN_BASE=public.ecr.aws/docker/library/maven:3.9.11-eclipse-temurin-21 -t java-patchgate-harness-maven:local .
```

</details>

## 接入模型

把 [`.env.example`](.env.example) 复制为 `.env`，填写 `OPENAI_API_KEY`、`OPENAI_BASE_URL` 和 `OPENAI_MODEL`。地址填服务商的 API 根路径，服务商需要支持 Responses API 和函数调用。环境变量优先于文件。可以用 `--model` 覆盖模型名，或用 `--env-file` 指定配置文件。

```powershell
python -m java_patchgate_harness run --case cart-total --provider openai
python -m java_patchgate_harness benchmark --provider openai --repeat 2
```

宿主机的 Python 进程把任务和工具结果发给模型，Docker 里的 Maven 断网运行。实际的 `.env` 已加入 Git 忽略规则，运行工件默认保存在 `runs/`。

## 看结果

命令运行完会打印 `report.md` 的路径。同一目录下还有 Maven 日志、`trace.jsonl` 和 `summary.json`。

| 指标或文件 | 怎么看 |
| --- | --- |
| `FAIL_TO_PASS` | 原先复现缺陷的测试，修复后有多少通过。 |
| `PASS_TO_PASS` | 原先通过的测试，修复后有多少仍然通过。 |
| `patch.diff` | 完整套件验收通过后导出的补丁。 |

用 DeepSeek Flash 实测，三个内置任务均通过。两个 FastCSV 用例里，一题在 12 轮内通过，另一题以 16 轮为上限独立复跑，在第 13 轮通过。每题的结果和复现命令见 [评测说明](evals/README.zh-CN.md)。

## 加入自己的任务

从 [内置 case.json](java_patchgate_harness/fixtures/cart-total/case.json) 开始改。`project` 相对于任务文件定位。用 `包名.类名#方法名` 标注复现缺陷的测试，用 `editable_files` 列出允许改动的生产代码。当前工作区格式适用于单模块 Maven 项目，要求根目录有 `pom.xml`，Java 源码和测试使用标准目录。

```powershell
python -m java_patchgate_harness run --task path/to/case.json --provider openai
```

隐藏测试怎么放、工具如何限制修改、Docker 怎么执行，见 [架构](docs/ARCHITECTURE.zh-CN.md)。运行项目测试用 `python -m unittest discover -s tests -v`。

## 参考

- 评测设计与执行证据。 [duchenyang-stu/repoharness](https://github.com/duchenyang-stu/repoharness/blob/main/docs/eval-design.md) · [Conradgui/repo-harness](https://github.com/Conradgui/repo-harness#readme)
- 两份 FastCSV 源码快照保留了上游的 MIT 许可证。 [版本出处](evals/README.zh-CN.md)
