#!/usr/bin/env python3
"""tex_lint.py - static LaTeX checks; no TeX distribution required.
Checks \\cite vs .bib/\\bibitem, \\ref vs \\label, duplicate labels, environment and
brace balance, \\input targets, figure files, CJK without ctex/xeCJK.
Usage: python scripts/tex_lint.py --project work/src [--main main.tex] \
           --out work/lint.json [--prose work/prose.txt]
Exit 0 when no error-level finding; warnings are allowed.
"""
import argparse, glob, json, os, re, sys

CITE = re.compile(r"\\[A-Za-z]*[Cc]ite[A-Za-z]*\*?\s*(?:\[[^\]]*\]\s*)*\{([^}]*)\}")
REF = re.compile(r"\\(?:ref|eqref|autoref|cref|Cref|pageref|nameref)\*?\s*\{([^}]*)\}")
LABEL = re.compile(r"\\label\s*\{([^}]*)\}")
BIBKEY = re.compile(r"@[A-Za-z]+\s*[{(]\s*([^,\s]+)\s*,")
BIBITEM = re.compile(r"\\bibitem(?:\[[^\]]*\])?\{([^}]*)\}")
ENV = re.compile(r"\\(begin|end)\{([^}]*)\}")
INCL = re.compile(r"\\(?:input|include|subfile)\s*\{([^}]*)\}")
GRAPH = re.compile(r"\\includegraphics\*?(?:\[[^\]]*\])?\s*\{([^}]*)\}")
CJKPKG = re.compile(r"(ctex|xeCJK|fontspec)")
VERB = re.compile(r"\\begin\{(verbatim\*?|lstlisting|minted|Verbatim)\}.*?\\end\{\1\}", re.S)
VERB_INLINE = re.compile(r"\\verb\*?(\W)(.*?)\1", re.S)
CJK = re.compile(r"[\u4e00-\u9fff]")
TITLE = re.compile(r"\\title\s*[\[{]")
AUTHOR = re.compile(r"\\author\s*[\[{]")
ABS = re.compile(r"\\begin\{abstract\}")
KEYWORDS = re.compile(r"\\keywords?\s*\{|\\begin\{keywords\}")
BIBFILE = re.compile(r"\\bibliography\s*\{([^}]*)\}")
FLOAT = re.compile(r"\\begin\{(figure|table)\*?\}(.*?)\\end\{\1\*?\}", re.S)
GRAPH_EXT = (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".ps", ".svg")

def read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw=fh.read()
        if str(path).lower().endswith(".tex"):
            raw=masked(raw)
        return re.sub(r"(?<!\\)((?:\\\\)*)%[^\n]*",r"\1",raw)

def masked(text):
    # Preserve source line numbers when skipping example code.
    def blank(m):
        return re.sub(r"[^\n]", " ", m.group())
    return VERB_INLINE.sub(blank, VERB.sub(blank, text))


def collect(main, project):
    root=os.path.realpath(project)
    files, missing, stack = {}, [], [(main, 0)]
    seen=set()
    while stack:
        path, depth = stack.pop()
        identity=os.path.realpath(path)
        if identity in seen:
            continue
        seen.add(identity)
        files[path] = read(path)
        if files[path]:
            for name in INCL.findall(files[path]):
                base, bare = os.path.dirname(path), name.strip()
                target = next((os.path.join(folder, bare + e) for folder in dict.fromkeys([os.path.dirname(main),base]) for e in ("", ".tex")
                               if os.path.commonpath([root,os.path.realpath(os.path.join(folder,bare+e))])==root and os.path.isfile(os.path.join(folder, bare + e))), None)
                stack.append((target, depth + 1)) if target else missing.append((path, bare))
    return files, missing

def hits(pat, text): return [(m, text.count("\n", 0, m.start()) + 1) for m in pat.finditer(text)]

def issue(bucket, kind, path, line, message): bucket.append({"type": kind, "file": path, "line": line, "message": message})

