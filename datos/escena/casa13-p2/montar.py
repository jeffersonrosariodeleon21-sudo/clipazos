import json,sys,os,subprocess,cv2,numpy as np,soundfile as sf
from PIL import Image,ImageDraw,ImageFont
from boca import leer,apertura,camino
W,H,FPS=1080,1920,30; OUT=sys.argv[1]; SOLO=None; K=json.load(open('tomas.json'))
J=json.load(open('pos.json')); P=J['pos']; CORTE,TOTAL=J['corte'],J['total']; v,sr=sf.read('voz.wav'); s=lambda i:P[i][0]; e=lambda i:sum(P[i])
k=int(.03*sr); env=np.convolve(np.abs(v),np.ones(k)/k,'same')
TXT={'01':('G','Si tú haces delivery... y te brindan pan... no te lo comas.'),'02':('P','Tato... ¿tú miraste?'),'03':('G','¿Yo? ¿Mirar? ¡No, qué va!'),
'04':('P','Entonces... ¿por qué tú tienes la foto en la mano?'),'05':('B','Don Pato... ¿usted me está viendo?'),'06':('P',"Mira pa' trás."),'07':('G','¡Doña, abra la puerta! ¡Abra, que yo soy de confianza!'),
'08':('G','No, espérese... así de fácil tampoco.'),'09':('V','Ese es el delivery del 87... ese, el del 97... y ese, el del 2007.'),'10':('G',"¡Pero si to' son yo!"),'11':('V','Cada diez años tú vuelves... y se te olvida.'),
'12':('G','¿Y por qué se me olvida?'),'13':('V','Por el pan.'),'14':('G','¿Qué pan?'),'15':('V','El pan... de Don Pato.'),'16':('G','Diache... y yo que me comí dos.'),'17':('P','Tato... ábreme. Te traje más pan.'),'18':('V','No le abras.'),
'19':('G','Está bien... pero una pregunta, doña... ¿y usted quién es?')}
PES={'13.':6,'1987?':30}
def tramos(a,b,gap=.11):
    u=.10*env[int(a*sr):int(b*sr)].max(); on=env[int(a*sr):int(b*sr):240]>u; g=[]
    for i,o in enumerate(on):
        q=a+i*240/sr
        if o:
            if g and q-g[-1][1]<gap: g[-1][1]=q
            else: g.append([q,q])
    return [x for x in g if x[1]-x[0]>.06]
GR={'01':[4,4,4],'02':[1,2],'03':[1,1,3],'04':[1,9],'05':[2,4],'06':[3],'07':[1,3,6],'08':[2,4],'09':[6,2,2,5],'10':[5],'11':[5,4],'12':[6],'13':[1,2],'14':[2],'15':[2,3],'16':[1,6],'17':[1,1,4],'18':[3],'19':[2,3,1,4]}   # palabras por pedazo hablado
def tiempos(i):
    a,d=P[i]; seg=tramos(a,a+d); w=TXT[i][1].split(); assert len(seg)==len(GR[i]) and sum(GR[i])==len(w),(i,seg); r=[]; j=0
    for (x,y),n in zip(seg,GR[i]):
        g=w[j:j+n]; j+=n; pes=np.array([len(z.strip("¡!¿?.,'"))+1.5 for z in g]); c=x+np.concatenate([[0],np.cumsum(pes)/pes.sum()])*(y-x); r+=[(z,c[k],c[k+1]) for k,z in enumerate(g)]
    return r
T={i:tiempos(i) for i in TXT}; cuando=lambda i,p:next(a for x,a,b in T[i] if x.startswith(p))
subs=[]
for i in TXT:
    g=[]
    for j,x in enumerate(T[i]):
        g.append(x)
        if j==len(T[i])-1 or len(g)==3 or sum(len(y[0])+1 for y in g)+len(T[i][j+1][0])>14 or x[0][-1] in '.!?,': subs.append([g[0][1],g[-1][2]+.12,g,TXT[i][0]]); g=[]
