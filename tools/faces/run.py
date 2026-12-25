import sys,os;sys.path.insert(0,'.')
from face import *;from cast import CAST
import time
for a in sys.argv[2:]:
    t=time.time();render(CAST[int(a)],f'{os.getcwd()}/out/raw{a}.png',spp=int(sys.argv[1]),W=int(os.environ.get('W',480)),H=int(os.environ.get('W',480))*5//4);print(a,round(time.time()-t),'s',flush=True)

if os.environ.get('HERO'): render(CAST[0],os.getcwd()+'/out/hero.png',W=int(os.environ.get("HW",1500)),H=int(os.environ.get("HW",1500))*9//16,spp=30,hero=True);print('hero done',flush=True)
