import sys,json,urllib.request,urllib.error
def q(query,variables=None):
    req=urllib.request.Request('https://blue-api.morpho.org/graphql',data=json.dumps({'query':query,'variables':variables or {}}).encode(),headers={'content-type':'application/json','user-agent':'sift-model/1.0'})
    try:
        return json.load(urllib.request.urlopen(req,timeout=90))
    except urllib.error.HTTPError as e:
        return json.loads(e.read())
if __name__=='__main__':
    print(json.dumps(q(sys.stdin.read()),indent=1))
