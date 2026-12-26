import json,math,numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
w=json.load(open('room/world.json'));r=np.random.default_rng(3);FB='/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf';FR='/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf';f=lambda s,b=0:ImageFont.truetype(FB if b else FR,s)
T=(70,190,205);DT=(24,78,90);R=(255,52,40);IN=(200,225,225)
lines=w.get('lines') or w.get('land') or [];
def world(d,x,y,W,H,lo=(-168,190),la=(-56,78),col=T):
    X=lambda l:x+(l-lo[0])/(lo[1]-lo[0])*W;Y=lambda a:y+(la[1]-a)/(la[1]-la[0])*H
    D=w['dots']
    for i in range(0,len(D),2):
        a,b=X(D[i]/10),Y(D[i+1]/10)
        if x<a<x+W and y<b<y+H: d.ellipse((a-1.6,b-1.6,a+1.6,b+1.6),fill=(38,120,134))
    for k,v in w.items():
        if k=='dots': continue
        S={'us':100}.get(k,10)
        for L in v:
            if not isinstance(L,list): continue
            m=max(abs(q) for q in L);s=100;P=[(X(L[i]/s),Y(L[i+1]/s)) for i in range(0,len(L)-1,2)]
            run=[]
            for p in P+[None]:
                if p and x<=p[0]<=x+W and y<=p[1]<=y+H and (not run or abs(p[0]-run[-1][0])<W*.3): run.append(p)
                else:
                    if len(run)>1: d.line(run,fill=col,width=2)
                    run=[p] if p and x<=p[0]<=x+W and y<=p[1]<=y+H else []
    return X,Y
def arc(d,a,b,h=.22,c=R,wd=4):
    P=[]
    for t in np.linspace(0,1,40): P.append((a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t-abs(b[0]-a[0])*h*4*t*(1-t)))
    d.line(P,fill=c,width=wd)
def mark(d,p,n=3):
    for k in range(n): q=9+k*13;d.ellipse((p[0]-q,p[1]-q,p[0]+q,p[1]+q),outline=R,width=3)
    d.ellipse((p[0]-6,p[1]-6,p[0]+6,p[1]+6),fill=(255,190,180))
def frame(d,b,t): d.rectangle(b,fill=(3,14,18),outline=DT,width=3);d.text((b[0]+16,b[1]+10),t,font=f(30,1),fill=IN)
def rows(d,b,n,c=DT):
    for i in range(n):
        y=b[1]+(b[3]-b[1])*(i+.5)/n;x=b[0]
        while x<b[2]-40: l=int(r.integers(26,120));d.rectangle((x,y-4,min(x+l,b[2]),y+4),fill=c if r.random()>.12 else T);x+=l+16
