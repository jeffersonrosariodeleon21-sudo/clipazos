import json,cv2,numpy as np
from boca import *
K={"aviso":dict(f="01",caja=[190,250,400,450],t="G",V=80,cara=[.5,.33],luz=1.25),"tel":dict(f="02",caja=[210,190,430,400],t="G",V=80,cara=[.54,.27],luz=1.25),
"patotel":dict(f="05",caja=[230,410,450,510],t="O",V=40,cara=[.57,.43],luz=1.1),"toca":dict(f="08",caja=[170,250,410,460],t="G",V=80,cara=[.5,.35],luz=1.3,tiembla=1.5),
"manos":dict(f="13",caja=[190,240,400,440],t="G",V=90,cara=[.5,.32],luz=1.25),"pared":dict(f="14",caja=[200,330,370,520],t="G",V=60,cara=[.45,.42],luz=1.4),
"shock":dict(f="18",caja=[180,200,420,440],t="G",V=80,cara=[.5,.29],luz=1.3),"vieja":dict(f="20",caja=[210,400,400,500],t="O",V=45,cara=[.5,.42],luz=1.2),
"pan":dict(f="22",a=27,caja=[180,220,410,440],t="G",V=90,cara=[.5,.31],luz=1.3),"puertap":dict(f="24",caja=[210,400,430,510],t="O",V=45,cara=[.54,.42],luz=1.15),
"raro":dict(f="26",caja=[180,200,420,430],t="G",V=80,cara=[.5,.3],luz=1.3)}
for n,i,c,l in(('abre',10,[.55,.68],1.4),('calle',7,[.5,.47],1.25)):
    x=cv2.resize(cv2.imread(f'../t4/plano_{i:02d}.jpg'),(576,1024),interpolation=cv2.INTER_AREA); w=cv2.VideoWriter(f'{n}.mp4',cv2.VideoWriter_fourcc(*'mp4v'),24,(576,1024)); [w.write(x) for _ in range(81)]; w.release()
    K[n]=dict(f=f'{n}.mp4',caja=None,cara=c,luz=l)
R=[]
for n,c in K.items():
    if len(c['f'])==2: c['f']=f"../k3/clip_{c['f']}.mp4"
    if not c['caja']: continue
    fr=leer(c['f'])[:c.get('a',999)]; a=apertura(fr,c['caja'],c['t'],c['V']); o=np.argsort(a); m=len(o)//2; x0,y0,x1,y1=c['caja']; y0-=70 if c['t']=='O' else 0
    R.append(np.hstack([cv2.resize(fr[i][y0:y1,x0:x1],(150,120)) for i in list(o[:4])+list(o[m-2:m+2])+list(o[-4:])]))
cv2.imwrite('b.jpg',np.clip(np.vstack(R)*1.3,0,255).astype(np.uint8)); json.dump(K,open('tomas.json','w'),indent=0)
