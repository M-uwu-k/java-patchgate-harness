# 评测

[首页](../README.zh-CN.md) · [English](README.md) · [架构](../docs/ARCHITECTURE.zh-CN.md)

内置套件覆盖退货期限、免邮门槛，以及跨两个 Java 类的购物车数量计算。下面两道题来自 FastCSV 的真实缺陷。

## FastCSV 用例

每个任务都包含上游修复前提交的完整 `lib/src/main/java`。上游使用 Gradle，这里用一个单模块 Maven 项目编译对应快照。JUnit 用例按缺陷和相邻行为编写。两套测试也单独在上游修复后的快照上跑过，均通过。

| 任务 | 症状 | 修复前提交 | 上游修复 |
| --- | --- | --- | --- |
| [`fastcsv-quote-eof`](fastcsv-quote-eof/case.json) | 容错模式下，未闭合字段末尾的转义引号可能被丢掉。 | [914d6ed](https://github.com/osiegmar/FastCSV/tree/914d6ed1836223a028d8ba3e726bf5460b23a2d2/lib/src/main/java) | [35fc587](https://github.com/osiegmar/FastCSV/commit/35fc5875cd3dfd716dd45bca079b81cf622cb153) |
| [`fastcsv-skip-eof`](fastcsv-skip-eof/case.json) | 查找不存在的行后，已经跳过且没有换行符的末行可能再次被读取。 | [efc1633](https://github.com/osiegmar/FastCSV/tree/efc163346b09ed5fafc7b958d19d220f403b485a/lib/src/main/java) | [be02dab](https://github.com/osiegmar/FastCSV/commit/be02dabe7bade7d83257be93370d5cb4d285a53d) |

每题有两个缺陷测试和三个回归测试，最终验收会加入隐藏用例。模型可以看到修复前源码、允许编辑的路径、问题描述和可见测试结果。

## 实测记录

模型为 `deepseek-flash`，每行记录一次单题运行或一轮套件运行。

| 运行 | 轮数上限 | 结果 | FAIL_TO_PASS | PASS_TO_PASS |
| --- | ---: | --- | ---: | ---: |
| 内置套件 | 8 | 3/3 个任务通过 | 6/6 | 13/13 |
| FastCSV 引号用例 | 12 | 第 9 轮通过 | 2/2 | 3/3 |
| FastCSV 跳行用例 | 12 | 用完轮数预算时还未产出补丁 | — | — |
| FastCSV 跳行用例，单独复跑 | 16 | 第 13 轮通过 | 2/2 | 3/3 |

**统一 12 轮预算下，FastCSV 通过 1/2 个任务。** 测试比例只统计进入候选验收的运行。这批评测一共覆盖五道题。

## 复现

先按 [首页](../README.zh-CN.md) 构建测试镜像并配置模型，在仓库根目录运行：

```powershell
python -m java_patchgate_harness benchmark --provider openai
python -m java_patchgate_harness benchmark --task evals/fastcsv-quote-eof/case.json --task evals/fastcsv-skip-eof/case.json --provider openai --max-turns 12 --out runs/fastcsv
python -m java_patchgate_harness run --task evals/fastcsv-skip-eof/case.json --provider openai --max-turns 16 --out runs/fastcsv-retry
```

终端会打印结果目录。复盘时可一起查看单题报告 `report.md`、Maven 日志和通过验收的 `patch.diff`。
