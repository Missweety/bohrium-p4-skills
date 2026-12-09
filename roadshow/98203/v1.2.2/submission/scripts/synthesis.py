#!/usr/bin/env python3
"""Bind an authored research synthesis to a frozen protocol and actual source paragraphs.

1.2.2 adds independently recorded effect-direction review plus conservative antonym and
negation/qualifier backstops. A direction_review records an Agent/human reading of the complete
quote and statement; it is an auditable judgement, not automated semantic understanding.

1.2.1 closes five independently reproduced gaps in the 1.2.0 evidence gates:
  * substantive claims and research gaps must satisfy quote -> check -> statement consistency;
    missing PICO-like keys or a statement/check mismatch moves the item to 待复核.
  * research gaps use the same support gate and no longer crash the assembler.
  * evidence material type comes from the frozen source index (records.material_type plus locator),
    not from the decision table's self-declared basis.
  * report merges with an incomplete study_basis and exclusions with non-supporting support blocks
    are counted as pending review, not as confirmed studies/exclusions.
These are mechanical consistency checks, not a proof of scientific or semantic correctness.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

SUPPORTED = {'.pdf', '.docx', '.md', '.txt', '.tex', '.json', '.csv', '.tsv', '.bib', '.ris'}
ROOT_SKIP = {'case.json', 'task.md', 'resources.yaml', 'readme.md'}
CONTRACT_KEYS = ('output_contract', 'output_contracts', 'required_output_fields',
                 'required_fields', 'result_contract', 'output_fields', 'contract')
ALIAS_FIELDS = {
    'researchproduct': 'review', 'review': 'review', 'report': 'review', 'reviewmd': 'review',
    'synthesis': 'review', 'draft': 'review', 'reviewtext': 'review', 'systematicreview': 'review',
    'evidence': 'evidence_matrix', 'matrix': 'evidence_matrix', 'evidencetable': 'evidence_matrix',
    'screeningdecisions': 'screening', 'screeningrecords': 'screening', 'decisions': 'screening',
    'screeninglog': 'screening', 'uncertainties': 'uncertainty', 'changelog': 'change_log',
    'prisma': 'flow', 'prismaflow': 'flow', 'searchflow': 'flow', 'searchstrategy': 'protocol',
    'protocol': 'protocol', 'sourcefiles': 'sources', 'sourcelist': 'sources',
    'artifacts': 'deliverables', 'files': 'deliverables',
}

# Chinese labels for the internal two-stage screening states; the raw English keys stay in
# flow.json for machine consumers, review.md renders these labels for human delivery.
CN_STATE = {
    'records_identified': '初筛题录总数',
    'duplicates': '重复题录',
    'title_excluded': '题录/摘要确认排除',
    'title_exclusion_pending': '题录/摘要排除待复核',
    'title_pending': '题录待定',
    'fulltext_requested': '进入全文筛选',
    'included_records': '全文纳入（题录数）',
    'fulltext_excluded': '全文确认排除',
    'fulltext_exclusion_pending': '全文排除待复核',
    'fulltext_unretrieved': '全文未取得（暂不判断）',
    'fulltext_pending': '全文待定',
    'included_reports': '纳入报告（去重）',
    'included_studies': '独立研究数',
}
CN_KIND = {'finding': '研究发现', 'comparison': '跨研究比较',
           'inference': '合理推断', 'conflict': '冲突证据'}
SUPPORT_KEYS = ('population', 'intervention', 'comparator', 'outcome', 'unit', 'timepoint', 'condition')
STATEMENT_REQUIRED_KEYS = ('population', 'intervention', 'comparator', 'outcome')
DIRECTION_VALUES = {'increase', 'decrease', 'no_change', 'mixed', 'unclear', 'not_applicable'}
DIRECTION_QUALIFIERS = {'none', 'not_applicable', 'statistical_insignificance', 'uncertain', 'conditional', 'mixed'}
DIRECTION_ANTONYMS = (('降低', '升高'), ('下降', '上升'), ('减少', '增加'),
                      ('改善', '恶化'), ('提高', '降低'))
NEGATION_QUALIFIER_TERMS = ('未显著', '不显著', '无统计学意义', '尚未', '未降低', '未使',
                            '未观察到', '没有降低', '没有改善', '无改善', '未改善', '不降低')
SUPPORT_KEY_CN = {'population': '人群/对象', 'intervention': '干预/暴露', 'comparator': '对照',
                  'outcome': '结局', 'unit': '单位', 'timepoint': '时间点', 'condition': '适用条件'}
CN_BASIS_TYPE = {'author_stated': '作者明示', 'corpus_bounded_inference': '基于当前材料范围的推断'}
CN_STUDY_MAPPING = {'record.study_id': '依据记录中的 study_id，且归并依据完整',
                    'incomplete': '映射不完整', 'basis_incomplete': '归并依据不完整，待复核'}
EVIDENCE_BASIS = {'title', 'abstract', 'title_abstract', 'fulltext', 'other'}
FLOW_ORDER = ('records_identified', 'duplicates', 'title_excluded', 'title_exclusion_pending',
              'title_pending', 'fulltext_requested', 'included_records', 'fulltext_excluded',
              'fulltext_exclusion_pending', 'fulltext_unretrieved', 'fulltext_pending')


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temp.replace(path)


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _plausible(text):
    sample = text[:4000]
    if not sample:
        return True
    bad = sum(1 for ch in sample if (ord(ch) < 32 and ch not in '\n\r\t') or ch == '\ufffd')
    return bad / len(sample) < 0.05


def read_text(path):
    """Decode a local material or JSON file; real corpora mix UTF-8, BOM, UTF-16 and GBK."""
    data = Path(path).read_bytes()
    if data.startswith((b'\x00\x00\xfe\xff', b'\xff\xfe\x00\x00')):
        return data.decode('utf-32'), 'utf-32'
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16'), 'utf-16'
    if data.startswith(b'\xef\xbb\xbf'):
        return data[3:].decode('utf-8', 'replace'), 'utf-8-sig'
    try:
        return data.decode('utf-8'), 'utf-8'
    except UnicodeDecodeError:
        pass
    try:
        text = data.decode('gb18030')
        if _plausible(text):
            return text, 'gb18030'
    except UnicodeDecodeError:
        pass
    return data.decode('utf-8', 'replace'), 'utf-8-replace'


def load_json(path, label):
    try:
        text, enc = read_text(path)
    except OSError as exc:
        raise ValueError(f'{label} file is unreadable ({Path(path).name}): {exc.strerror}')
    text = text.lstrip('\ufeff')
    try:
        return json.loads(text), enc
    except json.JSONDecodeError as exc:
        raise ValueError(f'{label} is not valid JSON ({Path(path).name}), line {exc.lineno} '
                         f'column {exc.colno}: {exc.msg}')


def norm_rel(value):
    s = str(value).replace('\\', '/').strip()
    while s.startswith('./'):
        s = s[2:]
    return unicodedata.normalize('NFC', s).lstrip('/')


def norm_ws(value):
    # Keep Unicode letters and digits only; drop spaces and punctuation so that
    # "30 天全因死亡率" and "随机、双盲、安慰剂对照" still match their literal source text.
    return re.sub(r'[\W_]+', '', str(value)).lower()


def numeric_tokens(value):
    """Numeric literals used for a conservative statement/quote consistency check."""
    return [Decimal(token) for token in re.findall(r'\d+(?:\.\d+)?', str(value))]


def criterion_text(value):
    """Operational definition of one inclusion/exclusion criterion."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ('definition', 'text', 'description', 'rule', 'criteria'):
            if isinstance(value.get(key), str) and value[key].strip():
                return value[key].strip()
    return ''


