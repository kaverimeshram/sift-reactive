"""Reference integer inference, identical to the Solidity math (int256, truncating division).
features (all int, bps): util_bps, util_delta_bps, oracle_premium_bps, lltv_bps
hidden_j = max(0, (sum_i W1[j][i]*x[i] + B1[j]) / 10000)      B1 scaled 1e8 (weight scale 1e4 * input scale 1e4)
out      = sum_j W2[j]*hidden_j + B2                            hidden scaled 1e4, W2 scaled 1e4, so out and B2 scaled 1e8
stuck-risk flag = out >= threshold
Run: python3 infer_int.py  -> checks vectors.json against this function (writes it if train.py just produced vectors).
"""
import json,os,sys
H=os.path.dirname(os.path.abspath(__file__))
def tdiv(a,b):  # Solidity int256 division truncates toward zero
    q=abs(a)//abs(b); return q if (a<0)==(b<0) else -q
def infer(x,W):
    assert len(x)==4 and all(isinstance(v,int) for v in x)
    h=[max(0,tdiv(sum(w*v for w,v in zip(row,x))+b,10000)) for row,b in zip(W['W1'],W['B1'])]
    return sum(w*v for w,v in zip(W['W2'],h))+W['B2']
def risky(x,W): return infer(x,W)>=W['threshold']
if __name__=='__main__':
    W=json.load(open(os.path.join(H,'weights.json'))); V=json.load(open(os.path.join(H,'vectors.json')))
    for v in V['vectors']:
        o=infer(v['features'],W); assert o==v['out'] and (o>=W['threshold'])==v['risky'],(v,o)
    assert tdiv(-7,2)==-3 and tdiv(7,2)==3
    print('ok',len(V['vectors']),'vectors match')
