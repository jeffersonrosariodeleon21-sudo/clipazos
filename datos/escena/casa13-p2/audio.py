import json,subprocess,numpy as np,soundfile as sf,tinysoundfont as tsf
SR=48000; V='/home/claude/vid/voz/r3/'; rng=np.random.default_rng(5)
G=[('01','01_tato_2',.15,1.04,1,0),('02','02_pato_1',1.5,1,1,0),('03','03_tato_2',.3,1.08,1,0),('04','04_pato_1',.6,1.02,1,0),('05','05_tato_1',.8,1,1,-2),('06','06_pato_2',.8,.95,1,1),
('07','07_tato_2',3.0,1.15,1,1),('08','08_tato_2',2.1,1.05,1,0),('09','09_vieja_2',1.5,1.06,1.32,-1),('10','10_tato_3',.35,1,1,2),('11','11_vieja_2',.6,1,1.32,-1),('12','12_tato_1',.4,1,1,0),
('13','13_vieja_1',.6,1,1.32,-1),('14','14_tato_1',.9,1,1,0),('15','15_vieja_2',.8,1,1.32,-1),('16','16_tato_1',.9,1,1,0),('17','17_pato_3',1.8,1,1,0),('18','18_vieja_2',.5,1,1.32,0),('19','19_tato_3',1.1,1,1,0)]
X=[];P={};t=0
for i,f,a,vel,tono,vol in G:
    fl='silenceremove=start_periods=1:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_threshold=-42dB,areverse,highpass=f=80,'
    if vel!=1 or tono!=1: fl+=f'rubberband=tempo={vel}:pitch={tono}:formant=preserved:pitchq=quality,'
    fl+='acompressor=threshold=-20dB:ratio=2.5:attack=6:release=120,loudnorm=I=-16:TP=-2'
    if i in('02','04','06'): fl+=',highpass=f=350,lowpass=f=3200,loudnorm=I=-16:TP=-2'
    subprocess.run(['ffmpeg','-v','error','-y','-i',V+f+'.wav','-af',fl,'-ar',str(SR),'-ac','1','y.wav'],check=True)
    x=sf.read('y.wav')[0]*10**(vol/20); t+=a; P[i]=(t,len(x)/SR); X.append(x); t+=len(x)/SR
s=lambda i:P[i][0]; fin=lambda i:sum(P[i]); CORTE=fin('19')+.5; total=CORTE+2.6; N=int(total*SR)
voz=np.zeros(N); seca=np.zeros(N); fx=np.zeros(N)
def pon(m,x,t,g=1):
    a=max(0,int(t*SR)); b=min(N,a+len(x)); m[a:b]+=g*x[:b-a]
def ti(d): return np.arange(int(d*SR))/SR
def eco(x,ds=((.11,.35),(.23,.25),(.41,.16),(.63,.09))):
    y=np.zeros(len(x)+SR); y[:len(x)]=x
    for d,g in ds: k=int(d*SR); y[k:k+len(x)]+=g*x
    return y
for x,(i,*_) in zip(X,G): pon(seca,x,s(i)); pon(voz,eco(x) if i in('09','11','13','15','18') else x,s(i))
def suave(n,k): return np.convolve(n,np.ones(k)/k,'same')
def viento(d): q=ti(d); n=suave(rng.standard_normal(len(q)),60); return n*(.5+.5*np.sin(2*np.pi*.23*q+1)*np.sin(2*np.pi*.11*q))*np.minimum(1,q/.4)*np.minimum(1,(d-q)/.4)*2.2
def grillos(d): q=ti(d); return np.sin(2*np.pi*4300*q)*(np.sin(2*np.pi*31*q)>0)*((q%.62)<.26)*.07*np.minimum(1,(d-q)/.1)
def motor(d,f0,f1):
    q=ti(d); ph=np.cumsum(np.linspace(f0,f1,len(q)))/SR; y=np.exp(-(ph%1)*7)*(1+.5*(np.floor(ph)%2)); y-=suave(y,400); return np.tanh(1.8*(y+rng.standard_normal(len(q))*np.exp(-(ph%1)*9)*.2))*np.minimum(1,q/.1)*np.minimum(1,(d-q)/.25)
