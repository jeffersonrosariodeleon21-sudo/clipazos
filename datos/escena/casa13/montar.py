import json,sys,os,subprocess,cv2,numpy as np,soundfile as sf
from PIL import Image,ImageDraw,ImageFont
from boca import leer,apertura,camino
W,H,FPS=1080,1920,30; OUT=sys.argv[1]; SOLO=None; K=json.load(open('tomas.json'))
J=json.load(open('pos.json')); P=J['pos']; CORTE,TOTAL=J['corte'],J['total']; v,sr=sf.read('voz.wav'); s=lambda i:P[i][0]; e=lambda i:sum(P[i])
k=int(.03*sr); env=np.convolve(np.abs(v),np.ones(k)/k,'same')
TXT={'01':('G','Llevo tres noches llevándole comida a una casa... donde no vive nadie.'),'02':('P','¡Tato! Un pedido: dos panes, un salami... y una vela.'),
'03':('G','¿Una vela? ¿Y esa gente va a cenar... o va a rezar?'),'04':('P',"Es pa' la casa 13. Deja la funda, coge los cuartos... y no mire pa' la ventana."),
'05':('G','¿Y por qué no puedo mirar?'),'06':('P','El otro delivery... miró.'),'07':('G','¿Y dónde está?'),'08':('P','Por eso te contraté a ti.'),
'09':('G','Buenas... ¡delivery!'),'10':('B','Yo no toy mirando... yo no toy mirando...'),'11':('G','Toy mirando.'),'12':('V','Tato... llegaste tarde.'),
'13':('G','¿Y cómo usted sabe mi nombre?'),'14':('V','Porque tú vienes... todas las noches.'),'15':('G','¡Doña, si yo empecé hoy!'),'16':('G','Ese soy yo...'),
'17':('G','¿1987? ¡Yo ni había salido del huevo!'),'18':('V','Dale la vuelta.'),'19':('P','Tato... ¿tú miraste?')}
PES={'13.':6,'1987?':30}
def tramos(a,b,gap=.11):
    u=.10*env[int(a*sr):int(b*sr)].max(); on=env[int(a*sr):int(b*sr):240]>u; g=[]
    for i,o in enumerate(on):
        q=a+i*240/sr
        if o:
            if g and q-g[-1][1]<gap: g[-1][1]=q
            else: g.append([q,q])
    return [x for x in g if x[1]-x[0]>.06]
GR={'01':[8,4],'02':[1,2,1,3,3],'03':[2,6,4],'04':[5,3,3,6],'05':[6],'06':[3,1],'07':[3],'08':[6],'09':[1,1],'10':[4,4],'11':[2],'12':[1,2],'13':[6],'14':[3,3],'15':[1,4],'16':[3],'17':[1,6],'18':[3],'19':[1,1,1]}   # palabras por pedazo hablado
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
c0,v0,f0,d0=J['casa'],J['vela'],J['foto'],J['detras']
def corte(i,p): return cuando(i,p)-.05
B=[(0,'moto',1,1.18),(corte('01','donde'),'moto',1.55,1.7),(e('01')+.12,'@antes',1,1),(s('02')-.06,'tel',1.5,1.58),(corte('02','un'),'tel',1.85,2.0),(s('03')-.1,'vela',1.1,1.14),(corte('03','o'),'vela',1.6,1.7),
(s('04')-.35,'serio',1.22,1.32),(corte('04','Deja'),'serio',1.4,1.5),(corte('04','y'),'serio',1.7,1.9),(s('05')-.12,'nervioso',1.25,1.35),(s('06')-.4,'serio',1.5,1.75),(s('07')-.2,'nervioso',1.7,1.85),(s('08')-.5,'bolsa',1.1,1.35),
(c0,'casa',1,1.14),(s('09')-.1,'puerta',1.02,1.08),(s('10')-.25,'puerta',1.35,1.5),(s('11')-.3,'puerta',1.8,1.95),(v0,'ventana',1,1.35),(s('13')-.15,'susto',1.3,1.4),(s('14')-.5,'ventana',1.7,2.15),
(s('15')-.1,'susto',1.55,1.85),(f0,'@foto',1,1),(s('17')-.1,'mira',1.1,1.25),(corte('17','¡Yo'),'mira',1.6,1.75),(s('18')-.35,'ventana',2.3,2.5),(d0,'@detras',1,1),(s('19')-.25,'final',1.65,2.05)]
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
            d.text((x0,1300),z[0],font=f,fill=COL[q] if z[1]-.04<=t else 'white',stroke_width=12,stroke_fill='black'); x0+=d.textlength(z[0]+' ',font=f)
    return im
