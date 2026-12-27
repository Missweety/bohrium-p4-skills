#!/usr/bin/env python3
"""build_tex.py - run a real LaTeX build and triage its log (stdlib only).
Usage: python scripts/build_tex.py --tex work/src/main.tex --out work/build.json \
           [--engine auto|latexmk|pdflatex|xelatex|lualatex] [--max-passes 3] [--timeout 120]
Writes build.json with engine, command, passes, errors[], warnings[] and the pdf path.
Never reports success unless a PDF was produced by an actual run.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time

PKG = re.compile(r"\\(?:usepackage|RequirePackage)(?:\[[^\]]*\])?\{([^}]*)\}")

ERROR_HINTS = [
    (r"File `([^']*\.(?:sty|cls|bst))' not found", "missing_package"),
    (r"File `([^']+)' not found", "missing_file"),
    (r"Undefined control sequence", "undefined_command"),
    (r"Environment (\w+) undefined", "undefined_environment"),
    (r"Missing \$ inserted", "math_mode"),
    (r"Runaway argument", "runaway_argument"),
    (r"Unicode character .* not set up", "encoding"),
    (r"Font .* not found|fontspec Error", "missing_font"),
    (r"Emergency stop|Fatal error occurred", "fatal"),
]
WARN_HINTS = [
    (r"Reference `([^']*)' on page (\d+) undefined", "undefined_reference"),
    (r"Citation `([^']*)' on page (\d+) undefined", "undefined_citation"),
    (r"Label `([^']*)' multiply defined", "duplicate_label"),
    (r"Overfull \\hbox \(([\d.]+)pt too wide\)", "overfull_hbox"),
    (r"Package \w+ Warning: (.+)", "package_warning"),
]
FL = re.compile(r"^(\.{0,2}/?[\w./\\-]+\.(?:tex|sty|cls|bib)):(\d+): (.+)$")
CJKPKG = re.compile(r"\\(?:documentclass|usepackage)(?:\[[^\]]*\])?\{[^}]*(ctex|xeCJK|fontspec)")


def classify(message):
    for pattern, kind in ERROR_HINTS:
        if re.search(pattern, message):
            return kind
    return "latex_error"


def run(cmd, cwd, timeout):
    started = time.time()
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout)
        return {"cmd": " ".join(cmd), "returncode": proc.returncode,
                "seconds": round(time.time() - started, 1),
                "stdout": proc.stdout.decode("utf-8", "replace")[-3000:]}
    except FileNotFoundError:
        return {"cmd": " ".join(cmd), "returncode": 127, "seconds": 0.0, "error": "not installed"}
    except subprocess.TimeoutExpired:
        return {"cmd": " ".join(cmd), "returncode": 124, "seconds": timeout, "error": "timeout"}


def file_signature(path):
    if not os.path.isfile(path):
        return None
    st = os.stat(path)
    with open(path, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    return {"mtime_ns": st.st_mtime_ns, "bytes": st.st_size, "sha256": digest}


def project_hashes(root):
    excluded = {".pdf", ".log", ".aux", ".out", ".toc", ".lof", ".lot", ".fls", ".fdb_latexmk", ".synctex.gz"}
    result = {}
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in sorted(names):
            path = os.path.join(base, name)
            if os.path.splitext(name)[1].lower() in excluded or name in {"build.json", "env.json"}:
                continue
            with open(path, "rb") as fh:
                result[os.path.relpath(path, root)] = hashlib.sha256(fh.read()).hexdigest()
    return result


def parse_log(log_text):
    errors, warnings, rows = [], [], log_text.splitlines()
    for i, row in enumerate(rows):
        hit = FL.match(row.strip())
        if hit:
            errors.append({"type": classify(hit.group(3)), "file": hit.group(1),
                           "line": int(hit.group(2)), "message": hit.group(3)[:300]})
            continue
        if row.startswith("! "):
            msg = row[2:].strip()
            if any(msg == e["message"][:300] for e in errors):
                continue
            line_no, where = 0, ""
            for nxt in rows[i + 1:i + 9]:
                low = nxt.strip()
                target = re.match(r"l\.(\d+)", low)
                if low.endswith(".tex") or ".tex (" in low:
                    where = low[:160]
                if target:
                    line_no = int(target.group(1))
                    break
            errors.append({"type": classify(msg), "file": where, "line": line_no,
                           "message": msg[:300]})
    for pattern, kind in WARN_HINTS:
        for m in re.finditer(pattern, log_text):
            warnings.append({"type": kind, "message": m.group(0)[:200]})
    return errors, warnings[:80]


def finish(out, report, code):
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    if report.get("available"):
        env = {"engine": report["engine"], "engine_version": report.get("engine_version", "unknown"),
               "packages": report.get("packages", []), "source_sha1": report.get("source_sha1"),
               "command": report.get("command"), "repro": report.get("repro"),
               "project_sha256": report.get("project_sha256"),
               "compiled": report.get("compiled"), "pdf": report.get("pdf")}
        with open(os.path.join(os.path.dirname(os.path.abspath(out)), "env.json"),
                  "w", encoding="utf-8") as fh:
            json.dump(env, fh, ensure_ascii=False, indent=1)
    print("verdict=%s engine=%s compiled=%s passes=%d errors=%d warnings=%d"
          % (report["verdict"], report["engine"], report["compiled"], report["passes"],
             len(report["errors"]), len(report["warnings"])))
    for e in report["errors"][:8]:
        print("  ! %s %s:%s %s" % (e["type"], os.path.basename(str(e["file"])), e["line"], e["message"]))
    return code


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tex", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--engine", default="auto",
                    choices=["auto", "latexmk", "pdflatex", "xelatex", "lualatex"])
    ap.add_argument("--max-passes", type=int, default=3)
    ap.add_argument("--timeout", type=int, default=120)
    a = ap.parse_args()
    tex = os.path.abspath(a.tex)
    workdir, job = os.path.dirname(tex), os.path.splitext(os.path.basename(tex))[0]
    pdf, log = os.path.join(workdir, job + ".pdf"), os.path.join(workdir, job + ".log")
    rep = {"tex": tex, "job": job, "engine": a.engine, "available": False, "compiled": False,
           "passes": 0, "attempts": [], "pdf": None, "log": log, "errors": [], "warnings": [],
           "verdict": "fail"}
    if not os.path.isfile(tex):
        rep["errors"] = [{"type": "missing_main_file", "file": tex, "line": 0,
                          "message": "tex file not found"}]
        return finish(a.out, rep, 1)
    text = open(tex, encoding="utf-8", errors="replace").read()
    project_text = "\n".join(open(os.path.join(base,name),encoding="utf-8",errors="replace").read()
                             for base,dirs,names in os.walk(workdir) for name in names if name.endswith(".tex"))
    engine = a.engine
    if engine == "auto":
        engine = "xelatex" if CJKPKG.search(project_text) else "pdflatex"
        engine = "latexmk-" + engine if shutil.which("latexmk") else engine
    binary = engine.split("-")[0]
    rep["engine"] = engine
    if not shutil.which(binary):
        rep["verdict"] = "blocked"
        rep["errors"] = [{"type": "engine_unavailable", "file": tex, "line": 0,
                          "message": binary + " not installed; static checks only, do not claim a build"}]
        return finish(a.out, rep, 1)
    rep["available"] = True
    ver = (run([binary, "--version"], workdir, 20).get("stdout") or "unknown")
    rep["engine_version"] = ver.splitlines()[0].strip() if ver.strip() else "unknown"
    packages = []
    for name in PKG.findall(text):
        packages += [p.strip() for p in name.split(",") if p.strip()]
    rep["packages"] = sorted(dict.fromkeys(packages))
    rep["source_sha1"] = hashlib.sha1(open(tex, "rb").read()).hexdigest()
    rep["project_sha256"] = project_hashes(workdir)
    rep["pdf_before"] = file_signature(pdf)
    flags = ["-interaction=nonstopmode", "-file-line-error", "-halt-on-error"]
    if engine.startswith("latexmk"):
        cmds = [["latexmk", "-xelatex" if engine.endswith("xelatex") else "-pdf", "-g"] + flags + [job + ".tex"]]
    else:
        cmds = [[binary] + flags + [job + ".tex"]] * min(2, max(1, a.max_passes))
    latexmk_mode = (["-xelatex" if engine.endswith("xelatex") else "-pdf"] if engine.startswith("latexmk") else [])
    rep["command"] = " ".join([engine.split("-")[0]] + latexmk_mode + flags + [job + ".tex"])
    rep["repro"] = ("cd %s && %s  # %d pass(es), engine %s"
                    % (workdir, " && ".join(" ".join(c) for c in cmds), len(cmds), rep["engine_version"]))
    for cmd in cmds:
        rep["attempts"].append(run(cmd, workdir, a.timeout))
        rep["passes"] += 1
        if rep["attempts"][-1]["returncode"]:
            break
        if rep["passes"] >= 2 and len(cmds) < max(1,a.max_passes) and os.path.isfile(log):
            current = open(log,encoding="utf-8",errors="replace").read()
            if re.search(r"Rerun to get|Label\(s\) may have changed|Rerun LaTeX",current,re.I):
                cmds.append(cmd)
    rep["returncode"] = rep["attempts"][-1].get("returncode") if rep["attempts"] else None
    log_text = open(log, encoding="utf-8", errors="replace").read()[-4_000_000:] \
        if os.path.isfile(log) else ""
    if not log_text:
        log_text = "\n".join(r.get("stdout", "") for r in rep["attempts"])
    rep["errors"], rep["warnings"] = parse_log(log_text)
    rep["repro"] = "cd %s && %s  # actual attempted commands" % (
        workdir," && ".join(attempt["cmd"] for attempt in rep["attempts"]))
    rep["pdf_after"] = file_signature(pdf)
    pdf_fresh = bool(rep["pdf_after"]) and rep["pdf_after"] != rep["pdf_before"]
    pdf_valid = False
    if pdf_fresh:
        with open(pdf,"rb") as fh:
            pdf_valid = fh.read(5) == b"%PDF-"
    rep["pdf"] = pdf if pdf_valid else None
    if os.path.isfile(pdf) and not pdf_fresh:
        rep["errors"].append({"type":"stale_pdf","file":pdf,"line":0,
                              "message":"PDF was not changed by this run; refusing to count a pre-existing artifact"})
    elif pdf_fresh and not pdf_valid:
        rep["errors"].append({"type":"invalid_pdf","file":pdf,"line":0,
                              "message":"new output lacks the %PDF- header"})
    rep["compiled"] = bool(rep["pdf"]) and not rep["returncode"] and not rep["errors"]
    rep["verdict"] = "pass" if rep["compiled"] else \
        "review" if rep["pdf"] and not rep["returncode"] else "fail"
    return finish(a.out, rep, 0 if rep["compiled"] else 1)


if __name__ == "__main__":
    sys.exit(main())
