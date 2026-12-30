import json,sys,os,subprocess,cv2,numpy as np,soundfile as sf
from PIL import Image,ImageDraw,ImageFont
CL,OUT=sys.argv[1:3]; W,H,FPS=1080,1920,30
pos={i:(a,d) for i,a,d in json.load(open('pos.json'))}; v,sr=sf.read('voz.wav'); total=len(v)/sr
k=int(.02*sr); env=np.convolve(np.abs(v),np.ones(k)/k,'same')
def tramos(a,b,gap=.13):
    on=env[int(a*sr):int(b*sr):240]>.012; seg=[]
    for i,o in enumerate(on):
        q=a+i*240/sr
        if o:
            if seg and q-seg[-1][1]<gap: seg[-1][1]=q
            else: seg.append([q,q])
    return [s for s in seg if s[1]-s[0]>.07]
TXT={'01':('M','¡Muchacho! ¡Baja a botar la basura!'),'02':('P','Ya... voy... mai.'),'04':('M','¿Y la basura?'),'05':('P','Toy... bajando... mai.'),
'06':('M','¡Pero tú baja de esa mata una vez a la semana, y es a hacer pupú!'),'07':('P','Y eso... cansa... mai.'),
'09':('M','¡El camión se fue! ¡El chofer te esperó tanto, que se casó y tuvo dos muchachos!'),'10':('P','Felicidades.'),'11':('B','Deja que yo me quite la chancla.'),
'12':('R','¡Ya la boté, mai, ya la boté, ya la boté! ¡Bendición, mai!')}
def tiempos(i,tx):
    a,d=pos[i]; seg=tramos(a,a+d); w=tx.split()
    if '...' in tx:
        g=[x.strip() for x in tx.replace('...','...|').split('|') if x.strip()]
        if len(g)==len(seg): return [(p,s[0],s[1]) for p,s in zip(g,seg)]
    L=sum(s[1]-s[0] for s in seg); pesos=np.array([len(x)+1.2 for x in w]); c=np.concatenate([[0],np.cumsum(pesos)/pesos.sum()*L])
    def real(q):
        for s in seg:
            if q<=s[1]-s[0]+1e-6: return s[0]+q
            q-=s[1]-s[0]
        return seg[-1][1]
    return [(x,real(c[j]+1e-3),real(c[j+1])) for j,x in enumerate(w)]
subs=[]  # (inicio, fin, palabras[(t0,texto)], personaje)
for i,(q,tx) in TXT.items():
    ws=tiempos(i,tx); g=[]
    for j,x in enumerate(ws):
        g.append(x); lar=sum(len(y[0])+1 for y in g)
        if j==len(ws)-1 or lar+len(ws[j+1][0])>17 or x[0][-1] in '!?' or (x[0][-1]==',' and lar>8) or '...' in x[0]:
            subs.append([g[0][1],g[-1][2],g,q]); g=[]
for a,b in zip(subs,subs[1:]): a[1]=min(b[0],a[1]+.2)
subs[-1][1]+=.5
ch=next((x[1] for x in tiempos('09',TXT['09'][1]) if 'chofer' in x[0]),24.4)-.25
s=lambda i:pos[i][0]; e=lambda i:sum(pos[i]); pum=s('12')-.18
C=[(0,s('02')-.12,0,1,'g'),(s('02')-.12,e('02')+.3,3,1,''),(e('02')+.3,s('04')-.1,7,1,''),(s('04')-.1,s('05')-.35,10,1.08,'z'),(s('05')-.35,s('06')-.05,13,1,''),
(s('06')-.05,e('06')+.2,15,1.04,'g'),(e('06')+.2,s('08')-.45,17,1,'z'),(s('08')-.45,s('09')-.08,18,1,''),(s('09')-.08,ch,14,1.05,'g'),(ch,e('09')+.12,21,1,''),
(e('09')+.12,e('10')+.35,23,1,'z'),(e('10')+.35,pum-.46,25,1,'z'),(pum-.46,pum,27,1,''),(pum,pum+2.0,31,1,'g'),(pum+2.0,total,31,1.28,'g')]
print([(round(a,2),round(b,2),n) for a,b,n,_,_ in C])
def cargar(n):
    f=f'{CL}/clip_{n:02d}.mp4'
    if os.path.exists(f):
        c=cv2.VideoCapture(f); r=[]
        while True:
            o,x=c.read()
            if not o: break
            r.append(x)
        return r[{17:42,13:0}.get(n,0):{7:26,14:44}.get(n,999)]
    return [cv2.imread(f'img/plano_{n:02d}.jpg')]