def puerta(d=1.0):   # chirrido
    q=ti(d); f=180+120*np.sin(2*np.pi*.9*q)+rng.standard_normal(len(q)).cumsum()*.02; ph=np.cumsum(f)/SR; return np.tanh(3*np.sin(2*np.pi*ph)*np.sin(2*np.pi*ph*5.1))*((ph%1)<.35)*np.sin(np.pi*q/d)*.6
def golpe(f=55,d=1.4): q=ti(d); return np.sin(2*np.pi*(f*q+18*(1-np.exp(-q*14))/14))*np.exp(-q*3.2)+rng.standard_normal(len(q))*np.exp(-q*45)*.4
def vela(): q=ti(.5); return suave(rng.standard_normal(len(q)),8)*np.exp(-q*9)*np.minimum(1,q/.02)*2
def papel(d=.7): q=ti(d); n=rng.standard_normal(len(q)); return (n-suave(n,5))*np.sin(np.pi*q/d)**.6*(.6+.4*np.sin(2*np.pi*13*q))*.5
def rebobina(d=.55): q=ti(d); return np.sin(2*np.pi*np.cumsum(np.linspace(300,2600,len(q)))/SR)*(np.sin(2*np.pi*28*q)>-.2)*np.sin(np.pi*q/d)*.5
def timbre(d=1.0): q=ti(d); return (np.sin(2*np.pi*1180*q)+np.sin(2*np.pi*1420*q)+.5*np.sin(2*np.pi*2710*q))*(.5+.5*np.sign(np.sin(2*np.pi*21*q)))*np.minimum(1,(d-q)/.12)*.35
def tension(d,a=110,b=220):
    q=ti(d); y=sum(np.sin(2*np.pi*np.cumsum(np.linspace(a,b,len(q))*k)/SR+k) for k in(1,1.06,1.5,2.01)); return y*(q/d)**2*.22
