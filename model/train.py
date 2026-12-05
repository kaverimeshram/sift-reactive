"""4-8-1 MLP, numpy only. Split by collateral-asset group (every market of a group is on one side), early stop + threshold on a held-out train group split."""
import csv,json,os,sys,math,collections
import numpy as np
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H)
from infer_int import infer
F=['util_bps','util_delta_bps','oracle_premium_bps','lltv_bps']
R=list(csv.DictReader(open(os.path.join(H,'data.csv'))))
M={m['marketId']:m for m in json.load(open(os.path.join(H,'raw_markets.json')))}
X=np.array([[int(r[f]) for f in F] for r in R],float); y=np.array([int(r['label']) for r in R])
mk=np.array([r['market_key'] for r in R]); dts=np.array([int(r['days_to_stuck']) if r['days_to_stuck']!='' else 999 for r in R])
grp=np.array(['%s:%s'%(r['chain_id'],M[r['market_key']]['collateralAsset']['address'].lower()) for r in R])

def auc(s,y):
    o=np.argsort(s,kind='mergesort'); r=np.empty(len(s)); r[o]=np.arange(1,len(s)+1)
    for v in np.unique(s):  # average ties
        m=s==v
        if m.sum()>1: r[m]=r[m].mean()
    n1=y.sum(); n0=len(y)-n1
    return (r[y==1].sum()-n1*(n1+1)/2)/(n1*n0) if n1 and n0 else float('nan')
def prf(s,y,t):
    p=s>=t; tp=(p&(y==1)).sum(); fp=(p&(y==0)).sum(); fn=((~p)&(y==1)).sum()
    return tp/max(1,tp+fp),tp/max(1,tp+fn),int(tp),int(fp),int(fn)

def split(groups,yy,frac,seed):
    g=sorted(set(groups)); rng=np.random.RandomState(seed)
    for _ in range(1000):
        rng.shuffle(g); n=max(1,round(len(g)*frac)); te=set(g[:n]); m=np.isin(groups,list(te))
        if all(frac*0.6<=(yy[m]==c).sum()/(yy==c).sum()<=frac*1.4 for c in (0,1)): return m
    raise RuntimeError('no split')

def fit(Xtr,ytr,Xva,yva,seed,hid=8,epochs=6000,lr=0.01,wd=1e-3,pat=400):
    rng=np.random.RandomState(seed); mu=Xtr.mean(0); sd=Xtr.std(0)+1e-9
    A=(Xtr-mu)/sd; B=(Xva-mu)/sd
    w=np.where(ytr==1,0.5/ytr.sum(),0.5/(len(ytr)-ytr.sum()))*len(ytr)
    P={'W1':rng.randn(4,hid)*math.sqrt(2/4),'b1':np.zeros(hid)+0.1,'W2':np.abs(rng.randn(hid))*math.sqrt(1/hid),'b2':np.zeros(1)}
    P['W1'][:3]=np.abs(P['W1'][:3])  # monotone: risk never falls with util, util_delta, oracle_premium
    m={k:np.zeros_like(v) for k,v in P.items()}; v2={k:np.zeros_like(v) for k,v in P.items()}
    def fwd(Z,P):
        a=Z@P['W1']+P['b1']; h=np.maximum(a,0); return a,h,h@P['W2']+P['b2'][0]
    best=(1e9,None,0)
    for ep in range(1,epochs+1):
        a,h,o=fwd(A,P); p=1/(1+np.exp(-o)); d=(p-ytr)*w/len(ytr)
        g={'W2':h.T@d+wd*P['W2'],'b2':np.array([d.sum()])}
        dh=np.outer(d,P['W2'])*(a>0); g['W1']=A.T@dh+wd*P['W1']; g['b1']=dh.sum(0)
        for k in P:
            m[k]=0.9*m[k]+0.1*g[k]; v2[k]=0.999*v2[k]+0.001*g[k]**2
            P[k]=P[k]-lr*(m[k]/(1-0.9**ep))/(np.sqrt(v2[k]/(1-0.999**ep))+1e-8)
        P['W1'][:3]=np.maximum(P['W1'][:3],0); P['W2']=np.maximum(P['W2'],0)  # projection
        if ep%10==0:
            _,_,ov=fwd(B,P); pv=1/(1+np.exp(-ov)); wv=np.where(yva==1,0.5/yva.sum(),0.5/(len(yva)-yva.sum()))
            L=-(wv*(yva*np.log(pv+1e-9)+(1-yva)*np.log(1-pv+1e-9))).sum()
            if L<best[0]-1e-5: best=(L,{k:v.copy() for k,v in P.items()},ep)
            elif ep-best[2]>pat: break
    return best[1],mu,sd,best[2]

