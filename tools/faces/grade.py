import numpy as np,os,sys
from PIL import Image,ImageFilter
R='out/';O='../../frontend/assets/'
def g(src,dst,seed,sat=.5,gain=1.0):
    im=Image.open(src).convert('RGB');a=np.asarray(im,float)/255;bl=np.asarray(im.filter(ImageFilter.GaussianBlur(9)),float)/255
    a=a+.18*np.clip(bl-.25,0,1);l=(a@[.3,.59,.11])[...,None];a=l+(a-l)*sat
    a=np.clip((a-.055)*1.28*gain,0,1);a=a*a*(3-2*a)*.45+a*.55
    h,w=l.shape[:2];y,x=np.mgrid[-1:1:h*1j,-1:1:w*1j];a*=(1-.42*np.clip((x**2*.8+y**2*.6),0,1.3))[...,None]
    r=np.random.default_rng(seed).normal(0,1,(h,w));a+=(r*.016)[...,None];a=a*[.97,1,1.0]
    Image.fromarray((np.clip(a,0,1)*255).astype('uint8')).save(dst,quality=86,progressive=True)
for i in range(1,21):
    if os.path.exists(R+f'raw{i}.png') and os.path.getmtime(R+f'raw{i}.png')>os.path.getmtime(R+'run.py'): g(R+f'raw{i}.png',O+f'{i}.jpg',i,gain={5:1.7,12:1.6,19:1.5,8:1.35,14:1.4,6:1.35,11:1.3,2:1.25}.get(i,1.1))
if os.path.exists(R+'hero.png'): g(R+'hero.png',O+'hero.jpg',99,.95,1.12)
print(sorted(os.listdir(O)))
