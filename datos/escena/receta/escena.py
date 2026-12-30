# Escena por líneas: la voz manda y la música la sigue
import sys,json,subprocess,numpy as np,soundfile as sf,tinysoundfont as tsf
D,OUT=sys.argv[1:3]; G=json.load(open(sys.argv[3])); SR=48000
# G: lista de {f, antes(s), vel, tono, vol, eq, tempo-tag}
rng=np.random.default_rng(3); x_=[]; t=.15; pos=[]
for l in G:
    fl='silenceremove=start_periods=1:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_threshold=-42dB,areverse,highpass=f=80,'
    if l.get('vel',1)!=1 or l.get('tono',1)!=1: fl+=f"rubberband=tempo={l.get('vel',1)}:pitch={l.get('tono',1)}:formant=shifted:pitchq=quality,"
    fl+=l.get('eq','anull')+',acompressor=threshold=-20dB:ratio=2.5:attack=6:release=120,loudnorm=I=-16:TP=-2'
    subprocess.run(['ffmpeg','-v','error','-y','-i',f"{D}/{l['f']}",'-af',fl,'-ar',str(SR),'-ac','1','y.wav'],check=True)
    x=sf.read('y.wav')[0]*10**(l.get('vol',0)/20); t+=l['antes']; pos.append((t,len(x)/SR)); x_.append(x); t+=len(x)/SR
total=t+1.6; N=int(total*SR); voz=np.zeros(N); fx=np.zeros(N)
def pon(m,x,t,g=1):
    a=int(t*SR); b=min(N,a+len(x))
    if a<N and a>=0: m[a:b]+=g*x[:b-a]
for x,(a,d) in zip(x_,pos): pon(voz,x,a)
def ti(d): return np.arange(int(d*SR))/SR
def silbido(d,f0,f1): q=ti(d); return np.sin(2*np.pi*np.cumsum(np.linspace(f0,f1,len(q)))/SR)*np.sin(np.pi*q/d)
def vuelo(d=.45): # chancla dando vueltas en el aire
    q=ti(d); n=rng.standard_normal(len(q)); n=np.convolve(n,np.ones(6)/6,'same'); return n*(.5+.5*np.sin(2*np.pi*17*q))*np.linspace(.1,1,len(q))*.8
def golpe(): q=ti(.3); return (rng.standard_normal(len(q))*np.exp(-q*55)*1.1+np.sin(2*np.pi*170*q)*np.exp(-q*26)*.9)
def grillo(d):
    q=ti(d); return np.sin(2*np.pi*4300*q)*(np.sin(2*np.pi*31*q)>0)*((q%.55)<.24)*.10
def fin(i): return pos[i][0]+pos[i][1]
J={l['id']:i for i,l in enumerate(G)}
i=J['10']; pon(fx,grillo(pos[i][0]-fin(i-1)-.1),fin(i-1)+.05)      # silencio antes de "Felicidades"
i=J['12']; a=pos[i][0]; pon(fx,vuelo(),a-.62,.55); pon(fx,golpe(),a-.18,.75)  # chancla y ¡pum!
for k in('03','08'): i=J[k]; pon(fx,silbido(.38,500,1250),pos[i][0]-.42,.10)
# música
sy=tsf.Synth(samplerate=SR); s=sy.sfload('/usr/share/sounds/sf2/TimGM6mb.sf2')
for c,b,p in((9,128,0),(1,0,45),(2,0,58),(3,0,32)): sy.program_select(c,s,b,p,c==9)
ev=[]
def tramo(a,b,bpm,tipo):
    B=60/bpm; k=0
    while a+k*B/4<b-.03:
        q=a+k*B/4; m=k%16
        if tipo=='mama':   # rápido, tambora y güira
            if m%4==0: ev.append((q,9,36,96,.1))
            if m in(3,6,11,14): ev.append((q,9,64 if m in(3,11) else 63,84,.1)); 
            if m%2==0: ev.append((q,9,70,52,.05))
            if m in(0,6,8,14): ev.append((q,3,[45,52,48,52][(0,6,8,14).index(m)],96,.15))
            if m in(2,6,10,14): ev.append((q,1,[69,72,76,72][(2,6,10,14).index(m)],62,.1))
        elif tipo=='lento':  # tuba caminando de puntillas, bien despacio
            if m%4==0: ev.append((q,2,[33,40,36,40][m//4],78,.32))
            if m%4==2: ev.append((q,1,[57,60,64,60][m//4],58,.15)); ev.append((q,9,76,40,.05))
        k+=1
TIP={'01':('mama',126),'02':('lento',66),'04':('mama',126),'05':('lento',60),'06':('mama',130),'07':('lento',56),'09':('mama',136),'12':('mama',168)}
for k,(tp,bpm) in TIP.items():
    i=J[k]; a=pos[i][0]-(.05 if k!='12' else 0); b=fin(i)+(.12 if tp=='mama' else .25)
    if k=='12': b=fin(i)+.1
    tramo(a,b,bpm,tp)
e=fin(J['12'])+.18; ev+=[(e,9,36,118,.1),(e,9,38,112,.1),(e,9,49,80,1),(e,3,33,110,.6),(e,1,69,90,.5),(e,1,57,90,.5)]
seq=sorted([(q,1,c,n,v) for q,c,n,v,d in ev]+[(q+d,0,c,n,0) for q,c,n,v,d in ev]); p=0; bl=[]
def gen(m):
    if m>0: bl.append(np.frombuffer(bytes(sy.generate(m)),dtype=np.float32).reshape(-1,2).mean(1).copy())
for q,on,c,n,v in seq:
    m=min(N,int(q*SR)); gen(m-p); p=max(p,m); (sy.noteon(c,n,v) if on else sy.noteoff(c,n))
gen(N-p); mus=np.concatenate(bl)[:N]; mus/=np.abs(mus).max()
k=int(.12*SR); env=np.convolve(np.abs(voz),np.ones(k)/k,'same'); duck=1-.5*np.clip(env/.04,0,1); k=int(.08*SR); duck=np.convolve(duck,np.ones(k)/k,'same')
sf.write('voz.wav',voz,SR); json.dump([(l['id'],a,d) for l,(a,d) in zip(G,pos)],open('pos.json','w'))
sf.write('esc.wav',np.tanh(voz+mus*.42*duck+fx*.6),SR)
subprocess.run(['ffmpeg','-v','error','-y','-i','esc.wav','-af','volume=2.5dB,alimiter=limit=0.86,afade=t=out:st=%.2f:d=0.5'%(total-.5),'-ar','48000','-b:a','192k',OUT],check=True)
h=env>.03; print(OUT,round(total,1),'s; voz sobre música %.1f dB'%(20*np.log10(np.sqrt((voz[h]**2).mean())/np.sqrt(((mus*.42*duck)[h]**2).mean()))))
print([(l['id'],round(a,1),round(d,1)) for l,(a,d) in zip(G,pos)])
