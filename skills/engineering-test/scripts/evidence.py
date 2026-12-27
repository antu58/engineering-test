"""比对受信宿主计划和回执。只有显式指定的仓外裁判可实开成品。"""

import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys

DIGEST = re.compile("[0-9a-f]{64}")


def label(value):
    return isinstance(value, str) and value.strip() and value == value.strip()


def decode(data):
    def unique(pairs):
        data = dict(pairs)
        if len(data) != len(pairs):
            raise ValueError("证据或计划存在重复字段")
        return data

    try:
        doc = json.loads(data, object_pairs_hook=unique)
        json.dumps(doc, allow_nan=False)
    except (ValueError, RecursionError) as exc:
        raise ValueError("证据或计划不是有效的唯一键 JSON") from exc
    if not isinstance(doc, dict):
        raise ValueError("证据和计划须为 JSON 对象")
    return doc


def load(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("证据和计划须为独立普通文件")
    data = path.read_bytes()
    return decode(data), hashlib.sha256(data).hexdigest()


def plan(path):
    doc, digest = load(path)
    stage, subject = doc.get("stage"), doc.get("subject")
    if not isinstance(subject, dict) or not all(label(subject.get(k)) for k in ("candidate", "environment", "suite")):
        raise ValueError("计划缺候选、环境或断言版本")
    if stage == "external":
        cases, sampling = subject.get("scenarios"), subject.get("sampling")
        k, threshold = doc.get("k"), doc.get("threshold")
        if not (label(subject.get("model")) and label(subject.get("tools"))
                and isinstance(sampling, dict) and sampling
                and all(label(key) and (type(v) in (int, float, bool) or label(v)) for key, v in sampling.items())
                and isinstance(cases, dict) and cases
                and all(label(c) and label(v) for c, v in cases.items())
                and type(k) is int and k > 0 and type(threshold) in (float, int) and 0 < threshold <= 1):
            raise ValueError("外部计划须固定模型、工具、采样、场景版本、独立次数和阈值")
    elif stage in ("merge", "package"):
        checks = doc.get("checks")
        if not (isinstance(checks, list) and checks and all(map(label, checks)) and len(set(checks)) == len(checks)):
            raise ValueError("计划须指定非空、不重复的应验项")
        if stage == "package":
            bad = doc.get("reject")
            good = subject["candidate"]
            if not (DIGEST.fullmatch(good) and isinstance(bad, dict) and bad and good not in bad
                    and all(DIGEST.fullmatch(key) and case in checks for key, case in bad.items())):
                raise ValueError("成品计划须区分最终摘要与已知坏包，并指定同一条应失败的断言")
    else:
        raise ValueError("计划仅接受 merge、package 或 external，固定回放不能算独立实测")
    return doc, digest


def external(folder, spec, rows, plan_digest):
    cases, k = spec["subject"]["scenarios"], spec["k"]
    seen, traces, failed = set(), set(), set()
    for row in rows:
        case, index, trace = row.get("case"), row.get("round"), row.get("trace")
        if not (label(case) and case in cases and type(index) is int and 1 <= index <= k
                and (case, index) not in seen and row.get("reset") is True and row.get("redline") is False
                and row.get("status") in ("PASS", "FAIL") and label(trace)):
            raise ValueError("独立证据缺轮、重复、未重置、触及红线或未实测")
        seen.add((case, index))
        path = folder / trace
        if (not path.is_relative_to(folder) or ".." in path.parts or path.resolve() != path.absolute()
                or not path.is_file()):
            raise ValueError("轨迹证据缺失或越界")
        record, digest = load(path)
        info = path.stat()
        identity = (info.st_dev, info.st_ino)
        if (identity in traces or digest != row.get("sha256") or record.get("run") != folder.name
                or record.get("plan_sha256") != plan_digest or record.get("ref") != row["ref"]
                or record.get("case") != case or type(record.get("round")) is not int or record["round"] != index
                or not isinstance(record.get("trace"), (list, dict)) or not record["trace"]):
            raise ValueError("轨迹证据重复或与本次采集、计划和轮次不符")
        traces.add(identity)
        if row["status"] == "FAIL":
            failed.add(case)
    if len(seen) != len(cases) * k or (len(cases) - len(failed)) / len(cases) < spec["threshold"]:
        raise ValueError("独立证据缺轮或 pass^k 未达事前阈值")
    return f"独立采集证据相符，pass^{k} = {len(cases) - len(failed)}/{len(cases)}"


def check(folder, marker, expected, source, judge=None):
    spec, digest = plan(expected)
    if marker.stat().st_nlink != 1 or marker.read_text(encoding="ascii") != digest:
        raise ValueError("缺少事前计划或计划已变更")
    stage = spec["stage"]
    if judge is None:
        receipt, _ = load(source)
    else:
        # 不从项目、计划或回执取命令。只给验收方运行 ID，不把期望答案交给它。
        if (stage != "package" or not judge.is_absolute() or judge.resolve() != judge
                or any(parent.samefile(Path.cwd()) for parent in judge.parents)
                or judge.suffix != ".py" or not judge.is_file() or judge.stat().st_nlink != 1):
            raise ValueError("仅成品可指定仓外独立 Python 裁判绝对路径")
        result = subprocess.run([sys.executable, "-I", "-B", judge, folder.name], cwd=judge.parent,
                                stdin=subprocess.DEVNULL, capture_output=True)
        if result.returncode:
            raise ValueError("独立裁判实开失败")
        receipt = decode(result.stdout)
    if (receipt.get("run") != folder.name or receipt.get("stage") != stage
            or json.dumps(receipt.get("observed"), sort_keys=True) != json.dumps(spec["subject"], sort_keys=True)):
        raise ValueError("本次候选、阶段、环境、断言或采集配置与事前计划不符")
    rows = receipt.get("results")
    if not (isinstance(rows, list) and rows and all(isinstance(r, dict) and label(r.get("ref")) for r in rows)
            and len({r["ref"] for r in rows}) == len(rows)):
        raise ValueError("证据为空或独立运行引用缺失、重复")
    for row in rows:
        skipped = row.get("skipped", 0)
        failed = row.get("failed")
        if (type(skipped) is not int or skipped != 0 or
                ("failed" in row and (type(failed) is not int or failed < 0
                                      or bool(failed) != (row.get("status") == "FAIL")
                                      or type(row.get("hits")) is int and failed > row["hits"]))):
            raise ValueError("证据含跳过或与原生失败数矛盾")
    if stage == "external":
        return external(folder, spec, rows, digest)
    package = stage == "package"
    target = spec["subject"]["candidate"] if package else None
    required = {(target, case): "PASS" for case in spec["checks"]}
    if package:
        required.update({(bad, case): "FAIL" for bad, case in spec["reject"].items()})
    for row in rows:
        artifact = row.get("artifact") if package else None
        case, hits = row.get("case"), row.get("hits")
        if not (label(case) and (not package or label(artifact)) and type(hits) is int and hits > 0
                and row.get("kind") == ("launch" if package else "combination")
                and (row.get("status") != "FAIL" or row.get("reason") == "assertion")
                and (artifact, case) in required and required.pop((artifact, case)) == row.get("status")):
            raise ValueError("证据重复、零命中、实测方式或目标断言结果不符")
    if required:
        raise ValueError(f"缺少 {len(required)} 项证据")
    if not package:
        return "合流组合证据相符"
    if judge is None:
        return "仅核对回执，未启动裁判，不可移交。回执所列成品实开与坏包拒绝证据相符"
    return "独立实开成品，已知坏包被目标断言拒绝"
