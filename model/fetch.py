"""Sift training data fetcher. Stages are cached as json next to this file; delete a cache file to refetch.
Sources: Morpho API GraphQL (markets, daily history, asset USD price history), DefiLlama coins block API,
public archive RPCs (oracle.price() at historical blocks), morphowatch stuck-market snapshot (validation only).
"""
import json,os,sys,time,csv,urllib.request,urllib.error,concurrent.futures as cf
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H)
from _q import q
NOW=int(time.time()); START=1700000000
CHAINS={1:'ethereum',8453:'base'}
CAP_APY=2900.0  # borrowApy at the IRM max rate is ~2980 (x/yr)
def cache(name,fn):
    p=os.path.join(H,name)
    if os.path.exists(p): return json.load(open(p))
    r=fn(); json.dump(r,open(p,'w')); return r

def fetch_markets():
    Q='''query($first:Int,$skip:Int){ markets(first:$first, skip:$skip, where:{}){ items{ marketId lltv creationTimestamp listed
     badDebt{usd} realizedBadDebt{usd} collateralAsset{address symbol decimals} loanAsset{address symbol decimals}
     oracle{address type} morphoBlue{chain{id}}
     state{ price utilization borrowApy supplyAssetsUsd borrowAssetsUsd timestamp } } } }'''
    out=[];skip=0
    while True:
        it=q(Q,{'first':500,'skip':skip})['data']['markets']['items']
        out+=it; skip+=500
        if len(it)<500: return out

def candidates(M):
    ok=lambda m: m['morphoBlue']['chain']['id'] in CHAINS and m['state'] and m['collateralAsset'] and m['loanAsset'] and m['collateralAsset']['address']
    pos=[m for m in M if ok(m) and (m['state']['utilization'] or 0)>=0.99 and (m['state']['borrowApy'] or 0)>=CAP_APY]
    pid={m['marketId'] for m in pos}
    neg=[m for m in M if ok(m) and m['marketId'] not in pid and (m['state']['borrowApy'] or 0)<100 and ((m['state']['supplyAssetsUsd'] or 0)>=100000 or m['listed'])]
    return pos,neg

def fetch_hist(ids):
    o='{startTimestamp:%d,endTimestamp:%d,interval:DAY}'%(START,NOW)
    f=lambda n:'%s(options:%s){x y}'%(n,o)
    Q='{ markets(first:%d, where:{uniqueKey_in:%s}){ items{ marketId historicalState{ %s } } } }'
    out={}
    def one(b):
        r=q(Q%(len(b),json.dumps(b),' '.join(f(n) for n in ['utilization','borrowApy','supplyAssetsUsd','borrowAssetsUsd'])))
        if 'data' not in r: raise RuntimeError(str(r)[:300])
        return {m['marketId']:m['historicalState'] for m in r['data']['markets']['items']}
    bs=[ids[i:i+3] for i in range(0,len(ids),3)]
    with cf.ThreadPoolExecutor(4) as ex:
        for d in ex.map(one,bs): out.update(d)
    return out

def fetch_prices(assets):  # assets: list of (chain,address)
    o='{startTimestamp:%d,endTimestamp:%d,interval:DAY}'%(START,NOW)
    def one(b):
        body=' '.join('a%d:assetByAddress(address:"%s",chainId:%d){historicalPriceUsd(options:%s){x y}}'%(i,a,c,o) for i,(c,a) in enumerate(b))
        r=q('{ %s }'%body)
        if 'data' not in r: raise RuntimeError(str(r)[:300])
        r=r['data']
        return {'%d:%s'%(c,a.lower()):(r['a%d'%i] or {}).get('historicalPriceUsd') for i,(c,a) in enumerate(b)}
    out={}
    bs=[assets[i:i+8] for i in range(0,len(assets),8)]
    with cf.ThreadPoolExecutor(4) as ex:
        for d in ex.map(one,bs): out.update(d)
    return out

DAY=86400
GAP=2.0   # borrowApy (x/yr) that marks "stuck": calibrated so stuck_since matches the morphowatch snapshot (median offset 0 days over 34 matched markets)
RPCS={1:['https://eth.drpc.org','https://eth-mainnet.public.blastapi.io'],8453:['https://base.drpc.org','https://mainnet.base.org']}
SEL='0xa035b1fe'  # IOracle.price()

def ser(h,k): return {p['x']:p['y'] for p in h[k]}

