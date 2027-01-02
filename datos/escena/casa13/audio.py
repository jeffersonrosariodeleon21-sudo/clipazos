import json,subprocess,numpy as np,soundfile as sf,tinysoundfont as tsf
SR=48000; V='/home/claude/vid/voz/r2/'; rng=np.random.default_rng(5)
G=[('01','01_tato_1',.15,1.08,1,0),('02','02_pato_3',1.35,1.10,1,0),('03','03_tato_1',.25,1.06,1,0),('04','04_pato_3',.7,1.03,1,0),('05','05_tato_3',.35,1,1,0),
('06','06_pato_2',.8,1,1,0),('07','07_tato_1',.65,1,1,-1),('08','08_pato_2',.95,1,1,0),('09','09_tato_2',2.2,1,1,-1),('10','10_tato_1',1.1,1.04,1,-3),('11','11_tato_2',.9,1,1,0),
('12','12_vieja1_1',1.7,.95,1.32,-2),('13','13_tato_2',.7,1,1,0),('14','14_vieja1_2',.9,1,1.32,-2),('15','15_tato_1',.5,1.12,1,1),('16','16_tato_2',2.3,1,1,-1),('17','17_tato_3',.9,1.06,1,1),
('18','18_vieja1_2',.8,.95,1.32,-1),('19','19_pato_1',3.3,.95,1,0)]
X=[];P={};t=0
for i,f,a,vel,tono,vol in G:
    fl='silenceremove=start_periods=1:start_threshold=-42dB,areverse,silenceremove=start_periods=1:start_threshold=-42dB,areverse,highpass=f=80,'
    if vel!=1 or tono!=1: fl+=f'rubberband=tempo={vel}:pitch={tono}:formant=preserved:pitchq=quality,'
    fl+='acompressor=threshold=-20dB:ratio=2.5:attack=6:release=120,loudnorm=I=-16:TP=-2'
    if i=='19': fl+=',highpass=f=350,lowpass=f=3200,loudnorm=I=-16:TP=-2'
    subprocess.run(['ffmpeg','-v','error','-y','-i',V+f+'.wav','-af',fl,'-ar',str(SR),'-ac','1','y.wav'],check=True)
    x=sf.read('y.wav')[0]*10**(vol/20); t+=a; P[i]=(t,len(x)/SR); X.append(x); t+=len(x)/SR
s=lambda i:P[i][0]; fin=lambda i:sum(P[i]); CORTE=fin('19')+.55; total=CORTE+2.6; N=int(total*SR)
voz=np.zeros(N); seca=np.zeros(N); fx=np.zeros(N)
def pon(m,x,t,g=1):
    a=max(0,int(t*SR)); b=min(N,a+len(x)); m[a:b]+=g*x[:b-a]
def ti(d): return np.arange(int(d*SR))/SR
def eco(x,ds=((.11,.35),(.23,.25),(.41,.16),(.63,.09))):
    y=np.zeros(len(x)+SR); y[:len(x)]=x
    for d,g in ds: k=int(d*SR); y[k:k+len(x)]+=g*x
    return y
for x,(i,*_) in zip(X,G): pon(seca,x,s(i)); pon(voz,eco(x) if i in('12','14','18') else x,s(i))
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
pon(fx,motor(fin('01')+.1,75,82),0,.10); pon(fx,grillos(fin('01')),0,.6)
pon(fx,rebobina(),fin('01')+.12,.35); pon(fx,timbre(.7),fin('01')+.72,.25)
pon(fx,golpe(70,.9),s('06')-.45,.35); pon(fx,golpe(50),fin('08')+.15,.45)
c0=fin('08')+.3; pon(fx,viento(total-2.4-c0),c0,.16); pon(fx,grillos(s('11')-c0),c0,.8); pon(fx,motor(1.0,90,45),c0,.16)
pon(fx,puerta(),fin('09')+.1,.16); v0=fin('11')+.65; pon(fx,tension(.65,90,300),v0-.65,.35); pon(fx,vela(),v0,.5); pon(fx,golpe(45),v0,.55)
f0=fin('15')+.35; pon(fx,puerta(.6),f0-.1,.10); pon(fx,papel(),f0+.15,.5); pon(fx,golpe(60,.8),fin('16')+.25,.4)
d0=fin('18')+.35; pon(fx,papel(.35),d0,.5); pon(fx,tension(.5,120,420),d0+.1,.5); pon(fx,golpe(42,1.8),d0+.55,.85)
pon(fx,timbre(.55),d0+1.45,.30); pon(fx,timbre(.55),d0+2.1,.30); pon(fx,golpe(38,2.2),CORTE,.95)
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
cuerdas(0,fin('01')+.1,(45,52,57,60),44); pizz(.1,fin('01')+.1,92,50)
pizz(s('02')-.3,fin('03')+.1,112,66,True); cuerdas(s('04')-.4,fin('04')+.3,(45,51,57),44); pizz(s('05')-.1,s('06')-.5,92,46)
pizz(s('07')-.1,fin('07')+.2,92,46); 
for j,n in enumerate((64,63,57)): ev.append((fin('08')+.12+j*.13,1,n,78,.15))
cuerdas(c0,s('09')-.1,(45,48,54),46); pizz(s('10')-.2,fin('10')+.1,100,56); cuerdas(v0,s('15')-.1,(41,47,53,59),40)
for a,n in((s('12')-.5,80),(s('14')-.6,81),(s('18')-.5,80)): ev+= [(a,4,n,60,.5),(a+.22,4,n+1,52,.6)]
pizz(s('15')-.05,fin('15')+.1,150,66); cuerdas(f0,s('17')-.1,(45,51,57,63),40); pizz(s('17')-.05,fin('17')+.1,126,62); cuerdas(d0+.55,CORTE,(36,42,48,54),58)
for j,n in enumerate((57,60,63,68)): ev.append((CORTE+.9+j*.2,4,n+12,66,.9))
seq=sorted([(q,1,c,n,v) for q,c,n,v,d in ev]+[(q+d,0,c,n,0) for q,c,n,v,d in ev]);p=0;bl=[]
def gen(m):
    if m>0: bl.append(np.frombuffer(bytes(sy.generate(m)),dtype=np.float32).reshape(-1,2).mean(1).copy())
for q,on,c,n,v in seq:
    m=min(N,int(q*SR)); gen(m-p); p=max(p,m); (sy.noteon(c,n,v) if on else sy.noteoff(c,n))
gen(N-p); mus=np.concatenate(bl)[:N]; mus/=np.abs(mus).max()
k=int(.12*SR); env=suave(np.abs(voz),k); duck=suave(1-.45*np.clip(env/.04,0,1),int(.08*SR)); mm=mus*.6*duck; ff=fx*.7*(.5+.5*duck)
sf.write('voz.wav',seca,SR); json.dump(dict(pos=P,corte=CORTE,total=total,vela=v0,foto=f0,detras=d0,casa=c0),open('pos.json','w')); sf.write('esc.wav',np.tanh(voz+mm+ff),SR)
subprocess.run(['ffmpeg','-v','error','-y','-i','esc.wav','-af',f'loudnorm=I=-14:TP=-1.2:LRA=9,afade=t=out:st={total-.4}:d=0.4','-ar','48000','mezcla.wav'],check=True)
h=env>.03; r=lambda x:20*np.log10(np.sqrt((x[h]**2).mean())+1e-9); print('total',round(total,1),'voz/música',round(r(voz)-r(mm),1),'voz/efectos',round(r(voz)-r(ff),1)); print({i:(round(a,2),round(a+d,2)) for i,(a,d) in P.items()})
