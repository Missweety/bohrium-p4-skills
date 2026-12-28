from pathlib import Path
import csv,tempfile,subprocess,os,sys
r=Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);out=d/'out';ref=d/'refs.csv';hits=d/'hits.csv'
 ref.write_text('ref_id,doi,title,year,authors\nR1,,Study title,2020,John Smith\nR2,10.1234/test,More results,2022,A B\n')
 hits.write_text('record_id,doi,title,year,authors\nX1,10.1234/a,Study title,2020,John Smith\nX2,10.1234/b,Study title,2020,John Smith\nX3,10.1234/test,More results,2022,A B\n')
 p=subprocess.run([sys.executable,r/'scripts/coverage_audit.py','--input',d,'--refs',ref,'--hits',hits,'--out',out],capture_output=True)
 rows=list(csv.DictReader((out/'coverage.csv').open(encoding='utf-8-sig')))
 a,b=rows
 checks=[a['status']=='uncertain' and not a['matched_record_ids'],all(k in a['match_reason'] for k in ['10.1234/a','10.1234/b','X1','X2']),b['status']=='hit' and b['matched_record_ids']=='X3']
 print(sum(checks),len(checks),checks);sys.exit(not all(checks))
