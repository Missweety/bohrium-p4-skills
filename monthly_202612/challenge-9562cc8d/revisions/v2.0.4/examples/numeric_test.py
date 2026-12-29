import tempfile,json,subprocess,sys,csv
from pathlib import Path
root=Path(__file__).resolve().parents[1]
tests=[('12,34',None),('1,23,456',None),('1%2',None),('31%%',None),('1 2',None),('−2.5',-2.5),('15％',15),('1,234.5',1234.5),('2e-3',.002),('3.2%',3.2),('NaN',None),('Inf',None)]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp)
 with (d/'values.csv').open('w') as f:
    w=csv.writer(f);w.writerow(range(len(tests)));w.writerow([x for x,y in tests])
 subprocess.run([sys.executable,root/'scripts/data_profile.py','--input',d/'values.csv','--out',d],capture_output=True,check=True)
 data=json.loads((d/'profile.json').read_text())['columns']
 bad=[x for j,(x,y) in enumerate(tests) if data[str(j)].get('min')!=y]
 print(len(tests)-len(bad),'/ 12',bad)
 sys.path.insert(0,str(root/'scripts'))
 for script,fun in [('stat_report','num'),('chart_plan','to_num'),('make_figure','num'),('flag_outliers','num')]:
    if (root/'scripts'/(script+'.py')).exists():
        check=getattr(__import__(script),fun)
        errors=[x for x,y in tests if check(x)!=y]
        print(script,errors)
        bad+=errors
 sys.exit(int(bool(bad)))