def to_prose(text):
    body = VERB_INLINE.sub(" ", VERB.sub(" ", text))
    body = re.sub(r"\\(?:cite|ref|eqref|autoref|cref|Cref|pageref|label|includegraphics|begin|end"
                  r"|usepackage|documentclass|bibliography|bibliographystyle|input|include)"
                  r"\*?(?:\[[^\]]*\])?\{[^}]*\}", " ", body)
    body = re.sub(r"[{}$&_^~]", " ", re.sub(r"\\[A-Za-z@]+\*?", " ", body))
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"\n{3,}", "\n\n", body))

def finish(out, data):
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    print("verdict=%s errors=%d warnings=%d" % (data["verdict"], len(data["errors"]), len(data["warnings"])))
    for e in data["errors"][:8]: print("  !", e["type"], "%s:%s" % (os.path.basename(e["file"]), e["line"]), e["message"])
    for w in data["warnings"][:6]: print("  ~", w["type"], w["message"])
    return 0 if not data["errors"] else 1

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".")
    ap.add_argument("--main", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--prose", default="")
    a = ap.parse_args()
    errors, warnings = [], []
    cands = sorted(glob.glob(os.path.join(a.project, "**", "*.tex"), recursive=True))
    main_tex = os.path.join(a.project, a.main) if a.main else next(
        (p for p in cands if "\\documentclass" in read(p)), cands[0] if cands else "")
    if not main_tex or not os.path.isfile(main_tex):
        issue(errors, "no_main_file", "", 0, "no .tex with \\documentclass under project")
        return finish(a.out, {"verdict": "fail", "main": main_tex, "files": [], "stats": {},
                              "errors": errors, "warnings": warnings})
    files, missing_inputs = collect(main_tex, a.project)
    joined = "\n".join(files.values())
    for path, name in missing_inputs:
        issue(errors, "missing_input", path, 0, "\\input target not found: %s" % name)
    if "\\documentclass" not in files[main_tex]:
        issue(errors, "no_documentclass", main_tex, 0, "main file lacks \\documentclass")
    if "\\begin{document}" not in joined or "\\end{document}" not in joined:
        issue(errors, "no_document_env", main_tex, 0, "missing \\begin/\\end{document}")

    labels, refs, cites = {}, [], []
    for path, text in files.items():
        for m, ln in hits(LABEL, text):
            key = m.group(1).strip()
            if key in labels:
                issue(errors, "duplicate_label", path, ln,
                      "label '%s' already at %s:%d" % (key, labels[key][0], labels[key][1]))
            else:
                labels[key] = (path, ln)
        refs += [(key.strip(), path, ln) for m, ln in hits(REF, text) for key in m.group(1).split(",") if key.strip()]
        cites += [(k.strip(), path, ln) for m, ln in hits(CITE, text)
                  for k in m.group(1).split(",") if k.strip()]
        base = os.path.dirname(path)
        for m, ln in hits(GRAPH, text):
            name = m.group(1).strip()
            if not name.startswith("\\") and not any(
                    os.path.isfile(os.path.join(folder, name + e)) for folder in [os.path.dirname(main_tex),base] for e in ("",) + GRAPH_EXT):
                issue(errors, "missing_figure", path, ln, "figure file not found: %s" % name)
        stack = []
        for m, ln in hits(ENV, text):
            kind, name = m.group(1), m.group(2).strip()
            if kind == "begin":
                stack.append((name, ln))
            elif stack and stack[-1][0] == name:
                stack.pop()
            else:
                issue(errors, "environment_mismatch", path, ln, "\\end{%s} closes nothing open" % name)
                stack and stack.pop()
        for name, ln in stack:
            issue(errors, "environment_unclosed", path, ln, "\\begin{%s} not closed" % name)
        body, depth, neg = VERB_INLINE.sub(" ", VERB.sub(" ", text)), 0, 0
        for m in re.finditer(r"(?<!\\)[{}]", body):
            depth += 1 if m.group(0) == "{" else -1
            if depth < 0 and not neg:
                neg = body.count("\n", 0, m.start()) + 1
        if neg or depth:
            issue(errors, "unbalanced_braces", path, neg, "extraneous '}'" if neg else "%d unclosed '{'" % depth)

    bibkeys = {m.group(1).strip() for m in BIBITEM.finditer(joined)}
    # Only declared databases are available to the document.
    databases = set()
    resource = re.compile(r"\\(?:bibliography|addbibresource|addglobalbib|addsectionbib)\s*(?:\[[^\]]*\]\s*)?\{([^}]+)\}")
    root = os.path.dirname(os.path.abspath(main_tex))
    for path,text in files.items():
        for match,ln in hits(resource,text):
            for raw in match.group(1).split(","):
                name = raw.strip()
                if not name or "\\" in name:
                    issue(warnings,"dynamic_bibliography",path,ln,"unresolved database expression")
                    continue
                bf = os.path.realpath(os.path.join(root, name if name.lower().endswith(".bib") else name+".bib"))
                if os.path.commonpath([os.path.realpath(a.project),bf]) != os.path.realpath(a.project) or not os.path.isfile(bf):
                    issue(errors,"missing_bib_file",path,ln,"bibliography not available in project: "+name)
                    continue
                if bf in databases:
                    continue
                databases.add(bf)
                for entry,line in hits(BIBKEY,read(bf)):
                    key = entry.group(1)
                    if key in bibkeys:
                        issue(errors,"duplicate_bib_key",bf,line,"duplicate citation key: "+key)
                    bibkeys.add(key)
    if any(key != "*" for key,_,_ in cites) and not bibkeys:
        issue(errors, "no_bibliography", cites[0][1], cites[0][2], "\\cite without any .bib/\\bibitem")
    for key, path, ln in cites:
        if bibkeys and key not in bibkeys and key != "*":
            issue(errors, "cite_key_missing_in_bib", path, ln, "\\cite{%s}: key not in bibliography" % key)
    for key, path, ln in refs:
        if key not in labels:
            issue(errors, "ref_without_label", path, ln, "\\ref{%s}: no matching \\label" % key)
    if CJK.search(joined) and not CJKPKG.search(joined):
        issue(errors, "cjk_without_ctex", main_tex, 0, "CJK text without ctex/xeCJK: use xelatex")
    # template required fields: strict when a .cls is shipped (migrating into a journal template)
    cls_files = glob.glob(os.path.join(a.project, "**", "*.cls"), recursive=True)
    strict = bool(cls_files)
    title_bucket = errors if strict else warnings
    for pat, kind, label in ((TITLE, "missing_title", "\\title"),
                             (AUTHOR, "missing_author", "\\author")):
        if not pat.search(joined):
            issue(title_bucket, kind, main_tex, 0,
                  "template field %s missing%s" % (label, " (a .cls is present)" if strict else ""))
    for pat, kind, label in ((ABS, "missing_abstract", "abstract environment"),
                             (KEYWORDS, "missing_keywords", "\\keywords")):
        if not pat.search(joined):
            issue(warnings, kind, main_tex, 0, "template field %s missing" % label)
    # floats: caption without label breaks \ref-based numbering
    for m, ln in hits(FLOAT, joined):
        body = m.group(2)
        if "\\caption" in body and "\\label" not in body:
            issue(warnings, "float_without_label", main_tex, ln,
                  "%s without \\label: cannot be cross-referenced" % m.group(1))
        if "\\label" in body and "\\caption" in body and body.find("\\label") < body.find("\\caption"):
            issue(warnings, "label_before_caption", main_tex, ln,
                  "place \\label after \\caption so the number resolves to this float")
    if a.prose:
        os.makedirs(os.path.dirname(os.path.abspath(a.prose)) or ".", exist_ok=True)
        with open(a.prose, "w", encoding="utf-8") as fh:
            fh.write("\n\n".join(to_prose(t) for t in files.values()))
    return finish(a.out, {"verdict": "fail" if errors else ("review" if warnings else "pass"),
                          "main": main_tex, "files": sorted(files),
                          "stats": {"labels": len(labels), "bib_keys": len(bibkeys), "cite_calls": len(cites)},
                          "errors": errors, "warnings": warnings})


if __name__ == "__main__":
    sys.exit(main())
