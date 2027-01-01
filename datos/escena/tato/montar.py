import json,sys,os,subprocess,cv2,numpy as np,soundfile as sf
from PIL import Image,ImageDraw,ImageFont
from boca import leer,apertura,camino
W,H,FPS=1080,1920,30; OUT=sys.argv[1]; K=json.load(open('tomas.json'))
J=json.load(open('pos.json')); P=J['pos']; CORTE,TOTAL=J['corte'],J['total']; v,sr=sf.read('voz.wav'); s=lambda i:P[i][0]; e=lambda i:sum(P[i])
k=int(.03*sr); env=np.convolve(np.abs(v),np.ones(k)/k,'same')
TXT={'01':('G','Yo no busco trabajo. ¡El trabajo que me busque a mí!'),'02':('P',"¡Tato! Necesito un delivery. ¿Tú sabe' manejar motor?"),'03':('G','¿Motor? ¡Papá, yo nací arriba de un motor!'),
'04':('B','Don Pato... ¿y por dónde se prende esto?'),'05':('P','¡Ay, mi madre!'),'06':('G','¡Ay, ay, ay! ¡Párenme, párenme, que esto no tiene freno!')}
def tramos(a,b,gap=.11):
    u=.10*env[int(a*sr):int(b*sr)].max(); on=env[int(a*sr):int(b*sr):240]>u; g=[]
    for i,o in enumerate(on):
        q=a+i*240/sr
        if o:
            if g and q-g[-1][1]<gap: g[-1][1]=q
            else: g.append([q,q])
    return [x for x in g if x[1]-x[0]>.06]
GR={'01':[4,7],'02':[1,3,4],'03':[1,7],'04':[2,6],'05':[3],'06':[3,1,1,5]}   # palabras que caen en cada pedazo hablado
def tiempos(i):
    a,d=P[i]; seg=tramos(a,a+d); w=TXT[i][1].split(); assert len(seg)==len(GR[i]) and sum(GR[i])==len(w),(i,seg); r=[]; j=0
    for (x,y),n in zip(seg,GR[i]):
        g=w[j:j+n]; j+=n; pes=np.array([len(z.strip("¡!¿?.,'"))+1.5 for z in g]); c=x+np.concatenate([[0],np.cumsum(pes)/pes.sum()])*(y-x); r+=[(z,c[k],c[k+1]) for k,z in enumerate(g)]
    return r
T={i:tiempos(i) for i in TXT}; cuando=lambda i,p:next(a for x,a,b in T[i] if p in x)
subs=[]
for i in TXT:
    g=[]
    for j,x in enumerate(T[i]):
        g.append(x)
        if j==len(T[i])-1 or len(g)==3 or sum(len(y[0])+1 for y in g)+len(T[i][j+1][0])>14 or x[0][-1] in '.!?,' and not (i=='06' and j<2): subs.append([g[0][1],g[-1][2]+.12,g,TXT[i][0]]); g=[]
for a,b in zip(subs,subs[1:]): a[1]=min(a[1],b[0])
# tomas: inicio, fin, nombre, zoom0, zoom1
C=[(0,cuando('01','¡El')-.05,'silla',1,1.05),(cuando('01','¡El')-.05,s('02')-.12,'silla',1.55,1.66),
(s('02')-.12,cuando('02','¿Tú')-.05,'pato',1,1.05),(cuando('02','¿Tú')-.05,s('03')-.1,'pato',1.4,1.5),
(s('03')-.1,cuando('03','yo')-.04,'pecho',1.12,1.16),(cuando('03','yo')-.04,e('03')+.38,'pecho',1.6,1.8),
(e('03')+.38,s('04')-.05,'moto',1,1.03),(s('04')-.05,e('04')+.2,'moto',1.45,1.6),(e('04')+.2,s('05')-.1,'moto',1.05,1.05),
(s('05')-.1,s('06')-.22,'susto',1,1.3),(s('06')-.22,CORTE,'carrera',1,1.5)]
for a,b in zip(C,C[1:]): assert abs(a[1]-b[0])<1e-6 and a[1]>a[0],(a,b)
cl={}
for n,c in K.items():
    f=leer(c['f'])[c.get('de',0):c.get('a',999)]; cl[n]=(f,apertura(f,c['caja'],c['t']) if c.get('caja') else None)
def voznorm(ts):
    x=np.array([env[min(len(env)-1,int(t*sr))] for t in ts]); m=np.percentile(env[env>.01],90); return np.clip(x/m*1.15,0,1)
orden={}   # cuadro fuente para cada cuadro de salida, por toma seguida
i=0
while i<len(C):
    j=i
    while j+1<len(C) and C[j+1][2]==C[i][2]: j+=1
    a,b,n=C[i][0],C[j][1],C[i][2]; fr=[q for q in range(int(TOTAL*FPS)) if a<=q/FPS<b]; f,ap=cl[n]
    if ap is not None: idx=camino(ap,voznorm([q/FPS+.03 for q in fr]))
    else: idx=[min(len(f)-1,int((q/FPS-a)*24*K[n].get('vel',1))) for q in fr]
    if ap is not None: print(n,'parecido boca/voz',round(float(np.corrcoef([ap[x] for x in idx],voznorm([q/FPS+.03 for q in fr]))[0,1]),2))
    g=np.diff(idx); g=g[g!=0]; print(n,'cambios de sentido por segundo',round(float((np.sign(g[1:])!=np.sign(g[:-1])).sum()/(b-a)),1))
    orden.update({q:x for q,x in zip(fr,idx)}); i=j+1
