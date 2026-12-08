#!/usr/bin/env python3
"""Run the QCNN termbase from a local case or a writing25 case bundle."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = PACKAGE / 'outputs' if (PACKAGE / 'outputs/scripts/run_cases.py').is_file() else PACKAGE
sys.path.insert(0, str(ROOT / 'scripts'))
from run_cases import contains, run


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(directory, name, value):
    path = directory / name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return path


def rows(data, field):
    return data[field] if isinstance(data, dict) else data


def resolve(case_path, directory):
    if case_path:
        return [case_path]
    for root in (directory, Path('/app/input'), Path('/input'), Path('/app/environment')):
        if root:
            found = list(root.glob('cases/C*/input.json')) or list(root.glob('environment/cases/C*/input.json'))
            if found:
                return sorted(found)
            for name in ('input.json', 'case.json'):
                if (root / name).is_file():
                    return [root / name]
    return sorted((ROOT / 'cases').glob('C*/input.json'))


def evidence_candidates(topics, lexicon, sources, cards):
    languages = {row['id']:row['language'] for row in sources if row.get('state') == 'read'}
    for term in lexicon:
        if term['topic'] not in topics:
            continue
        matches, aliases = {}, {}
        for card in cards:
            lang = languages.get(card['source_id'])
            if lang not in {'zh', 'en'} or not card.get('locator'):
                continue
            if contains(term['term_' + lang], card['quote'], lang):
                matches.setdefault(lang, card['id'])
            for alias in term['aliases']:
                if alias in card['quote']:
                    aliases.setdefault(alias, card['id'])
        yield {
            **term, 'aliases': list(aliases), 'alias_evidence_ids': aliases,
            'evidence_ids': list(matches.values()),
            'concept_review': '申报领域词表的定义与范围作为判断依据。证据从本案可读摘录匹配，自动运行需结合原文复核概念边界。'
        }


def public_materials(value):
    sources, cards = [], []
    for source in rows(value, 'sources'):
        source_id = source.get('source_id', source.get('id'))
        sources.append({**source, 'id': source_id,
                        'state': source.get('access_state', source.get('state', 'missing'))})
        for excerpt in source.get('excerpts', []):
            quote = excerpt.get('quote', '')
            cards.append({**excerpt, 'id': f"{source_id}:{excerpt['excerpt_id']}",
                          'source_id': source_id, 'sha256': hashlib.sha256(quote.encode()).hexdigest()})
    return sources, cards


def run_case(case_path, output, proposal_path):
    incoming = load(case_path)
    case_id = incoming['case_id']
    if case_id not in {'C01', 'C02', 'C03'}:
        raise ValueError(f'unsupported case ID: {case_id}')
    fixture_path = ROOT / 'cases' / case_id / 'input.json'
    fixture = load(fixture_path)
    lexicon = load(ROOT / 'resources/domain-lexicon.json')
    output.mkdir(parents=True, exist_ok=True)
    material_log = {}
    contract_missing = False
    with TemporaryDirectory() as folder:
        directory = Path(folder)

        def read_role(role):
            path = incoming.get(role)
            if not path:
                return None
            ref = (case_path.parent / path).resolve()
            if not ref.is_file():
                material_log[role] = {'state': 'missing'}
                return None
            data = ref.read_bytes()
            material_log[role] = {'state':'read', 'sha256': hashlib.sha256(data).hexdigest()}
            return data.decode('utf-8')

        if 'source_index' not in incoming:
            case = incoming
            sources = load(case_path.parent / case['sources'])
            cards = load(case_path.parent / case['cards'])
            material_log['source_index'] = {'state':'case_materials'}
        else:
            for role in ('instructions', 'output_requirements'):
                contract_missing |= not bool(read_role(role))
            source_index = read_role('source_index')
            brief = read_role('brief')
            old = read_role('existing_library')
            requests = read_role('change_requests')
            read_role('evidence_file')
            domain = incoming.get('subfield') or incoming.get('domain', '')
            in_scope = any(name in domain.lower() for name in ('qcnn', '量子卷积', 'quantum convolution'))
            topics = [x['topic'] if isinstance(x, dict) else x
                      for x in json.loads(brief).get('concept_topics', [])] if brief else []
            if in_scope and not topics:
                topics = fixture['topics']
                material_log['topics'] = {'state':'frozen_qcnn_fallback'}
            case = {'case_id':case_id, 'mode':incoming['mode'], 'domain':domain, 'topics':topics,
                    'target':incoming['target_term_count']}
            if in_scope and not source_index:
                sources = load(ROOT / 'resources/sources.json')
                cards = load(ROOT / 'resources/cards.json')
                material_log['source_index'] = {'state':'frozen_qcnn_fallback'}
            else:
                sources, cards = public_materials(json.loads(source_index)) if source_index else ([], [])
            if in_scope:
                if old:
                    term_topics = {name: term['topic'] for term in lexicon
                                   for name in [term['term_zh'], *term['aliases']]}
                    case['old'] = []
                    for row in rows(json.loads(old), 'terms'):
                        zh = row.get('term_zh', row.get('zh', ''))
                        case['old'].append({
                            **row, 'term_zh':zh, 'term_en':row.get('term_en',row.get('en','')),
                            'topic':row.get('topic', term_topics.get(zh, zh))
                        })
                elif case['mode'] in {'audit','maintain'}:
                    case['old'] = fixture.get('old', [])
                    material_log['existing_library'] = {'state':'frozen_qcnn_fallback'}
                if requests:
                    parsed = rows(json.loads(requests), 'requests')
                    case['requests'] = [r for r in parsed if isinstance(r, dict) and 'id' in r
                                        and r.get('action') in {'check_access','dedup_sources','merge','clarify','add'}]
                    material_log['unprocessed_requests'] = [
                        r for r in parsed if r not in case['requests']]
                elif case['mode'] == 'maintain':
                    case['requests'] = fixture.get('requests', [])
                    material_log['change_requests'] = {'state':'frozen_qcnn_fallback'}
            else:
                lexicon = []
                material_log['domain'] = {'state':'outside_declared_scope', 'value':domain}

        case = {**case, 'sources':'sources.json', 'cards':'cards.json'}
        write(directory, 'sources.json', sources)
        write(directory, 'cards.json', cards)
        proposal = proposal_path or write(directory,'proposals.json',
                                           list(evidence_candidates(case['topics'],lexicon,sources,cards)))
        result = run(write(directory,'input.json',case), proposal, output)
        if contract_missing or material_log.get('unprocessed_requests'):
            result['status'] = 'partial'
            result['uncertainties'].append('missing_contract_or_unprocessed_requests')
        log = result['result']['run-log']
        log.update(status=result['status'], material_roles=material_log,
                   original_case_sha256=hashlib.sha256(case_path.read_bytes()).hexdigest(),
                   proposal_origin='provided' if proposal_path else 'local_lexicon_with_case_evidence')
        write(output, 'run-log.json', log)
        write(output, 'result.json', result)
        append_contract_outputs(output, result)
        return result


def append_contract_outputs(output, result):
    payload = result['result']
    source_rows = payload['sources']
    cards = {r['id']:r for r in payload['evidence']}
    published_terms, published_evidence = [], []
    for term in payload['terms']:
        ids = []
        alias_cards = term.get('alias_evidence_ids', {})
        for card_id in dict.fromkeys([*term['evidence_ids'], *alias_cards.values()]):
            card = cards[card_id]
            eid = f"{term['term_id']}:{card_id}"
            published_evidence.append({**card, 'evidence_id':eid, 'term_id':term['term_id'],
                                      'excerpt_id':card.get('excerpt_id', card_id),
                                      'support_type':'term_usage', 'concept_note':term['concept_review']})
            ids.append(eid)
        published_terms.append({**term, 'zh':term['term_zh'], 'en':term['term_en'],
                                'status_reason':'bilingual_source_match', 'evidence_ids':ids,
                                'alias_evidence_ids':{alias:f"{term['term_id']}:{card}"
                                                      for alias,card in alias_cards.items()}})
    write(output,'terms.json',{'library_version':'2.1.0','terms':published_terms})
    write(output,'pending.json',{'terms':[{
        **r,'status':'pending','status_reason':r['reason'],
        'term_id':f"pending-{hashlib.sha256(r['topic'].encode()).hexdigest()[:10]}",
        'zh':r.get('topic',''),'en':'','subfield':'','definition':'','usage_boundary':'',
        'aliases':[],'evidence_ids':[]
    } for r in payload['pending']]})
    write(output,'sources.json',{'sources':[
        {**s,'source_id':s['id'],'reading_scope':s.get('reading_scope', s.get('read_scope','')),
         'excerpts':s.get('excerpts',[
             {**c,'excerpt_id':c['id']} for c in cards.values() if c['source_id']==s['id']])}
        for s in source_rows]})
    write(output,'evidence.json',{'evidence':published_evidence})
    write(output,'changes.json',{'changes':payload['changes']})
    with (output/'summary.md').open('a',encoding='utf-8') as report:
        report.write(f"\n状态：{result['status']}。\n")
        for role, detail in payload['run-log']['material_roles'].items():
            report.write(f"- {role}: {detail.get('state', 'pending') if isinstance(detail,dict) else 'pending'}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path)
    parser.add_argument('--input-root', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--proposals', type=Path)
    args = parser.parse_args()
    if args.proposals and not args.input:
        parser.error('--proposals requires a single --input')
    reports = {}
    output = args.out or (Path('/app/output') if Path('/app').is_dir() else Path.cwd()/'run-output')
    for path in resolve(args.input,args.input_root):
        case_id = load(path)['case_id']
        if case_id not in {'C01','C02','C03'} or case_id in reports:
            raise ValueError(f'invalid or repeated case ID: {case_id}')
        reports[case_id] = run_case(path,output/case_id,args.proposals)
    if not reports:
        raise RuntimeError('no case input found')
    write(output,'result.json',{'status':'success' if all(x['status']=='success' for x in reports.values()) else 'partial',
                              'cases':reports})


if __name__ == '__main__':
    main()