def _pdf_pdftotext(path):
    if not shutil.which('pdftotext'):
        raise RuntimeError('pdftotext unavailable')
    p = subprocess.run(['pdftotext', '-layout', str(path), '-'], capture_output=True, timeout=180)
    if p.returncode:
        msg = (p.stderr.decode('utf-8', 'replace').strip().splitlines() or ['unknown error'])[-1]
        raise RuntimeError('pdftotext exit %d: %s' % (p.returncode, msg))
    data = p.stdout.decode('utf-8', 'replace').split('\f')
    if data and not data[-1].strip():
        data.pop()
    return [(f'p.{i}', t) for i, t in enumerate(data, 1)]


def _pdf_pypdf(path):
    try:
        from pypdf import PdfReader
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError('pypdf unavailable: %s' % type(exc).__name__)
    try:
        reader = PdfReader(str(path))
        return [(f'p.{i}', page.extract_text() or '') for i, page in enumerate(reader.pages, 1)]
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError('pypdf failed: %s: %s' % (type(exc).__name__, exc))


def read_pages(path):
    """Return ([(locator,text)], extraction metadata) for one material file."""
    suffix = path.suffix.lower()
    if suffix == '.pdf':
        tried = []
        best = None
        for fn in (_pdf_pdftotext, _pdf_pypdf):
            try:
                pages = fn(path)
            except Exception as exc:  # noqa: BLE001
                tried.append(f'{fn.__name__}: {exc}')
                continue
            size = sum(len(t.strip()) for _, t in pages)
            tried.append(f'{fn.__name__}: {len(pages)} pages, {size} chars')
            if best is None or size > best[0]:
                best = (size, pages, fn.__name__)
        if best is None:
            raise ValueError('PDF text extraction failed (' + '; '.join(tried) + ')')
        return best[1], {'engine': best[2], 'attempts': tried}
    if suffix == '.docx':
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read('word/document.xml'))
        ns = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        return [('document', '\n\n'.join(''.join(e.itertext()) for e in root.findall('.//w:p', ns)))], \
               {'engine': 'docx-xml'}
    text, enc = read_text(path)
    return [('text', text)], {'encoding': enc}


def prepare(a):
    if not a.input.is_dir():
        raise ValueError('material directory missing: ' + str(a.input))
    protocol, protocol_enc = load_json(a.protocol, 'protocol')
    if not isinstance(protocol, dict) or not isinstance(protocol.get('question'), str) or not protocol['question'].strip():
        raise ValueError('protocol needs a non-empty research question')
    if not isinstance(protocol.get('criteria'), dict) or not protocol['criteria']:
        raise ValueError('protocol criteria must be a non-empty id-to-definition dictionary')
    blank = [str(cid) for cid, value in protocol['criteria'].items() if not criterion_text(value)]
    if blank:
        raise ValueError('protocol criteria need a non-empty definition: ' + ', '.join(blank))
    snapshot = {'input_root': str(a.input.resolve()), 'protocol': protocol, 'protocol_sha256': sha(a.protocol),
                'protocol_encoding': protocol_enc, 'prepared_at': datetime.now(timezone.utc).isoformat(),
                'files': [], 'paragraphs': [], 'failures': [], 'skipped': []}
    skip = {a.protocol.resolve()}
    if a.records:
        skip.add(a.records.resolve())
    root = a.input.resolve()
    for path in sorted(a.input.rglob('*')):
        if not path.is_file():
            continue
        rel = str(path.relative_to(a.input))
        if path.is_symlink():
            snapshot['failures'].append({'source_id': rel, 'error': 'symlink skipped'})
            continue
        # Platform control files are only skipped at the material root; a nested task.md/README.md
        # can be a legitimate supplementary document.
        if path.parent.resolve() == root and path.name.lower() in ROOT_SKIP:
            snapshot['skipped'].append({'source_id': rel, 'reason': 'platform control file at input root'})
            continue
        if path.resolve() in skip:
            continue
        if path.suffix.lower() not in SUPPORTED:
            snapshot['failures'].append({'source_id': rel, 'error': 'unsupported material; convert with provenance'})
            continue
        h = sha(path)
        entry = {'source_id': rel, 'path': str(path.resolve()), 'sha256': h}
        before = len(snapshot['paragraphs'])
        try:
            pages, meta = read_pages(path)
            entry['extraction'] = meta
            for page, text in pages:
                if not text.strip():
                    snapshot['failures'].append({'source_id': rel, 'locator': page, 'error': 'empty_text_page'})
                for n, part in enumerate(re.split(r'\n\s*\n', text), 1):
                    if part.strip():
                        snapshot['paragraphs'].append({
                            'source_id': rel, 'sha256': h, 'locator': f'{page}/para.{n}', 'quote': part.strip()})
        except Exception as exc:  # noqa: BLE001
            snapshot['failures'].append({'source_id': rel, 'error': str(exc)})
        snapshot['files'].append(entry)
        if len(snapshot['paragraphs']) == before and not any(f.get('source_id') == rel for f in snapshot['failures']):
            snapshot['failures'].append({'source_id': rel, 'error': 'no_extractable_text'})
    if a.records:
        records, records_enc = load_json(a.records, 'records')
        snapshot['records_encoding'] = records_enc
    else:
        records = [{'id': f['source_id'], 'source_id': f['source_id'],
                    'record_basis': 'one record per file; use supplied bibliography when present'}
                   for f in snapshot['files']]
    if not isinstance(records, list) or not all(isinstance(r, dict) and isinstance(r.get('id'), str)
          and r['id'].strip() and isinstance(r.get('source_id'), str) and r['source_id'].strip() for r in records):
        raise ValueError('records must be objects with nonempty id and source_id')
    if len({r['id'] for r in records}) != len(records):
        raise ValueError('record ids must be unique')
    if not records and snapshot['files']:
        raise ValueError('records list is empty while the corpus has %d usable files; omit --records '
                         'to use one record per file' % len(snapshot['files']))
    for record in records:
        if 'study_id' in record and not (isinstance(record['study_id'], str) and record['study_id'].strip()):
            raise ValueError('record study_id must be a non-empty string when provided: ' + record['id'])
        if 'material_type' in record and record['material_type'] not in {'title', 'abstract', 'title_abstract', 'fulltext'}:
            raise ValueError('record material_type must be title/abstract/title_abstract/fulltext: ' + record['id'])
    by_rel = {norm_rel(f['source_id']): f['source_id'] for f in snapshot['files']}
    resolved = []
    for record in records:
        r = dict(record)
        original = r['source_id']
        key = None
        if os.path.isabs(original):
            try:
                key = norm_rel(Path(original).resolve().relative_to(root))
            except ValueError:
                key = None
        else:
            key = norm_rel(original)
        canon = by_rel.get(key)
        if canon is None:
            r['source_resolved'] = False
            snapshot['failures'].append({'source_id': original, 'record_id': r['id'],
                                         'error': 'record source_id not found in frozen corpus'})
        else:
            if canon != original:
                r['source_id_original'] = original
            r['source_id'] = canon
            r['source_resolved'] = True
        resolved.append(r)
    snapshot['records'] = resolved
    # Freeze evidence material type before any screening decision is authored. The decision-time
    # evidence.basis is only an annotation; round checks use this source-index metadata instead.
    types_by_source = {}
    for record in resolved:
        if record.get('source_resolved') and isinstance(record.get('material_type'), str):
            types_by_source.setdefault(record['source_id'], set()).add(record['material_type'])
    file_types = {}
    for entry in snapshot['files']:
        declared = types_by_source.get(entry['source_id'], set())
        material_type = next(iter(declared)) if len(declared) == 1 else ('mixed' if declared else 'unknown')
        entry['material_type'] = material_type
        file_types[entry['source_id']] = material_type
    for paragraph in snapshot['paragraphs']:
        paragraph['material_type'] = file_types.get(paragraph['source_id'], 'unknown')
    if not snapshot['paragraphs']:
        snapshot['failures'].append({'error': 'no extractable paragraphs in corpus; check material '
                                              'types, encodings and whether OCR is required'})
    save(a.out / 'sources.json', snapshot)
    text = '\n\n'.join(f"## {p['source_id']} — {p['locator']} — 材料类型: {p['material_type']}\n\n{p['quote']}"
                       for p in snapshot['paragraphs'])
    (a.out / 'source-index.md').write_text(text, encoding='utf-8')
    # Title/abstract is decided first; full-text screening only applies to included records, so the
    # template must not pre-fill a full-text state that contradicts the documented contract.
    template = {'case_id': protocol.get('case_id'), 'protocol_sha256': snapshot['protocol_sha256'],
                'title': '', 'question': protocol['question'], 'decisions': [
                    {'record_id': r['id'], 'title_abstract': 'pending', 'fulltext': 'not_applicable',
                     'duplicate_of': None, 'criterion': None, 'reason': '', 'quality': [], 'evidence': []}
                    for r in resolved],
                'sections': [], 'gaps': [], 'limitations': []}
    save(a.out / 'synthesis-template.json', template)
    return {'status': 'partial' if snapshot['paragraphs'] else 'failed',
            'sources': len(snapshot['files']), 'records': len(resolved),
            'unresolved_records': sum(1 for r in resolved if not r.get('source_resolved', True)),
            'failures': len(snapshot['failures']), 'skipped': len(snapshot['skipped']),
            'stage': 'evidence_prepared'}