def label_market(m,h,is_pos_cand):
    """Return (kind,since,days,util,apy). kind in pos,neg,amb."""
    u=ser(h,'utilization'); a=ser(h,'borrowApy')
    days=sorted(x for x in u if u[x] is not None)
    run=[(u[x]>=0.99) for x in days]
    # final continuous util>=0.99 run
    i=len(days)
    while i>0 and run[i-1]: i-=1
    since=next((x for x in days[i:] if (a.get(x) or 0)>=GAP),None)
    if is_pos_cand: return ('pos' if since else 'amb'),since,days,u,a
    # negatives: never 3+ consecutive days of util>=.99 with apy>=GAP; no bad debt
    bad=(m['badDebt'] or {}).get('usd',0)>0 or (m['realizedBadDebt'] or {}).get('usd',0)>0
    streak=best=0
    for x in days:
        streak=streak+1 if (u[x]>=0.99 and (a.get(x) or 0)>=GAP) else 0; best=max(best,streak)
    return ('amb' if (bad or best>=3) else 'neg'),None,days,u,a

def eth_block_fn():
    def one(ts):
        return ts,json.load(urllib.request.urlopen('https://coins.llama.fi/block/ethereum/%d'%ts,timeout=30))['height']
    anchors=list(range(1700000000,NOW-DAY,7*DAY))+[NOW-3600]
    def get():
        with cf.ThreadPoolExecutor(4) as ex: return dict(ex.map(one,anchors))
    A=cache('raw_eth_blocks.json',get); A=sorted((int(k),v) for k,v in A.items())
    def blk(ts):
        ts=min(ts,A[-1][0])
        for (t0,b0),(t1,b1) in zip(A,A[1:]):
            if t0<=ts<=t1: return int(b0+(b1-b0)*(ts-t0)/(t1-t0))
        raise ValueError(ts)
    return blk
def base_block(ts): return (ts-1686789347)//2   # Base genesis ts 1686789347, 2s blocks

def rpc_call(chain,to,block):
    body=json.dumps({'jsonrpc':'2.0','id':1,'method':'eth_call','params':[{'to':to,'data':SEL},hex(block)]}).encode()
    last=None
    for att in range(6):
        for url in RPCS[chain]:
            try:
                r=json.load(urllib.request.urlopen(urllib.request.Request(url,data=body,headers={'content-type':'application/json','user-agent':'sift-model/1.0'}),timeout=25))
                if 'result' in r and r['result'] not in ('0x',None): return int(r['result'],16)
                if 'error' in r and 'revert' in json.dumps(r['error']).lower(): return None
                last=str(r)[:120]
            except Exception as e: last=str(e)[:100]
        time.sleep(1.5*(att+1))
    return ('ERR',last)

def oracle_prices(reqs):
    """reqs: set of (chain,oracle,block). Cached incrementally in oracle_cache.json."""
    p=os.path.join(H,'oracle_cache.json'); C=json.load(open(p)) if os.path.exists(p) else {}
    key=lambda r:'%d:%s:%d'%(r[0],r[1].lower(),r[2])
    todo=[r for r in reqs if key(r) not in C]
    print('oracle calls todo',len(todo),'cached',len(reqs)-len(todo),flush=True)
    def one(r): return key(r),rpc_call(*r)
    n=0
    with cf.ThreadPoolExecutor(8) as ex:
        for k,v in ex.map(one,todo):
            if not (isinstance(v,tuple)): C[k]=v if v is None else str(v)
            n+=1
            if n%200==0: json.dump(C,open(p,'w')); print(' done',n,flush=True)
    json.dump(C,open(p,'w')); return C,key

def px_at(px,chain,addr,x):
    s=px.get('%d:%s'%(chain,addr.lower())) or []
    for p in s:
        if p['x']==x: return p['y']

