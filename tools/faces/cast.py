S=dict(pale=(.62,.40,.30),fair=(.55,.33,.23),olive=(.42,.25,.155),tan=(.33,.18,.105),brown=(.17,.082,.045),deep=(.085,.040,.023))
H=dict(black=(.008,.007,.007),dark=(.022,.013,.008),brown=(.055,.030,.016),red=(.20,.050,.016),blond=(.34,.22,.10),gray=(.23,.23,.23),white=(.55,.54,.52))
I=dict(Blue=(.10,.22,.32),Green=(.08,.16,.08),Brown=(.06,.028,.012),Gray=(.16,.20,.22),Hazel=(.13,.085,.03))
cau={'caucasian':1};afr={'african':1};asi={'asian':1}
def P(id,f,mix,skin,hair,style,iris,**k): return dict(seed=100+id*7,f=f,mix=mix,skin=S[skin],hair=H[hair],style=style,iris=I[iris],**k)
T=lambda **k:{a.replace('__','/').replace('_','-'):b for a,b in k.items()}
lip={'mouth/mouth-scale-vert-incr':.3}
CAST={
1:P(1,0,cau,'fair','brown','short','Hazel',beard='stubble',wt=.1,old=.25,light='side',ls=1,turn=20,red=1,brow=1.2,t={'chin/chin-prominent-incr':.5,'head/head-rectangular':.6}),
2:P(2,1,cau,'pale','blond','long','Blue',len=1.5,light='rim',ls=-1,turn=-24,old=.1,wt=-.3,brow=.7,browc=H['brown'],t={'cheek/@':0}),
3:P(3,0,cau,'fair','gray','slick','Brown',len=.5,light='top',ls=1,turn=12,old=.7,wt=.6,line=.12,t={'neck/neck-double-incr':.5,'nose/nose-volume-incr':.6}),
4:P(4,0,cau,'pale','red','short','Green',len=.30,sides=.045,beard='short',light='side',ls=-1,turn=-16,old=.45,wt=-.4,freckle=.4,fill=26,back=150,t={'nose/nose-hump-incr':.5}),
5:P(5,1,afr,'deep','black','bun','Brown',light='side',ls=1,turn=26,old=.15,brow=.9,t={}),
6:P(6,0,cau,'fair','brown','buzz','Blue',hood=1,beard='full',light='top',ls=-1,turn=-8,old=.4,wt=.5,brow=1.3,tilt=9,t={'forehead/forehead-trans-forward':.4}),
7:P(7,1,cau,'olive','white','slick','Gray',len=.4,light='low',ls=1,turn=14,old=1,wt=-.3,brow=.6,t={'head/head-age-incr':.6}),
8:P(8,0,afr,'brown','black','buzz','Brown',beard='mustache',light='rim',ls=1,turn=22,old=.3,wt=.1,brow=1.1,red=1,t={'head/head-square':.5}),
9:P(9,1,cau,'olive','dark','long','Green',len=2.6,light='side',ls=-1,turn=-20,old=.35,wt=-.5,brow=.9,part=-1,t={'nose/nose-hump-incr':.4,'cheek/l-cheek-bones-incr':.6,'cheek/r-cheek-bones-incr':.6}),
10:P(10,0,{'asian':.8,'caucasian':.2},'tan','black','short','Brown',len=.4,light='rim',ls=-1,turn=-14,old=.05,brow=1.1,t={}),
11:P(11,1,asi,'olive','black','long','Brown',len=2.4,light='top',ls=1,turn=18,old=.1,wt=-.3,brow=.8,t={}),
12:P(12,0,afr,'deep','black','bald','Brown',light='side',ls=-1,turn=-22,old=.6,wt=.2,brow=1,t={'head/head-oval':.5}),
13:P(13,0,cau,'fair','brown','buzz','Blue',hood=1,beard='short',light='side',ls=1,turn=16,old=.2,wt=.6,brow=1.2,tilt=6,t={'nose/nose-compression-compress':.5}),
14:P(14,1,afr,'brown','black','curly','Brown',len=.34,light='rim',ls=1,turn=20,old=.4,wt=.2,brow=.8,red=1,t={}),
15:P(15,0,cau,'olive','gray','long','Blue',len=1.9,beard='stubble',light='low',ls=-1,turn=-12,old=.65,wt=-.5,brow=1.3,t={'cheek/l-cheek-inner-decr':.7,'cheek/r-cheek-inner-decr':.7}),
16:P(16,1,cau,'pale','red','long','Green',len=2.7,wave=.02,light='side',ls=1,turn=24,old=0,wt=-.2,brow=.8,freckle=.35,red=1,t={}),
17:P(17,0,{'caucasian':.6,'asian':.4},'tan','dark','short','Gray',len=.22,beard='stubble',light='rim',ls=-1,turn=-26,old=.2,wt=.1,brow=1.4,t={'chin/chin-width-incr':.6,'forehead/forehead-trans-forward':.5}),
18:P(18,1,cau,'pale','gray','bun','Blue',light='top',ls=-1,turn=-10,old=.95,wt=.3,brow=.6,t={}),
19:P(19,0,{'african':.7,'caucasian':.3},'brown','black','short','Brown',len=.12,beard='stubble',light='side',ls=1,turn=14,old=.05,brow=1.2,t={'head/head-invertedtriangular':.5}),
20:P(20,0,cau,'pale','blond','slick','Blue',len=.6,light='rim',ls=1,turn=18,old=.35,wt=-.5,brow=.8,browc=H['brown'],t={'nose/nose-scale-vert-incr':.6,'head/head-scale-vert-incr':.4}),
}
CAST[2]['t']={'cheek/l-cheek-bones-incr':.5,'cheek/r-cheek-bones-incr':.5}

CAST[0]=P(40,0,cau,'fair','dark','buzz','Gray',hood=1,light='rim',ls=1,turn=-16,old=.3,wt=0,tilt=7,brow=1.2,red=1,fill=3,t={'chin/chin-prominent-incr':.5})

UNKNOWN={
'm':P(61,0,{'caucasian':.4,'african':.3,'asian':.3},'tan','black','short','Brown',len=.3,light='sil',ls=1,turn=8,old=.3,fill=0,t={}),
'f':P(62,1,{'caucasian':.4,'african':.3,'asian':.3},'tan','black','long','Brown',len=1.9,light='sil',ls=-1,turn=-8,old=.3,fill=0,t={}),
'x':P(63,0,{'caucasian':.4,'african':.3,'asian':.3},'tan','black','buzz','Brown',hood=1,light='sil',ls=1,turn=4,old=.3,fill=0,t={}),
}