def contract_names(obj, depth=0):
    names = set()
    if depth > 6:
        return names
    if isinstance(obj, str):
        for part in re.split(r'[,;，；\n]+', obj):
            p = part.strip()
            if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.\- ]{0,63}', p):
                names.add(p)
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            if isinstance(item, str) and item.strip():
                names.add(item.strip())
            elif isinstance(item, dict):
                for k in ('name', 'field', 'key', 'id', 'title'):
                    if isinstance(item.get(k), str) and item[k].strip():
                        names.add(item[k].strip())
                        break
                else:
                    names |= contract_names(item, depth + 1)
            elif isinstance(item, (list, dict)):
                names |= contract_names(item, depth + 1)
    elif isinstance(obj, dict):
        for k in ('fields', 'required', 'properties', 'schema', 'items', 'columns'):
            if k in obj:
                names |= contract_names(obj[k], depth + 1)
        if not names:
            for k, v in obj.items():
                if isinstance(v, (dict, list)) and k in ('spec', 'contract'):
                    names |= contract_names(v, depth + 1)
                else:
                    names.add(str(k))
    return {n for n in names if n}


def find_contract(obj, depth=0):
    if depth > 6:
        return None
    if isinstance(obj, dict):
        for k in CONTRACT_KEYS:
            if k in obj:
                return obj[k]
        for v in obj.values():
            found = find_contract(v, depth + 1)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = find_contract(v, depth + 1)
            if found is not None:
                return found
    return None


def apply_contract(result, case, out_dir):
    case_id = case.get('case_id') or case.get('caseId') or case.get('id')
    if case_id and not result.get('case_id'):
        result['case_id'] = case_id
    contract = find_contract(case)
    for _ in range(4):
        if not isinstance(contract, dict):
            break
        for k in CONTRACT_KEYS:
            if k in contract:
                contract = contract[k]
                break
        else:
            break
    if contract is None:
        return None
    names = sorted(contract_names(contract))
    if not names:
        return None

    def key(s):
        return re.sub(r'[^a-z0-9]', '', str(s).lower())

    existing = {key(k) for k in result}
    filled, unmapped = [], []
    review = None
    for name in names:
        n = key(name)
        if n in existing:
            continue
        target = ALIAS_FIELDS.get(n)
        if target == 'review':
            if review is None:
                review = (out_dir / 'review.md').read_text(encoding='utf-8')
            result[name] = review
            filled.append(name)
            continue
        if target and target in result:
            result[name] = result[target]
            filled.append(name)
            continue
        result[name] = None
        unmapped.append(name)
    return {'filled': filled, 'unmapped': unmapped}


def dedupe(items):
    seen = set()
    out = []
    for item in items:
        marker = json.dumps(item, ensure_ascii=False, sort_keys=True) if isinstance(item, (dict, list)) else str(item)
        if marker in seen:
            continue
        seen.add(marker)
        out.append(item)
    return out


