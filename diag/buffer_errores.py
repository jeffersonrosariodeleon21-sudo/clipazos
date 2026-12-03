import json, os, urllib.request
API="https://api.buffer.com"
def gql(q,v=None):
    req=urllib.request.Request(API,data=json.dumps({"query":q,"variables":v or {}}).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+os.environ["BUFFER_API_KEY"],"User-Agent":"clipazos/1.0"})
    try:
        with urllib.request.urlopen(req,timeout=60) as r: return json.loads(r.read().decode())
    except urllib.error.HTTPError as e: return {"http":e.code,"body":e.read().decode()[:1500]}
print("== PostPublishingError", json.dumps(gql('{__type(name:"PostPublishingError"){fields{name}}}')))
f=[x["name"] for x in gql('{__type(name:"PostPublishingError"){fields{name}}}')["data"]["__type"]["fields"]]
orgs=gql("{account{organizations{id name}}}")["data"]["account"]["organizations"]
print("== DailyPostingLimitsInput", json.dumps(gql('{__type(name:"DailyPostingLimitsInput"){inputFields{name}}}')))
for o in orgs:
    for st in (["error"],["sent"],["scheduled"],["sending"]):
        r=gql("query($i:PostsInput!){posts(first:40,input:$i){edges{node{id status channelService dueAt sentAt text externalLink error{%s}}}}}"%" ".join(f),
              {"i":{"organizationId":o["id"],"filter":{"status":st}}})
        print("== ORG",o["name"],st)
        if "data" not in r or not r["data"]: print(json.dumps(r)[:1500]); continue
        for e in r["data"]["posts"]["edges"]:
            n=e["node"]; print(n["status"],n["channelService"],n["dueAt"],n.get("sentAt"),(n["text"] or "")[:40].replace("\n"," "),"|",n.get("externalLink"),"|ERR:",json.dumps(n.get("error"),ensure_ascii=False))
