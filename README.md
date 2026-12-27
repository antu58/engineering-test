# engineering-test · 工程测试

从一次变更找到该跑的测试，从一条需求追到可复验的证据。这个 Agent Skill 用 Markdown 组织需求、清单和命令，复用项目原有的测试框架，不要求迁移源码旁的单测。

## 安装

官方源：[antu58/engineering-test](https://github.com/antu58/engineering-test)。选择一种方式即可，避免同一工具重复加载。

```sh
npx skills add antu58/engineering-test
```

也可按工具全局安装（需要 Node.js 和 npx）：

| 工具 | 命令 |
| --- | --- |
| Codex | `npx skills add antu58/engineering-test -a codex -g -y` |
| Claude Code | `npx skills add antu58/engineering-test -a claude-code -g -y` |
| Pi | `npx skills add antu58/engineering-test -a pi -g -y` |
| Antigravity | `npx skills add antu58/engineering-test -a antigravity -g -y` |

**手动安装或多工具共用一份源码**（macOS / Linux）：在本地克隆一次，把 `skills/engineering-test/` 链接到工具的 Skills 目录。示例只创建新链接，不覆盖已有安装。

```sh
git clone https://github.com/antu58/engineering-test.git
cd engineering-test
SKILL_DIR="$PWD/skills/engineering-test"
# 任选目标目录；也可换成 ~/.claude/skills、~/.pi/agent/skills 或 ~/.gemini/config/skills
target="$HOME/.codex/skills"
mkdir -p "$target"
link="$target/engineering-test"
if [ ! -e "$link" ] && [ ! -L "$link" ]; then ln -s "$SKILL_DIR" "$link"; fi
```

PaiCo 等支持本地 Skill 的工具可直接选用上述 `SKILL_DIR`（含 `SKILL.md`），或把 `target` 换成工具配置的 Skills 目录。软链安装在克隆目录执行 `git pull --ff-only` 即可更新。仓库也提供 [Codex](.codex-plugin/plugin.json) 和 [Claude Code](.claude-plugin/plugin.json) 插件清单；在仓库根执行 `claude --plugin-dir .` 可临时加载插件。

## 快速上手

在业务项目打开新会话，向 Agent 说明任务，例如：

```text
$engineering-test 根据现有测试建立 TESTING.md 和 tests/index.md，先整理登录模块，保留原生单测位置。
$engineering-test 本次改了会话过期逻辑。查所有调用端，跑相关回归，逐端报告证据、阻塞项和未覆盖风险。
```

获准初始化时，Agent 会检查项目根 `AGENTS.md`，缺失则新建，已有则仅补缺，不复制测试章程。标准指引如下：

```md
开发新需求、改需求、修 Bug、选测回归、更新测试清单或发版准出时，先加载 `engineering-test` Skill。
按 `TESTING.md` → `tests/index.md` 定向执行。开发开始时先更新清单与用例，再动业务代码；事故用常规入口自动选中最小反例。
```

**按需求分模块，模块内按技术分层。** [七份模板](skills/engineering-test/assets/) 以 `auth` 为例。以下是业务项目的目录，不是 Skill 的安装目录；按需创建，不必铺空目录。

```text
AGENTS.md                       # Skill 触发条件和测试入口
TESTING.md                      # 快检、合并、发版准出与清场规则
tests/
├── index.md                    # OKF 风格总索引：需求、职责、清单、命令入口
├── shared/environment.md       # 公共环境与隔离约束
├── fixtures/                   # 跨模块只读夹具
├── environments/               # local.md、dev.md、prod.md 等独立准出清单
├── auth/
│   ├── index.md                # 前置条件、分端导航与定向命令
│   ├── checklist.md            # 通用行为、边界、反例与关键预算
│   ├── checklists/             # web.md、ios.md 等分端差异
│   ├── api/  ui/  e2e/  evals/ # 接口、界面、链路、AI 评测
│   ├── fixtures/               # 模块样本与脱敏事故回放
│   └── .local/                 # 私有资源，不入 Git
└── .runs/<ID>/                 # 单次执行证据，不入 Git
```

- **多端与多环境独立 Checklist**：小项目从一份清单开始。端差异单列，环境准出分别核验。每项选 `[自动]`、`[实拍复核]` 或 `[人工必核]` 之一。缺条件标 `BLOCKED`，不删用例、不拿其他端或环境的通过结果抵扣。
- **Trace-to-Test**：优先增强已有反例，验证下一次同类差异能自动触发。经授权提取最小事件序列，脱敏复审后固定时钟和外部依赖，离线回放，验证修前失败、修后通过。
- **AI 轨迹评测**：固定回放只报回放。独立实测按工具调用、参数、顺序和最终状态判分。固定配置，每个样本独立重置运行 `k` 次；`pass^k = k 次全过的样本数 / 总样本数`。缺次不报达标，越权等红线单次触发即失败。

## 离线校验与 Git 隔离

需要 Git 和 Python 3.9+，无需第三方 Python 包。在**业务 Git 仓库根目录**运行，`SKILL_DIR` 设为已安装 Skill 的绝对路径。只使用安装目录的脚本，不将脚本复制到业务仓。

```sh
runs() { python3 "${SKILL_DIR:?}/scripts/runs.py" "$@"; }
runs init     # 仅在获准初始化时补齐根 .gitignore；后续只需 verify
runs verify
python3 "$SKILL_DIR/scripts/validate_tests.py" --strict
```

`verify` 检查 `/tests/.runs/` 和 `tests/**/.local/` 确实被忽略且无跟踪项。校验器检查索引互链、模块登记、清单标记和脚本引用。项目根缺少 `AGENTS.md`，或正文未提及 `engineering-test`、未指向 `TESTING.md` 时会发出警告；`--strict` 下警告也会失败。**校验通过不等于测试通过。** 校验成功后，按模块索引运行真实测试；如已有调度器管理记录，复用它的目录。

```sh
RUN_DIR=$(runs start) || exit 1
export RUN_DIR
# 在此执行选定测试，显式将脱敏产物写到 "$RUN_DIR"，保留测试退出码。
runs finish "${RUN_DIR##*/}"   # 所有写入进程退出后调用，只标记结束
runs list
runs clean "${RUN_DIR##*/}"    # 仅预览；确认无人使用且获准后才加 --yes
```

## 合流与交付

先查入与出的对称性。追到真实生效，走完修改、撤回、失败恢复。合流人重跑共享状态的组合反例。成品由独立验收方实开并用同一断言拦已知坏包。`--source` 只对账，`--judge` 才运行显式指定的仓外裁判。现有调度器可直接接入[事前计划与独立回执核对](skills/engineering-test/references/evidence.md)，原有命令保持可用。

## 验证本仓库

在本仓库根目录运行离线 CLI 回归。用例在临时 Git 仓库中执行，覆盖模板、分端与环境登记、命令路径、覆盖标记、Git 隔离及记录生命周期。

```sh
python3 -m unittest discover -s tests -v
```

[完整工作流](skills/engineering-test/SKILL.md) · [MIT License](LICENSE)