def plan(M,hist,pos,neg,px):
    """Pick (market,day,label) samples. Returns samples and counts."""
    import collections,random
    random.seed(7)
    stats=collections.Counter(); S=[]; posm=[]
    pid={m['marketId'] for m in pos}
    for m in pos+neg:
        kind,since,days,u,a=label_market(m,hist[m['marketId']],m['marketId'] in pid)
        stats['cand_'+('pos' if m['marketId'] in pid else 'neg')]+=1
        if kind=='amb': stats['dropped_ambiguous_'+('pos' if m['marketId'] in pid else 'neg')]+=1; continue
        sup=ser(hist[m['marketId']],'supplyAssetsUsd')
        if kind=='pos':
            ds=[x for x in days if since-7*DAY<=x<since+30*DAY]
            peak=max([sup.get(x) or 0 for x in days if x<since+1] or [0])
            if peak<10000: stats['dropped_pos_small(peak supply<10k USD)']+=1; continue
            posm.append((m,peak,[(x,1) for x in ds],since))
        else:
            ok=[x for x in days if (sup.get(x) or 0)>=10000]
            if len(ok)<10: stats['dropped_neg_small']+=1; continue
            ok=ok[5:]  # skip first days after listing
            k=min(8,len(ok)); idx=sorted(random.sample(range(len(ok)),k)) if len(ok)>k else range(len(ok))
            S+=[(m,x,0,None) for x in (ok[i] for i in idx)]
    # cap clones: <=3 positive markets per (chain,collateral,loan)
    posm.sort(key=lambda t:-t[1]); seen=collections.Counter()
    for m,peak,rows,since in posm:
        g=(m['morphoBlue']['chain']['id'],m['collateralAsset']['address'],m['loanAsset']['address'])
        seen[g]+=1
        if seen[g]>3: stats['dropped_pos_clone_cap']+=1; continue
        S+=[(m,x,lab,since) for x,lab in rows]
    return S,stats

def build(M,hist,px,S,C,key,blk):
    import collections
    rows=[];drop=collections.Counter()
    for m,x,lab,since in S:
        ch=m['morphoBlue']['chain']['id']; mid=m['marketId']; h=hist[mid]
        u=ser(h,'utilization'); ux=u.get(x); up=u.get(x-DAY)
        if ux is None or up is None: drop['no_util_24h_ago',lab]+=1; continue
        c,l=m['collateralAsset'],m['loanAsset']
        pc=px_at(px,ch,c['address'],x); pl=px_at(px,ch,l['address'],x)
        if not pc or not pl: drop['no_usd_price',lab]+=1; continue
        v=C.get(key((ch,m['oracle']['address'],blk[ch](x))))
        if v is None: drop['oracle_reverted_or_missing',lab]+=1; continue
        if not c['decimals'] or not l['decimals']: drop['no_decimals',lab]+=1; continue
        orc=int(v)/1e36*10**c['decimals']/10**l['decimals']; mkt=pc/pl
        prem=max(-5000,min(50000,round((orc-mkt)/mkt*1e4)))
        rows.append([mid,ch,x,round(ux*1e4),round((ux-up)*1e4),prem,round(int(m['lltv'])/1e14),lab,(x-since)//DAY if since else ''])
    return rows,drop

def main():
    M=cache('raw_markets.json',fetch_markets)
    pos,neg=candidates(M)
    print('markets',len(M),'pos cand',len(pos),'neg cand',len(neg),flush=True)
    ids=[m['marketId'] for m in pos+neg]
    hist=cache('raw_hist.json',lambda:fetch_hist(ids)); print('hist',len(hist),flush=True)
    assets=sorted({(m['morphoBlue']['chain']['id'],a['address']) for m in pos+neg for a in (m['collateralAsset'],m['loanAsset'])})
    px=cache('raw_prices.json',lambda:fetch_prices(assets)); print('prices',len(px),flush=True)
    S,stats=plan(M,hist,pos,neg,px); print(dict(stats),'samples',len(S),flush=True)
    blk={1:eth_block_fn(),8453:base_block}
    reqs={(m['morphoBlue']['chain']['id'],m['oracle']['address'],blk[m['morphoBlue']['chain']['id']](x)) for m,x,_,_ in S}
    C,key=oracle_prices(reqs)
    rows,drop=build(M,hist,px,S,C,key,blk)
    with open(os.path.join(H,'data.csv'),'w',newline='') as f:
        w=csv.writer(f); w.writerow('market_key,chain_id,ts,util_bps,util_delta_bps,oracle_premium_bps,lltv_bps,label,days_to_stuck'.split(',')); w.writerows(rows)
    json.dump({'plan':dict(stats),'dropped_rows':{'%s|%s'%k:v for k,v in drop.items()},'rows':len(rows)},open(os.path.join(H,'fetch_stats.json'),'w'),indent=1)
    print('rows',len(rows),dict(drop))

if __name__=='__main__': main()
