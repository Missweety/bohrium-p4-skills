#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extract nanopublication DRAFTS from a scientific paper (PDF or plain text).

Pipeline
  1. PDF -> text via `pdftotext -layout` (form-feed page separators).
  2. Page -> section-aware blocks -> sentences -> atomic clauses.
  3. Candidate filtering with claim cues.
  4. Rule-based subject-predicate-object drafting against resources/predicate_vocab.json.
  5. Provenance anchoring: verbatim quote + page/col/block/sentence/char span.
  6. Stable content-hash identifiers (sha256, see SKILL.md "ID rule").
  7. Writes paper.txt, paper.json, candidates.json, nanopubs.draft.json, extraction_report.json.

The output is a DRAFT. Every item carries review.status="pending" until an agent
confirms the triple, the minimal evidence span and the publication metadata.
Standard library only. Python >= 3.9.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import zlib
from datetime import datetime, timezone

SCHEMA_VERSION = "1.0"
DEFAULT_VOCAB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "resources", "predicate_vocab.json")

# ----------------------------------------------------------------------------
# text utilities
# ----------------------------------------------------------------------------


def nfkc(s: str) -> str:
    return unicodedata.normalize("NFKC", s)


def canon(s: str) -> str:
    """Canonical form used for hashing and quote matching."""
    s = nfkc(s)
    s = s.replace("\u00ad", "").replace("\u2010", "-").replace("\u2011", "-")
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
    s = s.replace("\ufb01", "fi").replace("\ufb02", "fl").replace("\ufb00", "ff")
    s = s.replace("\ufb03", "ffi").replace("\ufb04", "ffl").replace("\u0153", "oe")
    s = s.replace("\ufb05", "st").replace("\ufb06", "st")
    s = s.replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def canon_key(s: str) -> str:
    """Aggressive canonical form for identity: casefold, punctuation-free numbers."""
    s = canon(s).casefold()
    s = re.sub(r"\[[0-9,\s\-]+\]", "", s)          # citation markers
    s = re.sub(r"(\d+\.\d+)", lambda m: ("%g" % float(m.group(1))), s)
    s = re.sub(r"[^\w\s.%-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def word_count(s: str) -> int:
    return len(re.findall(r"[A-Za-z0-9][^\s]*", s))


def sha256_hex(s) -> str:
    if isinstance(s, bytes):
        return hashlib.sha256(s).hexdigest()
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------------
# PDF ingestion
# ----------------------------------------------------------------------------


def pdf_to_text(pdf_path: str, out_txt: str, report: dict, layout: bool = False,
                engine: str = "auto") -> str:
    """Extract text from a PDF.

    engine="auto" (default): try poppler `pdftotext` first, then fall back to
    the built-in standard-library extractor (no external dependency). Use
    engine="pdftotext" to forbid the fallback and engine="stdlib" to force it.

    Default poppler mode is reflow (no -layout): text then follows column
    reading order, which is what sentence-level anchoring needs. -layout keeps
    the physical grid but interleaves the two columns of a journal page; use it
    only for table-heavy pages via --layout.
    """
    if engine in ("auto", "pdftotext"):
        exe = shutil.which("pdftotext")
        if not exe:
            report["pdftotext"] = {"available": False,
                                   "note": "poppler pdftotext not on PATH"}
            if engine == "pdftotext":
                raise RuntimeError("pdftotext not found and --pdf-engine=pdftotext")
        else:
            cmd = [exe]
            if layout:
                cmd.append("-layout")
            cmd += ["-enc", "UTF-8", pdf_path, out_txt]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            report["pdftotext"] = {"cmd": cmd, "mode": "layout" if layout else "reflow",
                                   "returncode": proc.returncode,
                                   "stderr": proc.stderr.strip()[:2000]}
            if proc.returncode == 0:
                with open(out_txt, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
                if len(re.findall(r"[A-Za-z]", text)) >= 80:
                    report["pdf_engine_used"] = "pdftotext"
                    return text
                report.setdefault("warnings", []).append(
                    "pdftotext produced almost no text; trying stdlib fallback")
            elif engine == "pdftotext":
                raise RuntimeError("pdftotext failed: " + proc.stderr.strip()[:500])
    text, meta = pdf_to_text_stdlib(pdf_path)
    report["stdlib_pdf"] = meta
    report["pdf_engine_used"] = "stdlib"
    with open(out_txt, "w", encoding="utf-8") as fh:
        fh.write(text)
    return text


# ----------------------------------------------------------------------------
# standard-library PDF text extraction (fallback when poppler is unavailable)
# ----------------------------------------------------------------------------

_OBJ_RE = re.compile(rb"(\d+)\s+(\d+)\s+obj(.*?)endobj", re.S)
_CMAP_PAIR_RE = re.compile(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>")
_CMAP_RANGE_RE = re.compile(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>")


def _inflate(raw: bytes) -> bytes:
    for wbits in (15, -15, 47):
        try:
            return zlib.decompress(raw, wbits)
        except zlib.error:
            continue
    try:
        return zlib.decompressobj().decompress(raw)
    except zlib.error:
        return b""


def _stream_of(body: bytes):
    """Return (raw_stream_bytes, dictionary_bytes) or None."""
    i = body.find(b"stream")
    if i < 0:
        return None
    j = i + len(b"stream")
    if body[j:j + 2] == b"\r\n":
        j += 2
    elif body[j:j + 1] in (b"\n", b"\r"):
        j += 1
    k = body.rfind(b"endstream")
    if k < 0:
        return None
    return body[j:k], body[:i]


def _unicode_from_hex(hexbytes: bytes) -> str:
    try:
        raw = bytes.fromhex(hexbytes.decode("ascii"))
    except ValueError:
        return ""
    for enc in ("utf-16-be", "utf-8", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return ""


def _parse_cmap(data: bytes) -> dict:
    cmap = {}
    for blk in re.findall(rb"beginbfchar(.*?)endbfchar", data, re.S):
        for src, dst in _CMAP_PAIR_RE.findall(blk):
            try:
                cmap[int(src, 16)] = _unicode_from_hex(dst)
            except ValueError:
                continue
    for blk in re.findall(rb"beginbfrange(.*?)endbfrange", data, re.S):
        for lo, hi, dst in _CMAP_RANGE_RE.findall(blk):
            try:
                a, b = int(lo, 16), int(hi, 16)
                start = bytes.fromhex(dst.decode("ascii"))
                base = int.from_bytes(start[-2:], "big")
                for off in range(min(b - a, 65535) + 1):
                    cmap[a + off] = chr(base + off)
            except (ValueError, OverflowError):
                continue
    return cmap


def _read_literal(data: bytes, i: int):
    """Read a PDF literal string starting at data[i] == '('; return (bytes, next_i)."""
    out = bytearray()
    depth = 1
    i += 1
    n = len(data)
    escapes = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f",
               b"(": b"(", b")": b")", b"\\": b"\\"}
    while i < n:
        ch = data[i:i + 1]
        if ch == b"\\":
            nxt = data[i + 1:i + 2]
            if nxt in escapes:
                out += escapes[nxt]
                i += 2
            elif nxt.isdigit():
                m = re.match(rb"[0-7]{1,3}", data[i + 1:i + 4])
                if m:
                    out.append(int(m.group(0), 8) & 0xFF)
                    i += 1 + len(m.group(0))
                else:
                    i += 2
            elif nxt in (b"\n", b"\r"):
                i += 2
            else:
                out += nxt
                i += 2
            continue
        if ch == b"(":
            depth += 1
        elif ch == b")":
            depth -= 1
            if depth == 0:
                return bytes(out), i + 1
        out += ch
        i += 1
    return bytes(out), i


def _string_text(raw: bytes, cmap: dict, two_byte: bool) -> str:
    if not cmap:
        return raw.decode("latin-1", "replace")
    if two_byte:
        chars = []
        for k in range(0, len(raw) - 1, 2):
            code = (raw[k] << 8) | raw[k + 1]
            chars.append(cmap.get(code, ""))
        return "".join(chars)
    out = []
    for b in raw:
        out.append(cmap.get(b, chr(b) if 32 <= b < 127 else ""))
    return "".join(out)


_TJ_TOKEN_RE = re.compile(rb"\((?:\\.|[^()\\]|\((?:[^()\\]|\\.)*\))*\)|<[0-9A-Fa-f\s]+>|-?\d+(?:\.\d+)?")
_PDF_OP_RE = re.compile(rb"(TJ|Tj|Td|TD|T\*|Tm|ET|'|\")")


def _content_to_text(data: bytes, cmap: dict, two_byte: bool) -> str:
    """Turn one PDF content stream into line-separated text."""
    if len(data) > 4_000_000:
        data = data[:4_000_000]
    parts, buf = [], []
    i, n = 0, len(data)

    def flush():
        if buf:
            parts.append("".join(buf))
            buf.clear()

    while i < n:
        ch = data[i:i + 1]
        if ch == b"(":
            raw, i = _read_literal(data, i)
            buf.append(_string_text(raw, cmap, two_byte))
            continue
        if ch == b"<" and data[i:i + 2] != b"<<":
            j = data.find(b">", i)
            if j < 0:
                break
            hexs = re.sub(rb"\s+", b"", data[i + 1:j])
            if len(hexs) % 2:
                hexs += b"0"
            try:
                buf.append(_string_text(bytes.fromhex(hexs.decode("ascii")), cmap, two_byte))
            except (ValueError, UnicodeDecodeError):
                pass
            i = j + 1
            continue
        if ch == b"[":
            j = data.find(b"]", i)
            if j < 0:
                break
            pieces = []
            for m in _TJ_TOKEN_RE.finditer(data[i + 1:j]):
                tok = m.group(0)
                if tok.startswith(b"("):
                    raw, _ = _read_literal(tok, 0)
                    pieces.append(_string_text(raw, cmap, two_byte))
                elif tok.startswith(b"<"):
                    hexs = re.sub(rb"\s+", b"", tok[1:-1])
                    if len(hexs) % 2:
                        hexs += b"0"
                    try:
                        pieces.append(_string_text(bytes.fromhex(hexs.decode("ascii")),
                                                   cmap, two_byte))
                    except (ValueError, UnicodeDecodeError):
                        pass
                else:
                    try:
                        if float(tok) <= -180:
                            pieces.append(" ")
                    except ValueError:
                        pass
            buf.append("".join(pieces))
            i = j + 1
            continue
        m = _PDF_OP_RE.match(data, i)
        if m:
            op = m.group(1)
            if op in (b"Td", b"TD", b"T*", b"Tm", b"ET"):
                flush()
            i = m.end()
            continue
        i += 1
    flush()
    return "\n".join(p for p in (x.strip() for x in parts) if p)


def pdf_to_text_stdlib(pdf_path: str):
    """Best-effort PDF text extraction with zlib/re only.

    Returns (text, meta). Not a full PDF renderer: it reads page content
    streams, applies a merged ToUnicode CMap when one can be parsed, and emits
    one line per text-positioning operator. Scanned PDFs (image-only) yield no
    text and are reported as unreadable by the caller.
    """
    with open(pdf_path, "rb") as fh:
        data = fh.read()
    objs, decoded = {}, {}
    for m in _OBJ_RE.finditer(data):
        objs[int(m.group(1))] = m.group(3)

    def decode_stream(body):
        st = _stream_of(body)
        if not st:
            return None
        raw, head = st
        if b"FlateDecode" in head:
            return _inflate(raw)
        return raw

    # expand object streams so /Type /Page dictionaries become visible
    for num, body in list(objs.items()):
        if b"/ObjStm" not in body[:400]:
            continue
        st = _stream_of(body)
        if not st:
            continue
        raw, head = st
        payload = _inflate(raw) if b"FlateDecode" in head else raw
        m_n = re.search(rb"/N\s+(\d+)", head)
        m_f = re.search(rb"/First\s+(\d+)", head)
        if not (m_n and m_f):
            continue
        first = int(m_f.group(1))
        pairs = re.findall(rb"(\d+)\s+(\d+)", payload[:first])
        offsets = [(int(a), int(b)) for a, b in pairs]
        for idx, (onum, off) in enumerate(offsets):
            end = offsets[idx + 1][1] if idx + 1 < len(offsets) else len(payload) - first
            objs.setdefault(onum, payload[first + off:first + end])

    for num, body in objs.items():
        if _stream_of(body):
            dec = decode_stream(body)
            if dec is not None:
                decoded[num] = dec

    cmaps = []
    for blob in list(decoded.values()) + list(objs.values()):
        if b"beginbfchar" in blob or b"beginbfrange" in blob:
            cmaps.append(_parse_cmap(blob))
    merged, conflicts = {}, set()
    for cmap in cmaps:
        for k, v in cmap.items():
            if k in merged and merged[k] != v:
                conflicts.add(k)
            merged.setdefault(k, v)
    for k in conflicts:
        merged.pop(k, None)
    two_byte = bool(merged) and max(merged) > 255
    if not merged:
        merged = {}

    page_refs = {}
    for num, body in objs.items():
        if re.search(rb"/Type\s*/Page\b", body):
            refs = [int(x) for x in re.findall(rb"/Contents\s+(\d+)\s+\d+\s+R", body)]
            arr = re.search(rb"/Contents\s*\[(.*?)\]", body, re.S)
            if arr:
                refs += [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", arr.group(1))]
            page_refs[num] = refs
    kids = {}
    for num, body in objs.items():
        if re.search(rb"/Type\s*/Pages\b", body):
            arr = re.search(rb"/Kids\s*\[(.*?)\]", body, re.S)
            kids[num] = ([int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", arr.group(1))]
                         if arr else [])
    order, seen = [], set()
    referenced = {x for v in kids.values() for x in v}
    roots = [n for n in kids if n not in referenced]
    for root in roots[:1]:
        stack = [root]
        while stack:
            node = stack.pop(0)
            if node in seen:
                continue
            seen.add(node)
            if node in page_refs:
                order.append(node)
                continue
            stack = kids.get(node, []) + stack
    order += [n for n in sorted(page_refs) if n not in seen]
    pages = []
    for n in order:
        pages.append("\n".join(_content_to_text(decoded[r], merged, two_byte)
                               for r in page_refs[n] if r in decoded))
    if not pages:
        # no page tree recovered: treat text-bearing streams as one page each
        for num in sorted(decoded):
            blob = decoded[num]
            if b"BT" in blob and (b"Tj" in blob or b"TJ" in blob):
                pages.append(_content_to_text(blob, merged, two_byte))

    text = "\f".join(pages)
    meta = {"engine": "stdlib", "objects": len(objs), "decoded_streams": len(decoded),
            "pages": len(pages), "cmaps": len(cmaps), "cmap_codes": len(merged),
            "two_byte_codes": two_byte,
            "letters": len(re.findall(r"[A-Za-z]", text)),
            "note": "best-effort page content stream reader; verify quotes against the PDF"}
    return text, meta


NOISE_TOKEN_RE = re.compile(r"[^A-Za-z0-9]")


def is_noise_line(line: str) -> bool:
    """Drop table/figure noise: lines of single characters, rule lines, page numbers."""
    s = line.strip()
    if not s:
        return True
    if re.fullmatch(r"[-–—_=.|·•\s]{3,}", s):
        return True
    if re.fullmatch(r"\d{1,3}", s):
        return True
    toks = s.split()
    if len(toks) >= 6:
        tiny = sum(1 for t in toks if len(t) <= 1)
        if tiny / len(toks) > 0.35:
            return True
        if len(set(t.casefold() for t in toks)) / len(toks) < 0.45:
            return True
    if len(toks) <= 2 and not re.search(r"[A-Za-z]{2,}", s):
        return True
    return False


HEADING_NUM_RE = re.compile(r"^(?P<num>\d+(?:\.\d+){0,3})\s+(?P<title>[A-Z][A-Za-z0-9\-:,' ]{1,80})$")
SPECIAL_HEADINGS = {
    "abstract": "Abstract", "summary": "Abstract", "introduction": "Introduction", "background": "Background",
    "related work": "Related Work", "conclusion": "Conclusion", "conclusions": "Conclusion",
    "references": "References", "acknowledgements": "Acknowledgements",
    "acknowledgments": "Acknowledgements", "appendix": "Appendix",
}


def heading_of(line: str):
    s = line.strip()
    low = s.casefold().rstrip(":. ")
    if low in {"results", "discussion", "results and discussion", "methods", "materials and methods"}:
        return low.title()
    if low in SPECIAL_HEADINGS and len(s) <= 30:
        return SPECIAL_HEADINGS[low]
    m = HEADING_NUM_RE.match(s)
    if m and not s.endswith("."):
        return m.group("title").strip()
    if len(s) <= 60 and s.isupper() and len(s.split()) >= 2:
        return s.title()
    return None


def split_columns(lines):
    """Split physical lines of a two-column page into per-column line streams.

    pdftotext -layout puts text from both columns on one physical line. Without
    this split, sentence order is interleaved and cannot be anchored to a
    column. We estimate where the right column starts, then cut each line at the
    first run of >=3 spaces whose following text begins at or after that column.
    A left line that runs past the gutter keeps its full text.
    """
    if page_columns(lines) == 1:
        return [lines]
    leads = [len(ln) - len(ln.lstrip(" ")) for ln in lines
             if len(ln.strip()) >= 12 and not is_noise_line(ln)]
    right = [x for x in leads if x >= 30]
    if not right:
        return [lines]
    col2 = min(right)
    left_lines, right_lines = [], []
    for ln in lines:
        if not ln.strip():
            left_lines.append("")
            right_lines.append("")
            continue
        lead = len(ln) - len(ln.lstrip(" "))
        if lead >= col2:
            left_lines.append("")
            right_lines.append(ln)
            continue
        cut = None
        for m in re.finditer(r"   +", ln):
            if m.end() >= col2 and ln[m.end():].strip():
                cut = m.start()
                break
        if cut is None:
            left_lines.append(ln)
            right_lines.append("")
        else:
            left_lines.append(ln[:cut])
            right_lines.append(ln[cut:])
    return [left_lines, right_lines]


def page_blocks(raw_page: str):
    """Return blocks in reading order (left column first, then right column)."""
    return [blk for stream in split_columns(raw_page.splitlines())
            for blk in blocks_from_lines(stream)]


def blocks_from_lines(lines):
    """Return block = dict(lines, lead, text) from one continuous line stream."""
    blocks, cur = [], []
    for ln in lines:
        stripped = ln.strip()
        # A heading can share a physical line with body text in -layout output;
        # keep it as its own block so section tracking works.
        if (stripped and len(stripped) <= 60 and word_count(stripped) <= 12
                and not stripped.endswith(".") and heading_of(stripped)):
            if cur:
                blocks.append(cur)
                cur = []
            blocks.append([ln])
            continue
        if not ln.strip():
            if cur:
                blocks.append(cur)
                cur = []
        else:
            cur.append(ln)
    if cur:
        blocks.append(cur)
    if len(blocks) == 1 and len(blocks[0]) > 30:
        # text without blank lines (typical of the stdlib PDF reader or of
        # pre-extracted text): chunk into paragraph-sized blocks so that
        # page/block evidence pointers stay useful
        lines_all = blocks[0]
        blocks = [lines_all[i:i + 12] for i in range(0, len(lines_all), 12)]
    out = []
    for group in blocks:
        positions = [i for i, ln in enumerate(group) if not is_noise_line(ln)]
        if not positions:
            continue
        kept = [group[i] for i in positions]
        lead = sorted(len(ln) - len(ln.lstrip(" ")) for ln in kept)[len(kept) // 2]
        joined = ""
        for i, ln in enumerate(kept):
            piece = ln.strip()
            if i and joined.endswith("-") and piece[:1].islower():
                # line-break hyphen: keep it, join without a space. Removing it
                # would corrupt compounds such as English-to-German; the
                # validator matches such quotes after hyphenation repair.
                joined = joined + piece
            elif i:
                joined += " " + piece
            else:
                joined = piece
        has_gap = any(positions[j + 1] - positions[j] > 1 for j in range(len(positions) - 1))
        out.append({"lines": kept, "lead": lead, "text": canon(joined),
                    "n_lines": len(kept), "has_gap": has_gap})
    return out


def page_columns(lines):
    """Heuristic: 2 columns if >=20% of content lines start far right."""
    content = [ln for ln in lines if len(ln.strip()) >= 12 and not is_noise_line(ln)]
    if not content:
        return 1
    right = sum(1 for ln in content if (len(ln) - len(ln.lstrip(" "))) >= 24)
    return 2 if right / len(content) >= 0.20 else 1


def iter_blocks(pages, assume_prose: bool = False):
    """Yield the exact block units used for extraction and for validation.

    Shared by extract_nanopubs.py and validate_nanopubs.py so that a claimed
    page/block/sentence location can be re-checked without re-implementing the
    parser. assume_prose=True keeps front-matter text and skips the
    "wait for Abstract" rule, for papers without recognisable headings.
    """
    current_section = "unknown" if assume_prose else "front_matter"
    for page_no, page_raw in enumerate(pages, start=1):
        ncols = page_columns(page_raw.splitlines())
        page_flat = canon(page_raw)
        block_idx = 0
        for block in page_blocks(page_raw):
            heading = heading_of(block["text"])
            if heading and block["n_lines"] <= 2 and word_count(block["text"]) <= 12:
                current_section = heading
                continue
            if (not assume_prose and current_section == "front_matter"
                    and not block["text"].casefold().startswith("abstract")):
                continue
            if NON_CLAIM_SECTION.match(current_section):
                continue
            if block.get("has_gap") and block["n_lines"] <= 30:
                # table-like layout: rows were dropped, so sentence order cannot
                # be trusted. Long blocks are normal prose with blank lines.
                yield {"skipped": "line_gap", "page": page_no}
                continue
            block_idx += 1
            kind = "caption" if re.match(r"^(?:Figure|Table|Fig\.)\s*\d+", block["text"], re.I) else "prose"
            col = (2 if block["lead"] >= 24 else 1) if ncols == 2 else 1
            yield {"page": page_no, "page_flat": page_flat, "block": block_idx,
                   "section": current_section, "col": col, "kind": kind,
                   "text": block["text"], "sentences": split_sentences(block["text"])}


ABBREV = ("e.g", "i.e", "et al", "fig", "figs", "eq", "eqs", "ref", "refs", "vs", "etc",
          "cf", "approx", "no", "vol", "pp", "dr", "mr", "ms", "prof", "inc", "ltd", "sec",
          "sect", "al", "resp", "min", "max")


def split_sentences(text: str):
    """Return [(start, end, sentence)] over text. Abbreviation-guarded."""
    out, start = [], 0
    for m in re.finditer(r"[.!?](?=\s+[A-Z0-9(\[]|$)", text):
        end = m.end()
        cand = text[start:end]
        if not cand.strip():
            start = end
            continue
        tail = text[max(0, m.start() - 10):m.start()].lower().strip()
        if any(tail.endswith(a) for a in ABBREV):
            continue
        if re.search(r"\b(?:Fig|Eq|Ref|Tab)\.$", text[max(0, m.start() - 5):m.start() + 1]):
            continue
        out.append((start, end, cand.strip()))
        start = end
    if start < len(text) and text[start:].strip():
        out.append((start, len(text), text[start:].strip()))
    return out


LEAD_CONNECTIVE_RE = re.compile(
    r"^(?:however|moreover|furthermore|therefore|thus|hence|consequently|in addition|"
    r"additionally|in contrast|by contrast|instead|nevertheless|nonetheless|finally|"
    r"in this work|in this paper|in this section|as a result|for example|for instance|"
    r"importantly|notably|overall|similarly|likewise|meanwhile|accordingly|"
    r"we also|we further|we therefore|we thus)\s*,?\s+", re.I)


def strip_lead(s: str) -> str:
    prev = None
    while prev != s:
        prev = s
        s = LEAD_CONNECTIVE_RE.sub("", s, count=1).strip()
    return s


SPLIT_JOIN_RE = re.compile(
    r";\s+(?=[A-Z0-9])"
    r"|•\s*"
    r"|\s+(?:but|whereas|while|although|though)\s+(?=[A-Za-z])"
    r"|\s+and\s+(?=(?:can|could|will|would|may|might|must|should|is|are|was|were|has|have)\b)"
    r"|,\s+and\s+(?=(?:the|a|an|we|our|this|these|it|they|its|their|its)\b)",
    re.I)
SPLIT_PARTICIPLE_RE = re.compile(
    r",\s+(?=(?:based|using|relying|dispensing|improving|requiring|allowing|making|"
    r"including|compared|which|that|where|with|without|while|because)\b)", re.I)
VERB_HINT_RE = re.compile(
    r"\b(?:is|are|was|were|be|been|has|have|had|do|does|did|can|could|may|might|"
    r"will|would|should|shows?|found|finds?|observed?|reports?|demonstrat\w*|"
    r"propos\w*|introduc\w*|achiev\w*|improv\w*|increas\w*|decreas\w*|reduc\w*|"
    r"outperform\w*|associated?|correlat\w*|leads?|caused?|results?|generaliz\w*|"
    r"uses?|using|relies?|relied|requires?|allows?|enables?|consists?|composed?)\b", re.I)


def split_clauses(text: str):
    """Split a long sentence into atomic-looking clauses with offsets."""
    spans = [(0, len(text))]
    for rx in (SPLIT_JOIN_RE, SPLIT_PARTICIPLE_RE):
        nxt = []
        for a, b in spans:
            chunk = text[a:b]
            last = 0
            for m in rx.finditer(chunk):
                left = chunk[last:m.start()]
                right = chunk[m.end():]
                if word_count(left) >= 6 and word_count(right) >= 5:
                    nxt.append((a + last, a + m.start()))
                    last = m.end()
            nxt.append((a + last, b))
        spans = nxt
    out = []
    for a, b in spans:
        chunk = text[a:b].strip()
        if not chunk:
            continue
        if not VERB_HINT_RE.search(chunk) and word_count(chunk) < 6:
            continue
        off = text[a:b].find(chunk)
        out.append((a + off, a + off + len(chunk), chunk))
    return out


# ----------------------------------------------------------------------------
# predicate vocabulary
# ----------------------------------------------------------------------------


def load_vocab(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        vocab = json.load(fh)
    lookup = {}
    for p in vocab["predicates"]:
        lookup[p["id"].casefold()] = p
        lookup[p["label"].casefold()] = p
        for a in p.get("aliases", []):
            lookup[a.casefold()] = p
    vocab["_lookup"] = lookup
    return vocab


def pred(vocab: dict, pid: str):
    p = vocab["_lookup"].get(pid.casefold())
    if not p:
        raise KeyError("predicate not in vocabulary: " + pid)
    return p


# ----------------------------------------------------------------------------
# rule-based triple drafting
# ----------------------------------------------------------------------------

PATTERNS = [
    # (rule id, regex over a clause, predicate id, evidence kind)
    ("passive_reduces", r"^(?P<s>.+?)\s+(?:is|are|was|were)\s+(?:significantly\s+)?(?:reduced|decreased|lowered|inhibited)\s+(?:to|by)\s+(?P<o>.+)$", "reduces", "direct"),
    ("passive_increases", r"^(?P<s>.+?)\s+(?:is|are|was|were)\s+(?:significantly\s+)?(?:increased|improved|enhanced|raised|boosted)\s+(?:to|by)\s+(?P<o>.+)$", "increases", "direct"),
    ("passive_achieves", r"^(?P<s>.+?)\s+(?:is|are|was|were)\s+(?:achieved|attained)\s+(?:by|with)\s+(?P<o>.+)$", "achieves", "direct"),
    ("outperform", r"^(?P<s>.+?)\s+(?:outperforms?|surpasses?|is superior to|are superior to|better than)\s+(?P<o>.+)$", "outperforms", "direct"),
    ("higher_than", r"^(?P<s>.+?)\s+(?:is|are|was|were)\s+(?:significantly\s+)?(?:higher|greater|larger)\s+than\s+(?P<o>.+)$", "higher_than", "direct"),
    ("lower_than", r"^(?P<s>.+?)\s+(?:is|are|was|were)\s+(?:significantly\s+)?(?:lower|smaller)\s+than\s+(?P<o>.+)$", "lower_than", "direct"),
    ("achieves", r"^(?P<s>.+?)\s+(?:achieves?|attains?|reaches?|establishes?|sets?)\s+(?P<o>.+)$", "achieves", "direct"),
    ("generalizes", r"^(?P<s>.+?)\s+(?:generalizes?|transfers?|is generalizable)\s+(?:well\s+)?(?:to\s+)?(?P<o>.+)$", "generalizes_to", "direct"),
    ("presents_results", r"^(?P<s>.+?)\s+(?:presents?|presents? results?|reports?)\s+(?P<o>(?:these|the|our)?\s*results?.*)$", "reports", "direct"),
    ("proposes", r"^(?P<s>we|this (?:work|paper)|the authors)\s+(?:propose|proposes|introduce|introduces|present|presents|describe|describes)\s+(?P<o>.+)$", "proposes", "direct"),
    ("association", r"^(?P<s>.+?)\s+(?:is|are|was|were)\s+(?:significantly\s+|strongly\s+)?(?:associated|correlated)\s+with\s+(?P<o>.+)$", "associated_with", "direct"),
    ("causes", r"^(?P<s>.+?)\s+(?:causes?|caused|leads? to|led to|results? in|resulted in)\s+(?P<o>.+)$", "causes", "direct"),
    ("reduces", r"^(?P<s>.+?)\s+(?:reduces?|reduced|decreases?|decreased|lowers?|lowered|inhibits?|inhibited)\s+(?P<o>.+)$", "reduces", "direct"),
    ("increases", r"^(?P<s>.+?)\s+(?:increases?|increased|raises?|raised|boosts?|boosted|improves?|improved|enhances?|enhanced)\s+(?P<o>.+)$", "increases", "direct"),
    ("requires", r"^(?P<s>.+?)\s+(?:requires?|required|needs?|needed)\s+(?P<o>.+)$", "requires", "direct"),
    ("enables", r"^(?P<s>.+?)\s+(?:allows?|allowed|enables?|enabled|permits?)\s+(?P<o>.+)$", "enables", "direct"),
    ("uses", r"^(?P<s>.+?)\s+(?:uses|use|using|relies on|relied on|relying on|is based on|are based on|based solely on|based on)\s+(?P<o>.+)$", "uses", "direct"),
    ("composed_of", r"^(?P<s>.+?)\s+(?:is|are|was|were)\s+(?:also\s+)?(?:composed of|consists? of|made up of)\s+(?P<o>.+)$", "composed_of", "direct"),
    # the copula is quoted literally, so the evidence is direct; the weakness is
    # predicate granularity, which is tracked separately (weak_predicate flag)
    ("has_property", r"^(?P<s>.+?)\s+(?:is|are|was|were)\s+(?P<o>.+)$", "has_property", "direct"),
]

REPORTING_RE = re.compile(
    r"^(?P<s>.+?)\s+(?:shows?|showed|demonstrates?|demonstrated|finds?|found|"
    r"observes?|observed|reveals?|revealed|indicates?|indicated|suggests?|suggested)\s+that\s+(?P<c>.+)$", re.I)

ANAPHORA_RE = re.compile(r"^(?:this|these|it|they|those|such|its|their)\b", re.I)

HEDGE_RE = re.compile(r"\b(?:may|might|could|suggests?|suggested|likely|appears?|seems?|"
                      r"probably|potentially|presumably|we believe|we argue)\b", re.I)

NEGATION_RE = re.compile(r"\b(?:not|no|never|neither|nor|without|fail(?:s|ed)? to|"
                         r"cannot|can't|doesn't|don't|didn't|isn't|aren't|wasn't|weren't)\b", re.I)

NUM_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(%|BLEU|points?|days?|hours?|minutes?|"
                    r"GPUs?|FLOPs?|×|x|ms|s|M|B|K)?", re.I)


def subject_ok(s: str) -> bool:
    if not s:
        return False
    if re.match(r"^(?:For|In|On|With|At|Under|During|Across)\s", s, re.I) and "," not in s:
        return False
    if re.search(r"\b(?:with|of|in|on|for|to|by|as|and|or)$", s, re.I):
        return False
    first = s.split()[0]
    if first.islower() and (first.endswith("ed") or first.endswith("ing")):
        return False
    if first.casefold() in {"doing", "being", "having", "where", "which", "what", "when", "how"}:
        return False
    return True


def clean_phrase(s: str) -> str:
    s = strip_lead(s.strip())
    s = re.sub(r"^(?:Encoder|Decoder|Attention|Output|Input|Model)\s*:\s*", "", s, flags=re.I)
    s = re.sub(r"^(?:On|In|For|Across|Within|Under|During)\s+[^,]{2,90},\s*", "", s, flags=re.I)
    s = re.sub(r"^(?:that|which|who)\s+", "", s, flags=re.I)
    s = re.sub(r",\s*however\s*,\s*", " ", s, flags=re.I)
    s = re.sub(r"\s+," , ",", s)
    s = re.sub(r"\s+(?:would|will|can|could|may|might|should)$", "", s, flags=re.I)
    s = re.sub(r"\s+(?:have|has|had)\s+not\s+been\s+able\s+to$", "", s, flags=re.I)
    s = re.sub(r"[,\s]+$", "", s)
    s = re.sub(r"^[,\s]+", "", s)
    if re.search(r"\bwe$", s, re.I):
        s = "this work"
    return s.strip()


def entity_type(label: str) -> str:
    t = label.casefold()
    rules = [
        ("metric", r"\b(bleu|accuracy|f1|precision|recall|perplexity|score|auc|rmse|"
                   r"error rate|loss|flops?|speed|time|latency|throughput)\b"),
        ("dataset", r"\b(dataset|corpus|wmt|imagenet|cifar|mnist|newstest|benchmark|"
                    r"test set|training set)\b"),
        ("task", r"\b(task|translation|classification|regression|segmentation|"
                 r"recognition|generation|summarization|qa)\b"),
        ("model", r"\b(model|network|architecture|transformer|encoder|decoder|"
                  r"classifier|algorithm|framework|system)\b"),
        ("component", r"\b(layer|attention|head|module|block|embedding|unit|"
                      r"connection|sub-layer|sub-layer)\b"),
        ("gene_or_protein", r"\b(gene|protein|mrna|enzyme|receptor|kinase|factor|"
                            r"antibody|cell line)\b"),
        ("organism", r"\b(mouse|mice|rat|human|patient|species|organism|zebrafish|"
                     r"yeast|bacteria|plant)\b"),
        ("quantity", r"^\d"),
    ]
    for typ, rx in rules:
        if re.search(rx, t):
            return typ
    return "entity"


def try_patterns(clause: str):
    for rule, rx, pid, kind in PATTERNS:
        m = re.match(rx, clause, re.I)
        if not m:
            continue
        s = clean_phrase(m.group("s"))
        o = clean_phrase(m.group("o"))
        if rule in {"passive_reduces", "passive_increases", "passive_achieves"}:
            # A change magnitude or target after "by/to" is not an acting entity.
            return None
        if not s or not o:
            continue
        if word_count(s) == 1 and s.casefold() not in {"we", "it", "they", "this", "these", "i"}:
            continue
        if s.casefold() in ("we", "our", "us"):
            s = "this work"
        if re.search(r"\b(?:with|of|in|on|for|to|by|as|and|or)$", s, re.I):
            continue
        if not subject_ok(s):
            continue
        if pid == "reports" and re.match(r"(?:these|the|our)?\s*results?\s+in\s+(?:Table|Figure|Section)",
                                          o, re.I):
            continue
        if pid == "proposes" and re.match(r"(?:these|the|our)?\s*results?\b", o, re.I):
            continue
        if pid == "enables":
            o = re.sub(r"^for\s+", "", o, flags=re.I)
        if pid == "has_property" and re.match(r"^(?:not|that|which|where|who)\b", o, re.I):
            continue
        if pid == "causes" and re.search(r"\bresults?\s+in\s+(?:Table|Figure|Fig\.|Section)\b", clause, re.I):
            continue
        if pid == "has_property":
            if word_count(s) > 14 or word_count(o) < 2:
                continue
            if re.search(r"@|university|department|institute|google|research|brain|"
                         r"abstract|figure|table", s + " " + o, re.I):
                continue
        if pid in ("achieves", "proposes") and word_count(o) > 45:
            continue
        return rule, pid, kind, s, o
    return None


REPORTING_STRIP = re.compile(r"^(?:we|our results|our experiments|results|experiments|"
                             r"analysis|this work|the authors)\s+", re.I)


def extract_quantities(text: str):
    out = []
    for m in NUM_RE.finditer(text):
        raw = m.group(0).strip()
        if raw and raw not in out:
            out.append(raw)
    return out


def draft_from_sentence(sent: str, ctx: dict):
    """Return list of triple drafts for one sentence."""
    base = strip_lead(canon(sent))
    base = re.sub(r"^(?:Figure|Table|Fig\.)\s*\d+[:.]?\s*", "", base, flags=re.I)
    base = re.sub(r"\[[0-9,\s\-]+\]", "", base)
    base = re.sub(r"\s+", " ", base).strip()
    hedged = bool(HEDGE_RE.search(base))
    polarity = "negative" if NEGATION_RE.search(base) else "positive"

    main, reason = base, None
    parts = re.split(r"\s+because\s+", base, maxsplit=1, flags=re.I)
    if len(parts) == 2 and word_count(parts[0]) >= 3:
        main, reason = parts[0].strip(), parts[1].strip()

    extra = {"reason": reason} if reason else {}
    drafts = []

    def add(hit, rule_prefix="", reporting_verb=None, clause=None):
        rule, pid, kind, s, o = hit
        drafts.append({"rule": rule_prefix + rule, "predicate": pid, "evidence_kind": kind,
                       "subject": s, "object": o, "reporting_verb": reporting_verb,
                       "clause": clause or main, "qualifiers_extra": dict(extra)})

    # 1) reporting wrapper -> try to flatten the reported clause into a real relation
    m = REPORTING_RE.match(main)
    if m:
        inner = m.group("c").strip()
        hit = try_patterns(inner)
        if hit:
            add(hit, rule_prefix="reporting_flatten:", reporting_verb=m.group("s").strip())
            return drafts
        subj, obj = clean_phrase(m.group("s")), clean_phrase(inner)
        if subj and obj and word_count(obj) >= 4 and subject_ok(subj):
            drafts.append({"rule": "reporting_broad", "predicate": "reports",
                           "evidence_kind": "direct", "subject": subj, "object": obj,
                           "reporting_verb": None, "clause": inner,
                           "qualifiers_extra": dict(extra)})
            return drafts

    # 2) atomic clauses before the whole sentence
    clauses = split_clauses(main)
    if len(clauses) > 1:
        for a, b, clause in clauses:
            c = strip_lead(clause)
            mm = REPORTING_RE.match(c)
            if mm:
                hit = try_patterns(mm.group("c"))
                if hit:
                    add(hit, rule_prefix="reporting_flatten:", reporting_verb=mm.group("s").strip(), clause=c)
                    continue
            hit = try_patterns(c)
            if hit:
                add(hit, clause=c)
        if drafts:
            return drafts

    # 3) whole main clause
    hit = try_patterns(main)
    if hit:
        add(hit)
    return drafts


# ----------------------------------------------------------------------------
# identifiers
# ----------------------------------------------------------------------------


def publication_key(pub: dict) -> str:
    for field in ("doi", "arxiv_id", "url", "source_file_sha256"):
        ident = pub.get(field)
        if isinstance(ident, str) and ident.strip() and ident.casefold() != "not_reported":
            return canon_key(ident)
    return canon_key((pub.get("title") or "") + " " + str(pub.get("year") or ""))


def quantifier_key(qualifiers: dict) -> str:
    items = sorted((str(k), canon_key(str(v))) for k, v in qualifiers.items() if v not in (None, "", [], {}))
    return ";".join(k + "=" + v for k, v in items)


def content_key(subject: str, predicate_uri: str, obj: str, qualifiers: dict,
                polarity: str, pub: dict) -> str:
    return "|".join([
        "npv1",
        canon_key(subject),
        canon_key(predicate_uri),
        canon_key(obj),
        quantifier_key(qualifiers),
        polarity,
        publication_key(pub),
    ])


def render_assertion(subject: str, predicate_id: str, label: str, obj: str, polarity: str) -> str:
    special = {
        "composed_of": "is composed of",
        "has_property": "is",
        "higher_than": "is higher than",
        "lower_than": "is lower than",
        "associated_with": "is associated with",
        "reports": "reports that",
        "generalizes_to": "generalizes to",
        "outperforms": "outperforms",
    }
    verb = special.get(predicate_id, label)
    text = "%s %s %s" % (subject, verb, obj.rstrip(". ").strip())
    if polarity == "negative" and not NEGATION_RE.search(text):
        text = "It is not the case that " + text
    return text


PUB_TEMPLATE = {"template_id": "pa09:assertion-v1", "template_version": "1.1.0"}


def four_elements(np: dict) -> dict:
    """Check the four required nanopublication elements.

    assertion  = subject/predicate/object/polarity/assertion_text
    provenance = verbatim quote + page/col/block/sentence + method + evidence type
    publication = id + creation time + attribution + template
    pubinfo     = paper title/authors/year + template/vocab version
    """
    a = np.get("assertion") or {}
    pv = np.get("provenance") or {}
    pub = np.get("publication") or {}
    pi = np.get("publication_info") or {}
    loc = pv.get("location") if isinstance(pv.get("location"), dict) else {}
    checks = {
        "assertion": bool(
            isinstance(a.get("subject"), dict) and a["subject"].get("label")
            and isinstance(a.get("object"), dict) and a["object"].get("label")
            and isinstance(a.get("predicate"), dict) and a["predicate"].get("uri")
            and a.get("polarity") and a.get("assertion_text")),
        "provenance": bool(
            pv.get("quote") and loc
            and all(loc.get(k) is not None for k in ("page", "col", "block", "sentence"))
            and pv.get("extraction_method") and pv.get("evidence_type")),
        "publication": bool(
            pub.get("nanopub_id") and pub.get("created")
            and pub.get("attributed_to") and pub.get("template")),
        "pubinfo": bool(
            pi.get("title") and isinstance(pi.get("authors"), list) and pi.get("authors")
            and isinstance(pi.get("year"), int)
            and (pi.get("template") or PUB_TEMPLATE.get("template_id"))),
    }
    checks["complete"] = all(checks[k] for k in ("assertion", "provenance", "publication", "pubinfo"))
    checks["score"] = round(sum(1 for k in ("assertion", "provenance", "publication", "pubinfo")
                                if checks[k]) / 4.0, 2)
    return checks


_STOPWORDS = {"this", "that", "these", "those", "with", "from", "into", "than", "then",
              "they", "their", "there", "which", "while", "where", "when", "what", "have",
              "has", "had", "been", "being", "were", "was", "are", "is", "the", "and", "for",
              "not", "also", "such", "more", "most", "some", "can", "could", "may", "might",
              "will", "would", "should", "our", "its", "it", "we", "you", "use", "used",
              "using", "based", "over", "under", "about", "only", "very", "much", "many"}


def coverage_simple(needle: str, haystack: str) -> float:
    kws = [w.strip(".-") for w in re.findall(r"[a-z0-9][a-z0-9.\-]*",
                                             canon(haystack).casefold())]
    kws = [w for w in kws if len(w) >= 4 and w not in _STOPWORDS]
    if not kws:
        return 1.0
    h = canon(haystack).casefold()
    return sum(1 for k in kws if k in h) / len(kws)


def grade_confidence(assertion: dict, provenance: dict, flags: list) -> dict:
    """Deterministic confidence grading (high / medium / low) with stated basis."""
    score, basis = 1.0, []
    etype = provenance.get("evidence_type")
    if etype == "direct":
        basis.append("literal relation cue in the quoted sentence (direct evidence)")
    elif etype == "indirect":
        score -= 0.35
        basis.append("indirect evidence: relation is paraphrased, not spelled out")
    else:
        score -= 0.6
        basis.append("inferred evidence: claim needs an explicit reasoning chain")
    pid = (assertion.get("predicate") or {}).get("id")
    if pid == "has_property":
        score -= 0.2
        basis.append("weak fallback predicate has_property")
    if pid == "reports":
        score -= 0.15
        basis.append("broad reporting wrapper, reported finding not fully flattened")
    if assertion.get("hedged"):
        score -= 0.1
        basis.append("hedged wording (may/might/suggest)")
    if "anaphora_subject_or_object" in flags:
        score -= 0.15
        basis.append("pronoun subject/object resolved by context, not by the quote alone")
    if "possible_compound_operand" in flags:
        score -= 0.1
        basis.append("compound operand may hide a second fact")
    qwords = word_count(provenance.get("quote", ""))
    if qwords > 40:
        score -= 0.1
        basis.append("evidence span is long (%s words); minimality not guaranteed" % qwords)
    score = max(0.0, min(1.0, round(score, 2)))
    weak = pid in ("has_property", "reports") or assertion.get("hedged") or etype != "direct"
    if weak:
        # a weak predicate / hedge / non-direct evidence can never be "high",
        # even when no other penalty applied
        score = min(score, 0.79)
    grade = "high" if score >= 0.8 else ("medium" if score >= 0.5 else "low")
    if not basis:
        basis.append("literal relation cue in the quoted sentence (direct evidence)")
    return {"grade": grade, "score": score, "basis": basis,
            "method": "deterministic rule pa09-conf-1.1"}


def make_np(draft, sentence, location, section, pub, vocab, hedge, polarity, flags,
            page_flat, quote_offsets, created=None, vocab_version=None):
    p = pred(vocab, draft["predicate"])
    qualifiers = dict(draft.get("qualifiers_extra") or {})
    if draft.get("reporting_verb"):
        qualifiers["reporting_verb"] = draft["reporting_verb"]
    clause = draft.get("clause") or sentence
    markers = sorted({m.group(0).casefold() for m in HEDGE_RE.finditer(clause)})
    if markers:
        qualifiers["modality"] = markers
    quantities = extract_quantities(re.sub(r"\[[0-9,\s\-]+\]", "", clause))
    if quantities:
        qualifiers["quantities"] = quantities
    key = content_key(draft["subject"], p["uri"], draft["object"], qualifiers, polarity, pub)
    np_id = "np-" + sha256_hex(key)[:16]
    assertion_key = "|".join(["asv1", canon_key(draft["subject"]), p["uri"],
                              canon_key(draft["object"]), quantifier_key(qualifiers), polarity])
    prov_key = "|".join(["prv1", np_id, canon_key(sentence), str(location["page"]),
                         str(location["block"]), str(location["sentence"])])
    pub_key = "|".join(["pub1", publication_key(pub), canon_key(pub.get("version", ""))])
    created = created or datetime.now(timezone.utc).isoformat(timespec="seconds")
    pubinfo = dict(pub)
    pubinfo.setdefault("template", PUB_TEMPLATE["template_id"])
    pubinfo.setdefault("template_version", PUB_TEMPLATE["template_version"])
    pubinfo.setdefault("vocab_version", vocab_version or vocab.get("version"))
    np = {
        "nanopub_id": np_id,
        "assertion_id": "as-" + sha256_hex(assertion_key)[:16],
        "provenance_id": "pv-" + sha256_hex(prov_key)[:16],
        "publication_id": "pi-" + sha256_hex(pub_key)[:16],
        "content_key": key,
        "assertion": {
            "subject": {"label": draft["subject"], "type": entity_type(draft["subject"]),
                        "entity_iri": "urn:entity:" + sha256_hex(canon_key(draft["subject"]))[:16]},
            "predicate": {"id": p["id"], "label": p["label"], "uri": p["uri"]},
            "object": {"label": draft["object"], "type": entity_type(draft["object"]),
                       "entity_iri": "urn:entity:" + sha256_hex(canon_key(draft["object"]))[:16]},
            "polarity": polarity,
            "qualifiers": qualifiers,
            "assertion_text": clause,
            "hedged": hedge,
        },
        "provenance": {
            "quote": sentence,
            "location": location,
            "quote_span": quote_offsets,
            "evidence_type": draft["evidence_kind"],
            "extraction_method": "rule:" + draft["rule"],
            "section": section,
            "page_text_sha256": sha256_hex(page_flat),
        },
        "publication": {
            "nanopub_id": np_id,
            "created": created,
            "attributed_to": {
                "role": "extracting_agent",
                "name": "nanopub-extract",
                "version": "1.1.0",
                "source_authors": list(pub.get("authors") or []),
            },
            "source_paper": "urn:paper:" + sha256_hex(publication_key(pub))[:16],
            "template": PUB_TEMPLATE["template_id"],
            "license": "not_reported",
        },
        "publication_info": pubinfo,
        "inferred": False,
        "inference_chain": [],
        "confidence_basis": ("literal predicate cue in the quoted sentence; "
                             "rule-based draft, machine checks only"),
        "review": {"status": "pending", "needs_human": True, "flags": list(flags)},
    }
    np["confidence"] = grade_confidence(np["assertion"], np["provenance"], flags)
    np["four_elements"] = four_elements(np)
    return np


# ----------------------------------------------------------------------------
# metadata
# ----------------------------------------------------------------------------


AFFIL_RE = re.compile(r"university|department|institute|google|brain|college|"
                      r"laboratory|lab|school|inc\.|ltd|corp|@|arxiv|abstract", re.I)
NAME_PAIR_RE = re.compile(
    r"\b[A-Z\u00C0-\u024F][a-z\u00E0-\u024F\-]+(?:\s+[A-Z]\.)?\s+"
    r"[A-Z\u00C0-\u024F][a-z\u00E0-\u024F\-]+\b")
AUTHOR_HINT_RE = re.compile(r"\b[A-Z]\.(?:\s+[A-Z]\.)*(?:\s|[,;]|$)")


CITATION_RE = re.compile(
    r"\((?P<y>(?:19|20)\d{2})\)\s*(?P<title>[A-Z][^.]{12,220})\.\s*"
    r"(?P<venue>[A-Z][A-Za-z&:.\- ]{2,60})\s*\d+")
AUTHOR_PREFIX_RE = re.compile(
    r"(?P<authors>[A-Z][A-Za-z\-']+(?:\s+[A-Z]{1,3})?"
    r"(?:,\s*[A-Z][A-Za-z\-']+(?:\s+[A-Z]{1,3})?)*)\s*$")
AUTHOR_BLOCKLIST = re.compile(
    r"licen[cs]e|creative|commons|attribution|competing|interest|center|centre|"
    r"hospital|clinic|school|faculty|division|university|institute|department|"
    r"journal|essay|volume|issue|summary|abstract|citation|correspondence|e-?mail|"
    r"editor|published|received|accepted|copyright|open access|figure|table", re.I)


def extract_citation(lines):
    """Parse a 'Author JPA (2005) Title. Venue 2(8): e124.' citation line, if any."""
    for i in range(min(len(lines), 200)):
        for span in (1, 2, 3):
            win = " ".join(lines[i:i + span])
            m = CITATION_RE.search(win)
            if not m:
                continue
            prefix = win[:m.start()].strip()
            am = AUTHOR_PREFIX_RE.search(prefix)
            surnames = []
            if am:
                for part in re.split(r",| and ", am.group("authors")):
                    toks = part.split()
                    if toks and len(toks[0]) > 2 and not AUTHOR_BLOCKLIST.search(toks[0]):
                        surnames.append(toks[0])
            if not surnames:
                continue
            return {"year": int(m.group("y")),
                    "title": canon(m.group("title")).strip(" ,;"),
                    "surnames": surnames}
    return None


def extract_metadata(first_page_text: str, pdf_path: str, report: dict) -> dict:
    lines = [canon(ln) for ln in first_page_text.splitlines()]
    lines = [ln for ln in lines if ln and not is_noise_line(ln)]
    abs_idx = next((i for i, ln in enumerate(lines)
                    if re.fullmatch(r"(?:abstract|summary)", ln, re.I)), None)

    head = lines[:abs_idx or len(lines)]
    title, basis = None, None
    for i, ln in enumerate(head):
        if AFFIL_RE.search(ln):
            continue
        words = ln.split()
        if 3 <= len(words) <= 18 and len(ln) <= 140:
            caps = sum(1 for w in words if w[:1].isupper())
            if caps / len(words) >= 0.6:
                title = ln
                basis = "largest title-case line before Abstract/Summary"
                # join wrapped title continuation lines, stop at author lines
                j = i + 1
                while j < len(head):
                    nxt = head[j]
                    nw = nxt.split()
                    if (not nxt or len(nw) > 10 or len(nxt) > 100
                            or AUTHOR_HINT_RE.search(nxt) or NAME_PAIR_RE.fullmatch(nxt) or nxt.endswith(".")):
                        break
                    ncaps = sum(1 for w in nw if w[:1].isupper())
                    if ncaps / len(nw) < 0.6:
                        break
                    title += " " + nxt
                    j += 1
                break

    authors = []
    title_norm = title or ""
    for ln in head:
        if "@" in ln or ln == title_norm or ln in title_norm:
            continue
        if AFFIL_RE.search(ln):
            continue
        if AUTHOR_HINT_RE.search(ln) and len(ln) <= 120:
            parts = [p.strip() for p in re.split(r",| and ", ln) if p.strip()]
            for part in parts:
                if part and len(part.split()) <= 5 and part not in authors:
                    authors.append(part)
            continue
        pairs = NAME_PAIR_RE.findall(ln)
        if len(pairs) >= 2 or (len(pairs) == 1 and len(ln.split()) <= 4):
            for part in pairs:
                part = part.strip()
                if part and part not in authors:
                    authors.append(part)

    # A citation line ("Ioannidis JPA (2005) Why most published ... . PLoS Med
    # 2(8): e124.") is a much stronger metadata source than line position: some
    # PDFs draw the title after the abstract, which defeats "first title-case
    # line" heuristics. When the citation is present, locate the title lines by
    # word overlap and confirm the author line by surname.
    citation = extract_citation(lines)
    cit_basis = None
    if citation:
        cwords = set(canon_key(citation["title"]).split())
        found = None
        for i in range(len(lines) - 2):
            for span in (1, 2, 3):
                chunk = lines[i:i + span]
                joined = " ".join(chunk).strip()
                jw = set(canon_key(joined).split())
                if not jw or len(cwords & jw) / max(1, len(cwords)) < 0.7:
                    continue
                nxt = lines[i + span:i + span + 2]
                if not any(any(s.casefold() in x.casefold() for s in citation["surnames"])
                           for x in nxt):
                    continue
                while i + len(chunk) < len(lines):
                    extra = lines[i + len(chunk)]
                    if any(s.casefold() in extra.casefold() for s in citation["surnames"]):
                        break
                    tw = set(canon_key(" ".join(chunk + [extra])).split())
                    if len(cwords & tw) <= len(cwords & jw):
                        break
                    chunk.append(extra)
                    jw = tw
                while len(chunk) > 1:
                    trial = " ".join(chunk[1:])
                    tw = set(canon_key(trial).split())
                    if len(cwords & tw) / max(1, len(cwords)) >= 0.7:
                        chunk = chunk[1:]
                    else:
                        break
                author_line = next((x for x in lines[i + len(chunk):i + len(chunk) + 2]
                                    if any(s.casefold() in x.casefold()
                                           for s in citation["surnames"])), max(nxt, key=len))
                found = (" ".join(chunk).strip(), author_line)
                break
            if found:
                break
        if found:
            title, basis = found[0], "title lines matched the citation title and author line"
            parts = [p.strip() for p in re.split(r",| and ", found[1]) if p.strip()]
            authors = [p for p in parts if 0 < len(p.split()) <= 5
                       and not AUTHOR_BLOCKLIST.search(p)]
            cit_basis = "title and first author taken from citation line; verify against page 1"
        elif citation["title"]:
            title, basis = citation["title"], "title from the citation line on page 1"
            cit_basis = "citation-line title is sentence case"

    explicit_author = next((m.group(1) for ln in head
                            if (m := re.fullmatch(r"Authors?\s*:\s*(.+)", ln, re.I))), None)
    if explicit_author:
        authors = [a.strip() for a in re.split(r"[,;]| and ", explicit_author) if a.strip()]

    # drop author candidates that are affiliation/licence phrases or title words
    title_tokens = set(canon_key(title or "").split())
    authors = [a for a in authors
               if not AUTHOR_BLOCKLIST.search(a)
               and not (set(canon_key(a).split()) and
                        set(canon_key(a).split()) <= title_tokens)]

    arxiv = re.search(r"arXiv:\s*(\d{4}\.\d{4,5})(v\d+)?", first_page_text)
    year, year_basis = None, None
    if citation and citation.get("year"):
        year, year_basis = citation["year"], "year from the citation line on page 1"
    explicit_year = next((m.group(1) for ln in head
                          if (m := re.fullmatch(r"(?:Year|Publication year)\s*:\s*((?:19|20)\d{2})", ln, re.I))), None)
    if explicit_year:
        year, year_basis = int(explicit_year), "explicit year in source front matter"
    if arxiv:
        y = re.search(r"([0-9]{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(20\d{2}))",
                      first_page_text)
        if y:
            year = int(re.search(r"(20\d{2})", y.group(1)).group(1))
            year_basis = "arXiv version stamp: " + y.group(1)
    if not year:
        for m in re.finditer(r"\b(19|20)\d{2}\b", first_page_text):
            year = int(m.group(0))
            year_basis = "first 4-digit year on page 1"
            break
    doi = re.search(r"\b10\.\d{4,9}/[^\s\"<>]+", first_page_text)

    meta = {
        "title": title or "not_reported",
        "authors": authors,
        "year": year,
        "venue": "not_reported",
        "doi": doi.group(0).rstrip(".,;") if doi else "not_reported",
        "arxiv_id": (arxiv.group(1) + (arxiv.group(2) or "")) if arxiv else "not_reported",
        "version": (arxiv.group(2) if arxiv and arxiv.group(2) else "not_reported"),
        "url": ("https://arxiv.org/abs/" + arxiv.group(1)) if arxiv else "not_reported",
        "source_file_sha256": sha256_hex(open(pdf_path, "rb").read()) if pdf_path and os.path.exists(pdf_path) else "",
        "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metadata_basis": {
            "title": basis or "title not confidently detected",
            "year": year_basis or "not_reported",
            "venue": "not inferable from page 1",
            "authors": cit_basis or "heuristic name-line parsing; verify against page 1",
        },
    }
    report["metadata_warnings"] = []
    if meta["title"] == "not_reported":
        report["metadata_warnings"].append("title_not_detected")
    if not meta["authors"]:
        report["metadata_warnings"].append("authors_not_detected")
    if meta["doi"] == "not_reported" and meta["arxiv_id"] == "not_reported":
        report["metadata_warnings"].append("no_persistent_identifier")
    return meta


# ----------------------------------------------------------------------------
# main extraction
# ----------------------------------------------------------------------------


CUE_STRONG = re.compile(
    r"\b(?:show|shows|shown|demonstrate|demonstrates|find|finds|found|observe|observed|"
    r"reveal|reveals|indicate|indicates|suggest|suggests|propose|proposes|introduce|"
    r"achieve|achieves|improv|increase|decrease|reduc|outperform|surpass|correlat|"
    r"associated|leads? to|results? in|caus|generaliz|state of the art|significant|"
    r"higher than|lower than|greater than|smaller than|better than|compared with|"
    r"consists? of|composed of|requires?|allows?|enables?|because)\b", re.I)
CUE_MEDIUM = re.compile(r"\b(?:can|could|allows?|most|typically|remain|using|based on|"
                        r"we|our|this|these)\b", re.I)
NON_CLAIM_SECTION = re.compile(r"^(references|acknowledgements|appendix)$", re.I)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pdf", help="input PDF")
    ap.add_argument("--text", help="input plain text (form-feed separated pages)")
    ap.add_argument("--outdir", required=True, help="working directory for artifacts")
    ap.add_argument("--vocab", default=DEFAULT_VOCAB, help="predicate vocabulary JSON")
    ap.add_argument("--max-nanopubs", type=int, default=40)
    ap.add_argument("--min-sentence-words", type=int, default=7)
    ap.add_argument("--max-sentence-words", type=int, default=65)
    ap.add_argument("--source-sha256", help="SHA-256 of the original source file")
    ap.add_argument("--meta", default=None, help="optional paper.json to override extracted metadata")
    ap.add_argument("--layout", action="store_true",
                    help="use pdftotext -layout (physical grid; interleaves 2-column prose)")
    ap.add_argument("--pdf-engine", default="auto", choices=["auto", "pdftotext", "stdlib"],
                    help="PDF text engine; stdlib works without poppler")
    ap.add_argument("--created", default=None,
                    help="fixed ISO timestamp for publication.created (reproducible runs)")
    args = ap.parse_args()

    t0 = time.time()
    os.makedirs(args.outdir, exist_ok=True)
    report = {"schema_version": SCHEMA_VERSION, "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "inputs": {}, "counts": {}, "warnings": [], "errors": []}

    if not args.pdf and not args.text:
        ap.error("one of --pdf or --text is required")

    text_path = os.path.join(args.outdir, "paper.txt")
    if args.text:
        with open(args.text, encoding="utf-8", errors="replace") as fh:
            raw = fh.read()
        if os.path.abspath(args.text) != os.path.abspath(text_path):
            with open(text_path, "w", encoding="utf-8") as fh:
                fh.write(raw)
        report["inputs"]["text"] = os.path.abspath(args.text)
    else:
        raw = pdf_to_text(args.pdf, text_path, report, layout=args.layout,
                          engine=args.pdf_engine)
        report["inputs"]["pdf"] = os.path.abspath(args.pdf)

    pages = raw.split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    letter_counts = [len(re.findall(r"[A-Za-z]", p)) for p in pages]
    if not pages or sum(letter_counts) < 20:
        report["status"] = "unreadable"
        report["errors"].append("no_text_layer: fewer than 20 alphabetic characters; "
                                "run OCR (pdftoppm + tesseract) or supply --text")
        with open(os.path.join(args.outdir, "extraction_report.json"), "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print(json.dumps({"status": "unreadable", "pages": len(pages)}, ensure_ascii=False))
        return 2

    vocab = load_vocab(os.path.abspath(args.vocab))
    first_page = pages[0]
    if args.meta and os.path.exists(args.meta):
        with open(args.meta, encoding="utf-8") as fh:
            pub = json.load(fh)
        report["metadata_warnings"] = ["metadata loaded from --meta; verify against PDF page 1"]
    else:
        pub = extract_metadata(first_page, args.pdf, report)

    pub["source_file_sha256"] = args.source_sha256 or pub.get("source_file_sha256") or sha256_hex(raw)

    # persist metadata for downstream scripts and for the agent to correct
    with open(os.path.join(args.outdir, "paper.json"), "w", encoding="utf-8") as fh:
        json.dump(pub, fh, ensure_ascii=False, indent=2)

    def collect(assume_prose):
        cands, drf, blocks, gaps = [], [], 0, 0
        for blk in iter_blocks(pages, assume_prose=assume_prose):
            if blk.get("skipped"):
                gaps += 1
                continue
            blocks += 1
            page_no, page_flat = blk["page"], blk["page_flat"]
            current_section, col, kind = blk["section"], blk["col"], blk["kind"]
            block_idx = blk["block"]
            for si, (sa, sb, sent) in enumerate(blk["sentences"], start=1):
                sent = canon(sent)
                wc = word_count(sent)
                if wc < args.min_sentence_words or wc > args.max_sentence_words:
                    continue
                if sent[:1].islower():
                    continue  # mid-sentence fragment from a column/page break
                if len(re.findall(r"[A-Za-z]", sent)) / max(1, len(sent)) < 0.55:
                    continue
                toks = sent.split()
                if len(toks) >= 8 and len(set(t.casefold() for t in toks)) / len(toks) < 0.5:
                    continue
                if re.search(r"\b(\w+)(?:\s+\1\b){3,}", sent):
                    continue
                strong = len(CUE_STRONG.findall(sent))
                medium = len(CUE_MEDIUM.findall(sent))
                numeric = bool(NUM_RE.search(sent))
                hit = draft_from_sentence(sent, {})
                precise_hit = any(d["predicate"] not in {"reports", "has_property"} for d in hit)
                if strong < 1 and not (medium >= 2 and numeric) and not precise_hit:
                    continue
                page_off = page_flat.find(sent) if page_flat.count(sent) == 1 else -1
                location = {"page": page_no, "col": col, "block": block_idx,
                            "sentence": si,
                            "char_span": [page_off, page_off + len(sent)] if page_off >= 0 else [-1, -1],
                            "block_char_span": [sa, sb],
                            "block_char_len": len(blk["text"]), "kind": kind}
                base_flags = [] if hit else ["no_triple_pattern"]
                if re.search(r"\b(?:may|might|could|suggest|likely|appears?|seems?)\b", sent, re.I):
                    base_flags.append("hedged")
                if ANAPHORA_RE.search(sent):
                    base_flags.append("anaphora_subject_or_object")
                cand = {
                    "candidate_id": "cand-" + sha256_hex(str(page_no) + ":" + str(block_idx) + ":" + canon(sent))[:12],
                    "sentence": sent, "location": location, "section": current_section,
                    "kind": kind, "word_count": wc, "cue_strong": strong, "cue_medium": medium,
                    "numeric": numeric,
                    "triples": [dict(d) for d in hit],
                    "draft_status": "drafted" if hit else "not_extracted",
                    "predicate_mapping": ({"status": "mapped",
                                           "predicates": sorted({d["predicate"] for d in hit})}
                                          if hit else
                                          {"status": "unmapped",
                                           "reason": "no_controlled_vocabulary_pattern_matched",
                                           "vocab_version": vocab.get("version"),
                                           "note": "kept in the candidate pool; never emitted as a fabricated predicate"}),
                }
                cands.append(cand)
                for d in hit:
                    flags = list(base_flags)
                    if d["rule"].startswith("reporting_flatten"):
                        flags.append("nested_reporting_clause_flattened")
                    if d["predicate"] == "has_property":
                        flags.append("weak_predicate_has_property")
                    if d["predicate"] == "reports":
                        flags.append("broad_reporting_clause")
                    if word_count(d["subject"]) > 15:
                        flags.append("long_subject")
                    if word_count(d["object"]) > 25:
                        flags.append("long_object")
                    if re.search(r"\b(?:and|or)\b", d["subject"] + " " + d["object"]):
                        flags.append("possible_compound_operand")
                    hedge = bool(HEDGE_RE.search(d["clause"]))
                    polarity = "negative" if NEGATION_RE.search(d["clause"]) else "positive"
                    drf.append((cand, d, hedge, polarity, flags, page_flat))
        return cands, drf, blocks, gaps

    candidates, drafts, total_blocks, gap_blocks = collect(False)
    prose_fallback = False
    if not candidates:
        candidates, drafts, total_blocks, gap_blocks = collect(True)
        prose_fallback = True
        report["warnings"].append("no candidates under section detection; "
                                  "retried with assume_prose=true")

    # rank: non-weak predicates first, then strong cue count, then section priority
    sec_priority = {"Abstract": 5, "Introduction": 4, "Results": 5, "Discussion": 5,
                    "Conclusion": 5, "Results and Discussion": 5, "Background": 3}
    scored = []
    for item in drafts:
        cand, d = item[0], item[1]
        score = 2 * cand["cue_strong"] + cand["cue_medium"]
        if d["predicate"] == "has_property":
            score -= 2
        if "hedged" in item[4]:
            score -= 1
        score += sec_priority.get(cand["section"], 2)
        scored.append((score, item))
    scored.sort(key=lambda x: -x[0])

    seen_keys, selected = set(), []
    for score, item in scored:
        cand, d, hedge, polarity, flags, page_flat = item
        probe = make_np(d, cand["sentence"], cand["location"], cand["section"], pub, vocab,
                        hedge, polarity, flags, page_flat, cand["location"]["char_span"],
                        created=args.created, vocab_version=vocab.get("version"))
        if probe["content_key"] in seen_keys:
            continue
        seen_keys.add(probe["content_key"])
        probe["review"]["score"] = score
        selected.append(probe)
        if len(selected) >= args.max_nanopubs:
            break

    # dedupe candidate list for output (keep all as audit trail)
    with open(os.path.join(args.outdir, "candidates.json"), "w", encoding="utf-8") as fh:
        json.dump({"schema_version": SCHEMA_VERSION, "paper": pub, "candidates": candidates},
                  fh, ensure_ascii=False, indent=2)
    with open(os.path.join(args.outdir, "nanopubs.draft.json"), "w", encoding="utf-8") as fh:
        json.dump({"schema_version": SCHEMA_VERSION, "paper": pub, "nanopublications": selected,
                   "source_text": "paper.txt"}, fh, ensure_ascii=False, indent=2)

    drafted_sentences = len({c["candidate_id"] for c in candidates if c["draft_status"] == "drafted"})
    unmapped = [{"candidate_id": c["candidate_id"], "sentence": c["sentence"],
                 "location": c["location"], "status": "unmapped",
                 "reason": c["predicate_mapping"]["reason"]}
                for c in candidates if c["draft_status"] != "drafted"]
    report.update({
        "status": "success",
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "elapsed_seconds": round(time.time() - t0, 2),
        "counts": {
            "pages": len(pages),
            "pages_with_text": sum(1 for c in letter_counts if c >= 80),
            "blocks": total_blocks,
            "blocks_skipped_line_gap": gap_blocks,
            "candidate_sentences": len(candidates),
            "draft_sentences_with_triple": drafted_sentences,
            "draft_nanopublications": len(selected),
            "triple_patterns_not_matched": sum(1 for c in candidates if c["draft_status"] == "not_extracted"),
            "unmapped_candidates": len(unmapped),
            "four_elements_complete": sum(1 for np in selected if np["four_elements"]["complete"]),
            "confidence": {g: sum(1 for np in selected if np["confidence"]["grade"] == g)
                           for g in ("high", "medium", "low")},
            "assume_prose_fallback": prose_fallback,
        },
        "unmapped": unmapped,
        "vocab": {"path": os.path.abspath(args.vocab), "version": vocab.get("version"),
                  "predicates": len(vocab["predicates"])},
        "identifiers": {"scheme": "sha256(content_key)[:16], prefix np-/as-/pv-/pi-",
                        "content_key_version": "npv1"},
        "config": {"max_nanopubs": args.max_nanopubs,
                   "min_sentence_words": args.min_sentence_words,
                   "max_sentence_words": args.max_sentence_words,
                   "pdf_engine": args.pdf_engine,
                   "pdf_engine_used": report.get("pdf_engine_used", "text_input")},
    })
    with open(os.path.join(args.outdir, "extraction_report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(json.dumps({"status": "success", "pages": len(pages),
                      "candidate_sentences": len(candidates),
                      "draft_nanopublications": len(selected),
                      "four_elements_complete": sum(1 for np in selected
                                                    if np["four_elements"]["complete"]),
                      "unmapped_candidates": len(unmapped)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
