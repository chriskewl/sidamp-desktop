import sys, numpy as np
def load(p):
    d=np.fromfile(p,dtype=np.uint8).reshape(-1,28); return d
def period(d):
    regs=d[:,:25].astype(np.uint64)
    h=np.zeros(len(d),dtype=np.uint64)
    for i in range(25): h=h*np.uint64(1000003)+regs[:,i]
    N=len(h); L=N//3
    for P in range(30,N-L):
        if np.array_equal(h[N-L-P:N-P],h[N-L:N]):
            diff=np.nonzero(h[:N-P]!=h[P:])[0]
            S=int(diff[-1])+1 if len(diff) else 0
            return S,P
    return None,None
if __name__=='__main__':
    for p in sys.argv[1:]:
        d=load(p); S,P=period(d)
        vol=d[:,24]&15; gates=(d[:,4]&1)|(d[:,11]&1)|(d[:,18]&1)
        # last frame with any gate on
        on=np.nonzero(gates)[0]
        print(p, 'loop start',S,'period',P, 'last gate-on frame',on[-1] if len(on) else None, 'drops',int((d[:,25]!=0).sum()), 'vol set',sorted(set(vol.tolist()))[:6])