for a,b in zip(subs,subs[1:]): a[1]=min(a[1],b[0])
c0,g0,p0,i0,t0=(J[k] for k in('giro','golpe','puerta','dentro','toc'))
def corte(i,p): return cuando(i,p)-.05
SG=tramos(s('09'),e('09')); a87=cuando('09','87')-.55
B=[(0,'aviso',1.15,1.32),(corte('01','no'),'aviso',1.75,1.9),(e('01')+.12,'@titulo',1,1),(s('02')-.25,'patotel',1.2,1.3),(s('03')-.1,'tel',1.15,1.3),(s('04')-.4,'patotel',1.45,1.7),(s('05')-.35,'tel',1.6,1.8),(s('06')-.2,'patotel',1.9,2.05),
(c0,'tel',2.0,2.1),(g0,'calle',1,1.9),(s('07')-.85,'toca',1.02,1.12),(corte('07','¡Abra,'),'toca',1.45,1.6),(p0,'abre',1,1.4),(s('08')-.15,'manos',1.1,1.2),(corte('08','así'),'manos',1.6,1.75),(i0,'pared',1.15,1.35),
(a87,'@f0',1,1),(cuando('09','ese,')-.1,'@f1',1,1),(cuando('09','y')-.1,'@f2',1,1),(s('10')-.12,'shock',1.35,1.5),(s('11')-.25,'vieja',1.05,1.25),(s('12')-.15,'shock',1.7,1.8),(s('13')-.2,'vieja',1.4,1.5),(e('13')+.05,'pan',1.1,1.3),
(s('15')-.3,'vieja',1.6,1.75),(s('16')-.35,'pan',1.5,1.7),(t0,'shock',1.3,1.5),(s('17')-.3,'puertap',1.05,1.4),(s('18')-.15,'vieja',1.85,1.95),(s('19')-.35,'raro',1.2,1.35),(corte('19','¿y'),'raro',1.75,1.95)]
C=[(x[0],y[0],x[1],x[2],x[3]) for x,y in zip(B,B[1:]+[(CORTE,)])]
for a,b in zip(C,C[1:]): assert abs(a[1]-b[0])<1e-6 and a[1]>a[0],(a,b)
cl={}
for n,c in K.items():
    f=leer(c['f'])[c.get('de',0):c.get('a',999)]; cl[n]=(f,apertura(f,c['caja'],c['t'],c.get('V',140)) if c.get('caja') else None)
def voznorm(ts):
    x=np.array([env[min(len(env)-1,int(t*sr))] for t in ts]); m=np.percentile(env[env>.01],90); return np.clip(x/m*1.15,0,1)
orden={}   # cuadro fuente para cada cuadro de salida, por toma seguida
i=0
while i<len(C):
    j=i
    while j+1<len(C) and C[j+1][2]==C[i][2]: j+=1
    a,b,n=C[i][0],C[j][1],C[i][2]
    if n[0]=='@': i=j+1; continue
    fr=[q for q in range(int(TOTAL*FPS)) if a<=q/FPS<b]; f,ap=cl[n]
    if ap is not None: idx=camino(ap,voznorm([q/FPS+.03 for q in fr]))
    else: idx=[min(len(f)-1,int((q/FPS-a)*24*K[n].get('vel',1))) for q in fr]
    if ap is not None: print(n,'parecido boca/voz',round(float(np.corrcoef([ap[x] for x in idx],voznorm([q/FPS+.03 for q in fr]))[0,1]),2))
    g=np.diff(idx); g=g[g!=0]; print(n,'cambios de sentido por segundo',round(float((np.sign(g[1:])!=np.sign(g[:-1])).sum()/(b-a)),1))
    orden.update({q:x for q,x in zip(fr,idx)}); i=j+1
FF='/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf'; COL={'G':(255,214,40),'P':(90,220,255),'B':(255,214,40),'V':(200,170,255)}
def texto(im,t):
    d=ImageDraw.Draw(im)
    for a,b,g,q in [x for x in subs if x[0]-.03<=t<x[1]][-1:]:
        tam={'G':112,'P':112,'B':90,'V':88}[q]; p=min(1,(t-a+.03)/.1); tx=' '.join(z[0] for z in g); f=ImageFont.truetype(FF,tam)
        while d.textlength(tx,font=f)>W-150: tam-=4; f=ImageFont.truetype(FF,tam)
        f=ImageFont.truetype(FF,int(tam*(.82+.18*p))); x0=(W-d.textlength(tx,font=f))/2
        for z in g:
            d.text((x0,1540 if a87<=t<s('10')-.12 else 1300),z[0],font=f,fill=COL[q] if z[1]-.04<=t else 'white',stroke_width=12,stroke_fill='black'); x0+=d.textlength(z[0]+' ',font=f)
    return im
rng=np.random.default_rng(4); MANO=json.load(open('fuente.json'))
def carta(dentro,texto_,tam,pos,ang=0):
    w,h=700,980; c=Image.new('RGBA',(w,h),(236,226,202,255)); 
    if dentro is not None: c.paste(dentro.resize((w-90,h-210),3),(45,45))
    n=np.asarray(c).astype(np.int16).copy(); n[:,:,:3]+=rng.normal(0,7,(h,w,1)).astype(np.int16); yy,xx=np.mgrid[:h,:w]; bo=np.minimum.reduce([xx,yy,w-xx,h-yy])
    n[:,:,:3]=n[:,:,:3]-(28*np.exp(-bo/26))[:,:,None]; c=Image.fromarray(np.clip(n,0,255).astype(np.uint8),'RGBA'); d=ImageDraw.Draw(c)
    d.multiline_text(pos,texto_,font=ImageFont.truetype(MANO,tam),fill=(120,20,18) if dentro is None else (40,34,60),anchor='mm',align='center',spacing=14); return c
def vieja_foto(f,y0,y1,x0,x1,an):
    g=cv2.cvtColor(cv2.imread(f),cv2.COLOR_BGR2GRAY)[y0:y1,x0:x1].astype(float); lo,hi=np.percentile(g,[2,98]); g=np.clip((g-lo)/(hi-lo)*205+28,0,255)
    return carta(Image.fromarray(np.stack([np.clip(g*k,0,255) for k in(1.06,.94,.74)],2).astype(np.uint8)),an,150,(480,895))
