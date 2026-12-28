---
name: engineering-test
description: Maintain TESTING.md, tests/index.md and checklists by requirement, client and environment; run targeted regressions and release checks, turn bugs into replay tests, evaluate AI trajectories, and isolate local resources and run evidence across stacks.
license: MIT
metadata:
  version: "2.1.3"
  display_name: "工程测试"
  publisher: antu58
---

# 工程测试

先读项目约束、`TESTING.md` → `tests/index.md`。评审只读，写数据、调用外部服务和发布另获授权。

## 从用户结果选测

- **入与出对称。** 写入后独立读回，确认真实消费者、目标、次数和归属。配置能否查看、修改、撤回？任务和授权怎么停、失败怎么恢复？重试、晚到结果不能重复执行或串轮。
- 预期冲突只停争议项，由产品在原任务给出同一输入应发生与禁止的结果。确定开发后先更新共用清单与用例，再实现。沿差异、调用方和共享依赖选原生入口，一条足够不跑整组。
- **小改严禁全站遍历。** 纯逻辑和状态用单测。局部界面只跑受影响的 1–2 个状态，按需截关键图并逐张核。仅共享外壳大改或发版前跑跨端多状态组合。默认无头，复用已授权的隔离进程，每例重置数据。等目标状态，不反复冷启或固定睡眠。
- 事故优先增强原断言。保留最小脱敏反例，验证坏版因原错失败、修后通过。下次同类改动还要自动选中并执行到关键断言。只改文案、添台账或测替身自报不结案。

## 维护入口

获准初始化时只补 `AGENTS.md` 触发指引。按需用[章程](assets/TESTING.md)、[总索引](assets/tests-index.md)、[公共环境](assets/shared-environment.md)和[环境准出](assets/environment-checklist.md)。本地隔离，dev 专用账号，prod 只做获准只读核验。阶段、环境分别取证。

- 按业务域建[模块索引](assets/module-index.md)和[共用清单](assets/module-checklist.md)。共性只写一次，[分端](assets/client-checklist.md)只列差异、入口和观察点。清单项选 `[自动]`、`[实拍复核]` 或 `[人工必核]`。写可执行入口或操作与判据，实拍还须按场景逐图核验。
- 原生测试留在源码旁。模块按需用 `api/`、`ui/`、`e2e/`、`evals/`，索引或清单登记入口。公共脚本登记在总索引或公共环境。公共合成样本用 `tests/fixtures/`，专属反例用模块 `fixtures/`，私有资料只在隔离区，凭据安全注入。

## 哪些证据能用

- **合流。** 锁定实际父版本、整合树、依赖、配置与断言。按授权、轮次、设备和结果归属重跑组合反例，即使文件不重叠。例如批准后领取前停用设备，不能改投或重放。
- **成品。** 独立验收方控制裁判和记录，实开同一最终签名包或镜像走用户入口，用同一断言拒绝已知坏包。受测方自报、目录一致和回执对账均不能放行。
- **发版。** 用 `umask 077` 构建，以实际非特权身份实开，确认入口、依赖和静态资源可读，不放宽私有文件权限。从分发入口下载，逐字节比对批准的成品或核对其 SHA-256，并实测从旧版升级。离线用 `gitleaks` 扫描变更、解包内容和交付记录，发现泄密即停。
- **AI。** 离线固定回放只报回放。获准实测前固定候选、模型与工具、采样、场景版本、独立次数 k 和阈值。逐轮独立重置采集，按实际动作和最终状态判分。`pass^k` 只算 k 次全过的场景，缺轮不达标，越权即停。
- 从原生结果按候选、环境和断言回填实跑、跳过、首败与复验。零命中、缺证、未核图不能通过。缺条件写明影响与补验，继续独立项。不适用和获准豁免分列。适用必测项未过不放行。移交、部署授权与上线独立回读分开。
- 共享设备先核占用、独占时段和基线。只回收本次资源，不关他人设备。整机归零由持有整机独占权的人核。

## 离线校验与记录

在 Git 根用 Python 3.9+ 调安装版 `$SKILL_DIR/scripts/validate_tests.py --strict` 校验索引与隔离，不复制脚本。只让一层调度器管理 [runs.py](scripts/runs.py)。`start` 已自动验证隔离，显式重定向脱敏产物到 `tests/.runs/<ID>/`。所有写入结束再 `finish`，保留原退出码。默认保留，`clean` 按 ID 预览，核实无人使用且获准才加 `--yes`。

合流、成品和独立评测按[受信运行器接入](references/evidence.md)固定计划。`--source` 只读对账，成品验真用验收方显式指定的仓外 `--judge`。禁止从待测项目取裁判或信任其回执。
