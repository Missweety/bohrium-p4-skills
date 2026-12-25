from pathlib import Path
import sys,os
sys.path.insert(0,str(Path(os.environ.get('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from patent_normalize import classify_status
cases={'inactive':'inactive','invalid':'inactive','reactive':'unknown','unregistered':'unknown','unpublished':'unknown','possibly valid':'unknown','granted then expired':'unknown','有效/失效':'unknown','未确认有效':'unknown','active?':'unknown','pending':'pending','in force':'active','revoked':'inactive','lapsed':'expired','有效':'active','not yet granted':'unknown'}
bad=[s for s,v in cases.items() if classify_status(s)!=(v,v!='unknown')]
print(len(cases)-len(bad),'/',len(cases),bad)
sys.exit(bool(bad))
