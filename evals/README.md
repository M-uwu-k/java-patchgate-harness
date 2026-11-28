# FastCSV 真实缺陷评测

两个任务使用 FastCSV 修复前提交的完整 `lib/src/main/java`，保留上游 MIT 许可证。FastCSV 上游使用 Gradle，本目录使用单模块 Maven 包装来运行相同的生产源码。可见与隐藏 JUnit 测试均为本评测编写，覆盖复现条件及相关回归行为。结果仅以该套测试为准。

| 任务 | 修复前提交 | 上游修复 |
| --- | --- | --- |
| 未闭合引号字段 | [914d6ed](https://github.com/osiegmar/FastCSV/tree/914d6ed1836223a028d8ba3e726bf5460b23a2d2/lib/src/main/java) | [35fc587](https://github.com/osiegmar/FastCSV/commit/35fc5875cd3dfd716dd45bca079b81cf622cb153) |
| 跳过文件末尾记录 | [efc1633](https://github.com/osiegmar/FastCSV/tree/efc163346b09ed5fafc7b958d19d220f403b485a/lib/src/main/java) | [be02dab](https://github.com/osiegmar/FastCSV/commit/be02dabe7bade7d83257be93370d5cb4d285a53d) |

上游修复链接用于复盘。模型调用仅收到任务描述、可见基线、允许编辑的路径和工具读到的可见文件。

```powershell
python -m java_patchgate_harness benchmark --task evals/fastcsv-quote-eof/case.json --task evals/fastcsv-skip-eof/case.json --provider openai --out runs/real-issues
```
