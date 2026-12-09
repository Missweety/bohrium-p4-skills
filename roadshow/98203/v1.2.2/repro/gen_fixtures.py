#!/usr/bin/env python3
"""Generate synthetic regression fixtures for systematic-review-evidence v1.2.2.

All material is synthetic and carries no real clinical claim. The generator runs
prepare once, then writes authored synthesis variants with exact source hashes and
locators from the frozen manifest. It is safe to rerun inside an extracted ZIP.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    package_root = Path(__file__).resolve().parents[1]
    parser.add_argument('--out', type=Path, default=package_root / 'demo')
    parser.add_argument('--script', type=Path, default=package_root / 'submission' / 'scripts' / 'synthesis.py')
    args = parser.parse_args()
    fix = args.out.resolve()
    corpus = fix / 'corpus'
    corpus.mkdir(parents=True, exist_ok=True)

    corpus_files = {
        'A_main.md': '# 合成试验 A：成人随机对照\n\n成人患者中，药物 X 相对安慰剂使 30 天全因死亡率降低 30%。\n\n注册号 NCT0001；试验为随机、双盲、安慰剂对照。\n\n本报告未提供重复次数或不确定性区间。\n',
        'A_preprint.md': '# 合成试验 A：预印本（同一注册号）\n\n本预印本报告注册号 NCT0001 的成人队列：药物 X 相对安慰剂使 30 天全因死亡率降低 30%。\n\n本预印本未提供重复次数或不确定性区间。\n',
        'B_children.md': '# 合成试验 B：儿童人群\n\n儿童患者中，药物 X 相对安慰剂未观察到全因死亡率下降。\n',
        'C_abstract.md': '# 合成摘要 C：仅摘要\n\n摘要声称药物 X 使死亡率降低 40%，全文未取得。\n',
        'D_obs.md': '# 合成观察研究 D：无对照\n\n本研究仅描述药物 X 的处方趋势，没有安慰剂对照，也未报告死亡率结局。\n',
        'E_negated.md': '# 合成试验 E：否定结果\n\n成人患者中，药物 X 相对安慰剂使 30 天全因死亡率未降低 30%。\n\n本报告未提供重复次数或不确定性区间。\n',
    }
    for name, text in corpus_files.items():
        (corpus / name).write_text(text, encoding='utf-8')

    protocol = {
        'case_id': 'supportcheck-synthetic',
        'version': '1.1',
        'question': '在成人患者中，药物 X 相对安慰剂对全因死亡率的影响如何？',
        'criteria': {
            'I1': '纳入报告需比较药物 X 与安慰剂，并报告全因死亡率结局。',
            'E1': '未报告死亡率结局或无安慰剂对照的研究排除。',
            'E2': '研究对象非成人的报告排除。',
        },
        'search': {'status': 'not_run', 'scope': '随包合成资料'},
    }
    records = [
        {'id': 'R1', 'source_id': 'A_main.md', 'material_type': 'fulltext',
         'study_id': 'S1', 'study_basis': '同一注册号 NCT0001'},
        {'id': 'R2', 'source_id': 'A_preprint.md', 'material_type': 'fulltext',
         'study_id': 'S1', 'study_basis': '同一注册号 NCT0001'},
        {'id': 'R3', 'source_id': 'B_children.md', 'material_type': 'fulltext', 'study_id': 'S2'},
        {'id': 'R4', 'source_id': 'C_abstract.md', 'material_type': 'abstract'},
        {'id': 'R5', 'source_id': 'D_obs.md', 'material_type': 'abstract', 'study_id': 'S4'},
    ]
    records_round_fulltext = [dict(r) for r in records]
    records_round_fulltext[4]['material_type'] = 'fulltext'
    records_unknown = [dict(r) for r in records]
    records_unknown[1].pop('study_id')
    records_unknown[1].pop('study_basis')
    records_missing_basis = [dict(r) for r in records]
    records_missing_basis[1].pop('study_basis')
    records_quote_negation = records + [
        {'id': 'R6', 'source_id': 'E_negated.md', 'material_type': 'fulltext', 'study_id': 'S3'}]
    write_json(fix / 'protocol.json', protocol)
    write_json(fix / 'records.json', records)
    write_json(fix / 'records-round-fulltext.json', records_round_fulltext)
    write_json(fix / 'records-unknown.json', records_unknown)
    write_json(fix / 'records-missing-basis.json', records_missing_basis)
    write_json(fix / 'records-quote-negation.json', records_quote_negation)

    prepared = fix / '.prepared'
    subprocess.run([sys.executable, str(args.script.resolve()), 'prepare', '--input', str(corpus),
                    '--protocol', str(fix / 'protocol.json'), '--records', str(fix / 'records.json'),
                    '--out', str(prepared)], check=True)
    sources = json.loads((prepared / 'sources.json').read_text(encoding='utf-8'))
    by_src = {}
    for paragraph in sources['paragraphs']:
        by_src.setdefault(paragraph['source_id'], {})[paragraph['locator']] = paragraph

    def ev(src, loc):
        p = by_src[src][loc]
        return {'source_id': src, 'sha256': p['sha256'], 'locator': loc, 'quote': p['quote']}

    def support(judgment, rationale, check, check_evidence):
        return {'judgment': judgment, 'rationale': rationale, 'check': check,
                'check_evidence': check_evidence}

    def direction(quote, statement, quote_qualifier='none', statement_qualifier='none', rationale=None):
        return {'quote_direction': quote, 'statement_direction': statement,
                'quote_qualifier': quote_qualifier, 'statement_qualifier': statement_qualifier,
                'reviewer': 'agent-independent-reading',
                'rationale': rationale or '独立阅读完整引句与正文后记录方向；未仅依赖单个关键词。'}

    decrease_review = direction('decrease', 'decrease')
    no_effect_review = direction('not_applicable', 'not_applicable', 'not_applicable', 'not_applicable',
                                 '该条为研究空白，不作效应方向声明。')

    q_main = ev('A_main.md', 'text/para.2')
    q_preprint = ev('A_preprint.md', 'text/para.2')
    q_children = ev('B_children.md', 'text/para.2')
    q_abstract = ev('C_abstract.md', 'text/para.2')
    q_obs = ev('D_obs.md', 'text/para.2')
    q_negated = ev('E_negated.md', 'text/para.2')
    adult_check = {'population': '成人患者', 'intervention': '药物 X',
                   'comparator': '安慰剂', 'outcome': '30 天全因死亡率'}
    preprint_check = {'population': '成人队列', 'intervention': '药物 X',
                      'comparator': '安慰剂', 'outcome': '30 天全因死亡率'}
    adult_support = support('supports', '引句与正文在人群、干预、对照和结局上逐项一致。',
                            adult_check, [dict(q_main)])
    preprint_support = support('supports', '预印本引句与正文在人群、干预、对照和结局上逐项一致。',
                               preprint_check, [dict(q_preprint)])

    def base_decisions():
        return [
            {'record_id': 'R1', 'title_abstract': 'include', 'fulltext': 'include', 'criterion': 'I1',
             'reason': '成人随机对照研究报告了药物 X 与安慰剂的全因死亡率比较。', 'evidence': [dict(q_main)],
             'quality': [{'domain': '结果报告完整性', 'judgment': '信息不足', 'basis': '缺少重复次数和不确定性区间。',
                          'evidence': [ev('A_main.md', 'text/para.4')],
                          'support': support('supports', '原文明示未提供重复次数和不确定性区间。',
                                             {'condition': '未提供重复次数或不确定性区间'},
                                             [ev('A_main.md', 'text/para.4')])}]},
            {'record_id': 'R2', 'title_abstract': 'include', 'fulltext': 'include', 'criterion': 'I1',
             'reason': '同一注册号的预印本报告了成人队列的死亡率结局。', 'evidence': [dict(q_preprint)],
             'quality': [{'domain': '结果报告完整性', 'judgment': '信息不足', 'basis': '缺少重复次数和不确定性区间。',
                          'evidence': [ev('A_preprint.md', 'text/para.3')],
                          'support': support('supports', '原文明示未提供重复次数和不确定性区间。',
                                             {'condition': '未提供重复次数或不确定性区间'},
                                             [ev('A_preprint.md', 'text/para.3')])}]},
            {'record_id': 'R3', 'title_abstract': 'include', 'fulltext': 'exclude', 'criterion': 'E2',
             'reason': '研究对象为儿童，非成人，按 E2 排除。', 'evidence': [dict(q_children)],
             'support': support('supports', '引句明确说明研究对象为儿童，符合 E2。',
                                {'population': '儿童患者', 'outcome': '全因死亡率'}, [dict(q_children)])},
            {'record_id': 'R4', 'title_abstract': 'include', 'fulltext': 'unretrieved',
             'reason': '题录保留待核，全文未取得。', 'evidence': []},
            {'record_id': 'R5', 'title_abstract': 'exclude', 'fulltext': 'not_applicable', 'criterion': 'E1',
             'reason': '无安慰剂对照、未报告死亡率结局，按 E1 排除。', 'evidence': [dict(q_obs)],
             'support': support('supports', '引句说明无对照且未报告死亡率结局，符合 E1。',
                                {'comparator': '安慰剂', 'outcome': '死亡率'}, [dict(q_obs)])},
        ]

    def finding(text, supp, quote=None):
        reviewed_support = dict(supp)
        reviewed_support.setdefault('direction_review', dict(decrease_review))
        return {'kind': 'finding', 'text': text,
                'evidence': [dict(quote or q_main)], 'support': reviewed_support}

    def normal_claims():
        return [
            finding('成人患者中，药物 X 相对安慰剂使 30 天全因死亡率降低 30%。', adult_support),
            finding('预印本报告同一注册号 NCT0001 的成人队列中，药物 X 相对安慰剂使 30 天全因死亡率降低 30%。',
                    preprint_support, quote=q_preprint),
        ]

    def synth(decisions, claims, gaps=None):
        return {'case_id': protocol['case_id'], 'protocol_sha256': sources['protocol_sha256'],
                'title': '药物 X 对全因死亡率影响的合成综述（合成演示）',
                'decisions': decisions,
                'sections': [{'heading': '成人患者中的死亡率结果', 'claims': claims}],
                'gaps': gaps or [],
                'limitations': ['全部输入为合成资料，不代表任何真实临床结论。',
                                '仅基于随包材料，未执行数据库检索。']}

    write_json(fix / 'synthesis-normal.json', synth(base_decisions(), normal_claims()))

    wrong_claims = [
        finding('儿童患者中，药物 X 相对安慰剂使 30 天全因死亡率降低 30%。',
                support('contradicts', '引句为成人患者，正文误写为儿童患者。', adult_check, [dict(q_main)])),
        finding('儿童患者中，药物 X 相对安慰剂使 30 天全因死亡率降低 30%。',
                support('supports', '声明的人群与引句不符。',
                        {**adult_check, 'population': '儿童患者'}, [dict(q_main)])),
    ]
    write_json(fix / 'synthesis-wrong-conclusion.json', synth(base_decisions(), wrong_claims))

    # New adversarial case: quote and check agree on adults, but the text says children.
    write_json(fix / 'synthesis-support-text-mismatch.json', synth(
        base_decisions(),
        [finding('儿童患者中，药物 X 相对安慰剂使 30 天全因死亡率降低 30%。',
                 support('supports', 'check 与引句一致，但正文与 check 不一致。', adult_check, [dict(q_main)]))],
    ))

    # New adversarial case: omitting check must not bypass the claim/text gate.
    write_json(fix / 'synthesis-missing-check.json', synth(
        base_decisions(),
        [finding('儿童患者中，药物 X 相对安慰剂使 30 天全因死亡率降低 30%。',
                 support('supports', '缺少结构化 check。', {}, [dict(q_main)]))],
    ))

    # The support check uses the outcome paragraph, but the displayed/matrix evidence is unrelated.
    write_json(fix / 'synthesis-unbound-claim-evidence.json', synth(
        base_decisions(),
        [finding('成人患者中，药物 X 相对安慰剂使 30 天全因死亡率降低 30%。',
                 adult_support, quote=ev('A_main.md', 'text/para.4'))],
    ))

    # PICO fields match, but the statement changes the quoted effect from 30% to 90%.
    write_json(fix / 'synthesis-numeric-statement-mismatch.json', synth(
        base_decisions(),
        [finding('成人患者中，药物 X 相对安慰剂使 30 天全因死亡率降低 90%。', adult_support)],
    ))

    # Direction review catches an independently recorded decrease -> increase mismatch.
    reversed_claim = finding('成人患者中，药物 X 相对安慰剂使 30 天全因死亡率升高 30%。', adult_support)
    reversed_claim['support']['direction_review'] = direction('decrease', 'increase')
    write_json(fix / 'synthesis-direction-mismatch.json', synth(base_decisions(), [reversed_claim]))

    # Even a falsely concordant reviewer record cannot hide the direct antonym pair.
    write_json(fix / 'synthesis-direction-reviewer-mislabeled.json', synth(
        base_decisions(),
        [finding('成人患者中，药物 X 相对安慰剂使 30 天全因死亡率升高 30%。', adult_support)],
    ))

    # Qualified/negated effects remain pending even when the reviewer tries to classify them.
    qualified_claim = finding('成人患者中，药物 X 相对安慰剂使 30 天全因死亡率未显著降低 30%。', adult_support)
    qualified_claim['support']['direction_review'] = direction(
        'decrease', 'unclear', statement_qualifier='statistical_insignificance')
    write_json(fix / 'synthesis-negated-qualified.json', synth(base_decisions(), [qualified_claim]))
    write_json(fix / 'synthesis-negation-reviewer-mislabeled.json', synth(
        base_decisions(),
        [finding('成人患者中，药物 X 相对安慰剂使 30 天全因死亡率未降低 30%。', adult_support)],
    ))

    # Quote-side negation must also be checked when the reviewer record is falsely concordant.
    quote_negation_decisions = base_decisions() + [
        {'record_id': 'R6', 'title_abstract': 'include', 'fulltext': 'include', 'criterion': 'I1',
         'reason': '成人对照研究报告了全因死亡率结局。', 'evidence': [dict(q_negated)],
         'quality': [{'domain': '结果报告完整性', 'judgment': '信息不足', 'basis': '缺少重复次数和不确定性区间。',
                      'evidence': [ev('E_negated.md', 'text/para.3')],
                      'support': support('supports', '原文明示未提供重复次数和不确定性区间。',
                                         {'condition': '未提供重复次数或不确定性区间'},
                                         [ev('E_negated.md', 'text/para.3')])}]},
    ]
    quote_negation_support = support('supports', '复核字段被误填为与原句一致。', adult_check, [dict(q_negated)])
    quote_negation_claim = finding('成人患者中，药物 X 相对安慰剂使 30 天全因死亡率降低 30%。',
                                   quote_negation_support, quote=q_negated)
    write_json(fix / 'synthesis-quote-negation-reviewer-mislabeled.json',
               synth(quote_negation_decisions, [quote_negation_claim]))

    valid_gap = {
        'text': '成人患者中，药物 X 相对安慰剂对 30 天全因死亡率的长期随访证据不足。',
        'basis_type': 'corpus_bounded_inference', 'evidence': [dict(q_main)],
        'support': {**support('supports', '原文仅报告 30 天结局；长期随访不足是当前材料范围内的限定推断。',
                              adult_check, [dict(q_main)]), 'direction_review': dict(no_effect_review)},
    }
    write_json(fix / 'synthesis-gap-valid.json', synth(base_decisions(), normal_claims(), [valid_gap]))
    wrong_gap = dict(valid_gap)
    wrong_gap['text'] = '儿童患者中，药物 X 相对安慰剂对 30 天全因死亡率的长期随访证据不足。'
    write_json(fix / 'synthesis-gap-wrong.json', synth(base_decisions(), normal_claims(), [wrong_gap]))

    wrong_round = base_decisions()
    wrong_round[4]['evidence'] = [dict(q_obs, basis='fulltext')]
    write_json(fix / 'synthesis-wrong-round.json', synth(wrong_round, normal_claims()))
    mislabeled_round = base_decisions()
    mislabeled_round[4]['evidence'] = [dict(q_obs, basis='abstract')]
    write_json(fix / 'synthesis-wrong-round-mislabeled.json', synth(mislabeled_round, normal_claims()))

    exclusion_unclear = base_decisions()
    exclusion_unclear[4]['support'] = support(
        'unclear', '是否满足 E1 仍需人工复核。', {'comparator': '安慰剂', 'outcome': '死亡率'}, [dict(q_obs)])
    write_json(fix / 'synthesis-exclusion-unclear.json', synth(exclusion_unclear, normal_claims()))

    write_json(fix / 'synthesis-missing-fulltext.json', synth(
        base_decisions(),
        [{'kind': 'finding', 'text': '摘要声称药物 X 使死亡率降低 40%。',
          'evidence': [dict(q_abstract)],
          'support': support('supports', '摘要数字直接支持结论。', {'outcome': '死亡率'}, [dict(q_abstract)])}],
    ))
    write_json(fix / 'synthesis-fabricated.json', synth(
        base_decisions(),
        [finding('药物 X 使死亡率降低 90%。',
                 support('supports', '引用成立。', adult_check, [dict(q_main)]),
                 quote=dict(q_main, quote='这句话没有出现在任何材料中。'))],
    ))
    write_json(fix / 'synthesis-normal-unknown.json', synth(base_decisions(), normal_claims()))

    print(json.dumps({'fixtures': sorted(p.name for p in fix.glob('synthesis-*.json')),
                      'protocol_sha256': sources['protocol_sha256']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
