#!/usr/bin/env python3
"""Explicit-plan, source-bound data analysis with actual plots and reproducible model baseline."""
import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import os
import re
import tempfile
from pathlib import Path
import shutil
import sqlite3
import sys
import time
import traceback

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def safe(value):
    if isinstance(value,dict):return {str(k):safe(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [safe(v) for v in value]
    if hasattr(value,'tolist'):return safe(value.tolist())
    if hasattr(value,'item'):return safe(value.item())
    if isinstance(value,float) and not math.isfinite(value):return None
    return value

def text_save(path,text):
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,delete=False) as stream:
        stream.write(text);temporary=stream.name
    os.replace(temporary,path)

def save(path,value):
    text_save(path,json.dumps(safe(value),ensure_ascii=False,indent=2)+'\n')

def norm(name):
    return re.sub(r'[^a-z0-9]','',str(name).lower())

CONTRACT_ALIASES={'caseid':'case_id','id':'case_id','analysisgoal':'analysis_goal','goal':'analysis_goal',
                  'statistics':'statistics','metrics':'statistics','analysis':'statistics','results':'statistics',
                  'summary':'summary','sources':'sources','uncertainty':'uncertainty','limits':'uncertainty',
                  'changelog':'change_log','changes':'change_log','log':'change_log',
                  'artifacts':'artifacts','files':'artifacts','rows':'rows'}
CONTRACT_FILES={'report':'report.md','reportmd':'report.md','figure':'figure.png','figurepng':'figure.png',
                'plot':'figure.png','plotpng':'figure.png','cleaned':'cleaned.csv','cleanedtable':'cleaned.csv',
                'plotdata':'plot-data.csv','model':'model.json','snapshot':'snapshot.json',
                'environment':'environment.json','env':'environment.json','resultstable':'results-table.csv',
                'results':'results-table.csv'}

def contract_field_names(contract):
    if isinstance(contract,list):return [str(x) for x in contract]
    if isinstance(contract,dict):
        if isinstance(contract.get('fields'),list):return [str(x) for x in contract['fields']]
        if contract and 'fields' not in contract:return [str(x) for x in contract]
    return []

def write_results_table(out,mode,metrics,summaries):
    rows=[]
    if mode in {'compare','correlation','regression','classification'} and metrics:
        for key,value in metrics.items():
            if key=='ci95' and isinstance(value,list) and len(value)==2:
                rows.extend([('ci95_low',value[0]),('ci95_high',value[1])])
            elif isinstance(value,(list,dict)):
                rows.append((key,json.dumps(safe(value),ensure_ascii=False)))
            else:rows.append((key,value))
    else:
        for column,summary in summaries.items():
            for key,value in summary.items():rows.append((column+'.'+key,value))
    with (out/'results-table.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.writer(stream);writer.writerow(['metric','value']);writer.writerows(rows)
    return 'results-table.csv'

def apply_contract(case,result,out):
    """Satisfy the field names/artifact names declared by the case output_contract.

    Values are aliases of real computed results (never fabricated); a field that has no
    producer is reported as null and downgrades the status instead of faking success.
    """
    names=contract_field_names(case.get('output_contract'))
    if not names:return result
    gaps=[]
    for name in names:
        key=norm(name)
        if key in result and result[key] is not None:continue
        target=CONTRACT_ALIASES.get(key)
        if target and result.get(target) is not None:
            result[name]=result[target];continue
        if key in CONTRACT_FILES:
            filename=CONTRACT_FILES[key]
            if (out/filename).is_file():
                result[name]=filename;continue
            gaps.append(name);result[name]=None;continue
        gaps.append(name);result[name]=None
    if gaps:
        result.setdefault('uncertainty',[]).append('output_contract fields without a produced value: '+', '.join(gaps))
        if result.get('status')=='success':result['status']='partial'
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--case',type=Path,required=True)
    p.add_argument('--plan',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();started=time.monotonic();case_id=None;events=[];out=a.out
    # Load and resolve inputs before creating output files so errors cannot overwrite original data.
    try:
        case=json.loads(a.case.read_text());case_id=case.get('case_id',case.get('id'))
        plan=json.loads(a.plan.read_text())
        source=Path(plan['data'])
        if not source.is_absolute():source=a.case.parent/source
        source=source.resolve()
        if not source.is_file():raise ValueError('selected dataset does not exist')
        controls=[source,a.case.resolve(),a.plan.resolve()]
        if any(out.resolve()==f or f.parent==out.resolve() or f.parent in out.resolve().parents for f in controls):
            raise ValueError('choose output outside the directories containing original data and controls')
    except Exception as exc:
        failure={'case_id':case_id,'status':'failed','error':str(exc),'sources':[],
                 'uncertainty':[str(exc)],'change_log':['preflight failed']}
        # On an unsafe destination, report only to stdout. Otherwise replace stale success.
        protected=[a.case.resolve().parent,a.plan.resolve().parent]
        if 'source' in locals():protected.append(source.parent)
        safe_output=not any(out.resolve()==root or root in out.resolve().parents for root in protected)
        if safe_output:
            try:
                out.mkdir(parents=True,exist_ok=True);save(out/'result.json',failure)
                text_save(out/'report.md','# 本次分析失败\n\n'+str(exc))
            except OSError:
                pass
        print(json.dumps(failure,ensure_ascii=False))
        return
    out.mkdir(parents=True,exist_ok=True)
    # Each run supersedes the previous success before any risky operation.
    save(out/'result.json',{'case_id':case_id,'status':'partial','uncertainty':['analysis in progress'],
                            'sources':[],'change_log':[]})
    text_save(out/'report.md','# 本次分析处理中\n')
    for old in ('figure.png','figure.svg','statistics.json','model.json','plot-data.csv','cleaned.csv'):
        (out/old).unlink(missing_ok=True)
    try:
        import numpy as np
        import pandas as pd
        import scipy.stats as stats
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        source_hash=sha(source);plan_hash=sha(a.plan)
        snapshot={'path':str(source),'sha256':source_hash,'plan_sha256':plan_hash,
                  'plan':plan,'case_id':case_id}
        save(out/'snapshot.json',snapshot)
        if source.suffix.lower() in {'.sqlite','.db','.sqlite3'}:
            # SQL execution is isolated to a read-only database and read-only authorizer.
            query=plan.get('sql')
            if not isinstance(query,str):raise ValueError('SQLite input requires explicit read-only SQL')
            con=sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)
            allowed={sqlite3.SQLITE_SELECT,sqlite3.SQLITE_READ,sqlite3.SQLITE_FUNCTION,sqlite3.SQLITE_RECURSIVE}
            con.set_authorizer(lambda action,*rest:sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
            try:frame=pd.read_sql_query(query,con)
            finally:con.close()
        elif source.suffix.lower() in {'.xlsx','.xls'}:
            if 'sheet' not in plan:raise ValueError('Excel input requires an explicit sheet name')
            frame=pd.read_excel(source,sheet_name=plan['sheet'],keep_default_na=False)
        else:
            with source.open(encoding=plan.get('encoding','utf-8-sig'),newline='') as f:
                headers=next(csv.reader(f,delimiter=plan.get('delimiter',',')),[])
            if len(headers)!=len(set(headers)):raise ValueError('duplicate CSV header names')
            frame=pd.read_csv(source,sep=plan.get('delimiter',','),encoding=plan.get('encoding','utf-8-sig'),
                              keep_default_na=False)
        if frame.empty:raise ValueError('input table is empty')
        if not frame.columns.is_unique:raise ValueError('duplicate column names require explicit repair')
        lineage='_source_row'
        while lineage in frame.columns:lineage+='_'
        n_original=len(frame);features=plan.get('features')
        if not isinstance(features,list) or not features or len(set(features))!=len(features):
            raise ValueError('features must be a nonempty unique list of actual numeric columns')
        mode=plan.get('mode')
        if mode not in {'describe','compare','correlation','regression','classification'}:
            raise ValueError('mode must be explicit and supported')
        target=plan.get('target')
        required=features+([target] if target is not None else [])
        group_id=plan.get('group_id')
        if group_id is not None:required.append(group_id)
        absent=[c for c in required if not isinstance(c,str) or c not in frame.columns]
        if absent:raise ValueError('missing columns: '+str(absent))
        if target in features:raise ValueError('target cannot be a predictor')
        if mode!='describe' and target is None:raise ValueError('selected mode requires target/group column')
        events.append({'stage':'import','rows':len(frame),'columns':list(frame.columns),'lineage_column':lineage})
        duplicates=int(frame.duplicated().sum())
        if plan.get('drop_exact_duplicates') is True:
            frame=frame.drop_duplicates().copy()
        else:frame=frame.copy()
        frame[lineage]=frame.index+2
        events.append({'stage':'duplicates','flagged':duplicates,'removed':n_original-len(frame),
                       'basis':plan.get('duplicate_basis','exact duplicate rows retained by default')})
        missing_values=plan.get('missing_values',[''])
        if not isinstance(missing_values,list):raise ValueError('missing_values must be a list')
        numeric=features+([target] if mode in {'correlation','regression'} else [])
        for column in numeric:
            original=frame[column].copy()
            frame[column]=pd.to_numeric(frame[column].replace(missing_values,np.nan),errors='coerce')
            frame.loc[~np.isfinite(frame[column]),column]=np.nan
            changed=original.astype(str)!=frame[column].astype(str)
            failures=frame[column].isna()
            events.append({'stage':'numeric','column':column,'missing_or_invalid':int(failures.sum()),
                           'affected_source_rows':frame.loc[failures,lineage].tolist()})
        for column,rule in plan.get('conversions',{}).items():
            if column not in numeric or not rule.get('basis'):raise ValueError('unit conversion requires numeric column and basis')
            factor=float(rule['factor']);offset=float(rule.get('offset',0))
            if not math.isfinite(factor) or factor==0 or not math.isfinite(offset):raise ValueError('invalid unit conversion')
            frame[column]=frame[column]*factor+offset
            events.append({'stage':'unit_conversion','column':column,**rule})
        warnings=[];metrics={};model=None
        if not plan.get('basis'):warnings.append('analysis method/variable selection rationale must be completed')
        summaries={}
        for column in numeric:
            x=frame[column].dropna()
            summaries[column]={'n':len(x),'missing':int(frame[column].isna().sum()),
                               'mean':x.mean() if len(x) else None,'sd':x.std(ddof=1) if len(x)>1 else None,
                               'median':x.median() if len(x) else None,'min':x.min() if len(x) else None,
                               'max':x.max() if len(x) else None}
            q1,q3=x.quantile([.25,.75]) if len(x) else (np.nan,np.nan)
            iqr=q3-q1
            flags=(frame[column]<q1-1.5*iqr)|(frame[column]>q3+1.5*iqr)
            events.append({'stage':'outliers','column':column,'rule':'Tukey 1.5 IQR; flag only',
                           'source_rows':frame.loc[flags,lineage].tolist(),'removed':0})
        plot=pd.DataFrame();figure_note=''
        fig,ax=plt.subplots(figsize=(7.2,4.4))
        if mode=='describe':
            plot=pd.DataFrame([{'variable':c,**v} for c,v in summaries.items()])
            ax.bar(plot['variable'],plot['mean'])
            ax.set_ylabel('Mean (different units require separate panels)')
            ax.tick_params(axis='x',rotation=35)
            figure_note='描述统计均值图；不同单位需按实际任务分面，不能比较柱高推断效应。'
        elif mode in {'compare','correlation'}:
            if len(features)!=1:raise ValueError('this helper compares one declared outcome/pair at a time')
            col=features[0];valid=frame.dropna(subset=[col,target]).copy()
            if mode=='correlation':
                if group_id and valid[group_id].duplicated().any():
                    raise ValueError('repeated units require repeated-measures correlation or multilevel analysis')
                if len(valid)<3 or valid[col].nunique()<2 or valid[target].nunique()<2:
                    raise ValueError('correlation needs >=3 valid nonconstant pairs')
                method=plan.get('correlation_method','pearson')
                if method not in {'pearson','spearman'}:raise ValueError('unsupported correlation method')
                coefficient,pvalue=(stats.pearsonr if method=='pearson' else stats.spearmanr)(valid[col],valid[target])
                metrics={'method':method,'n':len(valid),'coefficient':coefficient,'p':pvalue}
                plot=valid[[lineage,col,target]];ax.scatter(plot[col],plot[target],s=18,alpha=.7)
                ax.set_xlabel(col);ax.set_ylabel(target)
            else:
                valid=valid.loc[~valid[target].astype(str).isin([str(v) for v in missing_values])].copy()
                labels=list(valid[target].unique())
                if len(labels)!=2:raise ValueError('Welch helper needs exactly two declared independent groups')
                if plan.get('independent_units') is not True:raise ValueError('comparison requires confirmed independent-unit design or use a paired/multilevel method')
                if group_id and valid[group_id].duplicated().any():raise ValueError('repeated units require paired/multilevel handling')
                x=valid.loc[valid[target]==labels[0],col];y=valid.loc[valid[target]==labels[1],col]
                if min(len(x),len(y))<2:raise ValueError('at least two independent observations per group required')
                vx,vy=x.var(ddof=1)/len(x),y.var(ddof=1)/len(y);se=math.sqrt(vx+vy)
                if not se:raise ValueError('zero standard error; no finite Welch inference')
                df=(vx+vy)**2/(vx*vx/(len(x)-1)+vy*vy/(len(y)-1))
                diff=x.mean()-y.mean();statistic=diff/se;pvalue=2*stats.t.sf(abs(statistic),df)
                critical=stats.t.ppf(.975,df)
                metrics={'method':'Welch t','groups':list(map(str,labels)),'n':[len(x),len(y)],
                         'difference':diff,'se':se,'df':df,'t':statistic,'p':pvalue,
                         'ci95':[diff-critical*se,diff+critical*se],'comparison_order':'first group minus second'}
                plot=valid[[lineage,target,col]]
                ax.boxplot([x,y],tick_labels=list(map(str,labels)))
                ax.set_ylabel(col)
                warnings.append('Welch assumes independent units and meaningful group/outcome definitions; inspect design and distributions.')
            if len(valid)!=len(frame):warnings.append(f'{len(frame)-len(valid)} rows excluded for missing required pair/outcome; logged as complete-case analysis')
        else:
            if mode=='classification':
                target_valid=frame[target].notna() & ~frame[target].astype(str).isin([str(v) for v in missing_values])
            else:target_valid=frame[target].notna()
            data=frame.loc[target_valid].copy()
            rng=np.random.default_rng(int(plan.get('seed',20261121)))
            fraction=float(plan.get('test_fraction',.2))
            if not 0<fraction<1:raise ValueError('test_fraction must be between 0 and 1')
            indices=np.arange(len(data))
            if group_id:
                if data[group_id].isna().any() or data[group_id].astype(str).isin([str(v) for v in missing_values]).any():
                    raise ValueError('group_id is missing; independent-unit split cannot be verified')
                units=data[group_id].drop_duplicates().to_numpy()
                if len(units)<3:raise ValueError('too few independent groups for holdout')
                rng.shuffle(units);test_units=set(units[:max(1,round(len(units)*fraction))])
                test=np.array([i for i,g in enumerate(data[group_id]) if g in test_units]);train=np.setdiff1d(indices,test)
            elif mode=='classification':
                tests=[]
                for label in sorted(data[target].astype(str).unique()):
                    idx=np.flatnonzero(data[target].astype(str).to_numpy()==label);rng.shuffle(idx)
                    if len(idx)<2:raise ValueError('too few rows in a class for stratified holdout')
                    tests.extend(idx[:max(1,min(len(idx)-1,round(len(idx)*fraction)))])
                test=np.array(sorted(tests));train=np.setdiff1d(indices,test)
            else:
                rng.shuffle(indices);test=indices[:max(1,round(len(indices)*fraction))];train=indices[max(1,round(len(indices)*fraction)):]
            if len(train)<2 or len(test)<1:raise ValueError('holdout split too small')
            X=data[features].to_numpy(dtype=float);median=np.nanmedian(X[train],axis=0)
            if not np.all(np.isfinite(median)):raise ValueError('a predictor is entirely missing in training data')
            X=np.where(np.isnan(X),median,X)
            mean=X[train].mean(axis=0);scale=X[train].std(axis=0);scale=np.where(scale>0,scale,1)
            X=(X-mean)/scale
            y=data[target].astype(str).to_numpy() if mode=='classification' else data[target].to_numpy(dtype=float)
            model={'features':features,'train_medians':median,'train_means':mean,'train_scales':scale,
                   'seed':plan.get('seed',20261121),'train_source_rows':data.iloc[train][lineage].tolist(),
                   'test_source_rows':data.iloc[test][lineage].tolist()}
            if mode=='regression':
                design=np.column_stack([np.ones(len(train)),X[train]])
                coef,_,rank,_=np.linalg.lstsq(design,y[train],rcond=None)
                predicted=np.column_stack([np.ones(len(test)),X[test]])@coef
                residual=y[test]-predicted
                sst=((y[test]-y[test].mean())**2).sum()
                metrics={'method':'OLS training fit, held-out prediction','train_n':len(train),'test_n':len(test),
                         'mae':abs(residual).mean(),'rmse':math.sqrt((residual**2).mean()),
                         'r2':1-(residual**2).sum()/sst if sst>0 else None,'design_rank':rank}
                model['coefficients']=coef
                if rank<design.shape[1]:warnings.append('training design is rank deficient; coefficients not uniquely identified')
                plot=pd.DataFrame({'source_row':data.iloc[test][lineage].to_numpy(),'observed':y[test],'predicted':predicted})
                ax.scatter(plot['observed'],plot['predicted'],s=18)
                lo=min(plot['observed'].min(),plot['predicted'].min());hi=max(plot['observed'].max(),plot['predicted'].max())
                ax.plot([lo,hi],[lo,hi],linestyle='--',color='gray')
                ax.set_xlabel('Observed '+target);ax.set_ylabel('Predicted '+target)
            else:
                labels=sorted(set(y[train]))
                if len(labels)<2:raise ValueError('at least two training classes required')
                classifier=plan.get('classifier','nearest_centroid')
                if classifier=='knn':
                    k=plan.get('neighbors',5)
                    if not isinstance(k,int) or isinstance(k,bool) or not 1<=k<=len(train):
                        raise ValueError('neighbors must be an integer within the training size')
                    distances=((X[test,None,:]-X[None,train,:])**2).sum(axis=2)
                    nearest=np.argsort(distances,axis=1,kind='stable')[:,:k]
                    predicted=np.array([sorted(labels,key=lambda label:(-int((y[train][indices]==label).sum()),label))[0]
                                        for indices in nearest])
                    model.update(classifier='knn',neighbors=k,training_features=X[train],training_labels=y[train],labels=labels)
                elif classifier=='nearest_centroid':
                    centroids=np.stack([X[train][y[train]==label].mean(axis=0) for label in labels])
                    predicted=np.array(labels)[((X[test,None,:]-centroids[None,:,:])**2).sum(axis=2).argmin(axis=1)]
                    model.update(classifier='nearest_centroid',centroids=centroids,labels=labels)
                else:raise ValueError('unsupported explicit classifier')
                all_labels=sorted(set(y));confusion=[[int(((y[test]==r)&(predicted==c)).sum()) for c in all_labels] for r in all_labels]
                metrics={'method':'standardized '+classifier+' baseline','train_n':len(train),'test_n':len(test),
                         'accuracy':float((predicted==y[test]).mean()),'labels':all_labels,'confusion_matrix':confusion}
                plot=pd.DataFrame({'source_row':data.iloc[test][lineage].to_numpy(),'observed':y[test],'predicted':predicted})
                ax.imshow(confusion,cmap='Blues');ax.set_xticks(range(len(all_labels)),all_labels,rotation=30)
                ax.set_yticks(range(len(all_labels)),all_labels);ax.set_xlabel('Predicted');ax.set_ylabel('Observed')
                for i,row in enumerate(confusion):
                    for j,val in enumerate(row):ax.text(j,i,str(val),ha='center',va='center')
            events.append({'stage':'split_and_fit','train_n':len(train),'test_n':len(test),
                           'target_missing_removed':len(frame)-len(data),'imputation':'training-only median',
                           'scaling':'training-only mean/SD','group_id':group_id})
            warnings.append('One seeded holdout is a baseline; model selection, repeated/cross validation and causal conclusions require additional task-specific analysis.')
        frame.to_csv(out/'cleaned.csv',index=False)
        plot.to_csv(out/'plot-data.csv',index=False)
        fig.tight_layout();fig.savefig(out/'figure.png',dpi=150);plt.close(fig)
        if model is not None:save(out/'model.json',model)
        save(out/'statistics.json',{'summary':summaries,'analysis':metrics})
        save(out/'change-log.json',events)
        write_results_table(out,mode,metrics,summaries)
        versions={k:importlib.metadata.version(k) for k in ('numpy','pandas','scipy','matplotlib')}
        save(out/'environment.json',{'python':sys.version,'packages':versions})
        if sha(source)!=source_hash:raise ValueError('source changed while pipeline ran')
        if not (out/'figure.png').is_file():raise ValueError('plot not produced')
        status='partial' if not plan.get('basis') else 'success'
        result={'case_id':case_id,'status':status,'analysis_goal':case.get('task',case.get('question',plan.get('goal'))),
                'statistics':safe(metrics),'summary':safe(summaries),'sources':[snapshot],
                'uncertainty':warnings,'change_log':events,
                'artifacts':['cleaned.csv','plot-data.csv','figure.png','statistics.json','results-table.csv',
                             'change-log.json','snapshot.json','environment.json','report.md']
                            +(['model.json'] if model is not None else []),
                'rows':{'original':n_original,'after_duplicate_policy':len(frame),'duplicate_flags':duplicates}}
        apply_contract(case,result,out)
        save(out/'result.json',result)
        if mode=='classification':
            lead=f"训练 {metrics['train_n']} 行、测试 {metrics['test_n']} 行，测试集准确率 {metrics['accuracy']:.2%}。"
        elif mode=='regression':
            lead=f"测试 {metrics['test_n']} 行，MAE={metrics['mae']:.6g}，RMSE={metrics['rmse']:.6g}，R²={metrics['r2']}。"
        elif mode=='compare':
            lead=f"第一组减第二组的均值差={metrics['difference']:.6g}，95% CI={metrics['ci95']}，p={metrics['p']:.6g}。"
        elif mode=='correlation':
            lead=f"{metrics['method']}系数={metrics['coefficient']:.6g}，有效配对n={metrics['n']}，p={metrics['p']:.6g}。"
        else:lead=f"已生成 {len(summaries)} 个声明数值变量的描述统计。"
        report=['# 科研数据分析报告','',str(result['analysis_goal'] or plan.get('basis')),'',
                '## 执行口径','',plan.get('basis','待补方法依据'),'',f'原始 {n_original} 行，重复标记 {duplicates}，清洗后 {len(frame)} 行。',
                '', '## 结果','',lead,'',json.dumps(safe(metrics or summaries),ensure_ascii=False,indent=2),'',
                '![实际分析图](figure.png)','','## 条件与限制','',figure_note,*['- '+x for x in warnings],
                '', '## 复核','',f'数据SHA-256 {source_hash}',f'计划SHA-256 {plan_hash}',
                '图表与plot-data.csv使用同一组实际计算值，原始数据及清洗规则均已保留。']
        text_save(out/'report.md','\n'.join(report)+'\n')
        print(json.dumps({'case_id':case_id,'status':status,'metrics':safe(metrics),'original_rows':n_original,
                          'elapsed_seconds':round(time.monotonic()-started,3)},ensure_ascii=False))
    except Exception as exc:
        result={'case_id':case_id,'status':'failed','error':f'{type(exc).__name__}: {exc}',
                'sources':[],'uncertainty':[str(exc)],'change_log':events}
        save(out/'result.json',result)
        text_save(out/'report.md','# 本次分析失败\n\n'+result['error']+'\n')
        print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