im=Image.new('RGB',(3400,820),(1,5,7));d=ImageDraw.Draw(im)
faces=['1','14','4','7','17','9','2','12']
frame(d,(10,10,560,540),'Open cases')
for i,n in enumerate(faces):
    p=Image.open(f'../../frontend/assets/{n}.jpg').convert('L').resize((122,152));q=Image.merge('RGB',[p.point(lambda v,k=k:int(min(255,v*1.5)*k)) for k in(.35,.85,.95)]);im.paste(q,(28+(i%4)*132,62+(i//4)*232));rows(d,(28+(i%4)*132,222+(i//4)*232,150+(i%4)*132,274+(i//4)*232),2)
frame(d,(10,555,560,810),'Signals');rows(d,(30,620,540,800),6)
frame(d,(575,10,985,400),'Alerts');rows(d,(595,70,965,390),9,(140,30,26));frame(d,(575,415,985,810),'Unknown')
d.rectangle((640,475,920,795),fill=(38,96,112));d.ellipse((715,520,845,690),fill=(3,8,10));d.pieslice((650,680,910,980),180,360,fill=(3,8,10));d.rectangle((575,798,985,820),fill=(1,5,7))
frame(d,(1000,10,2560,810),'');X,Y=world(d,1010,40,1540,740);C={'dc':(-77,38.9),'reyk':(-21.9,64.1),'lon':(0,51.5),'nai':(36.8,-1.3),'tok':(139.7,35.7),'lim':(-77,-12),'sea':(-122.3,47.6),'syd':(151,-33.8),'mum':(72.8,19)};P={k:(X(a),Y(b)) for k,(a,b) in C.items()}
for a in ('reyk','lon','nai','tok','lim','sea','mum'): arc(d,P[a],P['dc'],.16 if a!='tok' else .12)
for a in ('tok','lim','reyk','nai'): mark(d,P[a])
mark(d,P['dc'],4);d.text((1024,20),'Traffic',font=f(30,1),fill=IN)
frame(d,(2575,10,2985,400),'Network');N=[(2640,110),(2780,90),(2920,120),(2660,250),(2790,220),(2910,270),(2700,350),(2860,350)]
for i in range(8):
    for j in range(i):
        if r.random()<.42: d.line((*N[i],*N[j]),fill=R if r.random()<.2 else DT,width=3)
for p in N: d.ellipse((p[0]-9,p[1]-9,p[0]+9,p[1]+9),outline=IN,width=3,fill=(3,14,18))
frame(d,(2575,415,2985,810),'Recording')
for i in range(62): h=abs(math.sin(i*.33)*math.sin(i*.09+1))*120*r.uniform(.4,1)+4;d.rectangle((2597+i*6,620-h,2600+i*6,620+h),fill=R)
frame(d,(3000,10,3390,810),'Log');rows(d,(3020,70,3370,800),22)
im.save('room/wall.png')
for k in range(4):
    s=Image.new('RGB',(640,400),(2,10,13));e=ImageDraw.Draw(s)
    if k==0: X,Y=world(e,8,30,624,360);arc(e,(X(36),Y(-1)),(X(-77),Y(39)));mark(e,(X(36),Y(-1)))
    if k==1: rows(e,(20,40,620,390),14)
    if k==2:
        for i in range(98): h=abs(math.sin(i*.21)*math.sin(i*.05+1))*130*r.uniform(.4,1)+3;e.rectangle((22+i*6,210-h,25+i*6,210+h),fill=T)
    if k==3: rows(e,(260,40,620,390),12);p=Image.open('../../frontend/assets/9.jpg').convert('L').resize((220,275));s.paste(Image.merge('RGB',[p.point(lambda v,q=q:int(min(255,v*1.5)*q)) for q in(.35,.85,.95)]),(20,50))
    s.save(f'room/s{k}.png')
# our own emblem: a net closing on one point. Not any agency's seal
S=1200;e=Image.new('RGB',(S,S),(9,10,11));d=ImageDraw.Draw(e);c=S/2;M=(196,190,176)
for q,wd in((590,16),(425,8)): d.ellipse((c-q,c-q,c+q,c+q),outline=M,width=wd)
for k in range(24):
    a=k*math.pi/12;d.line((c+math.cos(a)*60,c+math.sin(a)*60,c+math.cos(a)*421,c+math.sin(a)*421),fill=(122,120,112),width=5)
for q in(110,185,265,345):
    P=[]
    for k in range(24):
        a0,a1=k*math.pi/12,(k+1)*math.pi/12
        for t in np.linspace(0,1,8): a=a0+(a1-a0)*t;z=q*(1-.10*math.sin(math.pi*t));P.append((c+math.cos(a)*z,c+math.sin(a)*z))
    d.line(P+[P[0]],fill=(150,147,137),width=6)
d.ellipse((c-46,c-46,c+46,c+46),fill=(200,30,24))
def ring(t,rad,size,start,up=1):
    F=f(size,1);tot=sum(F.getlength(x)+14 for x in t)/rad;a=start-tot/2*up
    global e
    for x in t:
        wd=(F.getlength(x)+14)/rad;a+=wd/2*up;g=Image.new('L',(220,220));ImageDraw.Draw(g).text((110,110),x,font=F,fill=255,anchor='mm');g=g.rotate(-math.degrees(a)-90 if up>0 else -math.degrees(a)+90,resample=Image.BICUBIC);e.paste(M,(int(c+math.cos(a)*rad-110),int(c+math.sin(a)*rad-110)),g);a+=wd/2*up
ring('DRAGNET',508,122,-math.pi/2);ring('CONTROL CENTER',508,72,math.pi/2,-1);e.save('room/emblem.png')
im.resize((1700,410)).save('/tmp/a.png');z=Image.new('RGB',(1700,860));z.paste(Image.open('/tmp/a.png'),(0,0));z.paste(e.resize((440,440)),(0,415))
for k in range(4): z.paste(Image.open(f'room/s{k}.png').resize((300,188)),(460+k*305,430))
z.save('/tmp/a.png')