clip={n:cargar(n) for n in {c[2] for c in C}}
F='/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf'
COL={'M':(255,92,168),'P':(120,235,120),'B':(255,70,70),'R':(120,235,120)}
def texto(im,t):
    d=ImageDraw.Draw(im)
    for a,b,g,q in [x for x in subs if x[0]-.03<=t<x[1]][-1:]:
        if True:
            tam={'M':96,'P':88,'B':80,'R':96}[q]; f=ImageFont.truetype(F,tam); lin=[[]]
            for x in g:
                if lin[-1] and d.textlength(' '.join(y[0] for y in lin[-1]+[x]),font=f)>W-190: lin.append([])
                lin[-1].append(x)
            y=1330
            for l in lin:
                x0=(W-d.textlength(' '.join(z[0] for z in l),font=f))/2
                for z in l:
                    if z[1]-.05<=t or q=='P': d.text((x0,y),z[0],font=f,fill=COL[q] if z[1]-.05<=t<z[2]+.05 else 'white',stroke_width=11,stroke_fill='black')
                    x0+=d.textlength(z[0]+' ',font=f)
                y+=tam+22
    for i,tx in (('03','TRES DÍAS\nDESPUÉS'),('08','DOS AÑOS\nDESPUÉS')):
        a=s(i)-.3
        if a<=t<e(i)+.25:
            p=min(1,(t-a)/.16); f=ImageFont.truetype(F,int(136*(1.35-.35*p))); d.multiline_text((W/2,430),tx,font=f,fill=(255,214,40),stroke_width=14,stroke_fill='black',anchor='mm',align='center',spacing=6)
    a=s('06')+1.0
    if a<=t<e('06')+.2:
        f=ImageFont.truetype(F,50); tx='DATO REAL'; w=d.textlength(tx,font=f); d.rounded_rectangle((W/2-w/2-34,250,W/2+w/2+34,334),26,fill=(255,214,40)); d.text((W/2,292),tx,font=f,fill='black',anchor='mm')
    return im
pr=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i','El-perezoso-y-la-basura.mp3','-c:v','libx264','-b:v','7M','-maxrate','10M','-bufsize','14M','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart',OUT],stdin=subprocess.PIPE)
rng=np.random.default_rng(1)
for fr in range(int(total*FPS)):
    t=fr/FPS; a,b,n,zo,mo=next(c for c in C if c[0]<=t<c[1]+1e-6); r=clip[n]; dur=len(r)/24
    q=(t-a)*24*min(1,dur/(b-a)) if mo is not None else 0
    if n==27: q=(t-a)/(b-a)*(len(r)-1)
    i0=min(int(q),len(r)-1); i1=min(i0+1,len(r)-1); x=cv2.addWeighted(r[i0],1-(q-int(q)),r[i1],q-int(q),0) if i1>i0 else r[i0]
    h,w=x.shape[:2]; z=zo*(1+(.07*(t-a)/(b-a) if 'z' in mo else 0)); dx=dy=0
    if 'g' in mo: z*=1.03; dx,dy=rng.normal(0,1.6,2)*min(1,env[min(len(env)-1,int(t*sr))]/.12)*w/576
    esc=max(W/w,H/h)*z; M=np.float32([[esc,0,W/2-esc*(w/2+dx)],[0,esc,H/2-esc*(h*(.5 if zo<1.2 else .42)+dy)]])
    if zo>1.2: M[1,2]=min(0,H*.45-esc*h*.36)
    y=cv2.warpAffine(x,M,(W,H),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_REFLECT)
    y=cv2.addWeighted(y,1.35,cv2.GaussianBlur(y,(0,0),2.2),-.35,0)
    f=t-pum
    if 0<=f<.12: y=cv2.addWeighted(y,1-(1-f/.12)*.9,np.full_like(y,255),(1-f/.12)*.9,0)
    im=texto(Image.fromarray(y[:,:,::-1]),t); pr.stdin.write(np.asarray(im)[:,:,::-1].tobytes())
pr.stdin.close(); pr.wait(); print(OUT,total)