def quant(P,mu,sd):
    # fold standardisation: z=(x_bps-mu)/sd ; real net takes x_bps/1e4
    s=sd/1e4; W1r=(P['W1']/s[:,None]).T  # [hid,4], per fraction unit
    b1=P['b1']-((P['W1']*(mu/sd)[:,None]).sum(0))
    return {'W1':[[int(round(v*1e4)) for v in row] for row in W1r],'B1':[int(round(v*1e8)) for v in b1],
            'W2':[int(round(v*1e4)) for v in P['W2']],'B2':int(round(P['b2'][0]*1e8))}
def fscore(P,mu,sd,Z):
    h=np.maximum(((Z-mu)/sd)@P['W1']+P['b1'],0); return h@P['W2']+P['b2'][0]
def iscores(W,Z): return np.array([infer([int(v) for v in z],W) for z in Z],float)

if __name__=='__main__':
    te=split(grp,y,0.30,seed=1); tr_all=~te
    va_local=split(grp[tr_all],y[tr_all],0.2,seed=2); idx=np.where(tr_all)[0]; va=np.zeros(len(y),bool); va[idx[va_local]]=True; tr=tr_all&~va
    best=None
    for seed in range(8):
        P,mu,sd,ep=fit(X[tr],y[tr],X[va],y[va],seed)
        sv=fscore(P,mu,sd,X[va]); a=auc(sv,y[va])
        print('seed',seed,'epochs',ep,'val auc',round(a,4),flush=True)
        if best is None or a>best[0]: best=(a,P,mu,sd,seed)
    _,P,mu,sd,seed=best
    W=quant(P,mu,sd)
    sv=iscores(W,X[va]); 
    ts=sorted(set(sv)); cand=np.unique(np.quantile(sv,np.linspace(0.02,0.98,97)))
    f1=lambda t:(lambda p,r:2*p*r/max(1e-9,p+r))(*prf(sv,y[va],t)[:2])
    thr=int(max(cand,key=f1)); W['threshold']=thr
    st=iscores(W,X[te]); sf=fscore(P,mu,sd,X[te])
    pre=te&((dts<0)|(y==0)); pm=(dts[te]<0)|(y[te]==0)
    res={'seed':int(seed),'split':'by collateral-asset group (chain:collateral address); test 30pct of groups, val 20pct of remaining groups',
     'test_auc_int':auc(st,y[te]),'test_auc_float':auc(sf,y[te]),'test_auc_prestuck_vs_neg':auc(st[pm],y[te][pm]),
     'val_auc':best[0],'threshold_out_int':thr,'threshold_note':'chosen to max F1 on validation groups; out scale 1e8'}
    p,r,tp,fp,fn=prf(st,y[te],thr); res['test_precision']=p; res['test_recall']=r; res['test_tp_fp_fn']=[tp,fp,fn]
    p,r,tp,fp,fn=prf(st[pm],y[te][pm],thr); res['test_prestuck_precision']=p; res['test_prestuck_recall']=r; res['test_prestuck_tp_fp_fn']=[tp,fp,fn]
    # base rate sanity: constant-feature baselines
    res['baseline_auc_util_only_test']=auc(X[te][:,0],y[te]); res['baseline_auc_premium_only_test']=auc(X[te][:,2],y[te]); res['baseline_auc_util_only_prestuck']=auc(X[te][:,0][pm],y[te][pm])
    cnt=lambda m:{'rows_pos':int(y[m].sum()),'rows_neg':int((y[m]==0).sum()),'markets_pos':len(set(mk[m&(y==1)])),'markets_neg':len(set(mk[m&(y==0)])),'groups':len(set(grp[m]))}
    res['counts']={'all':cnt(np.ones(len(y),bool)),'train':cnt(tr),'val':cnt(va),'test':cnt(te)}
    # checks that can fail: grouped 5-fold CV (same recipe, seed fixed) and a shuffled-label control on the same test groups
    gs=sorted(set(grp)); rng=np.random.RandomState(11); rng.shuffle(gs); cv=[]
    for k in range(5):
        tem=np.isin(grp,gs[k::5]); trm=~tem
        vl=split(grp[trm],y[trm],0.2,seed=3+k); vi=np.zeros(len(y),bool); vi[np.where(trm)[0][vl]]=True
        P2,mu2,sd2,_=fit(X[trm&~vi],y[trm&~vi],X[vi],y[vi],int(seed)); cv.append(auc(fscore(P2,mu2,sd2,X[tem]),y[tem]))
    res['cv5_auc_by_group']=[round(float(a),4) for a in cv]; res['cv5_auc_mean']=float(np.mean(cv))
    ysh=y[tr].copy(); np.random.RandomState(0).shuffle(ysh); yvs=y[va].copy(); np.random.RandomState(1).shuffle(yvs)
    P3,mu3,sd3,_=fit(X[tr],ysh,X[va],yvs,int(seed)); res['control_shuffled_label_test_auc']=auc(fscore(P3,mu3,sd3,X[te]),y[te])
    json.dump(res,open(os.path.join(H,'metrics.json'),'w'),indent=1)
    W['spec']={'features':F,'inputs':'integer bps','hidden':'relu(trunc((W1.x+B1)/10000)), 8 units; W1[:,0:3]>=0 and W2>=0 so out is non-decreasing in util, util_delta, oracle_premium','out':'W2.hidden+B2','scales':'W1,W2 x1e4; B1,B2,threshold x1e8','flag':'out>=threshold','chain_clamp':'oracle_premium_bps clamped to [-5000,50000]'}
    json.dump(W,open(os.path.join(H,'weights.json'),'w'),indent=1)
    # vectors: 5 test rows, mixed classes, from held-out markets
    ti=np.where(te)[0]; rng=np.random.RandomState(5)
    pick=list(rng.choice(ti[(y[ti]==1)&(dts[ti]<0)],2,replace=False))+list(rng.choice(ti[(y[ti]==1)&(dts[ti]>=0)],1,replace=False))+list(rng.choice(ti[y[ti]==0],2,replace=False))
    V=[{'features':[int(v) for v in X[i]],'out':int(infer([int(v) for v in X[i]],W)),'risky':bool(infer([int(v) for v in X[i]],W)>=thr),'label':int(y[i]),'market_key':mk[i],'ts':int(R[i]['ts'])} for i in pick]
    json.dump({'about':'features -> out from infer_int.infer with weights.json','vectors':V},open(os.path.join(H,'vectors.json'),'w'),indent=1)
    # example markets: held-out positives, scores over the week before stuck
    ex={}
    pm_=[k for k in dict.fromkeys(mk[te&(y==1)])]
    for k in pm_:
        sel=np.where((mk==k)&(dts<0))[0]
        if len(sel)>=5: ex[k]={'pair':'%s/%s'%(M[k]['collateralAsset']['symbol'],M[k]['loanAsset']['symbol']),'chain':int(R[sel[0]]['chain_id']),
            'rows':[{'days_to_stuck':int(dts[i]),'features':[int(v) for v in X[i]],'out':int(infer([int(v) for v in X[i]],W)),'risky':bool(infer([int(v) for v in X[i]],W)>=thr)} for i in sel]}
    json.dump(ex,open(os.path.join(H,'examples.json'),'w'),indent=1)
    print(json.dumps(res,indent=1))
