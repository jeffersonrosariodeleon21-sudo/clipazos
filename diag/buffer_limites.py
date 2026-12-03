import json, os, urllib.request, datetime
API="https://api.buffer.com"
def gql(q,v=None):
    req=urllib.request.Request(API,data=json.dumps({"query":q,"variables":v or {}}).encode(),headers={"Content-Type":"application/json","Authorization":"Bearer "+os.environ["BUFFER_API_KEY"],"User-Agent":"clipazos/1.0"})
    try:
        with urllib.request.urlopen(req,timeout=60) as r: return json.loads(r.read().decode())
    except urllib.error.HTTPError as e: return {"http":e.code,"body":e.read().decode()[:1500]}
t=gql('{__schema{queryType{fields{name type{name kind ofType{name kind ofType{name kind ofType{name}}}}}}}}')
for f in t["data"]["__schema"]["queryType"]["fields"]:
    if f["name"]=="dailyPostingLimits": print("RET",json.dumps(f["type"]))
for n in ["DailyPostingLimit","DailyPostingLimitStatus","ChannelDailyPostingLimit","DailyPostingLimitsInput"]:
    print(n,json.dumps(gql('query($n:String!){__type(name:$n){fields{name type{name kind ofType{name}}} inputFields{name type{name kind ofType{name}}}}}',{"n":n})))
o=gql("{account{organizations{id}}}")["data"]["account"]["organizations"][0]["id"]
chs=gql("query($o:OrganizationId!){channels(input:{organizationId:$o}){id name service}}",{"o":o})["data"]["channels"]
print(chs)
r=gql("query($i:PostsInput!){posts(first:30,input:$i){edges{node{status channelService dueAt sentAt error{rawError}}}}}",{"i":{"organizationId":o,"filter":{"status":["error","sent","scheduled"],"channelIds":[c["id"] for c in chs if c["service"]=="youtube"]}}})
for e in r["data"]["posts"]["edges"]: print("YT", json.dumps(e["node"]))
import sys; sys.stdout.flush()
for c in chs:
  for frag in ["{ __typename }"]:
    print(c["service"], json.dumps(gql("query($i:DailyPostingLimitsInput!){dailyPostingLimits(input:$i)%s}"%frag,{"i":{"channelIds":[c["id"]],"date":datetime.date.today().isoformat()}}))[:800])