FO=[vieja_foto('../t2/plano_04.jpg',90,790,80,635,'1987'),vieja_foto('../t4/plano_26.jpg',90,790,80,635,'1997'),vieja_foto('../t4/plano_13.jpg',60,760,80,635,'2007')]
fn_=cv2.warpAffine(cv2.GaussianBlur(cv2.imread('../t4/plano_22.jpg'),(0,0),12),np.float32([[1.9,0,-380],[0,1.9,-250]]),(W,H),borderMode=cv2.BORDER_REFLECT); FONDO=(fn_*.45).astype(np.uint8)
def pon_carta(c,cx,cy,z,ang,ancho=1):
    im=Image.fromarray(FONDO[:,:,::-1]).convert('RGBA'); c=c.resize((max(4,int(c.width*z*abs(ancho))),int(c.height*z)),3).rotate(ang,expand=True,resample=3)
    so=Image.new('RGBA',im.size,(0,0,0,0)); so.paste((0,0,0,150),(int(cx-c.width/2)+16,int(cy-c.height/2)+22),c); from PIL import ImageFilter
    im.alpha_composite(so.filter(ImageFilter.GaussianBlur(18))); im.alpha_composite(c,(max(0,int(cx-c.width/2)),max(0,int(cy-c.height/2)))) if cx-c.width/2>=0 and cy-c.height/2>=0 else im.paste(c,(int(cx-c.width/2),int(cy-c.height/2)),c); return im.convert('RGB')
def especial(n,t,a,b):
    f=t-a
    if n=='@titulo':
        x=(cv2.GaussianBlur(ult,(0,0),16)*.3).astype(np.uint8); im=Image.fromarray(x[:,:,::-1]); d=ImageDraw.Draw(im); p=min(1,f/.14)
        d.text((W/2,820),'LA CASA 13',font=ImageFont.truetype(FF,int(150*(1.3-.3*p))),fill=(255,214,40),stroke_width=14,stroke_fill='black',anchor='mm')
        if f>.4: d.text((W/2,990),'PARTE 2',font=ImageFont.truetype(FF,96),fill='white',stroke_width=11,stroke_fill='black',anchor='mm')
        return im
    i=int(n[2]); p=1-(1-min(1,f/.22))**3; return pon_carta(FO[i],W/2+(1-p)*900*(1 if i%2 else -1),860,1.2+.07*f,[-5,4,-3][i]*p+14*(1-p))
def cuadro(x,z,cx,cy,dx,dy):
    h,w=x.shape[:2]; es=max(W/w,H/h)*z; tx=np.clip(W/2-es*w*cx+dx,W-es*w,0); ty=np.clip(H*.42-es*h*cy+dy,H-es*h,0) if z>1.001 else H/2-es*h/2
    y=cv2.warpAffine(x,np.float32([[es,0,tx],[0,es,ty]]),(W,H),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT); return cv2.addWeighted(y,1.35,cv2.GaussianBlur(y,(0,0),2.2),-.35,0)
pr=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i','mezcla.wav','-c:v','libx264','-b:v','7M','-maxrate','10M','-bufsize','14M','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart',OUT],stdin=subprocess.PIPE)
fondo=None
for q in range(int(TOTAL*FPS)):
    t=q/FPS
    if t<CORTE:
        a,b,n,z0,z1=next(c for c in C if c[0]<=t<c[1]+1e-6); u=(t-a)/(b-a)
        if n[0]=='@': im=especial(n,t,a,b)
        else:
            z=z0+(z1-z0)*u; g=K[n].get('tiembla',0); dx,dy=rng.normal(0,g,2) if g else (0,0); z=z*1.02 if g else z
            x=cuadro(cl[n][0][orden[q]],max(z,1.0001),*K[n]['cara'],dx,dy)
            if n=='calle' and .5<t-g0<.62: x=(x*.35).astype(np.uint8)
            if K[n].get('luz'): x=np.clip(x.astype(np.float32)*K[n]['luz']+4,0,255).astype(np.uint8)
            ult=x; im=Image.fromarray(x[:,:,::-1])
        im=texto(im,t)
    else:
        f=t-CORTE; im=Image.new('RGB',(W,H),(6,6,10)); d=ImageDraw.Draw(im)
        if f>.35: p=min(1,(f-.35)/.14); d.multiline_text((W/2,800),'¿QUIÉN LE ABRE\nA DON PATO?',font=ImageFont.truetype(FF,int(126*(1.3-.3*p))),fill='white',stroke_width=10,stroke_fill='black',anchor='mm',align='center',spacing=4)
        if f>.9:
            ft=ImageFont.truetype(FF,92); w=d.textlength('PARTE 3',font=ft); d.rounded_rectangle((W/2-w/2-50,1040,W/2+w/2+50,1190),40,fill=(255,214,40)); d.text((W/2,1115),'PARTE 3',font=ft,fill='black',anchor='mm')
    if SOLO is None or q in SOLO: pr.stdin.write(np.asarray(im)[:,:,::-1].tobytes())
pr.stdin.close(); pr.wait(); print(OUT)