rng=np.random.default_rng(4); MANO=json.load(open('fuente.json'))
def carta(dentro,texto_,tam,pos,ang=0):
    w,h=700,980; c=Image.new('RGBA',(w,h),(236,226,202,255)); 
    if dentro is not None: c.paste(dentro.resize((w-90,h-210),3),(45,45))
    n=np.asarray(c).astype(np.int16).copy(); n[:,:,:3]+=rng.normal(0,7,(h,w,1)).astype(np.int16); yy,xx=np.mgrid[:h,:w]; bo=np.minimum.reduce([xx,yy,w-xx,h-yy])
    n[:,:,:3]=n[:,:,:3]-(28*np.exp(-bo/26))[:,:,None]; c=Image.fromarray(np.clip(n,0,255).astype(np.uint8),'RGBA'); d=ImageDraw.Draw(c)
    d.multiline_text(pos,texto_,font=ImageFont.truetype(MANO,tam),fill=(120,20,18) if dentro is None else (40,34,60),anchor='mm',align='center',spacing=14); return c
g_=cv2.cvtColor(cv2.imread('../t2/plano_20.jpg'),cv2.COLOR_BGR2GRAY)[105:1105,0:704].astype(float); g_=np.clip((g_-118)*1.15+118,0,255)
FRENTE=carta(Image.fromarray(np.stack([np.clip(g_*k,0,255) for k in(1.06,.94,.74)],2).astype(np.uint8)),'1987',150,(505,895)); ATRAS=carta(None,'NO\nCONFÍES\nEN EL\nPATO',128,(350,480))
fn_=cv2.warpAffine(cv2.GaussianBlur(cv2.imread('../t2/plano_12.jpg'),(0,0),9),np.float32([[1.6,0,-20],[0,1.55,-30]]),(W,H)); FONDO=(fn_*.5).astype(np.uint8)
def pon_carta(c,cx,cy,z,ang,ancho=1):
    im=Image.fromarray(FONDO[:,:,::-1]).convert('RGBA'); c=c.resize((max(4,int(c.width*z*abs(ancho))),int(c.height*z)),3).rotate(ang,expand=True,resample=3)
    so=Image.new('RGBA',im.size,(0,0,0,0)); so.paste((0,0,0,150),(int(cx-c.width/2)+16,int(cy-c.height/2)+22),c); from PIL import ImageFilter
    im.alpha_composite(so.filter(ImageFilter.GaussianBlur(18))); im.alpha_composite(c,(max(0,int(cx-c.width/2)),max(0,int(cy-c.height/2)))) if cx-c.width/2>=0 and cy-c.height/2>=0 else im.paste(c,(int(cx-c.width/2),int(cy-c.height/2)),c); return im.convert('RGB')
def especial(n,t,a,b):
    f=t-a
    if n=='@antes':
        x=(cv2.GaussianBlur(ult,(0,0),16)*.35).astype(np.uint8); r=int(14*max(0,1-f/.5))
        if r: x[:,:,2]=np.roll(x[:,:,2],r*3,1)
        im=Image.fromarray(x[:,:,::-1]); d=ImageDraw.Draw(im); p=min(1,f/.14); d.multiline_text((W/2,880),'TRES NOCHES\nANTES',font=ImageFont.truetype(FF,int(138*(1.3-.3*p))),fill=(255,214,40),stroke_width=14,stroke_fill='black',anchor='mm',align='center'); return im
    if n=='@foto':
        p=1-(1-min(1,f/.75))**3; q=np.clip((t-e('16')-.2)/.28,0,1); q=q*q*(3-2*q); z=1.18+1.15*q; return pon_carta(FRENTE,W/2-185*z*q,2500-(2500-900)*p-395*z*q+120*q,z,-38+32*p+6*q)
    u=np.clip((f-.12)/.42,0,1); an=np.cos(np.pi*u); k=f-.55; sa=rng.normal(0,14*np.exp(-k*6),2) if k>0 else (0,0); return pon_carta(FRENTE if an>0 else ATRAS,W/2+sa[0],900+sa[1],1.18+.08*max(0,k),-4,max(.03,abs(an)))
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
            if n=='ventana' and t-v0<.35 and t>=v0: x=np.clip(x*(t-v0)/.35,0,255).astype(np.uint8)
            if K[n].get('luz'): x=np.clip(x.astype(np.float32)*K[n]['luz']+4,0,255).astype(np.uint8)
            ult=x; im=Image.fromarray(x[:,:,::-1])
        im=texto(im,t)
    else:
        f=t-CORTE; im=Image.new('RGB',(W,H),(6,6,10)); d=ImageDraw.Draw(im)
        if f>.35: p=min(1,(f-.35)/.14); d.multiline_text((W/2,800),'¿QUÉ ESCONDE\nDON PATO?',font=ImageFont.truetype(FF,int(126*(1.3-.3*p))),fill='white',stroke_width=10,stroke_fill='black',anchor='mm',align='center',spacing=4)
        if f>.9:
            ft=ImageFont.truetype(FF,92); w=d.textlength('PARTE 2',font=ft); d.rounded_rectangle((W/2-w/2-50,1040,W/2+w/2+50,1190),40,fill=(255,214,40)); d.text((W/2,1115),'PARTE 2',font=ft,fill='black',anchor='mm')
    if SOLO is None or q in SOLO: pr.stdin.write(np.asarray(im)[:,:,::-1].tobytes())
pr.stdin.close(); pr.wait(); print(OUT)
