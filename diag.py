import sys; sys.path.insert(0,'.')
import publicar as p, json
def intro(n):
    d=p.gql('query($n:String!){__type(name:$n){fields{name type{name kind ofType{name kind ofType{name}}} args{name type{name ofType{name}}}} inputFields{name type{name kind ofType{name}}}}}',{'n':n})['__type']
    print('##',n, json.dumps(d)[:2500] if d else None)
for n in ('Post','PostsInput','PostsFiltersInput','PostMetric','PostMetrics','Channel'): 
    try: intro(n)
    except Exception as e: print(n,e)
try:
    o=p.gql('query{account{organizations{id}}}')['account']['organizations'][0]['id']
    c=p.gql('query($o:OrganizationId!){channels(input:{organizationId:$o}){id name service externalLink displayName}}',{'o':o}); print(c)
except Exception as e: print('ch',e)
for st in ('sent','error'):
    try:
        r=p.gql('query($i:PostsInput!){posts(input:$i,first:100){edges{node{id status dueAt channelService externalLink text}}}}',{'i':{'organizationId':o,'filter':{'status':[st]}}})
        for e in r['posts']['edges']:
            n=e['node']; print(st,n['dueAt'],n['channelService'],n.get('externalLink'),n['text'][:60].replace('\n',' '))
    except Exception as e: print(st,e)
