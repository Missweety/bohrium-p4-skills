import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(os.getenv('SKILL_ROOT',Path(__file__).resolve().parents[1]))/'scripts'))
from check_revision import plan_turn,doc_index
docs=doc_index({'draft.txt':{'version':'1'}})
tests=[
 ('不要清稿，只翻译摘要','faithful_translate','section:摘要'),
 ('这轮别翻译，只清稿方法','clean_for_submission','section:方法'),
 ('只翻译第一句','faithful_translate','first_sentence'),
 ('仅翻译首句','faithful_translate','first_sentence'),
 ('不要清稿引言，只清稿结论','clean_for_submission','section:结论'),
 ('不用翻译首段，仅翻译结果','faithful_translate','section:结果'),
 ('请不要清稿，照录全文','quote_verbatim','full'),
 ('只改首句并清稿','clean_for_submission','first_sentence'),
 ('不要翻译成英文，只翻译成中文','faithful_translate','full'),
 ('Translate the text','faithful_translate','full'),
 ('翻译成英文并清稿','clarify','full'),
 ('请清稿全文','clean_for_submission','full'),
 ('先不要翻译，等我确认','clarify','full'),
 ('只翻译第一段','faithful_translate','first_paragraph')]
bad=[]
for i,(req,a,s) in enumerate(tests):
 r=plan_turn(dict(turn_id="1",request=req),docs,'draft.txt',[])["actions"][0]
 if (r["action"],r["scope"])!=(a,s):bad.append(i)
print(len(tests)-len(bad),len(tests),bad);sys.exit(bool(bad))
