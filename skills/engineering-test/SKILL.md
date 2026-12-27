---
name: engineering-test
description: Maintain TESTING.md, tests/index.md and checklists by requirement, client and environment; run targeted regressions and release checks, turn bugs into replay tests, evaluate AI trajectories, and isolate local resources and run evidence across stacks.
license: MIT
metadata:
  version: "2.1.0"
  display_name: "工程测试"
  publisher: antu58
---

# 工程测试

先读项目约束、`TESTING.md` 和 `tests/index.md`。对照实际差异、调用方与 CI，沿用原生工具。计划和审查只读。写数据、调外部服务或发布须另有授权。架构取舍归 `engineering-arch`，线上操作归 `engineering-ops`。

## 先查入与出的对称性

抓同一个用户动作，一路验到结果，再走回去。不另填表。

- **数据**有产出或存储，就追到真实消费与生效。写入成功后独立读回，核实际调用目标、次数、可见结果和归属。
- **页面与交互**有填写或配置，就检查展示、修改与撤回。重开后看当前值，再验下一次实际行为。
- **状态与权限**有创建、开启、发起或授权，就验清理、关闭、撤销、终止与失败恢复。重试不重复执行，晚到结果不越权、不串轮。

预检只查相关版本、服务、设备、角色、数据和写入与费用边界，不索取凭据。有相反预期，产品先在原任务裁决“应发生 + 绝不能发生”。未定不写清单、不提前写测试。确定后先改共用清单与用例，再实现。按变更、调用方与共享依赖定向选测，一条足够不跑整组。

## 初始化与维护

获准后保留根 `AGENTS.md` 原规则，只补缺少的指引。

> 开发、修复、选测或准出先加载 `engineering-test`，按 `TESTING.md` → `tests/index.md` 执行。
> 需求确定后先更新清单和用例，再实现。事故补能自动选中的最小反例。

- [根章程](assets/TESTING.md)只写流程和目录。[总索引](assets/tests-index.md)回链章程，登记[公共环境](assets/shared-environment.md)、各模块、清单与环境。`tests/shared/` 直属脚本在总索引或公共环境逐一登记。
- 按业务域建[模块索引](assets/module-index.md)与[共用清单](assets/module-checklist.md)。共用规则只写一处，分端只列差异、入口和观察点。少量差异加端标签，必要时拆[分端清单](assets/client-checklist.md)并与模块索引互链。无共通项可只留分端。改一端测该端与相关共通项，共享契约变化覆盖所有消费者。
- 模块按需建 `api/`、`ui/`、`e2e/`、`evals/`，入口在索引或清单逐一引用。原生测试留在源码旁。纯辅助放 `shared/` 或 `fixtures/`。`common.*`、`*.fixture.*`、`__init__.py` 及已登记入口直接导入的同目录 Python/JS/TS 辅助免单列。
- 清单列表一行一项，恰选一个标记。`[自动]` 给脚本路径或反引号内的命令、选择器。`[实拍复核]` 还要可定位场景及逐张核图判据。`[人工必核]` 写操作和可观察结果。背景用段落。链接相对文档，命令从项目根运行。
- 分环境时，总索引登记对应[准出清单](assets/environment-checklist.md)。local 核隔离与回收，dev 用专属账号验部署，prod 仅获准只读，禁写入、造数和破坏性验证。不跨环境抵扣，不预判发布后结果。
- `tests/fixtures/` 放只读公共样本，`tests/<模块>/fixtures/` 放专属合成样本和脱敏回放（Trace-to-Test）。本地配置与非公开大样例放模块 `.local/`，密钥安全注入。

## 哪些证据才算数