def format_search(search):
    if isinstance(search, str):
        return [search.strip()] if search.strip() else []
    lines = []
    if isinstance(search, dict):
        for key, value in search.items():
            if isinstance(value, (dict, list)):
                rendered = json.dumps(value, ensure_ascii=False)
            elif value is None:
                rendered = '未记录'
            else:
                rendered = str(value)
            lines.append(f'- {key}: {rendered}')
    elif isinstance(search, list):
        for item in search:
            lines.append('- ' + json.dumps(item, ensure_ascii=False) if not isinstance(item, str) else '- ' + item)
    return lines


def assemble(a):
    snapshot, snap_enc = load_json(a.sources, 'frozen sources manifest')
    work, work_enc = load_json(a.work, 'authored synthesis')
    if not isinstance(snapshot, dict) or 'protocol' not in snapshot or not isinstance(snapshot.get('files'), list):
        raise ValueError('frozen sources manifest is incomplete; rerun prepare against the same corpus')
    if not snapshot.get('paragraphs'):
        raise ValueError('frozen corpus has no extractable paragraphs; prepare must read real text before assembling')
    if not isinstance(work, dict):
        raise ValueError('authored synthesis must be a JSON object')
    protocol = snapshot['protocol']
    errors = []
    warnings = dedupe(list(snapshot.get('failures', [])))
    if work.get('protocol_sha256') != snapshot['protocol_sha256']:
        errors.append('frozen protocol hash mismatch')
    if work.get('case_id') != protocol.get('case_id'):
        errors.append('case_id mismatch')
    sources = {f['source_id']: f for f in snapshot['files']}
    for f in sources.values():
        p = Path(f['path'])
        if not p.is_file() or p.is_symlink() or sha(p) != f['sha256']:
            errors.append('source changed: ' + f['source_id'])
    context_errors = list(errors)
    paragraphs = {(p['source_id'], p['locator']): p for p in snapshot['paragraphs']}

    def indexed_material_type(item):
        """Resolve evidence type from the frozen index, never from decision-time basis alone."""
        if not isinstance(item, dict):
            return 'unknown'
        sid = norm_rel(item.get('source_id', ''))
        paragraph = paragraphs.get((sid, item.get('locator')))
        source = sources.get(sid, {})
        declared = (paragraph or {}).get('material_type') or source.get('material_type') or 'unknown'
        if declared in {'title', 'abstract', 'title_abstract', 'fulltext', 'mixed'}:
            return declared
        # A paginated locator is full-text evidence only when no more specific frozen type exists.
        if re.search(r'\bp\.\d+', str(item.get('locator', ''))):
            return 'fulltext'
        return 'unknown'

    def evidence(items, allowed=None):
        if not isinstance(items, list) or not items:
            return ['evidence missing']
        bad = list(context_errors)
        for e in items:
            if not isinstance(e, dict):
                bad.append('malformed evidence')
                continue
            sid = norm_rel(e.get('source_id', ''))
            p = paragraphs.get((sid, e.get('locator')))
            if p is None or not isinstance(e.get('quote'), str) or not e['quote'].strip() or e['quote'] not in p['quote']:
                bad.append('exact quote/locator mismatch')
            elif e.get('sha256') != p['sha256']:
                bad.append('quote source hash mismatch')
            if allowed is not None and sid not in allowed:
                bad.append('claim uses excluded/unretrieved source')
        return bad

    def support_check(support, allowed_sources, label, statement=None, display_evidence=None):
        """Check quote -> check and, for prose items, check -> statement consistency.

        Substantive claims and research gaps pass a statement and must provide the four core
        PICO-like fields. Screening/quality judgements do not pass a statement but still need a
        non-empty structured check. Only source binding and literal normalized consistency are
        mechanical; semantic adequacy remains an Agent/human responsibility.
        """
        if not isinstance(support, dict):
            return 'pending', {'item': label, 'reason': '缺少支持判断记录（判断、解释、结构化核对与核对引句）'}
        judgment = support.get('judgment')
        if judgment not in {'supports', 'contradicts', 'unclear'}:
            errors.append(f'{label}: support judgment missing or invalid')
            return 'error', {'item': label, 'reason': 'support judgment 无效（应 supports/contradicts/unclear）'}
        rationale = support.get('rationale')
        if not isinstance(rationale, str) or not rationale.strip():
            return 'pending', {'item': label, 'reason': '支持判断缺少解释'}
        ce = support.get('check_evidence')
        if not isinstance(ce, list) or not ce:
            return 'pending', {'item': label, 'reason': '支持判断缺少绑定原句'}
        quotes = []
        for e in ce:
            if not isinstance(e, dict):
                errors.append(f'{label}: malformed support check_evidence')
                return 'error', {'item': label, 'reason': 'support check_evidence 结构错误'}
            sid = norm_rel(e.get('source_id', ''))
            p = paragraphs.get((sid, e.get('locator')))
            if p is None or not isinstance(e.get('quote'), str) or not e['quote'].strip() or e['quote'] not in p['quote']:
                errors.append(f'{label}: support check_evidence exact quote/locator mismatch')
                return 'error', {'item': label, 'reason': 'support check_evidence 引句与冻结材料不符'}
            if e.get('sha256') != p['sha256']:
                errors.append(f'{label}: support check_evidence hash mismatch')
                return 'error', {'item': label, 'reason': 'support check_evidence 版本哈希不符'}
            if sid not in allowed_sources:
                errors.append(f'{label}: support check_evidence uses non-included source')
                return 'error', {'item': label, 'reason': 'support check_evidence 引用被排除/未取得全文的来源'}
            quotes.append(e['quote'])
        check = support.get('check')
        if not isinstance(check, dict) or not any(isinstance(check.get(k), str) and check[k].strip() for k in SUPPORT_KEYS):
            return 'pending', {'item': label, 'reason': '支持判断缺少结构化核对关键字段'}
        joined = '\n'.join(quotes)
        inconsistent = []
        malformed = []
        for k in SUPPORT_KEYS:
            if k not in check:
                continue
            v = check[k]
            if not isinstance(v, str) or not v.strip():
                malformed.append(SUPPORT_KEY_CN[k])
            elif norm_ws(v) not in norm_ws(joined):
                inconsistent.append(f'{SUPPORT_KEY_CN[k]}="{v}"')
        if malformed:
            return 'pending', {'item': label, 'reason': '支持核对字段为空或类型错误: ' + ', '.join(malformed)}
        if inconsistent:
            return 'pending', {'item': label, 'reason': '支持核对值与引句不一致: ' + '; '.join(inconsistent)}
        if statement is not None:
            if display_evidence is not None:
                def evidence_key(item):
                    return (norm_rel(item.get('source_id', '')), str(item.get('locator', '')),
                            str(item.get('quote', '')), str(item.get('sha256', '')))
                checked = sorted(evidence_key(e) for e in ce)
                displayed = sorted(evidence_key(e) for e in display_evidence if isinstance(e, dict))
                if checked != displayed:
                    return 'pending', {'item': label, 'reason': '正文引文与支持核对引句未一一绑定'}
            quoted_numbers = numeric_tokens(joined)
            missing_numbers = []
            for number in numeric_tokens(statement):
                if number not in quoted_numbers and number not in missing_numbers:
                    missing_numbers.append(number)
            if missing_numbers:
                return 'pending', {'item': label, 'reason': '正文数值与支持引句不一致: '
                                    + ', '.join(str(n) for n in missing_numbers)}
            missing = [SUPPORT_KEY_CN[k] for k in STATEMENT_REQUIRED_KEYS
                       if not isinstance(check.get(k), str) or not check[k].strip()]
            if missing:
                return 'pending', {'item': label, 'reason': '结论/研究空白缺少关键核对字段: ' + ', '.join(missing)}
            normalized_statement = norm_ws(statement)
            absent = [f'{SUPPORT_KEY_CN[k]}="{check[k]}"' for k in SUPPORT_KEYS
                      if isinstance(check.get(k), str) and check[k].strip()
                      and norm_ws(check[k]) not in normalized_statement]
            if absent:
                return 'pending', {'item': label, 'reason': '正文声明与支持核对值字面不一致: ' + '; '.join(absent)}
            # Direction is judged independently from the complete quote by an Agent/human reviewer.
            # The program compares that record and applies conservative lexical/qualifier backstops.
            direction = support.get('direction_review')
            if not isinstance(direction, dict):
                return 'pending', {'item': label, 'reason': '缺少独立效应方向复核记录'}
            if not isinstance(direction.get('reviewer'), str) or not direction['reviewer'].strip():
                return 'pending', {'item': label, 'reason': '效应方向复核缺少复核者'}
            if not isinstance(direction.get('rationale'), str) or not direction['rationale'].strip():
                return 'pending', {'item': label, 'reason': '效应方向复核缺少整句判断解释'}
            quote_direction = direction.get('quote_direction')
            statement_direction = direction.get('statement_direction')
            if quote_direction not in DIRECTION_VALUES or statement_direction not in DIRECTION_VALUES:
                return 'pending', {'item': label, 'reason': '效应方向复核的枚举值缺失或无效'}
            quote_qualifier = direction.get('quote_qualifier')
            statement_qualifier = direction.get('statement_qualifier')
            if quote_qualifier not in DIRECTION_QUALIFIERS or statement_qualifier not in DIRECTION_QUALIFIERS:
                return 'pending', {'item': label, 'reason': '效应限定条件的枚举值缺失或无效'}
            if quote_direction in {'unclear', 'mixed'} or statement_direction in {'unclear', 'mixed'}:
                return 'pending', {'item': label, 'reason': '引句或正文的效应方向不明确'}
            if quote_direction != statement_direction:
                return 'pending', {'item': label, 'reason': '独立复核记录的引句与正文效应方向不一致: '
                                    f'{quote_direction} -> {statement_direction}'}
            if (quote_direction == 'not_applicable') != (statement_direction == 'not_applicable'):
                return 'pending', {'item': label, 'reason': '引句与正文的效应方向适用范围不一致'}
            if quote_qualifier not in {'none', 'not_applicable'} or statement_qualifier not in {'none', 'not_applicable'}:
                return 'pending', {'item': label, 'reason': '引句或正文含统计学不显著、不确定或条件性限定'}
            for left, right in DIRECTION_ANTONYMS:
                if (left in joined and right in statement) or (right in joined and left in statement):
                    return 'pending', {'item': label, 'reason': f'引句与正文出现反向表述: {left}/{right}'}
            quote_negated = [term for term in NEGATION_QUALIFIER_TERMS if term in joined]
            statement_negated = [term for term in NEGATION_QUALIFIER_TERMS if term in statement]
            if quote_negated or statement_negated:
                locations = []
                if quote_negated:
                    locations.append('引句: ' + ', '.join(quote_negated))
                if statement_negated:
                    locations.append('正文: ' + ', '.join(statement_negated))
                return 'pending', {'item': label, 'reason': '引句或正文含否定/不确定性限定，需独立复核（'
                                    + '；'.join(locations) + '）'}
        if judgment != 'supports':
            judgment_cn = {'contradicts': '与结论冲突', 'unclear': '尚不明确'}[judgment]
            return 'pending', {'item': label, 'reason': f'支持判断为“{judgment_cn}”：{rationale}'}
        return 'accept', None

    records = {r['id']: r for r in snapshot.get('records', [])}
    for rid, r in records.items():
        if r.get('source_resolved') is False:
            errors.append('record source unresolved: %s -> %s' % (rid, r.get('source_id')))
    decisions = work.get('decisions', [])
    if not isinstance(decisions, list):
        raise ValueError('decisions must be a list')
    decided = {}
    counts = Counter()
    included = set()
    included_rids = set()
    exclusion_summary = Counter()
    pending_review = []
    quality_rows = []
    for d in decisions:
        rid = d.get('record_id')
        if rid not in records or rid in decided:
            errors.append('unknown/duplicate record decision: ' + str(rid))
            continue
        decided[rid] = d
        title, full = d.get('title_abstract'), d.get('fulltext')
        if title not in {'include', 'exclude', 'duplicate', 'pending'}:
            errors.append('invalid title/abstract decision: ' + rid)
            continue
        if title == 'duplicate':
            parent = d.get('duplicate_of')
            if parent not in records or parent == rid:
                errors.append('invalid duplicate target: ' + rid)
            elif parent in decided and decided[parent].get('title_abstract') == 'duplicate':
                errors.append('duplicate chains must reference a retained primary record')
            counts['duplicates'] += 1
        elif title == 'exclude':
            # Confirmed versus proposed exclusion is decided after the support gate below.
            pass
        elif title == 'pending':
            counts['title_pending'] += 1
        else:
            counts['fulltext_requested'] += 1
            if full == 'include':
                counts['included_records'] += 1
                included.add(records[rid]['source_id'])
                included_rids.add(rid)
                quality = d.get('quality')
                if a.systematic and (not isinstance(quality, list) or not quality):
                    errors.append('included study quality appraisal missing: ' + rid)
                elif isinstance(quality, list):
                    for item in quality:
                        if not isinstance(item, dict) or not item.get('domain') or not item.get('judgment') or not item.get('basis'):
                            errors.append('incomplete quality appraisal: ' + rid)
                            continue
                        errors.extend(evidence(item.get('evidence'), {records[rid]['source_id']}))
                        quality_status = '已确认'
                        if a.support_check:
                            st, entry = support_check(item.get('support'), {records[rid]['source_id']},
                                                      f'质量评价: {rid} / {item.get("domain")}')
                            if st != 'accept':
                                quality_status = '待复核'
                                pending_review.append(entry)
                            if st == 'error':
                                errors.append(entry['reason'])
                        quality_rows.append({'record_id': rid, 'source_id': records[rid]['source_id'],
                                             'domain': item.get('domain'), 'judgment': item.get('judgment'),
                                             'basis': item.get('basis'), 'status': quality_status})
            elif full == 'exclude':
                # Confirmed versus proposed exclusion is decided after the support gate below.
                pass
            elif full == 'unretrieved':
                counts['fulltext_unretrieved'] += 1
            elif full == 'pending':
                counts['fulltext_pending'] += 1
            else:
                errors.append('invalid fulltext decision: ' + rid)
        if title in {'duplicate', 'exclude', 'pending'} and full not in {None, 'not_applicable'}:
            errors.append('fulltext state contradicts title decision: ' + rid)
        if not d.get('reason'):
            errors.append('decision reason missing: ' + rid)
        if title == 'exclude' or (title == 'include' and full == 'exclude'):
            exclusion_stage = 'title' if title == 'exclude' else 'fulltext'
            if d.get('criterion') not in protocol['criteria']:
                errors.append('unknown exclusion criterion: ' + rid)
            confirmed = True
            if a.support_check:
                st, entry = support_check(d.get('support'), {records[rid]['source_id']},
                                          f'排除理由: {rid}')
                if st != 'accept':
                    confirmed = False
                    counts[exclusion_stage + '_exclusion_pending'] += 1
                    entry['record_id'] = rid
                    entry['stage'] = exclusion_stage
                    pending_review.append(entry)
                    if st == 'error':
                        errors.append(entry['reason'])
            if confirmed:
                counts[exclusion_stage + '_excluded'] += 1
                if d.get('criterion') in protocol['criteria']:
                    exclusion_summary[d.get('criterion')] += 1
        if title != 'pending' and not (title == 'include' and full in {'unretrieved', 'pending'}):
            bad = evidence(d.get('evidence'), {records[rid]['source_id']})
            errors.extend(rid + ': ' + x for x in bad)
        # Screening-round discipline uses frozen material metadata. Under --support-check an
        # unresolved type is not allowed to silently pass as an abstract; legacy mode retains 1.2.0.
        if title in {'exclude', 'duplicate'}:
            for e in d.get('evidence', []):
                if not isinstance(e, dict):
                    continue
                declared_basis = e.get('basis')
                indexed_basis = indexed_material_type(e)
                if declared_basis in EVIDENCE_BASIS and indexed_basis in EVIDENCE_BASIS and declared_basis != indexed_basis:
                    warnings.append(f'evidence basis disagrees with frozen material index: {rid}')
                if a.support_check:
                    if indexed_basis == 'fulltext':
                        errors.append(f'first-round decision cites full-text evidence/page: {rid}')
                        break
                    if indexed_basis in {'unknown', 'mixed', 'other'}:
                        errors.append(f'first-round evidence material type unresolved in frozen index: {rid}')
                        break
                elif declared_basis == 'fulltext' or (declared_basis not in EVIDENCE_BASIS and indexed_basis == 'fulltext'):
                    errors.append(f'first-round decision cites full-text evidence/page: {rid}')
                    break
        if full == 'exclude':
            for e in d.get('evidence', []):
                if isinstance(e, dict) and indexed_material_type(e) in {'title', 'abstract', 'title_abstract'}:
                    warnings.append(f'fulltext exclusion cites only title/abstract evidence: {rid}')
    for rid in records.keys() - decided.keys():
        errors.append('record not screened: ' + rid)
    # Order-independent duplicate parent validation.
    for rid, d in decided.items():
        if d.get('title_abstract') == 'duplicate':
            primary = decided.get(d.get('duplicate_of'), {})
            if primary.get('title_abstract') == 'duplicate':
                errors.append('duplicate chain/cycle: ' + rid)
            if not primary:
                errors.append('duplicate primary has no decision: ' + rid)
            parent = records.get(d.get('duplicate_of'), {})
            original = records[rid]
            source = sources.get(original.get('source_id'), {})
            parent_source = sources.get(parent.get('source_id'), {})
            same_source = original.get('source_id') == parent.get('source_id')
            same_bytes = source.get('sha256') and source.get('sha256') == parent_source.get('sha256')
            if not (same_source or same_bytes):
                errors.append('duplicate identity not established by actual source mapping/hash: ' + rid)
    counts['included_reports'] = len({sources[s]['sha256'] if s in sources else s for s in included})
    # Separate independent studies from reports only when the record table actually carries a mapping.
    # Each merge decision must record a basis; title similarity alone is a 待核 clue, never auto-merge.
    study_by_rid = {}
    for rid in sorted(included_rids):
        sid = records[rid].get('study_id')
        if isinstance(sid, str) and sid.strip():
            study_by_rid[rid] = sid.strip()
    study_groups = {}
    for rid, sid in study_by_rid.items():
        study_groups.setdefault(sid, []).append(rid)
    study_basis = {}
    for rid in sorted(included_rids):
        b = records[rid].get('study_basis')
        if isinstance(b, str) and b.strip():
            study_basis[rid] = b.strip()
    study_mapping = None
    included_studies = None
    study_group_missing = {}
    if included_rids:
        if len(study_by_rid) == len(included_rids):
            for sid, group in study_groups.items():
                if len(group) > 1:
                    missing = [rid for rid in group if rid not in study_basis]
                    if missing:
                        study_group_missing[sid] = missing
            if study_group_missing:
                study_mapping = 'basis_incomplete'
                for sid, missing in study_group_missing.items():
                    pending_review.append({'item': f'研究归并: {sid}',
                                           'reason': '同一 study_id 的多份报告缺少 study_basis，独立研究数暂不确认: '
                                                     + ', '.join(missing)})
            else:
                study_mapping = 'record.study_id'
                included_studies = len(study_groups)
        elif study_by_rid:
            study_mapping = 'incomplete'
            warnings.append({'study_mapping': '部分纳入记录缺少 study_id；独立研究数不计算，避免把报告数当研究数'})
        else:
            warnings.append({'study_mapping': '纳入记录未提供 study_id；独立研究数未计算'})
    pending = sum(counts[k] for k in ('title_pending', 'title_exclusion_pending', 'fulltext_pending',
                                      'fulltext_exclusion_pending', 'fulltext_unretrieved'))
    if pending:
        warnings.append({'pending_records': pending})
    sections = work.get('sections', [])
    if not isinstance(sections, list) or not sections:
        errors.append('readable synthesis sections missing')
    body = ['# ' + str(work.get('title') or '证据综述'), '',
            '**研究问题**：' + str(protocol['question']), '',
            '## 协议与检索',
            '', f"- 冻结协议版本: {protocol.get('version', '未标注')}",
            f"- protocol_sha256: {snapshot['protocol_sha256'][:16]}…",
            f"- case_id: {protocol.get('case_id')}"]
    for cid, value in protocol['criteria'].items():
        body.append(f'- {cid}: {criterion_text(value)}')
    search = protocol.get('search') or protocol.get('search_strategy')
    if search:
        body += ['', '检索策略与范围:', *format_search(search)]
    if quality_rows:
        body += ['', '## 纳入证据与质量', '', '| 记录 | 来源 | 评价维度 | 判断 | 状态 | 依据 |',
                 '|---|---|---|---|---|---|']
        for row in quality_rows:
            values = [row['record_id'], row['source_id'], row['domain'], row['judgment'], row['status'], row['basis']]
            body.append('| ' + ' | '.join(str(v).replace('|', '\\|').replace('\n', ' ') for v in values) + ' |')
    matrix = []
    accepted_sections = []
    rejected = []
    for section in sections:
        if not isinstance(section, dict) or not section.get('heading') or not isinstance(section.get('claims'), list) or not section['claims']:
            errors.append('empty synthesis section')
            continue
        accepted_claims = []
        section_body = []
        for claim in section['claims']:
            if not isinstance(claim, dict) or not isinstance(claim.get('text'), str) or not claim['text'].strip():
                errors.append('empty substantive claim')
                continue
            bad = evidence(claim.get('evidence'), included)
            if claim.get('kind') not in {'finding', 'comparison', 'inference', 'conflict'}:
                bad.append('claim kind missing/invalid')
            if claim.get('kind') in {'comparison', 'conflict'}:
                ids = {norm_rel(e.get('source_id', '')) for e in claim.get('evidence', []) if isinstance(e, dict)}
                if len(ids) < 2:
                    bad.append('cross-source comparison needs at least two evidence sources')
            if bad:
                errors.extend(bad)
                rejected.append({'item': claim, 'errors': bad})
                continue
            if a.support_check:
                st, entry = support_check(claim.get('support'), included,
                                          f'结论: {claim.get("text")}', statement=claim.get('text'),
                                          display_evidence=claim.get('evidence'))
                if st == 'error':
                    errors.append(entry['reason'])
                    rejected.append({'item': claim, 'errors': [entry['reason']]})
                    continue
                if st == 'pending':
                    pending_review.append({**entry, 'item': claim.get('text'), 'kind': claim.get('kind'),
                                           'evidence': claim.get('evidence')})
                    continue
            accepted_claims.append(claim)
            refs = []
            for e in claim.get('evidence', []):
                if not isinstance(e, dict):
                    continue
                refs.append(f"[{norm_rel(e.get('source_id', ''))} — {e.get('locator')}]")
                matrix.append({'claim': claim['text'], 'kind': claim.get('kind'), 'evidence': e})
            section_body += ['', claim['text'] + ' ' + ' '.join(refs)]
        if accepted_claims:
            accepted_sections.append({'heading': section['heading'], 'claims': accepted_claims})
            body += ['', '## ' + section['heading'], *section_body]
    if not included:
        warnings.append('no included source; only a bounded empty-evidence review is possible')
    # Research gaps use the same source and support gates as substantive claims.
    gap_lines = []
    accepted_gaps = []
    for gap in work.get('gaps', []):
        if not isinstance(gap, dict) or not gap.get('text') or gap.get('basis_type') not in CN_BASIS_TYPE:
            errors.append('gap needs explicit scope and basis')
            continue
        bad = evidence(gap.get('evidence'), included)
        if bad:
            errors.extend(bad)
            rejected.append({'item': gap, 'errors': bad})
            continue
        if a.support_check:
            st, entry = support_check(gap.get('support'), included,
                                      f'研究空白: {gap.get("text")}', statement=gap.get('text'),
                                      display_evidence=gap.get('evidence'))
            if st == 'error':
                errors.append(entry['reason'])
                rejected.append({'item': gap, 'errors': [entry['reason']]})
                continue
            if st == 'pending':
                pending_review.append({**entry, 'item': gap.get('text'), 'kind': 'research_gap',
                                       'evidence': gap.get('evidence')})
                continue
        accepted_gaps.append(gap)
        refs = []
        for e in gap.get('evidence', []):
            if not isinstance(e, dict):
                continue
            refs.append(f"[{norm_rel(e.get('source_id', ''))} — {e.get('locator')}]")
            matrix.append({'claim': gap['text'], 'kind': 'research_gap', 'evidence': e})
        gap_lines.extend(['', gap['text'] + '（' + CN_BASIS_TYPE[gap['basis_type']] + '） ' + ' '.join(refs)])
    body += ['', '## 研究空白与限制']
    body.extend(gap_lines)
    for limit in work.get('limitations', []):
        body += ['', '- ' + str(limit)]
    # Chinese flow table generated from the ledger (never re-typed).
    flow = {key: 0 for key in FLOW_ORDER}
    flow['records_identified'] = len(records)
    flow.update(counts)
    if study_mapping:
        flow['study_mapping'] = study_mapping
        if included_studies is not None:
            flow['included_studies'] = included_studies
    if study_groups:
        flow['study_mapping_detail'] = {
            sid: {'reports': g, 'basis': [study_basis.get(r) for r in g],
                  'status': 'pending_review' if sid in study_group_missing else 'confirmed',
                  'missing_basis': study_group_missing.get(sid, [])}
            for sid, g in study_groups.items()}
    flow['closed'] = len(records) == sum(counts[k] for k in (
        'duplicates', 'title_excluded', 'title_exclusion_pending', 'title_pending', 'fulltext_requested')) and counts['fulltext_requested'] == sum(
        counts[k] for k in ('included_records', 'fulltext_excluded', 'fulltext_exclusion_pending',
                            'fulltext_unretrieved', 'fulltext_pending'))
    if not flow['closed']:
        errors.append('screening flow does not close')
    # Render the Chinese flow table.
    body += ['', '## 筛选流程', '', '| 环节 | 数量 |', '|---|---|']
    for k in FLOW_ORDER:
        body.append(f'| {CN_STATE[k]} | {flow.get(k, 0)} |')
    body.append(f'| {CN_STATE["included_reports"]} | {flow.get("included_reports", 0)} |')
    if included_studies is not None:
        body.append(f'| {CN_STATE["included_studies"]} | {included_studies} |')
    elif study_mapping == 'basis_incomplete':
        body.append('| 独立研究数 | 待复核（归并依据不完整） |')
    elif study_mapping == 'incomplete':
        body.append('| 独立研究数 | 未计算（映射不完整） |')
    else:
        body.append('| 独立研究数 | 未提供（记录缺 study_id） |')
    body.append('')
    body.append(f'- 流程闭合：{"是" if flow["closed"] else "否"}')
    if study_mapping:
        body.append(f'- 独立研究映射：{CN_STUDY_MAPPING.get(study_mapping, study_mapping)}')
    if study_groups:
        body.append('- 研究合并明细：')
        for sid, g in study_groups.items():
            state = '待复核' if sid in study_group_missing else '已确认'
            body.append(f'  - {sid}: 报告 {", ".join(g)}；{state}')
    # Exclusion reason summary (criterion -> count) from the same ledger.
    if exclusion_summary:
        body += ['', '## 排除原因汇总', '', '| 条款 | 定义 | 排除数 |', '|---|---|---|']
        for cid, cnt in sorted(exclusion_summary.items()):
            body.append(f'| {cid} | {criterion_text(protocol["criteria"].get(cid, ""))} | {cnt} |')
    # Pending review table for gated conclusions.
    pending_review = dedupe(pending_review)
    if pending_review:
        body += ['', '## 待复核', '', '| 项目 | 原因 |', '|---|---|']
        for entry in pending_review:
            body.append(f'| {entry.get("item", "")} | {entry.get("reason", "")} |')
    errors = dedupe(errors)
    warnings = dedupe(warnings)
    status = 'partial' if errors or warnings or pending_review else 'success'
    case_id = work.get('case_id') or protocol.get('case_id')
    result = {'case_id': case_id, 'status': status, 'title': work.get('title'), 'sections': accepted_sections,
              'gaps': accepted_gaps, 'quality_appraisal': quality_rows,
              'rejected': rejected, 'pending_review': pending_review,
              'screening': decisions, 'flow': flow,
              'evidence_matrix': matrix, 'sources': snapshot['files'], 'uncertainty': warnings, 'errors': errors,
              'protocol': {'case_id': protocol.get('case_id'), 'version': protocol.get('version'),
                           'question': protocol.get('question'), 'criteria': protocol['criteria'],
                           'search': protocol.get('search') or protocol.get('search_strategy'),
                           'protocol_sha256': snapshot['protocol_sha256']},
              'protocol_sha256': snapshot['protocol_sha256'],
              'deliverables': ['review.md', 'evidence-matrix.json', 'flow.json', 'validation.json'],
              'change_log': ['Screened each supplied record, checked source-bound evidence, rendered authored synthesis',
                             '1.2.1: quote-check-statement gates, frozen material typing, pending exclusion/study counts',
                             '1.2.2: direction review, antonym and quote/statement negation backstops']}
    (a.out / 'review.md').write_text('\n'.join(body) + '\n', encoding='utf-8')
    if getattr(a, 'case', None):
        case, case_enc = load_json(a.case, 'case description')
        if not isinstance(case, dict):
            raise ValueError('case description must be a JSON object')
        case_id_case = case.get('case_id') or case.get('caseId') or case.get('id')
        if case_id_case and protocol.get('case_id') and case_id_case != protocol['case_id']:
            warnings.append({'case_id_mismatch': {'case': case_id_case, 'protocol': protocol['case_id']}})
        info = apply_contract(result, case, a.out)
        if info is not None:
            result['contract_fields'] = {'source': a.case.name, 'encoding': case_enc,
                                         'filled_aliases': info['filled'], 'unmapped': info['unmapped']}
            if info['unmapped']:
                warnings.append({'unmapped_contract_fields': info['unmapped']})
    result['status'] = 'partial' if errors or warnings or pending_review else 'success'
    save(a.out / 'result.json', result)
    save(a.out / 'validation.json', {'passed': not errors, 'errors': errors, 'warnings': warnings,
                                     'pending_review': pending_review})
    save(a.out / 'flow.json', flow)
    save(a.out / 'evidence-matrix.json', matrix)
    return {'status': result['status'], 'validation_passed': not errors, 'flow': flow, 'errors': errors,
            'pending_review_count': len(pending_review),
            'unmapped_contract_fields': (result.get('contract_fields') or {}).get('unmapped', [])}


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='mode', required=True)
    p = sub.add_parser('prepare')
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--protocol', type=Path, required=True)
    p.add_argument('--records', type=Path)
    p = sub.add_parser('assemble')
    p.add_argument('--sources', type=Path, required=True)
    p.add_argument('--work', type=Path, required=True)
    p.add_argument('--systematic', action='store_true')
    p.add_argument('--support-check', action='store_true',
                   help='gate substantive claims / quality judgements / exclusion reasons on explicit support blocks')
    p.add_argument('--case', type=Path, help='optional /input/case.json: complete every output_contract field')
    for p in sub.choices.values():
        p.add_argument('--out', type=Path, required=True)
    a = parser.parse_args()
    if a.mode == 'prepare' and (a.out.resolve() == a.input.resolve() or a.input.resolve() in a.out.resolve().parents):
        print(json.dumps({'status': 'failed', 'error': 'work output must be outside source input'}, ensure_ascii=False))
        return 1
    if a.mode == 'assemble':
        try:
            raw, _ = load_json(a.sources, 'frozen sources manifest')
            roots = [Path(raw['input_root']).resolve()] if raw.get('input_root') else [
                Path(f['path']).resolve().parent for f in raw.get('files', [])]
            if any(a.out.resolve() == root or root in a.out.resolve().parents for root in roots):
                print(json.dumps({'status': 'failed', 'error': 'assembly output must be outside original source tree'}, ensure_ascii=False))
                return 1
        except ValueError as exc:
            print(json.dumps({'status': 'failed', 'error': str(exc)}, ensure_ascii=False))
            return 1
        except Exception:
            pass
    a.out.mkdir(parents=True, exist_ok=True)
    if a.mode == 'assemble':
        save(a.out / 'result.json', {'status': 'partial', 'uncertainty': ['assembling current source-bound synthesis']})
        save(a.out / 'validation.json', {'passed': False, 'errors': ['assembly in progress']})
        (a.out / 'review.md').write_text('# 本轮综述处理中\n')
    try:
        r = prepare(a) if a.mode == 'prepare' else assemble(a)
    except Exception as exc:
        r = {'status': 'failed', 'error': f'{type(exc).__name__}: {exc}'}
        if a.mode == 'assemble':
            save(a.out / 'result.json', r)
            save(a.out / 'validation.json', {'passed': False, 'errors': [r['error']]})
            (a.out / 'review.md').write_text('# 本轮综述失败\n\n' + r['error'])
        else:
            save(a.out / 'sources.json', {'input_root': str(a.input.resolve()), 'protocol': {},
                                          'files': [], 'paragraphs': [], 'records': [], 'failures': [r['error']]})
    print(json.dumps(r, ensure_ascii=False))
    return 0 if r.get('status') != 'failed' else 1


if __name__ == '__main__':
    sys.exit(main())
