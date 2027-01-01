import sys,json,subprocess,numpy as np,soundfile as sf
import tinysoundfont as tsf
SR=48000; V='/home/claude/vid/voz/r/'; rng=np.random.default_rng(3)
# id, archivo, silencio antes, vel, vol
G=[('01','galan_01_v2_2',.12,1.08,0),('02','pato_02_v1_2',.28,1.10,.5),('03','galan_03_v2_2',.25,1.12,1),('04','galan_04_v2_2',1.05,1,-5),('05','pato_05_v1_2',1.15,1.05,1.5),('06','galan_06_v2_2',.45,1.22,2)]
X=[];pos=[];t=0
for i,f,a,vel,vol in G:
    fl='silenceremove=start_periods=1:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_threshold=-42dB,areverse,highpass=f=80,'
    if vel!=1: fl+=f'rubberband=tempo={vel}:formant=preserved:pitchq=quality,'
    fl+='acompressor=threshold=-20dB:ratio=2.5:attack=6:release=120,loudnorm=I=-16:TP=-2'
    subprocess.run(['ffmpeg','-v','error','-y','-i',V+f+'.wav','-af',fl,'-ar',str(SR),'-ac','1','y.wav'],check=True)
    x=sf.read('y.wav')[0]*10**(vol/20); t+=a; pos.append((i,t,len(x)/SR)); X.append(x); t+=len(x)/SR
P={i:(a,d) for i,a,d in pos}; fin=lambda i:sum(P[i]); CORTE=fin('06')+.25; total=CORTE+2.3; N=int(total*SR)
voz=np.zeros(N); fx=np.zeros(N)
def pon(m,x,t,g=1):
    a=max(0,int(t*SR)); b=min(N,a+len(x)); m[a:b]+=g*x[:b-a]
for x,(i,a,d) in zip(X,pos): pon(voz,x,a)
def ti(d): return np.arange(int(d*SR))/SR
def motor(d,f0,f1,r=.25):   # explosiones de un motor de 2 tiempos
    q=ti(d); f=np.linspace(f0,f1,len(q))*(1+.03*np.sin(2*np.pi*6*q)); ph=np.cumsum(f)/SR; s=np.exp(-(ph%1)*7)*(1+.5*(np.floor(ph)%2))
    s=s-np.convolve(s,np.ones(400)/400,'same'); n=rng.standard_normal(len(q))*np.exp(-(ph%1)*9)*r; y=np.tanh(1.8*(s+n)); e=np.minimum(1,q/.05)*np.minimum(1,(d-q)/.08); return y*e
def silbido(d,a,b): q=ti(d); return np.sin(2*np.pi*np.cumsum(np.linspace(a,b,len(q)))/SR)*np.sin(np.pi*q/d)
def choque():
    q=ti(1.3); n=rng.standard_normal(len(q)); return n*np.exp(-q*7)*.8+np.sin(2*np.pi*60*q)*np.exp(-q*9)+sum(np.sin(2*np.pi*f*q)*np.exp(-q*5)*.16 for f in(823,1290,1877,2640))
a4=fin('04'); pon(fx,motor(.16,26,20),a4+.25,.35); pon(fx,motor(.16,28,20),a4+.50,.38)      # prende a patadas
pon(fx,motor(.42,35,120),a4+.74,.5); pon(fx,motor(P['05'][1]+.45,95,110),a4+1.14,.26)
pon(fx,motor(CORTE-fin('05'),120,190),fin('05'),.30); pon(fx,silbido(.5,1700,500),CORTE-.45,.12); pon(fx,choque(),CORTE,.75)
pon(fx,silbido(.28,500,1300),a4-P['04'][1]-.55,.10)
sy=tsf.Synth(samplerate=SR); s=sy.sfload('/usr/share/sounds/sf2/TimGM6mb.sf2')
for c,b,p in((9,128,0),(1,0,21),(2,0,24),(3,0,33)): sy.program_select(c,s,b,p,c==9)
ev=[]
def tramo(a,b,bpm,tipo):
    B=60/bpm;k=0
    while a+k*B/4<b-.03:
        q=a+k*B/4;m=k%16;ac=(k//16)%2; r=[45,40][ac]
        if tipo=='dembow':
            if m%4==0: ev.append((q,9,36,104,.1))
            if m in(3,6,11,14): ev.append((q,9,38,78,.1))
            if m%2==0: ev.append((q,9,42,46,.05))
            if m in(0,3,6,8,11,14): ev.append((q,3,r-12 if m in(0,8) else r,92,.14))
            if m in(2,5,10,13): 
                for n in([57,60,64] if ac==0 else [56,59,64]): ev.append((q,2,n+12,50,.09))
        if tipo=='loco':   # merengue a mil
            if m%4==0: ev.append((q,9,36,104,.1))
            if m in(3,6,7,11,14,15): ev.append((q,9,64 if m<8 else 63,90,.1))
            ev.append((q,9,70,56,.04))
            if m in(0,4,8,12): ev.append((q,3,r-12 if m%8==0 else r-5,100,.14))
            ev.append((q,1,([69,72,76,72] if ac==0 else [68,71,76,71])[m%4]+(12 if m>7 else 0),66,.08))
        k+=1
tramo(0,P['04'][0]-.62,96,'dembow'); tramo(fin('05')-.05,CORTE,160,'loco')
q=CORTE+.95
for j,n in enumerate((69,68,67)): ev.append((q+j*.26,1,n,80,.24 if j<2 else .5))
seq=sorted([(q,1,c,n,v) for q,c,n,v,d in ev]+[(q+d,0,c,n,0) for q,c,n,v,d in ev]);p=0;bl=[]
def gen(m):
    if m>0: bl.append(np.frombuffer(bytes(sy.generate(m)),dtype=np.float32).reshape(-1,2).mean(1).copy())
for q,on,c,n,v in seq:
    m=min(N,int(q*SR)); gen(m-p); p=max(p,m); (sy.noteon(c,n,v) if on else sy.noteoff(c,n))
gen(N-p); mus=np.concatenate(bl)[:N]; mus/=np.abs(mus).max()
k=int(.12*SR); env=np.convolve(np.abs(voz),np.ones(k)/k,'same'); duck=1-.5*np.clip(env/.04,0,1); k=int(.08*SR); duck=np.convolve(duck,np.ones(k)/k,'same')
sf.write('voz.wav',voz,SR); json.dump(dict(pos=P,corte=CORTE,total=total),open('pos.json','w'))
sf.write('esc.wav',np.tanh(voz+mus*.55*duck+fx*.6*(.45+.55*duck)),SR)
subprocess.run(['ffmpeg','-v','error','-y','-i','esc.wav','-af',f'loudnorm=I=-14:TP=-1.2,afade=t=out:st={total-.3}:d=0.3','-ar','48000','-c:a','pcm_s16le','mezcla.wav'],check=True)
h=env>.03; r=lambda x:20*np.log10(np.sqrt((x[h]**2).mean())+1e-9); print(P,'corte',round(CORTE,2),'total',round(total,2)); print('voz/musica dB',round(r(voz)-r(mus*.55*duck),1),'voz/efectos',round(r(voz)-r(fx*.6*(.45+.55*duck)),1))
