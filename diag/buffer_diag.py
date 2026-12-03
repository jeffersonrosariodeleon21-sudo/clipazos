import json, os, urllib.request
API="https://api.buffer.com"
def gql(q,v=None):
    req=urllib.request.Request(API,data=json.dumps({"query":q,"variables":v or {}}).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+os.environ["BUFFER_API_KEY"],"User-Agent":"clipazos/1.0"})
    try:
        with urllib.request.urlopen(req,timeout=60) as r: return json.loads(r.read().decode())
    except urllib.error.HTTPError as e: return {"http":e.code,"body":e.read().decode()[:1500]}
def typ(n):
    r=gql('query($n:String!){__type(name:$n){name kind fields{name args{name type{name kind ofType{name kind ofType{name}}}} type{name kind ofType{name kind ofType{name}}}} inputFields{name type{name kind ofType{name kind ofType{name}}}} enumValues{name}}}',{"n":n})
    print("== TYPE",n); print(json.dumps(r)[:6000])
q=gql('{__schema{queryType{fields{name args{name type{name kind ofType{name kind ofType{name}}}}}}}}')
print("== QUERY FIELDS"); print(json.dumps(q)[:5000])
for n in ["Post","PostsInput","PostsFiltersInput","PostStatus","PostError","PostConnection","PostsResults","PostEdge","Error"]:
    typ(n)