FF='/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf'; COL={'G':(255,214,40),'P':(90,220,255),'B':(255,214,40)}
def texto(im,t):
    d=ImageDraw.Draw(im)
    for a,b,g,q in [x for x in subs if x[0]-.03<=t<x[1]][-1:]:
        tam={'G':112,'P':112,'B':84}[q]; p=min(1,(t-a+.03)/.1); tx=' '.join(z[0] for z in g); f=ImageFont.truetype(FF,tam)
        while d.textlength(tx,font=f)>W-150: tam-=4; f=ImageFont.truetype(FF,tam)
        f=ImageFont.truetype(FF,int(tam*(.82+.18*p))); x0=(W-d.textlength(tx,font=f))/2
        for z in g:
            d.text((x0,1300),z[0],font=f,fill=COL[q] if z[1]-.04<=t else 'white',stroke_width=12,stroke_fill='black'); x0+=d.textlength(z[0]+' ',font=f)
    return im
rng=np.random.default_rng(4); PL=[(rng.uniform(60,W-60),rng.uniform(-700,500),rng.uniform(170,300),rng.uniform(0,6),rng.uniform(.7,1.3),[(150,62,28),(40,92,58),(196,98,40)][rng.integers(3)]) for _ in range(16)]
def pluma(im,x,y,ang,t,c):
    L=Image.new('RGBA',(200,400)); d=ImageDraw.Draw(L); d.ellipse((40,20,160,320),fill=c+(255,)); d.ellipse((72,50,152,300),fill=tuple(min(255,int(k*1.3)) for k in c)+(255,)); d.line([(100,40),(100,390)],fill=(245,228,200,255),width=9)
    for yy in (110,190,250): d.polygon([(165,yy),(110,yy+26),(168,yy+22)],fill=(0,0,0,0))
    L=L.resize((int(75*t),int(150*t)),3).rotate(ang,expand=True,resample=3); im.paste(L,(int(x-L.width/2),int(y-L.height/2)),L)
def cuadro(x,z,cx,cy,dx,dy):
    h,w=x.shape[:2]; es=max(W/w,H/h)*z; tx=np.clip(W/2-es*w*cx+dx,W-es*w,0); ty=np.clip(H*.42-es*h*cy+dy,H-es*h,0) if z>1.001 else H/2-es*h/2
    y=cv2.warpAffine(x,np.float32([[es,0,tx],[0,es,ty]]),(W,H),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT); return cv2.addWeighted(y,1.35,cv2.GaussianBlur(y,(0,0),2.2),-.35,0)
pr=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i','mezcla.wav','-c:v','libx264','-b:v','7M','-maxrate','10M','-bufsize','14M','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart',OUT],stdin=subprocess.PIPE)
fondo=None
for q in range(int(TOTAL*FPS)):
    t=q/FPS
    if q in orden:
        a,b,n,z0,z1=next(c for c in C if c[0]<=t<c[1]+1e-6); u=(t-a)/(b-a); z=z0+(z1-z0)*u; g=0
        if n=='carrera': g=5+9*u
        elif n=='susto': g=4
        elif n=='moto' and t>e('04')+.2: g=7 if (e('04')+.25<t<e('04')+.41 or e('04')+.5<t<e('04')+.66 or t>e('04')+.74) else 0
        dx,dy=rng.normal(0,g,2) if g else (0,0); z=z*1.02 if g else z
        x=cuadro(cl[n][0][orden[q]],max(z,1.0001),*K[n]['cara'],dx,dy); ult=x; im=texto(Image.fromarray(x[:,:,::-1]),t)
    else:
        f=t-CORTE
        if fondo is None: fondo=(cv2.GaussianBlur(ult,(0,0),22)*.32).astype(np.uint8)
        x=fondo.copy()
        if f<.14: x=np.full_like(x,int(255*(1-f/.14)))+(x*(f/.14)).astype(np.uint8)
        im=Image.fromarray(x[:,:,::-1])
        for (px,py,vy,an,ta,c) in PL: pluma(im,px+40*np.sin(2.2*f+an),py+vy*f*1.6+300,40*np.sin(2.5*f+an)+an*50,ta,c)
        d=ImageDraw.Draw(im)
        if f>.35: p=min(1,(f-.35)/.14); d.multiline_text((W/2,800),'¿LLEGÓ\nEL PEDIDO?',font=ImageFont.truetype(FF,int(150*(1.3-.3*p))),fill='white',stroke_width=14,stroke_fill='black',anchor='mm',align='center',spacing=4)
        if f>.95:
            ft=ImageFont.truetype(FF,92); w=d.textlength('PARTE 2',font=ft); d.rounded_rectangle((W/2-w/2-50,1040,W/2+w/2+50,1190),40,fill=(255,214,40)); d.text((W/2,1115),'PARTE 2',font=ft,fill='black',anchor='mm')
    pr.stdin.write(np.asarray(im)[:,:,::-1].tobytes())
pr.stdin.close(); pr.wait(); print(OUT)
