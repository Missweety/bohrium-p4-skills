"""Exact decimal and unit matching for text and labelled table cells."""
from decimal import Decimal
import csv, io, re

units=r'kg|mg|[μµu]g|ng|g|mmol|mol|mL|[μµu]L|L|ms|min|s|h|nm|mm|cm|m|kPa|Pa|MHz|Hz|°C|℃|%|％|‰'
atom=r'(?:day|d|'+units+r')(?:\^[23]|[²³])?'
compound=atom+r'(?:[ \t]*/[ \t]*'+atom+r')*'
quantity=re.compile(r'(?<![A-Za-z0-9_.])([+−-]?[ \t]*(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?)(?:[ \t]*('+compound+r')(?![A-Za-z/]))?')
def canonical(unit):
    return re.sub(r'\s+','',unit).replace('µ','μ').replace('ug','μg').replace('uL','μL').replace('℃','°C').replace('％','%').replace('²','^2').replace('³','^3')

def scan(text,default=''):
    for m in quantity.finditer(text):
        n=re.sub(r'[\s,]','',m[1]).replace('−','-')
        yield m[0].strip(),(Decimal(n),canonical(m[2] or default))

def column_unit(h):
    if re.search(r'(?:^|[_ ])(?:pct|percent)$',h.strip(),re.I):
        return '%'
    m=re.search(r'(?:^|[_ (\[])('+compound+r')(?:\]|\))?$',h.strip())
    return m[1] if m else ''

def qualified_scan(text,default=""):
    marks={"≤":"<=","≥":">=","＜":"<","＞":">","≈":"~","约":"~","约为":"~","小于":"<","大于":">","不超过":"<=","至少":">=","=":""}
    marks.update({"不小于":">=","不大于":"<=","不低于":">=","不高于":"<=","至多":"<=","低于":"<","高于":">","≤":"<=","≧":">=","at least":">=","at most":"<=","less than":"<","more than":">","approximately":"~","about":"~"})
    for m,(token,key) in zip(quantity.finditer(text),scan(text,default)):
        prefix=text[max(0,m.start()-32):m.start()].rstrip().lower()
        hit=re.search(r"(<=|>=|[<>＜＞≤≥≈~=]|约为?|不?[大小]于|不?[高低]于|不超过|至少|至多|≧|at least|at most|less than|more than|approximately|about)$",prefix)
        raw=hit[0] if hit else ""
        yield raw+token,(key[0],key[1],marks.get(raw,raw))


def verify_numbers(draft,corpus):
    index={}
    parts=re.split(r'(?m)^===== FILE: (.+?) =====[ \t]*\r?\n',corpus)
    for path,text in zip(['']+parts[1::2],parts[::2]):
        def store(cell,line,unit=''):
            for token,key in qualified_scan(cell,unit):
                index.setdefault(key,dict(source=path,line=line,source_value=token,unit=key[1]))
        if path.lower().endswith(('.csv','.tsv')):
            reader=csv.reader(io.StringIO(text),delimiter=',' if path.lower().endswith('.csv') else '\t')
            headers=next(reader,[])
            defaults=list(map(column_unit,headers))
            rows=[headers] if any(re.fullmatch(r'[+−-]?\d+(?:\.\d+)?',x.strip()) for x in headers) else []
            for row in rows:
                for x in row:store(x,1)
            for row in reader:
                for j,x in enumerate(row):
                    store(x,reader.line_num,defaults[j] if j<len(defaults) else '')
        else:
            for line,body in enumerate(text.splitlines(),1):
                store(body,line)
    numbers=[]; missing={}; checks=[]
    for token,key in qualified_scan(draft):
        numbers.append(token)
        source=index.get(key)
        if not source:missing[token]=None
        checks.append(dict(value=token,match=source))
    return numbers,list(missing),checks