- **分支与合流分开。** 合流人锁定实际父版本、整合树、依赖、配置和断言。按共享授权、轮次、设备状态、结果归属选组合反例，文件不重叠也要查。比如批准后、领取前暂停设备，不改投、不重放，晚到结果仍归原轮。最终合流候选重跑，旧分支结果不能抵账。
- **移交前真打开最终包。** 发版核逐模块、逐适用端及当期环境必测项。独立验收方对同一签名包或最终镜像按摘要启动，走用户入口验允许与拒绝。把错入口、缺组件等已知坏包送过同一门禁，必须因目标断言失败。目录一致、源码预检、零件单测和截图数量不能替代实开。
- **事故回流。** 追问为何发生、为何漏检。复用或增强原断言，把脱敏最小反例放进常规入口，证明坏版因原错失败、好版通过。拿下一次同类差异验证自动选中且跑到关键断言，未验证仍留缺口。只记错题或清单不结案。Trace-to-Test 只取获准样本，脱敏复审，回放不接生产。
- **AI 评测。** 离线固定回放只报回放。外部实测须获准，事前固定候选、模型与工具版本、采样、场景版本、独立次数 k 和阈值。由独立采集器记录每轮重置、运行引用、轨迹摘要和判分。按动作与最终状态判定，输出相同不等于复用。`pass^k` 为 k 次全过的场景占比，缺轮不达标，越权一次即停。
- **对账与缺口。** 事前确定应验范围，按候选、环境、断言版本从原生结果回填命中、跳过、首败和复验。空集、零命中、漏项、无证或未核图不判通过。缺条件先报影响与补验办法，保留首败，继续独立项。`PASS` 有证符合，`FAIL` 实测失败，`PARTIAL` 部分有结论，`BLOCKED` 受阻，`NOT_RUN` 未执行。`SKIP` 只记不适用，`WAIVED` 仅获准承担风险，分列依据与范围，豁免不转通过、不代替运维必核。未通过的适用必测项不放行。移交、部署授权、上线独立回读分开。
- **共享设备。** 模拟器和真机按设备登记占用人、独占时段与基线。冲突就受阻，只清本任务资源，绝不关别人的设备。整机归零由持有整机独占权的人核。

## 离线校验与运行记录

`SKILL_DIR` 指本文件所在绝对目录。在目标 Git 根用 Python 3.9+ 调用安装版 `$SKILL_DIR/scripts/runs.py` 和 [validate_tests.py](scripts/validate_tests.py)。禁止复制到业务仓。索引、入口变化后和合并前严格校验，结构通过不代替实跑。

只由一层调度器管理运行目录。合流、成品、独立评测可用 `runs start --plan` 与 `runs evidence` [对账](references/evidence.md)，输入取受信宿主原生记录，不信待测包自报或手填。

```sh
runs() { python3 "${SKILL_DIR:?}/scripts/runs.py" "$@"; }
runs init                         # 仅获准初始化时，幂等补根 .gitignore 并验证
runs verify                       # 只读；每次管理记录也自动校验
python3 "$SKILL_DIR/scripts/validate_tests.py" --strict  # 默认仅错误失败，严格模式警告也失败
RUN_DIR=$(runs start) || exit 1
export RUN_DIR
ID=${RUN_DIR##*/}
# 逐个设置工具输出到 "$RUN_DIR/工具名/" 后运行；环境变量不会自动重定向
runs finish "$ID"                  # 所有写入进程退出后标记结束，不代表通过
runs list
runs clean "$ID"                   # 只预览
# runs clean "$ID" --yes           # 确认无人使用且获准后才删除该次记录
```

[runs.py](scripts/runs.py) 核对根 `.gitignore` 精确包含 `/tests/.runs/` 与 `tests/**/.local/`、实际生效且零跟踪。不忽略整个 `tests/`，不自动改索引。隔离或重定向失败不落盘，缺证标 `BLOCKED`。采集前脱敏，产物只进 `tests/.runs/<ID>/`。子任务复用目录，全部写入结束后在 `finally` 中 `finish`，保留原退出码。中断先查进程。默认保留，禁止批量删除。
