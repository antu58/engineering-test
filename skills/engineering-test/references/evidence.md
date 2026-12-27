# 受信运行器接入

普通选测沿用原命令。下例 `runs` 代表安装版 `python3 "$SKILL_DIR/scripts/runs.py"`。

```sh
RUN_DIR=$(runs start --plan "$PLAN") || exit 1
export RUN_DIR
ID=${RUN_DIR##*/}
# 宿主实跑并保留原退出码。在 finally 中待所有写入结束，再执行以下两步。
runs finish "$ID" || exit 1
runs evidence "$ID" --plan "$PLAN" --source "$RUN_DIR/source.json"  # 只读对账
```

成品验收只在已获准实开且验收方确认裁判可信时，用下行代替最后一步。

```sh
runs evidence "$ID" --plan "$PLAN" --judge "$TRUSTED_JUDGE"
```

`PLAN` 是运行前由受信宿主固定的 UTF-8 JSON 文件。`start` 只在原标记中保存其字节的 SHA-256。计划变化要新开运行。`source.json` 由独立采集器根据实际进程、最终文件和原生结果生成，宿主控制其来源与写权限，不从待测包、手填汇报或旧运行导入。只保留脱敏引用与必要断言。`--source` 退出 0 仅表示回执一致，伪造的成功也可能一致。不能据此移交。

**成品独立验真。** `--judge` 只接收验收方控制的仓外 Python 文件绝对实路径。用当前解释器 `-I -B` 在裁判目录调用，唯一参数是运行 ID。裁判自行定位签后成品与坏包、计算摘要、实开并检查用户结果。将实测 `run/stage/observed/results` 按下述格式输出为唯一 JSON，执行异常退出非零。坏包命中目标断言记在结果内。裁判与成品应隔离权限，验收方按运行 ID 保管首败，同一 ID 不重启，复验另开。路径检查无法认证裁判，禁止采用候选提供的脚本、验收值和自报结果。

## 最小合流例

```json
{"stage":"merge","subject":{"candidate":"merged-tree","environment":"local","suite":"v3"},"checks":["pause+send"]}
```

```json
{"run":"本次ID","stage":"merge","observed":{"candidate":"merged-tree","environment":"local","suite":"v3"},"results":[{"case":"pause+send","kind":"combination","hits":1,"status":"PASS","ref":"native-run/case-7"}]}
```

`candidate` 绑定实际整合树、父版本、依赖与配置，`suite` 是断言版本。`observed` 取现场值，不抄计划。`ref` 是可追溯且逐项唯一的原生运行引用。每个应验项必须恰有一次有效结果。零命中、跳过、失败、缺证、未核图或豁免均不能标为 `PASS`。首败另留，复验另开运行。

## 成品与模型只补各自需要的证据

- `package` 用最终签名文件或镜像的 SHA-256 作 `candidate`，计划另给 `reject`，从每份已知坏包的不同摘要映射到 `checks` 里的目标断言。摘要用 64 位小写十六进制。验收宿主实际打开各包，从原生断言取 `kind=launch` 和 `artifact` 实测摘要。好包全过，坏包只有同一断言被命中且 `status=FAIL`、`reason=assertion` 才算拦住。超时、崩溃、未到断言都不算。
- `external` 在 `subject` 中加 `model`、`tools` 版本、`sampling` 参数对象与 `scenarios`（场景名到版本）。计划用正整数 `k` 和 `threshold`（0 到 1，不含 0）替代 `checks`。固定回放不进入此模式。
- 独立采集器每轮重置后在本次目录写脱敏 JSON，含 `run`、`plan_sha256`、`case`、`round`（从 1 开始）、`ref` 和非空 `trace` 事件列表或对象。每轮回执给同一 `case`、`round`、`ref`，以及 `reset`、`redline` 布尔值、`status`（PASS 或 FAIL）、`trace` 相对文件路径和文件 `sha256`。独立引用、批次、计划、轮次和内容摘要均需一致。按场景算全过比例，越权一次即失败。

接入测试可直接看本仓库 `tests/test_engineering_test.py` 中的 `Evidence` 合成样本。工具退出 0 只表示本次回执符合预定判据，不能替代原生测试退出码、手工核验或发布决定。