def toc(): q=ti(.16); return np.sin(2*np.pi*95*q)*np.exp(-q*34)+rng.standard_normal(len(q))*np.exp(-q*120)*.35
def mastica(d=.9): q=ti(d); n=rng.standard_normal(len(q)); return (n-suave(n,9))*(np.sin(2*np.pi*3.2*q)>.3)*.5
pon(fx,grillos(fin('01')+.3),0,.6); pon(fx,golpe(50,.9),fin('01')+.15,.6); pon(fx,timbre(.55),fin('01')+.75,.28)
pon(fx,viento(s('08')-s('02')),s('02'),.14); pon(fx,grillos(s('06')-s('02')),s('02'),.7)
pon(fx,golpe(60,.9),s('04')-.35,.4); c0=fin('06')+.25; pon(fx,tension(.6,90,320),c0-.1,.5); g0=c0+.55; pon(fx,golpe(42,1.8),g0,.9)
for k in range(5): pon(fx,toc(),s('07')-.75+k*.16,.8)
for k in range(4): pon(fx,toc(),s('07')+1.1+k*.17,.5)
p0=fin('07')+.25; pon(fx,puerta(1.5),p0,.22); pon(fx,golpe(45),p0+1.3,.4)
i0=s('09')-.9; pon(fx,puerta(.8),i0,.12); pon(fx,golpe(48),i0+.3,.4)
pon(fx,golpe(60,.7),fin('09')+.05,.5); pon(fx,mastica(.75),fin('13')+.1,.5); pon(fx,mastica(.5),fin('14')+.1,.4)
t0=fin('16')+.35
for k in range(3): pon(fx,toc(),t0+k*.28,1.0)
pon(fx,golpe(44,1.6),t0+.9,.5); pon(fx,golpe(38,2.2),CORTE,.95)
sy=tsf.Synth(samplerate=SR); sfi=sy.sfload('/usr/share/sounds/sf2/TimGM6mb.sf2')
for c,b,p in((9,128,0),(1,0,45),(2,0,48),(3,0,32),(4,0,11),(5,0,70)): sy.program_select(c,sfi,b,p,c==9)
ev=[]
AR=[[57,60,64,68],[56,59,62,65]]   # la menor con séptima mayor / disminuido: misterio de comedia
def pizz(a,b,bpm,vol=62,caja=False):
    B=60/bpm;k=0
    while a+k*B/2<b-.05:
        q=a+k*B/2;m=k%16;ac=AR[(k//8)%2]; n=[0,2,1,3,2,1,3,2][m%8]
        if m%2==0 or m in(3,7,11): ev.append((q,1,ac[n]+(12 if m>=8 else 0),vol,.12))
        if m%4==0: ev.append((q,3,ac[0]-24 if m%8==0 else ac[2]-24,vol+18,.3))
        if caja:
            if m%4==2: ev.append((q,9,37,48,.05))
            if m%2==1: ev.append((q,9,70,32,.05))
        if m%8==0: ev.append((q,5,ac[0]-12,46,B*1.2))
        k+=1
def cuerdas(a,b,notas,vol=40): 
    for n in notas: ev.append((a,2,n,vol,b-a))
cuerdas(0,fin('01')+.1,(45,52,57,60),46)
pizz(s('02')-.3,fin('03')+.1,104,58); cuerdas(s('04')-.4,g0,(45,51,57),46); cuerdas(g0,s('07')-.9,(38,44,50,56),56)
pizz(s('07')-.4,fin('07')+.1,160,68,True); cuerdas(p0,s('08')-.1,(41,47,53),44); pizz(s('08')-.05,fin('08')+.1,112,62)
cuerdas(i0,s('10')-.05,(45,48,54,57),42); pizz(s('10')-.02,fin('10')+.1,140,66); cuerdas(s('11')-.3,s('14')-.4,(44,50,56),42)
for a_,n in((s('09')-.5,80),(s('11')-.4,81),(s('15')-.4,80)): ev+=[(a_,4,n,56,.5),(a_+.22,4,n+1,48,.6)]
for j,n in enumerate((64,63,57)): ev.append((fin('14')+.15+j*.13,1,n,78,.15))
pizz(s('16')-.05,fin('16')+.1,96,62); cuerdas(t0+.9,s('19')-.1,(36,42,48,54),54); pizz(s('19')-.05,fin('19'),84,60)
for j,n in enumerate((57,60,63,68)): ev.append((CORTE+.9+j*.2,4,n+12,66,.9))
seq=sorted([(q,1,c,n,v) for q,c,n,v,d in ev]+[(q+d,0,c,n,0) for q,c,n,v,d in ev]);p=0;bl=[]
def gen(m):
    if m>0: bl.append(np.frombuffer(bytes(sy.generate(m)),dtype=np.float32).reshape(-1,2).mean(1).copy())
for q,on,c,n,v in seq:
    m=min(N,int(q*SR)); gen(m-p); p=max(p,m); (sy.noteon(c,n,v) if on else sy.noteoff(c,n))
gen(N-p); mus=np.concatenate(bl)[:N]; mus/=np.abs(mus).max()
k=int(.12*SR); env=suave(np.abs(voz),k); duck=suave(1-.45*np.clip(env/.04,0,1),int(.08*SR)); mm=mus*.6*duck; ff=fx*.7*(.5+.5*duck)
sf.write('voz.wav',seca,SR); json.dump(dict(pos=P,corte=CORTE,total=total,giro=c0,golpe=g0,puerta=p0,dentro=i0,toc=t0),open('pos.json','w')); sf.write('esc.wav',np.tanh(voz+mm+ff),SR)
subprocess.run(['ffmpeg','-v','error','-y','-i','esc.wav','-af',f'loudnorm=I=-14.5:TP=-2:LRA=9,alimiter=limit=0.84:level=disabled,afade=t=out:st={total-.4}:d=0.4','-ar','48000','mezcla.wav'],check=True)
h=env>.03; r=lambda x:20*np.log10(np.sqrt((x[h]**2).mean())+1e-9); print('total',round(total,1),'voz/música',round(r(voz)-r(mm),1),'voz/efectos',round(r(voz)-r(ff),1)); print({i:(round(a,2),round(a+d,2)) for i,(a,d) in P.items()})
