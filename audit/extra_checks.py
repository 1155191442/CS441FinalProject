import json,os,re,collections,numpy as np,pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
D=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','data_full')
rd=lambda n: pd.read_csv(os.path.join(D,n),dtype=str,keep_default_na=False)
tr,va=rd('train.csv'),rd('val.csv')
A=os.path.dirname(os.path.abspath(__file__))
lab={json.loads(l)['id']:json.loads(l) for l in open(os.path.join(A,'audit_results.jsonl'),encoding='utf-8')}
for d in (tr,va):
    for k in ('acquisition','time_owned','acquisition_quote'): d[k]=d['id'].map(lambda i:lab[i][k])
    d['upd']=d['id'].map(lambda i:lab[i]['has_later_update'])
doc=lambda d:d['title']+' . '+d['text']
def fit(trd):
    vec=TfidfVectorizer(lowercase=True,ngram_range=(1,2),min_df=3,sublinear_tf=True)
    clf=LogisticRegression(C=1.0,max_iter=3000).fit(vec.fit_transform(doc(trd)),trd['label'].astype(int))
    return vec,clf
def boot_auc(s):
    y=s['label'].astype(int).values;p=s['score'].values;a=roc_auc_score(y,p)
    g=collections.defaultdict(list)
    for j,r in enumerate(s['rev'].values): g[r].append(j)
    ks=sorted(g);rng=np.random.RandomState(441);b=[]
    for _ in range(1000):
        idx=np.concatenate([g[ks[k]] for k in rng.randint(0,len(ks),len(ks))])
        if len(set(y[idx]))==2:b.append(roc_auc_score(y[idx],p[idx]))
    lo,hi=np.percentile(b,[2.5,97.5]);return '%.3f (%.3f-%.3f) pairs=%d'%(a,lo,hi,len(s)//2)
def evaluate(vec,clf,v,tag):
    v=v.copy();v['score']=clf.predict_proba(vec.transform(doc(v)))[:,1]
    v['pair']=v['id'].where(v['label']=='1',v['matched_to']);v['rev']=v['pair'].map(lambda i:i.split('_')[1])
    neg=v[v['label']=='0'].set_index('matched_to')['acquisition']
    pos=v[v['label']=='1'].set_index('id')['acquisition']
    P=list(v['pair'].unique())
    out={}
    for name,sel in [('all',P),('neg bought',[p for p in P if neg.get(p)=='bought']),('neg unstated',[p for p in P if neg.get(p)=='unstated']),
                     ('neg unstated & pos unstated',[p for p in P if neg.get(p)=='unstated' and pos.get(p)=='unstated'])]:
        out[name]=boot_auc(v[v['pair'].isin(set(sel))])
    print(tag);[print('  ',k,x) for k,x in out.items()]
vec,clf=fit(tr);evaluate(vec,clf,va,'BASELINE TF-IDF+LR')
# mask: delete purchase/return/price and free/program sentences words from all texts (train+val), retrain
pat=re.compile(r"\b(bought|buy|buying|purchas\w*|ordered|order|paid|pay|return\w*|refund\w*|price\w*|\$\d[\d.,]*|money|deal|sale|free|sample|program|vine|received|receive)\b",re.I)
def mask(d):
    d=d.copy();d['text']=d['text'].str.replace(pat,' ',regex=True);d['title']=d['title'].str.replace(pat,' ',regex=True);return d
mtr,mva=mask(tr),mask(va);vec2,clf2=fit(mtr);evaluate(vec2,clf2,mva,'MASKED purchase/free/price words')
# clean train: drop 17 mislabelled negatives (free) and 33 positive leaks from train; eval baseline val
ctr=tr[~(((tr['label']=='0')&(tr['acquisition']=='free_for_review'))|((tr['label']=='1')&(tr['acquisition']=='free_for_review')))]
print('train rows dropped',len(tr)-len(ctr))
vec3,clf3=fit(ctr);evaluate(vec3,clf3,va,'TRAIN without flagged free rows')
# length-only control
for d in (tr,va): d['len']=d['text'].str.split().str.len()
from sklearn.linear_model import LogisticRegression as L
m=L().fit(np.log1p(tr[['len']].astype(float)),tr['label'].astype(int))
va2=va.copy();va2['score']=m.predict_proba(np.log1p(va2[['len']].astype(float)))[:,1]
print('length-only all val AUROC %.3f'%roc_auc_score(va2['label'].astype(int),va2['score']))
# split counts
for nm,d in (('train',tr),('val',va)):
    print(nm,dict(collections.Counter(zip(d['label'],d['acquisition']))))
bid=set(open(os.path.join(A,'borderline_bought_ids.txt')).read().split())
v=va.copy();v['score']=clf.predict_proba(vec.transform(doc(v)))[:,1]
v['pair']=v['id'].where(v['label']=='1',v['matched_to']);v['rev']=v['pair'].map(lambda i:i.split('_')[1])
negs=v[v['label']=='0'].set_index('matched_to')
sel=[p for p in v['pair'].unique() if negs.loc[p,'acquisition']=='bought' and negs.loc[p,'id'] not in bid]
print('neg bought excl borderline',boot_auc(v[v['pair'].isin(set(sel))]))
