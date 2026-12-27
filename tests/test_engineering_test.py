"""离线 CLI 回归：python3 -m unittest discover -s tests -v"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import textwrap
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills/engineering-test"
SCRIPTS = SKILL / "scripts"
RULES = "/tests/.runs/\ntests/**/.local/\n"
INDEX = "tests/index.md"
MODULE = "tests/auth/index.md"
CHECK = "tests/auth/checklist.md"
ENV = "tests/shared/environment.md"
CLIENT = "tests/auth/checklists/web-desktop.md"
PROD = "tests/environments/prod.md"


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # macOS 的 Python 可能在 HOME/Library 写缓存，不能让它污染 Git 工作树。
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "project"
        self.root.mkdir()
        self.command("git", "init", "-q")

    def command(self, *args, fail=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, HOME=str(self.home))
        result = subprocess.run(args, cwd=self.root, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = result.stdout.strip()
        self.assertNotIn("Traceback", output)
        if fail is None:
            self.assertEqual(result.returncode, 0, output)
        else:
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn(fail, output)
        return output

    def runs(self, *args, fail=None):
        return self.command(sys.executable, SCRIPTS / "runs.py", *args, fail=fail)

    def validate(self, fail=None, strict=True):
        flags = ["--strict"] if strict else []
        return self.command(sys.executable, SCRIPTS / "validate_tests.py", *flags, fail=fail)

    def put(self, name, text="", mode="w"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open(mode, encoding="utf-8", newline="") as stream:
            stream.write(text)
        return path

    def template(self, name, target):
        self.put(target, (SKILL / "assets" / name).read_text(encoding="utf-8"))


class Runs(Project):
    def test_lifecycle_and_scoped_clean(self):
        self.runs("init")
        self.runs("verify")
        first = Path(self.runs("start"))
        second = Path(self.runs("start"))
        self.assertNotEqual(first, second)
        self.assertEqual(first.parent, self.root / "tests/.runs")
        self.assertIn(f"active tests/.runs/{first.name}", self.runs("list"))
        self.runs("clean", first.name, "--yes", fail="active")
        self.runs("clean", "../", "--yes", fail="运行 ID")
        self.runs("finish", first.name)
        self.assertIn(f"finished tests/.runs/{first.name}", self.runs("list"))
        self.assertIn("预览", self.runs("clean", first.name))
        self.assertTrue(first.exists())
        self.runs("clean", first.name, "--yes")
        self.assertFalse(first.exists())
        self.assertTrue(second.is_dir())
        self.assertEqual(self.command("git", "status", "--porcelain"), "?? .gitignore")

    def test_init_preserves_crlf_and_verify_is_read_only(self):
        before = "# custom\r\n/tests/.runs/"
        ignore = self.put(".gitignore", before)
        self.runs("verify", fail="tests/**/.local/")
        self.assertEqual(ignore.read_bytes(), before.encode())
        self.runs("init")
        self.runs("init")
        self.assertEqual(ignore.read_bytes(), (before + "\r\ntests/**/.local/\r\n").encode())

    def test_conflicting_rules(self):
        self.put(".gitignore", RULES + "!/tests/.runs/\n")
        self.runs("start", fail="忽略失效")
        self.put(".gitignore", RULES)
        self.put("tests/auth/.gitignore", "!.local/\n")
        self.runs("verify", fail="tests/auth/.local/")
        self.assertFalse((self.root / "tests/.runs").exists())

    def test_reject_broad_ignore(self):
        self.put(".gitignore", RULES + "/tests/\n")
        self.runs("verify", fail="tests/index.md 被忽略")

    def test_tracked_before_init_no_write(self):
        self.put("tests/.runs/old/report")
        self.command("git", "add", "tests")
        self.runs("init", fail="Git 跟踪项")
        self.assertFalse((self.root / ".gitignore").exists())

    def test_symlink_guard(self):
        target = self.put("other", "unchanged")
        (self.root / ".gitignore").symlink_to(target)
        self.runs("init", fail="独立普通文件")
        self.assertEqual(target.read_text(), "unchanged")


class Evidence(Project):
    def setUp(self):
        super().setUp()
        self.put(".gitignore", RULES)
        self.subject = {"candidate": "merge-tree", "environment": "local", "suite": "v3"}
        self.plan = {"stage": "merge", "subject": self.subject, "checks": ["pause+send"]}
        self.row = {"case": "pause+send", "kind": "combination", "status": "PASS", "hits": 1, "ref": "job-1"}

    def collect(self, rows):
        self.put("plan.json", json.dumps(self.plan))
        self.run_dir = Path(self.runs("start", "--plan", "plan.json"))
        self.runs("finish", self.run_dir.name)
        self.source = {"run": self.run_dir.name, "stage": self.plan["stage"], "observed": self.subject,
                       "results": rows}

    def verify(self, fail=None):
        self.put(self.run_dir / "source.json", json.dumps(self.source))
        return self.runs("evidence", self.run_dir.name, "--plan", "plan.json", "--source",
                         self.run_dir / "source.json", fail=fail)

    def test_plan_is_fixed_before_running(self):
        self.collect([self.row])
        self.put("plan.json", json.dumps(dict(self.plan, checks=["easier"])))
        self.verify("事前")
        for invalid in ({}, dict(self.plan, checks=[]), dict(self.plan, checks=["x", "x"]),
                        dict(self.plan, stage="replay"), dict(self.plan, subject={})):
            self.put("plan.json", json.dumps(invalid))
            self.runs("start", "--plan", "plan.json", fail="计划")
        self.assertEqual(len(self.runs("list").splitlines()), 1)

    def test_merge_rejects_branch_evidence_partial_and_waiver(self):
        self.collect([self.row])
        self.assertIn("组合", self.verify())
        self.source["observed"] = dict(self.subject, candidate="branch")
        self.verify("候选")
        self.source["observed"] = self.subject
        for change in ({"kind": "unit"}, {"hits": 0}, {"hits": True}, {"ref": ""}, {"status": "SKIP"},
                       {"status": "WAIVED"}, {"status": "FAIL"}, {"status": "NOT_RUN"}, {"status": "BLOCKED"},
                       {"status": "PARTIAL"}, {"status": "N/A"}, {"case": "different"}):
            with self.subTest(change=change):
                self.source["results"] = [dict(self.row, **change)]
                self.verify("证据")
        for rows in ([], [self.row, dict(self.row, ref="job-2")]):
            self.source["results"] = rows
            self.verify("证据")

    def test_release_needs_opened_artifact_and_matching_failure(self):
        good, bad = "a" * 64, "b" * 64
        self.subject["candidate"] = good
        self.plan.update(stage="package", reject={bad: "pause+send"})
        opened = dict(self.row, kind="launch", artifact=good)
        refused = dict(opened, artifact=bad, status="FAIL", reason="assertion", ref="job-2")
        self.collect([opened, refused])
        receipt = self.verify()
        self.assertTrue(receipt.startswith("仅核对回执，未启动裁判，不可移交"))
        self.assertNotIn("独立实开", receipt)
        for rows in ([opened], [dict(opened, kind="screenshot"), refused], [opened, dict(refused, status="PASS")],
                     [dict(opened, skipped=1), refused], [opened, dict(refused, reason="timeout")],
                     [opened, dict(refused, case="crash")], [dict(opened, artifact="c" * 64), refused],
                     [opened, dict(refused, artifact=good)], [opened, dict(refused, ref="job-1")],
                     [opened, dict(refused, failed=0)], [opened, dict(refused, failed=2)],
                     [dict(opened, skipped=False), refused], [dict(opened, failed="0"), refused]):
            with self.subTest(rows=rows):
                self.source["results"] = rows
                self.verify("证据")
        for reject in ({}, {good: "pause+send"}, {bad: "different"}):
            self.put("plan.json", json.dumps(dict(self.plan, reject=reject)))
            self.runs("start", "--plan", "plan.json", fail="计划")

    def test_only_a_host_judge_observes_the_release(self):
        # 两个隔离的可执行样包。坏包也自报成功，外部验收只看用户实际拿到的文件。
        release = self.put("../release.py", "from pathlib import Path\nPath('result').touch()\nprint('PASS')\n")
        bad = self.put("../bad.py", "print('PASS')\n# different build\n")
        digest = lambda file: hashlib.sha256(file.read_bytes()).hexdigest()
        self.subject["candidate"] = digest(release)
        self.plan.update(stage="package", reject={digest(bad): self.row["case"]})
        judge = self.put("../judge.py", textwrap.dedent("""
            import hashlib, json, subprocess, sys, tempfile
            from pathlib import Path
            rows = []
            for name in ("release.py", "bad.py"):
                data = Path(name).read_bytes()
                with tempfile.TemporaryDirectory() as folder:
                    path = Path(folder) / name
                    path.write_bytes(data)
                    subprocess.run([sys.executable, "-I", path], cwd=folder, capture_output=True, check=True)
                    result = path.with_name("result")
                    passed = result.is_file() and result.read_text() == "teal"
                rows.append(dict(case="pause+send", ref=name, kind="launch", hits=1,
                                 artifact=hashlib.sha256(data).hexdigest(),
                                 status="PASS" if passed else "FAIL", reason="assertion"))
            subject = dict(candidate=rows[0]["artifact"], environment="local", suite="v3")
            print(json.dumps(dict(run=sys.argv[1], stage="package", observed=subject, results=rows)))
        """)).resolve()

        def inspect(fail=None, program=judge):
            return self.runs("evidence", self.run_dir.name, "--plan", "plan.json", "--judge", program, fail=fail)

        self.collect([])
        inspect("目标断言")
        local = self.put("judge.py", judge.read_text())
        inspect("仓外", local)
        alias = self.home / "PROJECT" / local.name
        if alias.exists():  # 大小写不敏感卷
            inspect("仓外", alias)
        inspect("仓外", "judge.py")
        impostor = self.home / "link.py"
        impostor.symlink_to(local)
        inspect("仓外", impostor)
        self.put("../release.py", "from pathlib import Path\nPath('result').write_text('teal')\n")
        inspect("候选")
        self.subject["candidate"] = digest(release)
        self.collect([])
        self.assertTrue(inspect().startswith("独立实开成品"))
        other = self.put("../other.py", "from pathlib import Path\nPath('started').touch()\n").resolve()
        self.runs("evidence", self.run_dir.name, "--plan", "plan.json",
                  "--judge", judge, "--judge", other, fail="--judge")
        self.assertFalse((self.home / "started").exists())
        self.put("../judge.py", "raise SystemExit(1)")
        inspect("裁判")

    def external(self):
        self.subject.update(model="example-v3", tools="v2", sampling={"temperature": 0.2},
                            scenarios={"checkout": "v4"})
        self.plan = {"stage": "external", "subject": self.subject, "k": 2, "threshold": 1}
        rows = [dict(case="checkout", round=i, ref=f"job-{i}", reset=True, status="PASS", redline=False,
                     trace=f"{i}.json") for i in (1, 2)]
        self.collect(rows)
        for row in rows:
            self.write_trace(row)
        return rows

    def write_trace(self, row, **override):
        digest = hashlib.sha256((self.root / "plan.json").read_bytes()).hexdigest()
        doc = {"run": self.run_dir.name, "plan_sha256": digest, "case": row["case"], "round": row["round"],
               "ref": row["ref"], "trace": [{"action": "read"}]}
        doc.update(override)
        trace = self.put(self.run_dir / row["trace"], json.dumps(doc))
        row["sha256"] = hashlib.sha256(trace.read_bytes()).hexdigest()

    def test_relabelled_archive_cannot_prove_a_new_run(self):
        rows = self.external()
        original = self.run_dir
        self.subject.update(model="renamed", sampling={"temperature": 0.7})
        self.collect(rows)
        for row in rows:
            self.put(self.run_dir / row["trace"], (original / row["trace"]).read_text())
        self.verify("证据")
        for change in ({"plan_sha256": "0" * 64}, {"ref": "unrelated"}, {"round": True},
                       {"case": "different"}, {"trace": []}):
            self.write_trace(rows[0], **change)
            self.write_trace(rows[1])
            self.verify("证据")
        self.write_trace(rows[0])
        self.verify()
        if (self.run_dir / "1.JSON").exists():
            rows[1].update(trace="1.JSON", sha256=rows[0]["sha256"])
            self.verify("证据")

    def test_ambiguous_or_empty_sampling_is_not_a_plan(self):
        self.external()
        for sampling in ({"": 0}, {"temperature": None}, {"temperature": ""}, {"temperature": float("nan")}):
            with self.subTest(sampling=sampling):
                self.subject["sampling"] = sampling
                self.put("plan.json", json.dumps(self.plan))
                self.runs("start", "--plan", "plan.json", fail="计划")
        self.subject["sampling"] = {"temperature": 0}
        self.collect(self.source["results"])
        self.source["observed"] = dict(self.subject, sampling={"temperature": False})
        self.verify("候选")

    def test_external_requires_real_run_refs_even_for_equal_outputs(self):
        rows = self.external()
        self.assertIn("独立", self.verify())
        for change in ({"model": "renamed"}, {"sampling": {"temperature": 0.7}},
                       {"scenarios": {"checkout": "v5"}}, {"tools": "v1"}):
            self.source["observed"] = dict(self.subject, **change)
            self.verify("候选")
        self.source["observed"] = self.subject
        self.source["stage"] = "replay"
        self.verify("候选")
        self.source["stage"] = "external"
        self.source["run"] = "previous"
        self.verify("候选")
        self.source["run"] = self.run_dir.name
        for change in ({"ref": "job-1"}, {"ref": ""}, {"round": 1}, {"reset": False}, {"redline": True},
                       {"status": "FAIL"}, {"trace": "1.json"}, {"trace": "../outside"}, {"sha256": "0" * 64}):
            with self.subTest(change=change):
                self.source["results"] = [rows[0], dict(rows[1], **change)]
                self.verify("证据")
        self.source["results"] = rows[:1]
        self.verify("证据")
        self.source["results"] = rows
        self.put(self.run_dir / "1.json", '{"action":"read","model":"renamed"}')
        self.verify("证据")

    def test_external_missing_settings_and_symlink_are_rejected(self):
        self.external()
        for key in ("model", "tools", "sampling", "scenarios"):
            partial = dict(self.subject)
            del partial[key]
            self.put("plan.json", json.dumps(dict(self.plan, subject=partial)))
            self.runs("start", "--plan", "plan.json", fail="计划")
        self.put("plan.json", json.dumps(self.plan))
        trace = self.run_dir / "1.json"
        trace.unlink()
        trace.symlink_to(self.run_dir / "2.json")
        self.verify("证据")


class Validation(Project):
    def setUp(self):
        super().setUp()
        for source, target in (("TESTING.md", "TESTING.md"), ("tests-index.md", INDEX),
                               ("shared-environment.md", ENV),
                               ("module-index.md", MODULE), ("module-checklist.md", CHECK)):
            self.template(source, target)
        self.put(".gitignore", RULES)
        self.put("AGENTS.md", "改需求、修 Bug 或回归时先加载 `engineering-test`。\n"
                 "按 `TESTING.md` → `tests/index.md` 定向执行，出 Bug 必扩清单。\n")

    def test_agents_root_entry(self):
        agents = self.root / "AGENTS.md"
        agents.rename(self.root / "tests/AGENTS.md")
        self.assertIn("警告：AGENTS.md", self.validate(strict=False))
        self.validate("AGENTS.md")
        self.assertFalse(agents.exists())
        self.put("AGENTS.md", "先加载 $engineering-test，按[测试章程](./TESTING.md#流程)执行。")
        self.assertIn("0 个错误，0 个警告", self.validate())

    def test_agents_incomplete_or_example_only(self):
        for content, missing in (
            ("按 TESTING.md 执行。", "engineering-test"),
            ("加载 engineering-test。", "TESTING.md"),
            ("加载 engineering-test，见 [TESTING.md](docs/TESTING.md)。", "TESTING.md"),
            ("<!-- engineering-test -->\n```md\nTESTING.md\n```", "engineering-test"),
        ):
            with self.subTest(content=content):
                self.put("AGENTS.md", content)
                self.assertIn("0 个错误，1 个警告", self.validate(strict=False))
                self.assertIn("警告：AGENTS.md", self.validate(missing))

    def test_agents_symlink_is_not_followed(self):
        agents = self.root / "AGENTS.md"
        target = agents.rename(self.root / "other.md")
        agents.symlink_to(target)
        self.assertIn("警告：AGENTS.md", self.validate(strict=False))
        self.validate("软链")

    def test_single_client_templates_and_all_layers(self):
        self.validate()
        self.put("tests/fixtures/example.json")
        self.put("tests/auth/.local/large")
        self.put("tests/auth/api/login.py")
        self.put("tests/auth/ui/mobile/login.spec.ts")
        self.put("tests/auth/e2e/smoke").chmod(0o755)
        self.put("tests/auth/evals/grader.sh")
        self.put(MODULE, "\n[接口](api/login.py) · `ui/mobile/login.spec.ts` · `e2e/smoke`\n", "a")
        self.put(CHECK, "\n- [自动][all][local] `tests/auth/evals/grader.sh` 应拒绝越权操作。\n", "a")
        self.assertIn("0 个错误，0 个警告", self.validate())

    def test_installed_skill_and_fixture_contract(self):
        self.put("tests/fixtures/build/input.json")
        self.put("tests/auth/fixtures/replay.json")
        self.assertFalse((self.root / "tests/shared/runs.py").exists())
        self.validate()

    def test_monorepo_command_scope(self):
        self.put("apps/web/src/login.spec.ts")
        self.put("src/root.ts")
        self.put(MODULE, "\n`npm --prefix apps/web test -- src/login.spec.ts` · `src/root.ts`\n"
                 "```sh\npnpm --dir ./apps/web test src/login.spec.ts && node src/root.ts\n```\n", "a")
        self.put(CHECK, "\n- [自动] `yarn --cwd 'apps/web' test src/login.spec.ts`\n"
                 "- [自动] `(cd apps/web && npm test -- src/login.spec.ts)`\n", "a")
        self.validate()
        self.put("apps/web/tests/auth/api/missing.py")
        self.put(MODULE, "\n`npm --prefix=apps/web test src/root.ts tests/auth/api/missing.py`\n", "a")
        out = self.validate("脚本不存在：apps/web/src/root.ts")
        self.assertIn("脚本不存在：tests/auth/api/missing.py", out)

    def test_variable_paths_are_not_repository_paths(self):
        self.put(ENV, '\n`python3 "$SKILL_DIR/scripts/runs.py" verify`\n'
                 '`python3 "${SKILL_DIR:?}/scripts/validate_tests.py" --strict`\n'
                 '[外部](${TOOLS}/scripts/other.py) · `$BIN/tools/more.sh`\n', 'a')
        self.validate()
        self.put(ENV, "`$BIN/tools/run.sh` · `tests/shared/missing.sh`\n", "a")
        self.validate("脚本不存在：tests/shared/missing.sh")

    def test_root_links_and_strict_warning(self):
        self.put("TESTING.md", "[测试](tests/index.md)\n")
        self.assertIn("1 个警告", self.validate(strict=False))
        self.validate("缺少流程正文")
        self.put("TESTING.md", "[索引](tests/index.md)\n验完同一包的允许、拒绝和真实结果再移交。\n")
        self.validate()
        self.put("TESTING.md", "# 章程\n[索引](tests/index.md)\n<!-- 备注 -->\n" + "\n" * 90 + "待定")
        self.validate("缺少流程正文")
        self.put("TESTING.md", "仅文字 tests/index.md\n")
        self.validate("缺少到 tests/index.md", strict=False)
        self.put(INDEX, "[伪回链](https://example.invalid/TESTING.md)")
        self.validate("缺少到 TESTING.md")

    def test_missing_files_and_modules(self):
        self.put("tests/chat/index.md")
        self.put(INDEX, "\n[不存在](ghost/index.md)\n", "a")
        (self.root / CHECK).unlink()
        out = self.validate("未登记 tests/chat/index.md")
        for name in ("tests/ghost/index.md", "tests/chat/checklist.md", CHECK):
            self.assertIn(name, out)

    def test_dead_links(self):
        self.put(MODULE, "\n[脚本](api/missing.py)\n", "a")
        self.put(CHECK, "\n- [自动] `python3 tests/auth/ui/dead.ts`\n", "a")
        self.assertIn("tests/auth/api/missing.py", self.validate("脚本不存在：tests/auth/ui/dead.ts"))

    def test_orphans_not_credited_by_comments_or_other_modules(self):
        self.put("tests/auth/api/session.py")
        self.put("tests/auth/e2e/go").chmod(0o755)
        self.put("tests/chat/index.md", "`tests/auth/e2e/go`")
        self.put("tests/chat/checklist.md", "- [人工必核] 核对消息。")
        self.put(INDEX, "\n[聊天](chat/index.md) [清单](chat/checklist.md)\n", "a")
        out = self.validate("孤儿脚本：tests/auth/api/session.py")
        self.assertIn("孤儿脚本：tests/auth/e2e/go", out)

    def test_helper_conventions_and_direct_sibling_imports(self):
        directory = "tests/auth/api/"
        for name in ("__init__.py", "common.py", "user.fixture.ts", "shared/helper.py", "fixtures/data.js",
                     "helpers.py", "client.ts", "mock.cjs", "setup.js"):
            self.put(directory + name)
        self.put(directory + "entry.py", "from .helpers import make_user\n# import unused\n")
        self.put(directory + "entry.ts", "import { login } from './client';\n"
                 "const mock = require('./mock.cjs');\nimport './setup.js';\n")
        self.put(MODULE, "\n`api/entry.py` · `api/entry.ts`\n", "a")
        self.validate()
        self.put(directory + "unused.py")
        self.put(directory + "common.spec.ts")
        out = self.validate("孤儿脚本：tests/auth/api/unused.py")
        self.assertIn("孤儿脚本：tests/auth/api/common.spec.ts", out)
        self.put(MODULE, "\n`api/common.spec.ts` · `api/unused.py`\n", "a")
        self.validate()

    def test_shared_direct_scripts_need_public_reference(self):
        for name in ("__init__.py", "README.md", "types.d.ts", "metadata.json", "lib/helper.py"):
            self.put("tests/shared/" + name)
        self.put("tests/shared/probe.py")
        self.put("tests/shared/smoke.sh")
        self.put(MODULE, "\n`tests/shared/probe.py`\n", "a")
        self.assertIn("0 个错误，2 个警告", self.validate(strict=False))
        self.validate("未登记公共脚本：tests/shared/probe.py")
        self.put(ENV, "\n[探针](probe.py)\n", "a")
        self.put(INDEX, "\n`shared/smoke.sh`\n", "a")
        self.validate()

    def test_fenced_commands_and_private_tree(self):
        self.put("tests/auth/api/session.py")
        self.put("tests/auth/api/.local/private.py")
        self.put(MODULE, "\n```sh\npython3 tests/auth/api/session.py\n```\n", "a")
        self.validate()
        self.put(MODULE, "\n```sh\npython3 tests/auth/api/gone.py\n```\n", "a")
        self.validate("脚本不存在：tests/auth/api/gone.py")

    def test_invalid_directory_column(self):
        self.put(INDEX, "\n| `missing/` | 未建模块 | 无 | 无 |\n", "a")
        self.validate("模块目录不存在：tests/missing/")

    def test_checklist_coverage(self):
        self.put(CHECK, "- [ ] 无覆盖标记\n1. [未知] 未知\n* [自动] 无入口\n- [自动][人工必核] 冲突\n")
        out = self.validate("原生选择器")
        self.assertEqual(out.count("覆盖标记"), 3)
        self.put(CHECK, "# 只有标题\n")
        self.validate("缺少测试清单条目")

    def test_review_entry_and_background_table(self):
        self.put("tests/auth/ui/capture.ts")
        self.put(CHECK, "说明段落。\n\n| 前置 | 边界 |\n| --- | --- |\n| 沙箱 | 只读 |\n\n"
                 "- [实拍复核][web] `login screenshot` 登录按钮完整可见。\n"
                 "- [实拍复核] `capture --out page.png` 登录提示不遮住按钮。\n"
                 "- [实拍复核] [采集](ui/capture.ts) 双窗口退出后均回到登录页。\n")
        self.validate()
        self.put(CHECK, "- [实拍复核] 核对登录页。\n- [实拍复核] [说明](index.md)\n"
                 "- [实拍复核] 对比 `login.png`\n- 前置无标记\n", "a")
        out = self.validate("覆盖标记")
        self.assertEqual(out.count("缺采集入口"), 3)

    def test_manual_needs_action_and_verdict_in_list_or_table(self):
        for text in ("", "[ios][dev] <!-- 只有注释 -->", "待定。", "核对窗口。", "点击退出。", "退出应用。",
                     "操作：待定，结果：待定。", "`TODO`", "打开菜单，待定", "Click logout.", "打开 App", "检查后台。"):
            with self.subTest(text=text):
                self.put(CHECK, "- [人工必核]" + text)
                self.validate("操作和判据", strict=False)
        header = "| 操作 | 预期 | 覆盖 |\n| --- | --- | --- |\n"
        self.put(CHECK, header + "| | | [人工必核] |")
        self.validate("操作和判据")
        self.put(CHECK, header + "| 退出 | 窗口关闭 | [人工必核] |\n"
                 "- [人工必核][web] 退出后无法打开旧会话。\n- [人工必核] 切号 → 旧消息消失。\n"
                 "- [人工必核] 点击退出返回登录页。\n- [人工必核] Click logout and expect the sign-in screen.")
        self.validate()

    def test_photo_needs_scene_and_criterion(self):
        self.put("tests/auth/ui/capture.ts")
        self.put(MODULE, "\n[采集](ui/capture.ts)\n", "a")
        for text in ("`NoSuchScene993`", "`logout` 逐张核图。", "`logout` 核图判据：待定", "`logout` 预期：TODO", "`logout` 核图。", "`capture` 逐张核对。", "`ui/capture.ts` 待定",
                     "ui/capture.ts", "[采集](ui/capture.ts)", "[ios] `capture` <!-- 按钮可见 -->"):
            with self.subTest(text=text):
                self.put(CHECK, "- [实拍复核] " + text)
                self.validate("核图判据", strict=False)
        for text in ("退出后两窗都显示登录页。", "`TODO` 两窗都回登录页。", "`待定` 不应溢出。"):
            self.put(CHECK, "- [实拍复核] " + text)
            self.validate("缺采集入口")
        self.put(CHECK, "| 场景 | 预期 | 覆盖 |\n| --- | --- | --- |\n| `logout` | 登录页可见 | [实拍复核] |\n"
                 "- [实拍复核] `capture --scene logout` 两窗均回到登录页，按钮可见。")
        self.validate()

    def test_client_requires_module_backlink(self):
        self.put(MODULE, "\n[桌面](checklists/web-desktop.md)\n", "a")
        self.put(CLIENT, "[总索引](../../index.md)\n- [人工必核] 退出后重开窗口，仍停在登录页。\n")
        self.validate(f"{CLIENT}：缺少回链 {MODULE}")
        self.put(CLIENT, "\n[模块](../index.md#clients)\n", "a")
        self.validate()

    def test_local_missing_or_negated(self):
        self.put(".gitignore", "/tests/.runs/\n")
        self.validate("tests/**/.local/")
        self.runs("init")
        self.put("tests/auth/.gitignore", "!.local/\n")
        self.validate("忽略失效")

    def test_forced_add(self):
        for name in ("tests/auth/.local/example", "tests/auth/sub/.local/file", "tests/.runs/run/log"):
            with self.subTest(name=name):
                path = self.put(name)
                self.command("git", "add", "-f", name)
                self.runs("verify", fail="Git 跟踪项")
                self.validate("Git 跟踪项")
                self.assertEqual(self.command("git", "ls-files"), name)
                self.command("git", "rm", "--cached", "-q", name)
                self.assertTrue(path.exists())

    def test_split_clients_with_and_without_common(self):
        self.template("client-checklist.md", CLIENT)
        self.validate(f"{MODULE}：未登记 {CLIENT}")
        self.put(MODULE, "\n[桌面](checklists/web-desktop.md) [手机](checklists/ios.md)\n", "a")
        self.put("tests/auth/checklists/ios.md", "[模块](../index.md)\n- [自动] [脚本](../ui/ios.ts)\n")
        self.put("tests/auth/ui/ios.ts")
        self.validate()
        (self.root / CHECK).unlink()
        for doc, link in ((MODULE, "index.md#clients"), (INDEX, "auth/index.md#clients")):
            content = (self.root / doc).read_text(encoding="utf-8")
            self.put(doc, content.replace("auth/checklist.md" if doc == INDEX else "checklist.md", link))
        self.validate()
        self.put(CLIENT, "- [自动] `../ui/dead.ts`\n- 缺标记\n")
        self.assertIn("覆盖标记", self.validate("tests/auth/ui/dead.ts"))

    def test_environment_registration_markers_and_dead_links(self):
        self.template("environment-checklist.md", PROD)
        self.validate(f"{INDEX}：未登记 {PROD}")
        self.put(INDEX, "\n[生产](environments/prod.md) [联调](environments/dev.md)\n", "a")
        self.validate("tests/environments/dev.md")
        self.put("tests/environments/dev.md", "- [自动] `tests/shared/probe.py`\n- 无标记\n")
        self.assertIn("覆盖标记", self.validate("脚本不存在：tests/shared/probe.py"))
        self.put("tests/shared/probe.py")
        self.put(ENV, "\n[探针](probe.py)\n", "a")
        self.put("tests/environments/dev.md", "- [自动] `tests/shared/probe.py`\n")
        self.validate()


if __name__ == "__main__":
    unittest.main()
