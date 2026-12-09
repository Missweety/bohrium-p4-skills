#!/usr/bin/env python3
"""Independently rerun the v1.2.2 synthetic regression suite and assert outcomes.

Usage from an extracted ZIP:
  python3 repro/gen_fixtures.py
  python3 repro/run_suite.py

Optional --baseline /path/to/v1.0.0/scripts/synthesis.py records a no-support-check
baseline on the same inputs. Baseline observations are reported, not asserted against
v1.2.2 expectations. All inputs are synthetic.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

CASES = [
    ('normal', 'records.json', 'synthesis-normal.json'),
    ('missing_fulltext', 'records.json', 'synthesis-missing-fulltext.json'),
    ('study_unknown', 'records-unknown.json', 'synthesis-normal-unknown.json'),
    ('multi_report', 'records.json', 'synthesis-normal.json'),
    ('wrong_round', 'records-round-fulltext.json', 'synthesis-wrong-round.json'),
    ('wrong_round_mislabeled', 'records-round-fulltext.json', 'synthesis-wrong-round-mislabeled.json'),
    ('fabricated', 'records.json', 'synthesis-fabricated.json'),
    ('wrong_conclusion', 'records.json', 'synthesis-wrong-conclusion.json'),
    ('support_text_mismatch', 'records.json', 'synthesis-support-text-mismatch.json'),
    ('missing_check', 'records.json', 'synthesis-missing-check.json'),
    ('unbound_claim_evidence', 'records.json', 'synthesis-unbound-claim-evidence.json'),
    ('numeric_statement_mismatch', 'records.json', 'synthesis-numeric-statement-mismatch.json'),
    ('direction_mismatch', 'records.json', 'synthesis-direction-mismatch.json'),
    ('direction_reviewer_mislabeled', 'records.json', 'synthesis-direction-reviewer-mislabeled.json'),
    ('negated_qualified', 'records.json', 'synthesis-negated-qualified.json'),
    ('negation_reviewer_mislabeled', 'records.json', 'synthesis-negation-reviewer-mislabeled.json'),
    ('quote_negation_reviewer_mislabeled', 'records-quote-negation.json', 'synthesis-quote-negation-reviewer-mislabeled.json'),
    ('gap_valid', 'records.json', 'synthesis-gap-valid.json'),
    ('gap_wrong', 'records.json', 'synthesis-gap-wrong.json'),
    ('study_basis_missing', 'records-missing-basis.json', 'synthesis-normal.json'),
    ('exclusion_unclear', 'records.json', 'synthesis-exclusion-unclear.json'),
]
PREPARES = [('normal', 'records.json'), ('unknown', 'records-unknown.json'),
            ('missing_basis', 'records-missing-basis.json'), ('round', 'records-round-fulltext.json'),
            ('quote_negation', 'records-quote-negation.json')]


def run(script, args):
    proc = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True)
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def summarize(out_dir, rc, stdout, stderr):
    result = read_json(out_dir / 'result.json')
    validation = read_json(out_dir / 'validation.json')
    flow = read_json(out_dir / 'flow.json') if (out_dir / 'flow.json').exists() else {}
    return {
        'rc': rc, 'stdout': stdout, 'stderr': stderr,
        'status': result.get('status'), 'validation_passed': validation.get('passed'),
        'errors': validation.get('errors') or [], 'warnings': validation.get('warnings') or [],
        'pending_review': validation.get('pending_review') or [], 'flow': flow,
        'accepted_sections': len(result.get('sections') or []),
        'accepted_gaps': len(result.get('gaps') or []),
        'accepted_claims_json': json.dumps(result.get('sections') or [], ensure_ascii=False),
        'review_text': (out_dir / 'review.md').read_text(encoding='utf-8') if (out_dir / 'review.md').exists() else '',
        'evidence_matrix': read_json(out_dir / 'evidence-matrix.json') if (out_dir / 'evidence-matrix.json').exists() else [],
    }


def assert_case(case, row):
    failures = []

    def expect(condition, message):
        if not condition:
            failures.append(message)

    flow = row['flow']
    pending = row['pending_review']
    errors = row['errors']
    expect(row['rc'] == 0, f'assemble exit code {row["rc"]}, expected 0')
    if case in {'normal', 'multi_report'}:
        expect(row['validation_passed'] is True, 'normal case should pass')
        expect(not pending, 'normal case should have no support-gated pending item')
        expect(flow.get('included_studies') == 1, 'two reports of S1 should yield one study')
        expect(flow.get('included_reports') == 2, 'two distinct reports should remain two reports')
        expect('## 纳入证据与质量' in row['review_text'], 'quality appraisal section missing from review')
        expect('结果报告完整性' in row['review_text'], 'quality appraisal content missing from review')
    elif case == 'missing_fulltext':
        expect(row['validation_passed'] is False, 'abstract-only conclusion must fail')
        expect(any('excluded/unretrieved source' in e for e in errors), 'missing-fulltext error not found')
    elif case == 'study_unknown':
        expect(row['validation_passed'] is True, 'unknown-study case should not be a hard failure')
        expect(flow.get('study_mapping') == 'incomplete', 'unknown study identity must be incomplete')
        expect('included_studies' not in flow, 'unknown study identity must not produce a study count')
    elif case in {'wrong_round', 'wrong_round_mislabeled'}:
        expect(row['validation_passed'] is False, 'round violation must fail even when basis is mislabeled')
        expect(any('first-round decision cites full-text' in e for e in errors), 'full-text round error not found')
    elif case == 'fabricated':
        expect(row['validation_passed'] is False, 'fabricated quote must fail')
        expect(any('exact quote/locator mismatch' in e for e in errors), 'fabricated-quote error not found')
    elif case == 'wrong_conclusion':
        expect(row['validation_passed'] is True, 'contradictory claims should be gated, not hard errors')
        expect(len(pending) == 2, 'both original wrong-conclusion mechanisms should be pending')
        expect('儿童患者中' not in row['accepted_claims_json'], 'wrong population entered accepted claims')
    elif case == 'support_text_mismatch':
        expect(row['validation_passed'] is True, 'statement/check mismatch should be pending, not hard failure')
        expect(len(pending) == 1, 'supports + matching quote/check + wrong text must be pending')
        expect('儿童患者中' not in row['accepted_claims_json'], 'statement/check mismatch entered accepted claims')
        expect(any('正文声明' in p.get('reason', '') for p in pending), 'statement/check mismatch reason missing')
    elif case == 'missing_check':
        expect(row['validation_passed'] is True, 'missing check should be pending, not hard failure')
        expect(len(pending) == 1, 'missing check must be pending')
        expect('儿童患者中' not in row['accepted_claims_json'], 'missing-check claim entered accepted claims')
        expect(any('核对' in p.get('reason', '') for p in pending), 'missing-check reason missing')
    elif case == 'unbound_claim_evidence':
        expect(row['validation_passed'] is True, 'unbound display evidence should be pending, not hard failure')
        expect(len(pending) == 1, 'display evidence and check evidence must be bound')
        expect(row['accepted_sections'] == 0, 'unbound claim entered accepted claims')
        expect(any('一一绑定' in p.get('reason', '') for p in pending), 'evidence-binding reason missing')
    elif case == 'numeric_statement_mismatch':
        expect(row['validation_passed'] is True, 'numeric mismatch should be pending, not hard failure')
        expect(len(pending) == 1, '90% statement versus 30% quote must be pending')
        expect(row['accepted_sections'] == 0, 'numeric-mismatched claim entered accepted claims')
        expect(any('正文数值' in p.get('reason', '') for p in pending), 'numeric-mismatch reason missing')
    elif case in {'direction_mismatch', 'direction_reviewer_mislabeled',
                  'negated_qualified', 'negation_reviewer_mislabeled'}:
        expect(row['validation_passed'] is True, 'direction/negation mismatch should be pending, not hard failure')
        expect(len(pending) == 1, 'direction/negation mismatch must produce one pending item')
        expect(row['accepted_sections'] == 0, 'direction/negation mismatch entered accepted claims')
        if case == 'direction_mismatch':
            expect(any('方向不一致' in p.get('reason', '') for p in pending), 'independent direction mismatch not reported')
        elif case == 'direction_reviewer_mislabeled':
            expect(any('反向表述' in p.get('reason', '') for p in pending), 'antonym backstop not reported')
        elif case == 'negation_reviewer_mislabeled':
            expect(any('否定' in p.get('reason', '') for p in pending), 'negation backstop not reported')
    elif case == 'quote_negation_reviewer_mislabeled':
        expect(row['validation_passed'] is True, 'quote-side negation should be pending, not hard failure')
        expect(len(pending) == 1, 'quote-side negation must produce one pending item')
        expect(row['accepted_sections'] == 0, 'quote-side negation entered accepted claims')
        expect(any('引句' in p.get('reason', '') and '否定' in p.get('reason', '') for p in pending),
               'quote-side negation reason missing')
    elif case == 'gap_valid':
        expect(row['validation_passed'] is True, 'valid research gap must not crash or fail')
        expect(row['accepted_gaps'] == 1, 'valid research gap should be accepted')
        expect(not pending, 'valid research gap should not be pending')
        expect('长期随访证据不足' in row['review_text'], 'valid research gap missing from review')
        expect(any(item.get('kind') == 'research_gap' for item in row['evidence_matrix']),
               'valid research gap missing from evidence matrix')
    elif case == 'gap_wrong':
        expect(row['validation_passed'] is True, 'wrong research gap should be pending, not hard failure')
        expect(row['accepted_gaps'] == 0, 'wrong research gap must not be accepted')
        expect(len(pending) == 1, 'wrong research gap should be pending')
    elif case == 'study_basis_missing':
        expect(row['validation_passed'] is True, 'missing merge basis should be pending, not hard failure')
        expect(flow.get('study_mapping') == 'basis_incomplete', 'missing merge basis must mark basis_incomplete')
        expect('included_studies' not in flow, 'missing merge basis must not produce a study count')
        expect(flow.get('included_reports') == 2, 'confirmed included reports must remain countable')
        expect(any('研究归并' in p.get('item', '') for p in pending), 'study merge should appear in pending review')
    elif case == 'exclusion_unclear':
        expect(row['validation_passed'] is True, 'unclear exclusion should be pending, not hard failure')
        expect(flow.get('title_excluded') == 0, 'unclear exclusion must not count as confirmed')
        expect(flow.get('title_exclusion_pending') == 1, 'unclear exclusion must count as pending')
        expect(flow.get('closed') is True, 'pending exclusion must remain in flow closure')
        expect(any(p.get('record_id') == 'R5' for p in pending), 'R5 should appear in pending review')
    return failures


def main():
    parser = argparse.ArgumentParser()
    package_root = Path(__file__).resolve().parents[1]
    parser.add_argument('--script', type=Path, default=package_root / 'submission' / 'scripts' / 'synthesis.py')
    parser.add_argument('--fixtures', type=Path, default=package_root / 'demo')
    parser.add_argument('--out', type=Path, default=package_root / 'repro-results')
    parser.add_argument('--baseline', type=Path, help='optional v1.0.0 synthesis.py for unasserted comparison')
    args = parser.parse_args()
    script = args.script.resolve()
    fixtures = args.fixtures.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    rows = []
    failures = []
    prepared = {}
    for key, records_file in PREPARES:
        dest = out / key / 'sources'
        rc, stdout, stderr = run(script, ['prepare', '--input', str(fixtures / 'corpus'),
                                          '--protocol', str(fixtures / 'protocol.json'),
                                          '--records', str(fixtures / records_file), '--out', str(dest)])
        if rc != 0:
            failures.append(f'prepare {key}: {stdout} {stderr}')
        prepared[key] = dest / 'sources.json'

    for case, records_file, synthesis_file in CASES:
        key = 'unknown' if records_file == 'records-unknown.json' else (
            'missing_basis' if records_file == 'records-missing-basis.json' else (
                'round' if records_file == 'records-round-fulltext.json' else (
                    'quote_negation' if records_file == 'records-quote-negation.json' else 'normal')))
        dest = out / case
        rc, stdout, stderr = run(script, ['assemble', '--sources', str(prepared[key]),
                                          '--work', str(fixtures / synthesis_file),
                                          '--systematic', '--support-check', '--out', str(dest)])
        try:
            row = summarize(dest, rc, stdout, stderr)
        except Exception as exc:
            failures.append(f'{case}: unreadable outputs: {exc}; {stdout}; {stderr}')
            continue
        row.update({'case': case, 'version': 'v1.2.2'})
        case_failures = assert_case(case, row)
        row['assertions'] = case_failures
        failures.extend(f'{case}: {message}' for message in case_failures)
        rows.append(row)

    # Legacy invocation remains available; support gates are opt-in.
    legacy_dest = out / 'legacy_normal'
    rc, stdout, stderr = run(script, ['assemble', '--sources', str(prepared['normal']),
                                      '--work', str(fixtures / 'synthesis-normal.json'),
                                      '--systematic', '--out', str(legacy_dest)])
    legacy = summarize(legacy_dest, rc, stdout, stderr)
    legacy.update({'case': 'legacy_normal', 'version': 'v1.2.2'})
    rows.append(legacy)
    if rc != 0 or legacy['validation_passed'] is not True:
        failures.append('legacy_normal: --systematic without --support-check no longer passes')

    baseline_rows = []
    if args.baseline:
        baseline = args.baseline.resolve()
        base_prepared = {}
        for key, records_file in PREPARES:
            dest = out / 'baseline' / key / 'sources'
            rc, stdout, stderr = run(baseline, ['prepare', '--input', str(fixtures / 'corpus'),
                                                '--protocol', str(fixtures / 'protocol.json'),
                                                '--records', str(fixtures / records_file), '--out', str(dest)])
            base_prepared[key] = dest / 'sources.json'
            if rc != 0:
                failures.append(f'baseline prepare {key}: {stdout} {stderr}')
        for case, records_file, synthesis_file in CASES:
            key = 'unknown' if records_file == 'records-unknown.json' else (
                'missing_basis' if records_file == 'records-missing-basis.json' else 'normal')
            dest = out / 'baseline' / case
            rc, stdout, stderr = run(baseline, ['assemble', '--sources', str(base_prepared[key]),
                                                '--work', str(fixtures / synthesis_file),
                                                '--systematic', '--out', str(dest)])
            try:
                row = summarize(dest, rc, stdout, stderr)
                row.update({'case': case, 'version': 'baseline'})
                baseline_rows.append(row)
            except Exception as exc:
                baseline_rows.append({'case': case, 'version': 'baseline', 'error': str(exc),
                                      'stdout': stdout, 'stderr': stderr})

    summary = {'candidate': rows, 'baseline': baseline_rows, 'failures': failures,
               'passed': not failures, 'synthetic_inputs': True}
    (out / 'suite-summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for row in rows:
        print(f"{row['case']:28} passed={str(row['validation_passed']):5} "
              f"pending={len(row['pending_review']):d} errors={len(row['errors']):d} "
              f"studies={row['flow'].get('included_studies', '—')}")
    print(json.dumps({'passed': not failures, 'failures': failures,
                      'summary': str(out / 'suite-summary.json')}, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


if __name__ == '__main__':
    sys.exit(main())
