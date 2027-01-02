import cv2,numpy as np
def leer(f):
    c=cv2.VideoCapture(f);r=[]
    while True:
        o,x=c.read()
        if not o: return r
        r.append(x)
def apertura(fr,caja,tipo,V=140):
    """Alto del pico (amarillo/naranja) en la caja de la cara: crece cuando abre."""
    x0,y0,x1,y1=caja; out=[]; prev=None
    for f in fr:
        h=cv2.cvtColor(f[y0:y1,x0:x1],cv2.COLOR_BGR2HSV)
        if tipo=='O':   # patos: cuánto interior de la boca (oscuro o rojo) se ve
            out.append(float((cv2.inRange(h,(0,0,0),(180,255,V))|cv2.inRange(h,(165,110,40),(180,255,255))|cv2.inRange(h,(0,140,40),(4,255,255))).mean())); continue
        m=cv2.inRange(h,(17,120,V),(34,255,255)) if tipo=='G' else cv2.inRange(h,(6,140,V),(20,255,255))
        m=cv2.morphologyEx(m,cv2.MORPH_CLOSE,np.ones((25,9),np.uint8)); n,l,s,c=cv2.connectedComponentsWithStats(m)
        if n<2: out.append(out[-1] if out else 0); continue
        k=1+np.argmax(s[1:,4]); out.append(s[k,3]/max(1,s[k,2]) if tipo=='P' else s[k,3])
    a=np.array(out,float); a=np.convolve(np.pad(a,1,'edge'),[.25,.5,.25],'valid'); lo,hi=np.percentile(a,[8,92]); return np.clip((a-lo)/(hi-lo+1e-6),0,1)
def camino(ap,voz,giro=.9):
    """Qué cuadro mostrar en cada instante para que el pico siga a la voz. Cambiar de dirección cuesta caro: así no tiembla."""
    S,T=len(ap),len(voz); pen={0:.05,1:0,2:.03}; C=np.full((T,2,S),1e9); B=np.zeros((T,2,S,2),int); C[0,0]=(ap-voz[0])**2
    for t in range(1,T):
        for r in (0,1):
            for r0 in (0,1):
                for d in (0,1,2):
                    o=np.full(S,1e9); x=C[t-1,r0]; k=d if r==0 else -d
                    if k>0: o[k:]=x[:S-k]
                    elif k<0: o[:k]=x[-k:]
                    else: o=x.copy()
                    o=o+pen[d]+(giro if r!=r0 else 0); q=o<C[t,r]; C[t,r][q]=o[q]; B[t,r][q]=(k,r0)
            C[t,r]+=(ap-voz[t])**2
    r,s=np.unravel_index(np.argmin(C[-1]),(2,S)); out=[int(s)]
    for t in range(T-1,0,-1): k,r0=B[t,r,s]; s-=k; r=r0; out.append(int(s))
    return out[::-1]
if __name__=='__main__':
    for n,c,t in(('21',(150,150,420,420),'G'),('03',(150,200,480,500),'P'),('07',(150,200,440,420),'G'),('30',(150,200,420,420),'G')):
        fr=leer(f'../c1/clip_{n}.mp4'); a=apertura(fr,c,t); print(n,np.round(a[::4],1)); o=np.argsort(a)
        im=np.hstack([cv2.resize(fr[i][c[1]:c[3],c[0]:c[2]],(170,170)) for i in list(o[:4])+list(o[38:42])+list(o[-4:])]); cv2.imwrite(f'b{n}.jpg',im)
    cv2.imwrite('b.jpg',np.vstack([cv2.imread(f'b{n}.jpg') for n in('21','03','07','30')]))
