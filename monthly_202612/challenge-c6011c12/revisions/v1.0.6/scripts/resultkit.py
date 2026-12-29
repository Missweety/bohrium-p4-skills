"""resultkit — 统一的结果元数据、执行日志与退出码。

设计原则：
1. 结果文件是"这次运行真实发生了什么"的记录，不是愿望清单；写盘前自检
   文件是否真的存在、JSON 是否可解析。
2. 任何失败都要留下 result.json（status=blocked + reason.code），
   这样上游 AI 能原样引用原因，而不是靠猜。
3. 不写绝对路径到产物里（可迁移）；产物路径一律相对 outdir。
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional

SKILL_NAME = "series-style-unifier"
SKILL_VERSION = "1.0.6"

EXIT_OK = 0
EXIT_PARTIAL = 1
EXIT_BLOCKED = 2
EXIT_USAGE = 3

STATUS_BY_EXIT = {0: "success", 1: "partial", 2: "blocked"}


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def ensure_dir(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path


def rel(path: str, root: str) -> str:
    try:
        return os.path.relpath(path, root).replace(os.sep, "/")
    except ValueError:
        return os.path.basename(path)


class Run:
    """一次运行的记账对象。"""

    def __init__(self, outdir: str, case_id: str, skill_name: str = SKILL_NAME,
                 skill_version: str = SKILL_VERSION):
        self.outdir = ensure_dir(outdir)
        self.case_id = case_id if isinstance(case_id, str) and case_id.strip() else "unknown-case"
        self.case_id_source = "input" if isinstance(case_id, str) and case_id.strip() else "placeholder"
        self.skill_name = skill_name
        self.skill_version = skill_version
        self.started = time.time()
        self.outputs: List[Dict[str, Any]] = []
        self.checks: List[Dict[str, Any]] = []
        self.issues: List[Dict[str, str]] = []
        self.notes: List[str] = []
        self.log_path = os.path.join(self.outdir, "run.log")
        self.journal_path = os.path.join(self.outdir, "journal.jsonl")
        self.stage = "init"
        self.log("run.start", case_id=self.case_id, outdir=self.outdir)

    # -- 记录 ------------------------------------------------------------- #
    def log(self, event: str, **fields: Any) -> None:
        stamp = time.strftime("%H:%M:%S")
        payload = " ".join("%s=%s" % (k, v) for k, v in fields.items())
        line = "[%s] %-22s %s" % (stamp, event, payload)
        with open(self.log_path, "a", encoding="utf-8") as handle:
            handle.write(line.rstrip() + "\n")
        record = {"t": round(time.time() - self.started, 4), "event": event}
        record.update({k: (str(v) if not isinstance(v, (int, float, bool, list, dict, type(None))) else v)
                       for k, v in fields.items()})
        with open(self.journal_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def note(self, text: str) -> None:
        self.notes.append(text)
        self.log("note", text=text)

    def issue(self, code: str, detail: str, severity: str = "error") -> None:
        self.issues.append({"code": code, "detail": detail, "severity": severity})
        self.log("issue", code=code, severity=severity, detail=detail)

    def check(self, check_id: str, name: str, passed: bool, evidence: Any,
              dimension: str = "") -> None:
        self.checks.append({
            "id": check_id,
            "name": name,
            "dimension": dimension,
            "pass": bool(passed),
            "evidence": evidence,
        })
        self.log("check", id=check_id, passed=bool(passed))

    # -- 产物登记 --------------------------------------------------------- #
    def add_output(self, path: str, role: str, note: str = "") -> None:
        self.outputs.append({
            "path": rel(path, self.outdir),
            "role": role,
            "note": note,
            "bytes": os.path.getsize(path) if os.path.exists(path) else 0,
            "sha256": sha256_file(path) if os.path.exists(path) else "",
        })

    # -- 收尾 ------------------------------------------------------------- #
    def _runtime(self) -> Dict[str, Any]:
        try:
            import PIL  # noqa: F401
            pillow = getattr(PIL, "__version__", "unknown")
        except Exception:
            pillow = "missing"
        return {
            "python": platform.python_version(),
            "platform": platform.system(),
            "pillow": pillow,
            "elapsed_sec": round(time.time() - self.started, 3),
            "model_requests": 0,
            "mode": "deterministic-transform",
        }

    def _self_check(self) -> List[str]:
        problems: List[str] = []
        root=os.path.realpath(self.outdir)
        seen=set()
        for item in self.outputs:
            full = os.path.join(self.outdir, item["path"])
            actual=os.path.realpath(full)
            if os.path.commonpath([root,actual])!=root or os.path.islink(full):
                problems.append("invalid-output-path:"+item["path"])
                continue
            if actual in seen:
                problems.append("duplicate-output:"+item["path"])
            seen.add(actual)
            if os.path.exists(full) and not os.path.isfile(full):
                problems.append("not-a-file:"+item["path"])
                continue
            if not os.path.exists(full):
                problems.append("missing-output:%s" % item["path"])
            elif os.path.getsize(full) == 0:
                problems.append("empty-output:%s" % item["path"])
            elif os.path.getsize(full) != item["bytes"] or sha256_file(full) != item["sha256"]:
                problems.append("changed-output:%s" % item["path"])
        failed = [c["id"] for c in self.checks if not c["pass"]]
        if failed:
            self.notes.append("未通过的检查项: %s" % ", ".join(failed))
        return problems

    def payload(self, status: str, reason: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        self.stage = "finalize"
        problems = self._self_check()
        if problems and status == "success":
            status = "partial"
            reason = {"code": "artifact_integrity_error", "detail": ", ".join(problems)}
        failed_checks = [c["id"] for c in self.checks if not c["pass"]]
        by_severity: Dict[str, int] = {}
        for item in self.issues:
            by_severity[item["severity"]] = by_severity.get(item["severity"], 0) + 1
        return {
            "case_id": self.case_id,
            "case_id_source": self.case_id_source,
            "skill": {"name": self.skill_name, "version": self.skill_version},
            "status": status,
            "reason": reason,
            "outputs": self.outputs,
            "checks": self.checks,
            "checks_summary": {
                "total": len(self.checks),
                "passed": len([c for c in self.checks if c["pass"]]),
                "failed": failed_checks,
            },
            "issues_summary": {"total": len(self.issues), "by_severity": by_severity},
            "issues": self.issues,
            "notes": self.notes,
            "self_check": {"ok": not problems, "problems": problems},
            "runtime": self._runtime(),
        }

    def finish(self, status: str, reason: Optional[Dict[str, str]] = None) -> int:
        payload = self.payload(status, reason)
        path = os.path.join(self.outdir, "result.json")
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.outdir, prefix=".result-", delete=False
        ) as handle:
            tmp = handle.name
            try:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.close()
                os.replace(tmp, path)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
        status = payload["status"]
        self.log("run.finish", status=status, checks=len(self.checks),
                 outputs=len(self.outputs), elapsed=payload["runtime"]["elapsed_sec"])
        return {v: k for k, v in STATUS_BY_EXIT.items()}.get(status, EXIT_BLOCKED)


def write_json(path: str, payload: Any) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def read_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def blocked(run: Run, code: str, detail: str) -> int:
    run.log("run.blocked", code=code, detail=detail)
    return run.finish("blocked", {"code": code, "detail": detail})
