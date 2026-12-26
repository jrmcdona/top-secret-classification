import bpy, numpy as np, math, sys, os, functools
from scipy.spatial import cKDTree
WET=.85
D=os.environ.get('MAKEHUMAN','makehuman/makehuman/data')+'/'
V=[];F={};g=None
for l in open(D+'3dobjs/base.obj'):
    if l.startswith('v '): V.append([float(a) for a in l.split()[1:4]])
    elif l.startswith('g '): g=l.split()[1]
    elif l.startswith('f '): F.setdefault(g,[]).append([int(a.split('/')[0])-1 for a in l.split()[1:]])
V=np.array(V)
@functools.lru_cache(None)
def tgt(n):
    a=[l.split() for l in open(D+'targets/'+n+'.target') if l.strip() and l[0]!='#']
    return np.array([int(x[0]) for x in a],int),np.array([[float(y) for y in x[1:4]] for x in a]).reshape(-1,3)
def build(p,rng):
    v=V.copy();S='female' if p['f'] else 'male';old=p.get('old',0)
    def add(n,w):
        if abs(w)>1e-4: i,d=tgt(n); v[i]+=d*w
    for e,w in p['mix'].items():
        add(f'macrodetails/{e}-{S}-young',w*(1-old)); add(f'macrodetails/{e}-{S}-old',w*old)
    wt=p.get('wt',0); m='averagemuscle'
    for age,a in(('young',1-old),('old',old)):
        add(f'macrodetails/universal-{S}-{age}-{m}-averageweight',a*(1-abs(wt)))
        add(f'macrodetails/universal-{S}-{age}-{m}-{"max" if wt>0 else "min"}weight',a*abs(wt))
    for n,w in p.get('t',{}).items():
        if n.startswith('*'): add(n[1:].replace('@','l'),w);add(n[1:].replace('@','r'),w)
        else: add(n,w)
    for n,w in (('eyebrows-left-down',.55),('eyebrows-right-down',.5),('eye-left-slit',.35),('eye-right-slit',.28),('mouth-compression',.35)): add('expression/units/caucasian/'+n,w*p.get('mood',1))
    # small random asymmetry and proportions, so nobody is a template
    for n in ['nose/nose-scale-horiz','nose/nose-scale-vert','nose/nose-hump','mouth/mouth-scale-horiz','chin/chin-width','chin/chin-height','head/head-scale-horiz','nose/nose-point-width']:
        w=rng.normal(0,.28); add(n+('-incr' if w>0 else '-decr'),abs(w))
    for s in 'lr':
        for n in [f'eyes/{s}-eye-height2',f'cheek/{s}-cheek-volume',f'eyes/{s}-eye-bag']:
            w=rng.normal(.0,.22); add(n+('-incr' if w>0 else '-decr'),abs(w))
    return v
B=lambda a:np.stack([a[...,0],-a[...,2],a[...,1]],-1)     # y up -> z up, facing -y
def mesh(name,v,faces,mat,sub=2):
    ids=sorted({i for f in faces for i in f});m={a:b for b,a in enumerate(ids)}
    me=bpy.data.meshes.new(name);me.from_pydata(B(v[ids]).tolist(),[],[[m[i] for i in f] for f in faces]);me.materials.append(mat)
    o=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(o)
    for q in me.polygons:q.use_smooth=True
    if sub: s=o.modifiers.new('s','SUBSURF');s.levels=s.render_levels=sub
    return o
def nodes(name):
    m=bpy.data.materials.new(name);m.use_nodes=True;t=m.node_tree;return m,t,t.nodes['Principled BSDF']
def skin(col,eye,mouth,old,freckle=0):
    m,t,b=nodes('skin');N=t.nodes.new;L=t.links.new
    geo=N('ShaderNodeNewGeometry');pos=geo.outputs['Position']
    def noise(s,d=5,r=.6):
        n=N('ShaderNodeTexNoise');n.inputs['Scale'].default_value=s;n.inputs['Detail'].default_value=d;n.inputs['Roughness'].default_value=r;L(pos,n.inputs['Vector']);return n.outputs[0]
    def mix(a,c,f):
        x=N('ShaderNodeMix');x.data_type='RGBA'
        if isinstance(a,tuple): x.inputs[6].default_value=(*a,1)
        else: L(a,x.inputs[6])
        x.inputs[7].default_value=(*c,1);L(f,x.inputs[0]);return x.outputs[2]
    def ramp(s,a,c,mx=1.):
        r=N('ShaderNodeMapRange');r.inputs[1].default_value=a;r.inputs[2].default_value=c;r.inputs[4].default_value=mx;L(s,r.inputs[0]);return r.outputs[0]
    def blob(c,r,mx,sq=(1,1,1)):
        a=N('ShaderNodeVectorMath');a.operation='SUBTRACT';L(pos,a.inputs[0]);a.inputs[1].default_value=c
        s=N('ShaderNodeVectorMath');s.operation='MULTIPLY';L(a.outputs[0],s.inputs[0]);s.inputs[1].default_value=sq
        l=N('ShaderNodeVectorMath');l.operation='LENGTH';L(s.outputs[0],l.inputs[0]);return ramp(l.outputs['Value'],r,r*.25,mx)
    c=np.array(col);dk=tuple(c*np.array([.6,.48,.45]));rd=tuple(np.clip(c*np.array([1.0,.62,.56]),0,1))
    x=mix(col,dk,ramp(noise(2.2),.42,.75,.55));x=mix(x,rd,ramp(noise(5,6),.45,.7,.5))
    for s in(-1,1): x=mix(x,rd,blob((s*.42,eye[1],eye[2]-.55),.42,.45)); x=mix(x,tuple(c*np.array([.55,.40,.42])),blob((s*eye[0],eye[1],eye[2]-.1),.27,.7,(1,1,1.5)))
    x=mix(x,tuple(c*np.array([.78,.36,.34])),blob(tuple(mouth),.27,.75,(1,.6,2.3)))
    x=mix(x,tuple(c*np.array([.45,.3,.25])),ramp(noise(26,2),.66,.72,.35+freckle))
    L(x,b.inputs['Base Color']);b.inputs['Subsurface Weight'].default_value=.85;b.inputs['Subsurface Radius'].default_value=(.10,.036,.02);b.inputs['Subsurface Scale'].default_value=.32
    L(ramp(noise(9),.3,.7,.17),(q:=N('ShaderNodeMath')).inputs[0]);q.inputs[1].default_value=.36;L(q.outputs[0],b.inputs['Roughness'])
    vo=N('ShaderNodeTexVoronoi');vo.inputs['Scale'].default_value=38;L(pos,vo.inputs['Vector'])
    h=N('ShaderNodeMath');h.operation='MULTIPLY_ADD';L(vo.outputs[0],h.inputs[0]);h.inputs[1].default_value=.35;L(noise(14,8,.72),h.inputs[2])
    bu=N('ShaderNodeBump');bu.inputs['Strength'].default_value=.20+.22*old;bu.inputs['Distance'].default_value=.028;L(h.outputs[0],bu.inputs['Height']);L(bu.outputs[0],b.inputs['Normal']);return m
def plain(n,c,r,**k):
    m,t,b=nodes(n);b.inputs['Base Color'].default_value=(*c,1);b.inputs['Roughness'].default_value=r
    for a,x in k.items(): b.inputs[a].default_value=x
    return m
def cloth(c):
    m=plain('cloth',c,WET);t=m.node_tree;g=t.nodes.new('ShaderNodeNewGeometry');n=t.nodes.new('ShaderNodeTexNoise');n.inputs['Scale'].default_value=1.6;n.inputs['Detail'].default_value=9;b=t.nodes.new('ShaderNodeBump');b.inputs['Strength'].default_value=.7;b.inputs['Distance'].default_value=.25
    t.links.new(g.outputs['Position'],n.inputs['Vector']);t.links.new(n.outputs[0],b.inputs['Height']);t.links.new(b.outputs[0],t.nodes['Principled BSDF'].inputs['Normal']);return m
def hairmat(c,name='hair'):
    m=bpy.data.materials.new(name);m.use_nodes=True;t=m.node_tree;t.nodes.clear();h=t.nodes.new('ShaderNodeBsdfHairPrincipled');h.parametrization='COLOR';h.inputs['Color'].default_value=(*c,1);h.inputs['Roughness'].default_value=.38;h.inputs['Radial Roughness'].default_value=.5
    o=t.nodes.new('ShaderNodeOutputMaterial');t.links.new(h.outputs[0],o.inputs[0]);return m
def strands(name,P,rad,mat):       # P: strands x points x 3, already in blender space
    n,k=P.shape[:2];c=bpy.data.hair_curves.new(name);c.add_curves([k]*n);c.points.foreach_set('position',P.reshape(-1).astype(np.float32))
    r=np.tile(np.linspace(1,.25,k),n)*rad;c.points.foreach_set('radius',r.astype(np.float32));c.materials.append(mat)
    o=bpy.data.objects.new(name,c);bpy.context.collection.objects.link(o)
def surf(v,faces,n,rng):
    T=np.array([t for f in faces for t in((f[0],f[1],f[2]),(f[0],f[2],f[3])) if len(f)==4]);a,b,c=(v[T[:,i]] for i in range(3));N=np.cross(b-a,c-a);A=np.linalg.norm(N,axis=1)
    i=rng.choice(len(T),n,p=A/A.sum());u=rng.random((n,2));s=u.sum(1)>1;u[s]=1-u[s]
    # smooth vertex normals
    vn=np.zeros_like(v);[np.add.at(vn,T[:,j],N) for j in range(3)];vn/=np.linalg.norm(vn,axis=1)[:,None]+1e-9
    w=np.c_[1-u.sum(1),u];q=sum(v[T[i,j]]*w[:,j:j+1] for j in range(3));m=sum(vn[T[i,j]]*w[:,j:j+1] for j in range(3));return q,m/np.linalg.norm(m,axis=1)[:,None]
def head_only(p,CUT=1.95):
    global WET;WET=.85;rng=np.random.default_rng(p['seed']);sc=bpy.context.scene;before=set(bpy.data.objects);mb=set(bpy.data.materials)
    v=build(p,rng);body=F['body'];top=v[[i for f in body for i in f]][:,1].max()
    le=v[sorted({i for f in F['helper-l-eye'] for i in f})];re=v[sorted({i for f in F['helper-r-eye'] for i in f})];ec=(le.mean(0)+re.mean(0))/2
    mid=np.array([ec[0],0,0]);mo=v[tgt('mouth/mouth-scale-vert-incr')[0]];mo=mo[(abs(mo[:,0])<.25)];mouth=np.array([0,np.median(mo[:,1]),mo[:,2].max()])
    ex=abs(le.mean(0)[0]);es=B(np.array([ex,ec[1],le[:,2].max()]))
    head=[f for f in body if v[f[0]][1]>ec[1]-CUT]
    mesh('body',v,head,skin(p['skin'],es,B(mouth),p.get('old',0),p.get('freckle',0)))
    # eyes: iris painted by distance from the front of each eyeball
    for n in 'lr':
        e=le if n=='l' else re;m,t,b=nodes('eye');N=t.nodes.new;Lk=t.links.new;c0=e.mean(0);r0=(e[:,2].max()-c0[2]);fr=B(c0+np.array([p.get('gaze',0)*r0,0,r0]))
        d=N('ShaderNodeVectorMath');d.operation='DISTANCE';Lk(N('ShaderNodeNewGeometry').outputs['Position'],d.inputs[0]);d.inputs[1].default_value=fr
        r=N('ShaderNodeValToRGB');q=N('ShaderNodeMath');q.operation='DIVIDE';Lk(d.outputs['Value'],q.inputs[0]);q.inputs[1].default_value=r0;Lk(q.outputs[0],r.inputs[0]);i=np.array(p['iris'])*.45
        cr=r.color_ramp;cr.elements[0].position=.19;cr.elements[0].color=(.002,.002,.002,1);cr.elements[1].position=.62;cr.elements[1].color=(.55,.46,.43,1)
        for ps,cc in((.22,i*1.3),(.36,i),(.45,i*.25),(.50,np.array([.52,.44,.41]))): el=cr.elements.new(ps);el.color=(*cc,1)
        Lk(r.outputs[0],b.inputs['Base Color']);b.inputs['Roughness'].default_value=.06;b.inputs['Coat Weight'].default_value=1;mesh('eye'+n,v,F[f'helper-{n}-eye'],m,2)
    # hair
    ears=set().union(*[set(i_[np.linalg.norm(d_,axis=1)>.42*np.linalg.norm(d_,axis=1).max()]) for i_,d_ in (tgt('ears/l-ear-scale-incr'),tgt('ears/r-ear-scale-incr'))]);hf=[f for f in body if v[f[0]][1]>ec[1]-2 and len(f)==4];clean=hf
    sp,sn=surf(v,hf,90000,rng);kd=cKDTree(sp);hh=[f for f in clean if v[f].mean(0)[1]>ec[1]-1.2];Hz=v[[i for f in hh for i in f]][:,2];z1,z0=np.percentile(Hz,99.5),Hz.min();up=top-ec[1]
    q,nr=surf(v,clean,260000,rng);t=(ec[2]+.25-q[:,2])/(ec[2]+.25-z0);y=(q[:,1]-ec[1])/up;ho=p.get('line',0)
    wob=.03*np.sin(q[:,0]*9)+.02*np.sin(q[:,0]*23+1)
    ln=np.interp(t,[0,.08,.17,.24,.29,.335,.43,.58,.70,1],[.68+ho,.66+ho*1.2,.57+ho*1.3,.42+ho,.12,-.12,-.16,-.42,-.80,-.92])+wob*np.interp(t,[0,.5,1],[1,1,.3])
    dens=np.clip((y-ln)/.16,0,1)**1.3*(((t-.558)/.128)**2+((y+.20)/.37)**2>1)*(y<(.50+.12*t if p.get('hat') else 9));sc_=rng.random(len(q))<dens;TP=np.clip((y-.18)/.42,0,1);TP=TP*TP*(3-2*TP);EDG=np.clip((y-ln)/.30,.25,1);Hc=hairmat(p['hair']);style=p['style'];length=p.get('len',.3)
    def grow(r,n,L,k,comb,grav,off,curl=0,jit=.25,stiff=.6):
        m=len(r);out=[r-n*.02];d=n*.8+comb(r,n)+rng.normal(0,jit,(m,3));d/=np.linalg.norm(d,axis=1)[:,None];x=r.copy();LL=L*(rng.uniform(.75,1.1,m) if np.isscalar(L) else 1);ph=rng.uniform(0,6.28,m);clump=np.sin(r@np.array([7.,3,5]))*3
        for s in range(1,k):
            d=d*stiff+comb(x,n)*(1-stiff)+np.array([0,-grav,0])*(s/k+.3)
            d/=np.linalg.norm(d,axis=1)[:,None]+1e-9;x=x+d*(LL/k).reshape(-1,1)
            if curl: x=x+curl*np.stack([np.sin(ph*.25+clump+s*1.6),np.cos(ph*.25+clump+s*1.6),np.sin(clump+s*1.3)],1)
            ds,ix=kd.query(x);h=((x-sp[ix])*sn[ix]).sum(1);o_=off*(.4+.6*rng.random(m)) if s==1 else o_
            low=(h<o_)&(ds<.5);x[low]+=sn[ix][low]*(o_-h)[low][:,None];out.append(x.copy())
        return B(np.stack(out,1))
    pick=lambda n:rng.permutation(np.where(sc_)[0])[:n]
    if style!='bald':
        side=p.get('part',1)*.22
        if style=='buzz': i=pick(80000);strands('h',grow(q[i],nr[i],.045,3,lambda x,n:np.array([0,-.2,.3]),0,.0),.0026,Hc)
        elif style=='short': i=pick(62000);strands('h',grow(q[i],nr[i],EDG[i]*(p.get('sides',.07)+(length-p.get('sides',.07))*TP[i])*rng.uniform(.7,1.15,len(i)),8,lambda x,n:np.stack([np.full(len(x),.28*np.sign(side)),0*x[:,0]-.1,np.where(x[:,1]>ec[1]+.55*up,.30,-.35)],1),.42,.022,jit=.26),.0030,Hc)
        elif style=='slick': i=pick(64000);strands('h',grow(q[i],nr[i]*.4,EDG[i]*(.12+(length-.12)*TP[i]),9,lambda x,n:np.stack([x[:,0]*.15,0*x[:,0]-.05,-np.ones(len(x))],1),.25,.022,jit=.12),.0030,Hc)
        elif style=='curly': i=pick(62000);strands('h',grow(q[i],nr[i]*.6,EDG[i]*(p.get('sides',.08)+(length-p.get('sides',.08))*TP[i])*rng.uniform(.7,1.15,len(i)),16,lambda x,n:n*.35+np.array([.25,-.05,-.3]),.2,.03,curl=.026,jit=.4),.0030,Hc)
        elif style=='bun':
            i=pick(36000);strands('h',grow(q[i],nr[i]*.2,1.5,14,lambda x,n:(np.array([0,top-.24,z0+.12])-x)*1.2,.0,.025,jit=.06),.0045,Hc)
            u=rng.normal(size=(9000,3));u/=np.linalg.norm(u,axis=1)[:,None];ct=np.array([0,top-.34,z0+.02]);w=np.cross(u,rng.normal([0,0,3],.6,(9000,3)));w/=np.linalg.norm(w,axis=1)[:,None];a=np.linspace(0,1.6,9);strands('bn',B(np.stack([ct+.27*(u*np.cos(b)+w*np.sin(b)) for b in a],1)),.005,Hc)
        elif style=='long':
            i=pick(70000);strands('h',grow(q[i],nr[i]*.5,length*rng.uniform(.72,1.05,len(i)),26,lambda x,n:np.stack([np.where(q[i][:,0]>side,1,-1)*np.where(x[:,1]>ec[1]+.25*up,0.62,.0),0*x[:,0]-.35,np.where(x[:,1]>ec[1],-.45,-.12)],1),.55,.05,jit=.17,stiff=.74,curl=p.get('wave',.006)),.0032,Hc)
    # brows, lashes, beard
    ex0=v[le.shape and tgt('eyebrows/eyebrows-trans-up')[0]];
    q2,n2=surf(v,[f for f in clean if v[f[0]][2]>ec[2]-1.0],700000,rng);ax=abs(q2[:,0]);_i,_d=tgt('eyebrows/eyebrows-trans-up');_w=_d[:,1].clip(0);bh=(v[_i][:,1]*_w).sum()/_w.sum()-.165+p.get('browh',0);arc=bh+.07*np.sin(np.clip((ax-.13)/(ex*1.75-.13),0,1)*2.3)
    bt=p.get('brow',1);wd=.032*bt*np.interp(ax,[.1,.2,ex*1.2,ex*1.8],[.7,1.1,.9,.25]);bm=(ax>.10)&(ax<ex*1.85)&(rng.random(len(ax))<np.exp(-((q2[:,1]-arc)/(wd*.85))**2)*np.interp(ax,[.1,.2,ex*1.3,ex*1.85],[.25,.8,1,.2]))&(q2[:,2]>ec[2]-.1);i=rng.permutation(np.where(bm)[0])[:int(480*bt)];bc=plain('b',tuple(np.array(p.get('browc',p['hair']))*.8+.02),.95)
    if len(i): strands('b',grow(q2[i],n2[i]*.35,.105,5,lambda x,n:np.stack([np.sign(x[:,0]),.35-(abs(x[:,0])>ex*1.1)*.8,-.2+0*x[:,0]],1),.0,.004,jit=.35),.0014,bc)
    for s in 'lr':
        for a_ in '12':
            fs=[f for k_ in [f'helper-{s}-eyelashes-{a_}'] for f in F[k_]];pts=v[sorted({i for f in fs for i in f})];
            E_=pts-(le if s=='l' else re).mean(0);rr=np.linalg.norm(E_,axis=1);inn=pts[rr<np.median(rr)];
            if len(inn)<3: continue
            inn=inn[np.argsort(inn[:,0])];u=rng.random(46)*(len(inn)-1);j=u.astype(int);b0=inn[j]+(inn[j+1]-inn[j])*(u-j)[:,None];upy=1 if inn[:,1].mean()>ec[1] else -1;L_=.075 if upy>0 else .03
            c0=(le if s=='l' else re).mean(0);dx=(b0-c0)*np.array([.8,0,0]);st=np.stack([b0+a*(dx*.5+np.array([0,upy*L_*(a*.9),L_*(1-.3*a)]))+rng.normal(0,.004*a+1e-6,b0.shape) for a in np.linspace(0,1,5)],1);strands('l',B(st),.0022,hairmat((.012,.01,.01),'l'))
    bd=p.get('beard')
    if bd:
        yy=q2[:,1];lip=mouth[1];hw=.36;nb=lip+.24;jaw=(ax-.32)*.9
        m=np.zeros(len(q2));cheek=lip+np.interp(ax,[0,.30,.42,.56,.66],[-.13,-.02,.12,.36,.95]);low=yy<cheek;mus=(yy<nb)&(yy>lip+.075)&(ax<hw+.05)&(q2[:,2]>mouth[2]-.35)
        soul=(yy<lip-.12);m=np.where(low&(soul|(ax>hw)),1.,0);m=np.where(mus,1.,m);m*=np.clip((cheek-yy)/.26,0,1)**1.4*(~mus)+mus*np.clip((nb-yy)/.07,0,1)*np.clip((hw+.05-ax)/.12,0,1);m*=np.clip((yy-(lip-1.05))/.25,0,1);t2=(ec[2]+.25-q2[:,2])/(ec[2]+.25-z0);m*=np.clip((.445-t2)/.05,0,1)
        if bd=='mustache': m=mus*1.
        q3,n3=q2[m>rng.random(len(m))],n2[m>2] if False else None;i=np.where(m>rng.random(len(m)))[0];n_,L_,r_=dict(stubble=(38000,.022,.0020),full=(52000,.17,.0024),short=(70000,.075,.0023),mustache=(9000,.10,.0024))[bd];i=rng.permutation(i)[:n_]
        strands('bd',grow(q2[i],n2[i]*.35,L_*np.clip(m[i],.3,1)*rng.uniform(.55,1.2,len(i)),3 if bd=='stubble' else 9,lambda x,n:np.stack([np.sign(x[:,0])*np.where(x[:,1]>lip+.05,.7,.05),0*x[:,0]-1,.15+0*x[:,0]],1),.2,.006,jit=.34,curl=.007 if bd=='full' else 0),r_,hairmat(p.get('beardc',p['hair']),'bd'))
    for m in set(bpy.data.materials)-mb:
        if not m.node_tree: continue
        for n in list(m.node_tree.nodes):
            if n.type=='NEW_GEOMETRY':
                tc=m.node_tree.nodes.new('ShaderNodeTexCoord')
                for l in list(n.outputs['Position'].links): m.node_tree.links.new(tc.outputs['Object'],l.to_socket)
    return v,[o for o in bpy.data.objects if o not in before]
def render(p,out,W=480,H=600,spp=56,hero=False):
    global WET;WET=.32 if hero else .85;rng=np.random.default_rng(p['seed']);bpy.ops.wm.read_factory_settings(use_empty=True);sc=bpy.context.scene
    v=build(p,rng);body=F['body'];top=v[[i for f in body for i in f]][:,1].max()
    le=v[sorted({i for f in F['helper-l-eye'] for i in f})];re=v[sorted({i for f in F['helper-r-eye'] for i in f})];ec=(le.mean(0)+re.mean(0))/2
    mid=np.array([ec[0],0,0]);mo=v[tgt('mouth/mouth-scale-vert-incr')[0]];mo=mo[(abs(mo[:,0])<.25)];mouth=np.array([0,np.median(mo[:,1]),mo[:,2].max()])
    ex=abs(le.mean(0)[0]);es=B(np.array([ex,ec[1],le[:,2].max()]))
    head=[f for f in body if v[f[0]][1]>ec[1]-3.2]
    mesh('body',v,head,skin(p['skin'],es,B(mouth),p.get('old',0),p.get('freckle',0)))
    # eyes: iris painted by distance from the front of each eyeball
    for n in 'lr':
        e=le if n=='l' else re;m,t,b=nodes('eye');N=t.nodes.new;Lk=t.links.new;c0=e.mean(0);r0=(e[:,2].max()-c0[2]);fr=B(c0+np.array([p.get('gaze',0)*r0,0,r0]))
        d=N('ShaderNodeVectorMath');d.operation='DISTANCE';Lk(N('ShaderNodeNewGeometry').outputs['Position'],d.inputs[0]);d.inputs[1].default_value=fr
        r=N('ShaderNodeValToRGB');q=N('ShaderNodeMath');q.operation='DIVIDE';Lk(d.outputs['Value'],q.inputs[0]);q.inputs[1].default_value=r0;Lk(q.outputs[0],r.inputs[0]);i=np.array(p['iris'])*.45
        cr=r.color_ramp;cr.elements[0].position=.19;cr.elements[0].color=(.002,.002,.002,1);cr.elements[1].position=.62;cr.elements[1].color=(.55,.46,.43,1)
        for ps,cc in((.22,i*1.3),(.36,i),(.45,i*.25),(.50,np.array([.52,.44,.41]))): el=cr.elements.new(ps);el.color=(*cc,1)
        Lk(r.outputs[0],b.inputs['Base Color']);b.inputs['Roughness'].default_value=.06;b.inputs['Coat Weight'].default_value=1;mesh('eye'+n,v,F[f'helper-{n}-eye'],m,2)
    # hair
    ears=set().union(*[set(i_[np.linalg.norm(d_,axis=1)>.42*np.linalg.norm(d_,axis=1).max()]) for i_,d_ in (tgt('ears/l-ear-scale-incr'),tgt('ears/r-ear-scale-incr'))]);hf=[f for f in body if v[f[0]][1]>ec[1]-2 and len(f)==4];clean=hf
    sp,sn=surf(v,hf,90000,rng);kd=cKDTree(sp);hh=[f for f in clean if v[f].mean(0)[1]>ec[1]-1.2];Hz=v[[i for f in hh for i in f]][:,2];z1,z0=np.percentile(Hz,99.5),Hz.min();up=top-ec[1]
    q,nr=surf(v,clean,260000,rng);t=(ec[2]+.25-q[:,2])/(ec[2]+.25-z0);y=(q[:,1]-ec[1])/up;ho=p.get('line',0)
    wob=.03*np.sin(q[:,0]*9)+.02*np.sin(q[:,0]*23+1)
    ln=np.interp(t,[0,.08,.17,.24,.29,.335,.43,.58,.70,1],[.68+ho,.66+ho*1.2,.57+ho*1.3,.42+ho,.12,-.12,-.16,-.42,-.80,-.92])+wob*np.interp(t,[0,.5,1],[1,1,.3])
    dens=np.clip((y-ln)/.16,0,1)**1.3*(((t-.558)/.128)**2+((y+.20)/.37)**2>1)*(y<(.50+.12*t if p.get('hat') else 9));sc_=rng.random(len(q))<dens;TP=np.clip((y-.18)/.42,0,1);TP=TP*TP*(3-2*TP);EDG=np.clip((y-ln)/.30,.25,1);Hc=hairmat(p['hair']);style=p['style'];length=p.get('len',.3)
    def grow(r,n,L,k,comb,grav,off,curl=0,jit=.25,stiff=.6):
        m=len(r);out=[r-n*.02];d=n*.8+comb(r,n)+rng.normal(0,jit,(m,3));d/=np.linalg.norm(d,axis=1)[:,None];x=r.copy();LL=L*(rng.uniform(.75,1.1,m) if np.isscalar(L) else 1);ph=rng.uniform(0,6.28,m);clump=np.sin(r@np.array([7.,3,5]))*3
        for s in range(1,k):
            d=d*stiff+comb(x,n)*(1-stiff)+np.array([0,-grav,0])*(s/k+.3)
            d/=np.linalg.norm(d,axis=1)[:,None]+1e-9;x=x+d*(LL/k).reshape(-1,1)
            if curl: x=x+curl*np.stack([np.sin(ph*.25+clump+s*1.6),np.cos(ph*.25+clump+s*1.6),np.sin(clump+s*1.3)],1)
            ds,ix=kd.query(x);h=((x-sp[ix])*sn[ix]).sum(1);o_=off*(.4+.6*rng.random(m)) if s==1 else o_
            low=(h<o_)&(ds<.5);x[low]+=sn[ix][low]*(o_-h)[low][:,None];out.append(x.copy())
        return B(np.stack(out,1))
    pick=lambda n:rng.permutation(np.where(sc_)[0])[:n]
    if style!='bald':
        side=p.get('part',1)*.22
        if style=='buzz': i=pick(80000);strands('h',grow(q[i],nr[i],.045,3,lambda x,n:np.array([0,-.2,.3]),0,.0),.0026,Hc)
        elif style=='short': i=pick(62000);strands('h',grow(q[i],nr[i],EDG[i]*(p.get('sides',.07)+(length-p.get('sides',.07))*TP[i])*rng.uniform(.7,1.15,len(i)),8,lambda x,n:np.stack([np.full(len(x),.28*np.sign(side)),0*x[:,0]-.1,np.where(x[:,1]>ec[1]+.55*up,.30,-.35)],1),.42,.022,jit=.26),.0030,Hc)
        elif style=='slick': i=pick(64000);strands('h',grow(q[i],nr[i]*.4,EDG[i]*(.12+(length-.12)*TP[i]),9,lambda x,n:np.stack([x[:,0]*.15,0*x[:,0]-.05,-np.ones(len(x))],1),.25,.022,jit=.12),.0030,Hc)
        elif style=='curly': i=pick(62000);strands('h',grow(q[i],nr[i]*.6,EDG[i]*(p.get('sides',.08)+(length-p.get('sides',.08))*TP[i])*rng.uniform(.7,1.15,len(i)),16,lambda x,n:n*.35+np.array([.25,-.05,-.3]),.2,.03,curl=.026,jit=.4),.0030,Hc)
        elif style=='bun':
            i=pick(36000);strands('h',grow(q[i],nr[i]*.2,1.5,14,lambda x,n:(np.array([0,top-.24,z0+.12])-x)*1.2,.0,.025,jit=.06),.0045,Hc)
            u=rng.normal(size=(9000,3));u/=np.linalg.norm(u,axis=1)[:,None];ct=np.array([0,top-.34,z0+.02]);w=np.cross(u,rng.normal([0,0,3],.6,(9000,3)));w/=np.linalg.norm(w,axis=1)[:,None];a=np.linspace(0,1.6,9);strands('bn',B(np.stack([ct+.27*(u*np.cos(b)+w*np.sin(b)) for b in a],1)),.005,Hc)
        elif style=='long':
            i=pick(70000);strands('h',grow(q[i],nr[i]*.5,length*rng.uniform(.72,1.05,len(i)),26,lambda x,n:np.stack([np.where(q[i][:,0]>side,1,-1)*np.where(x[:,1]>ec[1]+.25*up,0.62,.0),0*x[:,0]-.35,np.where(x[:,1]>ec[1],-.45,-.12)],1),.55,.05,jit=.17,stiff=.74,curl=p.get('wave',.006)),.0032,Hc)
    # brows, lashes, beard
    ex0=v[le.shape and tgt('eyebrows/eyebrows-trans-up')[0]];
    q2,n2=surf(v,[f for f in clean if v[f[0]][2]>ec[2]-1.0],700000,rng);ax=abs(q2[:,0]);_i,_d=tgt('eyebrows/eyebrows-trans-up');_w=_d[:,1].clip(0);bh=(v[_i][:,1]*_w).sum()/_w.sum()-.165+p.get('browh',0);arc=bh+.07*np.sin(np.clip((ax-.13)/(ex*1.75-.13),0,1)*2.3)
    bt=p.get('brow',1);wd=.032*bt*np.interp(ax,[.1,.2,ex*1.2,ex*1.8],[.7,1.1,.9,.25]);bm=(ax>.10)&(ax<ex*1.85)&(rng.random(len(ax))<np.exp(-((q2[:,1]-arc)/(wd*.85))**2)*np.interp(ax,[.1,.2,ex*1.3,ex*1.85],[.25,.8,1,.2]))&(q2[:,2]>ec[2]-.1);i=rng.permutation(np.where(bm)[0])[:int(480*bt)];bc=plain('b',tuple(np.array(p.get('browc',p['hair']))*.8+.02),.95)
    if len(i): strands('b',grow(q2[i],n2[i]*.35,.105,5,lambda x,n:np.stack([np.sign(x[:,0]),.35-(abs(x[:,0])>ex*1.1)*.8,-.2+0*x[:,0]],1),.0,.004,jit=.35),.0014,bc)
    for s in 'lr':
        for a_ in '12':
            fs=[f for k_ in [f'helper-{s}-eyelashes-{a_}'] for f in F[k_]];pts=v[sorted({i for f in fs for i in f})];
            E_=pts-(le if s=='l' else re).mean(0);rr=np.linalg.norm(E_,axis=1);inn=pts[rr<np.median(rr)];
            if len(inn)<3: continue
            inn=inn[np.argsort(inn[:,0])];u=rng.random(46)*(len(inn)-1);j=u.astype(int);b0=inn[j]+(inn[j+1]-inn[j])*(u-j)[:,None];upy=1 if inn[:,1].mean()>ec[1] else -1;L_=.075 if upy>0 else .03
            c0=(le if s=='l' else re).mean(0);dx=(b0-c0)*np.array([.8,0,0]);st=np.stack([b0+a*(dx*.5+np.array([0,upy*L_*(a*.9),L_*(1-.3*a)]))+rng.normal(0,.004*a+1e-6,b0.shape) for a in np.linspace(0,1,5)],1);strands('l',B(st),.0022,hairmat((.012,.01,.01),'l'))
    bd=p.get('beard')
    if bd:
        yy=q2[:,1];lip=mouth[1];hw=.36;nb=lip+.24;jaw=(ax-.32)*.9
        m=np.zeros(len(q2));cheek=lip+np.interp(ax,[0,.30,.42,.56,.66],[-.13,-.02,.12,.36,.95]);low=yy<cheek;mus=(yy<nb)&(yy>lip+.075)&(ax<hw+.05)&(q2[:,2]>mouth[2]-.35)
        soul=(yy<lip-.12);m=np.where(low&(soul|(ax>hw)),1.,0);m=np.where(mus,1.,m);m*=np.clip((cheek-yy)/.26,0,1)**1.4*(~mus)+mus*np.clip((nb-yy)/.07,0,1)*np.clip((hw+.05-ax)/.12,0,1);m*=np.clip((yy-(lip-1.05))/.25,0,1);t2=(ec[2]+.25-q2[:,2])/(ec[2]+.25-z0);m*=np.clip((.445-t2)/.05,0,1)
        if bd=='mustache': m=mus*1.
        q3,n3=q2[m>rng.random(len(m))],n2[m>2] if False else None;i=np.where(m>rng.random(len(m)))[0];n_,L_,r_=dict(stubble=(38000,.022,.0020),full=(52000,.17,.0024),short=(70000,.075,.0023),mustache=(9000,.10,.0024))[bd];i=rng.permutation(i)[:n_]
        strands('bd',grow(q2[i],n2[i]*.35,L_*np.clip(m[i],.3,1)*rng.uniform(.55,1.2,len(i)),3 if bd=='stubble' else 9,lambda x,n:np.stack([np.sign(x[:,0])*np.where(x[:,1]>lip+.05,.7,.05),0*x[:,0]-1,.15+0*x[:,0]],1),.2,.006,jit=.34,curl=.007 if bd=='full' else 0),r_,hairmat(p.get('beardc',p['hair']),'bd'))
    # dark coat: the shoulders pushed outward, plus a raised collar
    nk=mouth[1]-.93;C=cloth(p.get('coat',(.012,.012,.014)));vn=np.zeros_like(v)
    for f in body:
        a=np.cross(v[f[1]]-v[f[0]],v[f[2]]-v[f[0]])
        for i in f: vn[i]+=a
    vn/=np.linalg.norm(vn,axis=1)[:,None]+1e-9;v2=v+vn*np.interp(v[:,1],[nk-.6,nk+.1],[.2,.1])[:,None];mesh('coat',v2,[f for f in body if ec[1]-5<v[f].mean(0)[1]<nk+.05*np.sin(v[f[0]][0]*3)],C)
    ring=[];cz=v[[i for f in body for i in f if abs(v[i][1]-nk)<.18]];cz=cz[abs(cz[:,0])<1.2];c_=np.array([0,(cz[:,2].max()+cz[:,2].min())/2]);rx,rz=abs(cz[:,0]).max(),(cz[:,2].max()-cz[:,2].min())/2;K=48;hgt=p.get('collar',.55);rows=[]
    for h_,o_ in((-.45,.42),(-.1,.24),(.25,.2),(.6,.24),(1,.33),(.95,.40),(.4,.36),(-.3,.52)):
        a=np.linspace(-math.pi/2+.32,1.5*math.pi-.32,K)-0;rr=[]
        for b_ in a: fr=(math.sin(b_)+1)/2;rr.append([ (rx+o_)*math.cos(b_), nk-.1+h_*hgt*(1-.15*fr)-.22*(1-fr)*0-(.30*max(0,-math.sin(b_))), c_[1]-(rz+o_)*math.sin(b_)])
        rows.append(rr)
    cv=np.array(rows).reshape(-1,3);cf=[[r*K+i,r*K+i+1,(r+1)*K+i+1,(r+1)*K+i] for r in range(7) for i in range(K-1)];mesh('collar',cv,cf,C)
    K2=40;tv=[[(rx+o_)*math.cos(6.2832*i/K2),nk+h_,c_[1]-(rz+o_)*math.sin(6.2832*i/K2)] for h_,o_ in((-.5,.3),(-.2,.13),(.05,.05),(.24,.035),(.27,.0),(.1,-.05)) for i in range(K2)];mesh('shirt',np.array(tv),[[r*K2+i,r*K2+(i+1)%K2,(r+1)*K2+(i+1)%K2,(r+1)*K2+i] for r in range(5) for i in range(K2)],C)
    if style=='hood' or p.get('hood'):
        # a lathe-like shell around the skull, open at the face
        vv=[];A,Z=40,26;hc=np.array([0,ec[1]+.05,(z0+ec[2])/2-.05]);hw_=np.percentile(abs(v[[i for f in hh for i in f]][:,0]),98)+.40;hd=(ec[2]-z0)/2+.32
        for j in range(Z):
            y_=np.interp(j,[0,6,16,Z-1],[nk-.35,lipy:=mouth[1]-.3,ec[1]+.55,top+.30]);k_=np.interp(j,[0,5,10,16,20,23,Z-1],[1.25,1.02,1,.98,.83,.6,.12])
            for i_ in range(A):
                a=-math.pi/2+math.pi*2*(i_/(A-1))*.80+math.pi*.20;fold=1+.03*math.sin(i_*1.1+j*.5);vv.append([hw_*k_*fold*math.cos(a),y_+.1*max(0,-math.sin(a))*(j>14),hc[2]-hd*k_*1.12*fold*math.sin(a)])
        vv=np.array(vv);o=mesh('hood',vv,[[r*A+i,r*A+i+1,(r+1)*A+i+1,(r+1)*A+i] for r in range(Z-1) for i in range(A-1)],C);s=o.modifiers.new('t','SOLIDIFY');s.thickness=.09
    if p.get('hat'):      # a felt fedora: brim dipped in front, crown pinched, a dark band
        zf=ec[2]+.30;cz_=(z0+zf)/2;Rx,Rz=.80,(zf-z0)/2+.09;hb=ec[1]+.50*up;A=72;TL=p.get('hattilt',-.05)
        def ring_(o_,h_,pin=0,brim=0):
            R=[]
            for i_ in range(A):
                a=2*math.pi*i_/A;c,s2=math.cos(a),math.sin(a);f_=max(0,s2);yy_=h_+brim*(-.24*f_**2+.10*abs(c)**3+.10*max(0,-s2)**2);xx=(Rx+o_)*c*(1-pin*f_**1.5);zz=(Rz+o_*(1.0 if o_<0 else 1.02))*s2*(1-pin*.12*f_)
                R.append([xx,hb+yy_+TL*zz*-1*.9,cz_+zz])
            return R
        rows_=[ring_(.56,.00,0,1),ring_(.545,.03,0,1),ring_(.28,.03,0,.5),ring_(.03,.03),ring_(0,.08),ring_(-.02,.34,.08),ring_(-.06,.58,.24),ring_(-.11,.72,.40),ring_(-.19,.77,.50),ring_(-.29,.73,.56),ring_(-.42,.62,.62),ring_(-.60,.56,.7),ring_(-.76,.55,.7)]
        FE=plain('felt',p.get('hatc',(.035,.034,.034)),.95);Hv=np.array(rows_).reshape(-1,3);o=mesh('hat',Hv,[[r_*A+i_,r_*A+(i_+1)%A,(r_+1)*A+(i_+1)%A,(r_+1)*A+i_] for r_ in range(len(rows_)-1) for i_ in range(A)]+[[(len(rows_)-1)*A+i_ for i_ in range(A)]],FE);sd=o.modifiers.new('t','SOLIDIFY');sd.thickness=.025
        Bv=np.array([ring_(.02,.05),ring_(.022,.12),ring_(.012,.27,.02),ring_(.0,.29,.02)]).reshape(-1,3);mesh('band',Bv,[[r_*A+i_,r_*A+(i_+1)%A,(r_+1)*A+(i_+1)%A,(r_+1)*A+i_] for r_ in range(3) for i_ in range(A)],plain('band',(.006,.006,.006),.35))
    if p.get('shirt'): bpy.data.objects['shirt'].data.materials[0]=plain('sh',p['shirt'],.8)
    # stand everyone at the same height, turn them, light them
    root=bpy.data.objects.new('root',None);bpy.context.collection.objects.link(root);cen=B(np.array([0,(top+mouth[1])/2-.12,ec[2]-.75]));root.location=cen
    for o in list(bpy.data.objects):
        if o!=root: o.location=-cen;o.parent=root
    root.rotation_euler=(math.radians(p.get('tilt',3)),math.radians(p.get('roll',0)),math.radians(p.get('turn',18)));root.location=(0,0,0)
    # position-based skin and iris textures must follow the turn: read positions in object space
    for m in bpy.data.materials:
        if not m.node_tree: continue
        for n in list(m.node_tree.nodes):
            if n.type=='NEW_GEOMETRY':
                tc=m.node_tree.nodes.new('ShaderNodeTexCoord')
                for l in list(n.outputs['Position'].links): m.node_tree.links.new(tc.outputs['Object'],l.to_socket)
    def lamp(loc,e,size,c,spot=None):
        l=bpy.data.lights.new('l','SPOT' if spot else 'AREA');l.energy=e;l.color=c
        if spot: l.spot_size=math.radians(spot);l.spot_blend=.6;l.shadow_soft_size=size
        else: l.size=size
        o=bpy.data.objects.new('l',l);o.location=loc;bpy.context.collection.objects.link(o);import mathutils;o.rotation_euler=(-mathutils.Vector(loc)).to_track_quat('-Z','Y').to_euler()
    k=p.get('light','side');s=p.get('ls',1);cold=(.80,.92,1);warm=(1,.80,.58);red=(1,.10,.05)
    if k=='side': lamp((s*7.5,-5.6,4.6),p.get('key',820),2.6,p.get('kc',cold));lamp((-s*6,6,4),p.get('back',520),1.4,red if p.get('red') else (.45,.7,.85))
    if k=='top': lamp((s*1.2,-3.6,10),1500,1.2,warm);lamp((-s*7,6,2),260,1.5,(.4,.65,.8))
    if hero: lamp((-8,-.4,3.4),1500,.8,(.30,.78,.92));lamp((7,3.5,3.5),2300,1.2,(1,.09,.05));lamp((.5,-3,10),170,1.0,(.8,.9,1))
    elif k=='rim': lamp((s*7,6.5,4.5),2400,1.4,cold);lamp((s*5.5,-7,1),170,3,(.8,.9,1));lamp((-s*7,5,3),700,1,red if p.get('red') else cold)
    if k=='sil':      # nobody yet: a figure in front of a dim light, with a thin edge
        lamp((s*6,8,5),420,1.2,(.45,.85,.95));lamp((-s*7,8,3),160,1.2,(1,.18,.12))
        for z_,e_ in((.6,520),):
            L=bpy.data.lights.new('b','POINT');L.energy=e_;L.color=(.42,.80,.90);L.shadow_soft_size=2;o=bpy.data.objects.new('b',L);o.location=(0,6.3,z_);bpy.context.collection.objects.link(o)
    if k=='neon': lamp((s*8,2.6,3),900,1.4,(1,.17,.09));lamp((-s*6,-5.5,3),520,2.6,(.45,.82,1));lamp((s*1,7,7),900,1.5,(1,.62,.34))
    if k.startswith('noir'):
        import mathutils
        L0=mathutils.Vector(p['klight']);lamp(tuple(L0),p.get('key',2600),p.get('ksize',.16),(1,1,1));lamp((-s*5,6.5,4),p.get('rimE',500),.8,(1,1,1))
        if k=='noirblinds':
            d=(-L0).normalized();c0=L0+d*(L0.length*.52);Q=d.to_track_quat('-Z','Y');bm=plain('slat',(0,0,0),1)
            for j in range(-14,15):
                if j==p.get('gap',99): continue
                me=bpy.data.meshes.new('slat');w_,h_=3.2,.052;pts=[(-w_,-h_,0),(w_,-h_,0),(w_,h_,0),(-w_,h_,0)];me.from_pydata(pts,[],[(0,1,2,3)]);me.materials.append(bm);o=bpy.data.objects.new('slat',me);o.visible_camera=False;o.rotation_mode='QUATERNION';o.rotation_quaternion=Q;o.location=c0+Q@mathutils.Vector((0,j*.185+.05,0));bpy.context.collection.objects.link(o)
    if k=='cctv': lamp((s*2,-4,11),1500,2.2,(1,1,1));lamp((-s*6,5,7),500,2,(1,1,1))
    if k=='low': lamp((s*2.5,-7,-6),850,1.2,warm);lamp((-s*7,6,4),700,1.4,(.4,.65,.85))
    lamp((0,-14,1),p.get('fill',9),6,(.6,.75,.9))
    w=bpy.data.worlds.new('w');sc.world=w;w.use_nodes=True;w.node_tree.nodes['Background'].inputs[0].default_value=(.003,.004,.005,1)
    bg=bpy.data.meshes.new('bg');bg.from_pydata([(-40,9,-20),(40,9,-20),(40,9,20),(-40,9,20)],[],[(0,1,2,3)]);bg.materials.append(plain('bg',(.02,.026,.028),1));bpy.context.collection.objects.link(bpy.data.objects.new('bg',bg));(None if k=='sil' or k.startswith('noir') else lamp((-s*5,4,5),p.get('back',520)/4,2,(.5,.7,.75)))
    cam=bpy.data.cameras.new('c');co=bpy.data.objects.new('c',cam);bpy.context.collection.objects.link(co);sc.camera=co;cam.lens=95;co.rotation_euler=(math.pi/2,0,0)
    if hero:
        cam.sensor_width=36;co.location=(-1.75,-15.2,-.45);cam.dof.use_dof=True;bpy.data.objects.remove(bpy.data.objects['bg'])
        for name,c,e in(('t',(.05,.55,.70),1.5),('r',(1,.04,.02),2.2),('u',(.03,.30,.42),.7),('a',(1,.42,.12),.7)):
            m=bpy.data.materials.new('bk'+name);m.use_nodes=True;t=m.node_tree;t.nodes.clear();em=t.nodes.new('ShaderNodeEmission');em.inputs[0].default_value=(*c,1);em.inputs[1].default_value=e;o_=t.nodes.new('ShaderNodeOutputMaterial');t.links.new(em.outputs[0],o_.inputs[0])
            for _ in range(20):
                y_=rng.uniform(16,60);k_=(y_+15.2)/95*36/2;bpy.ops.mesh.primitive_uv_sphere_add(segments=10,ring_count=6,radius=.0021*(y_+15),location=(-1.75+rng.uniform(-1,1)*k_,y_,-.45+(rng.normal(-.06,.13)-(.25*rng.random() if _%3==0 else 0))*k_));bpy.context.object.data.materials.append(m)
    else: co.location=(0,-11.4,-.22);cam.sensor_fit='VERTICAL';cam.sensor_height=36;cam.dof.use_dof=True
    cam.dof.focus_distance=abs(co.location.y)-.85;cam.dof.aperture_fstop=.30 if hero else .8
    if k.startswith('noir'):
        g=bpy.data.objects['bg'];g.location.y=p.get('wall',4.2)-9;g.data.materials[0]=plain('wall',(p.get('wallc',.10),)*3,.95)
    if p.get('cut'):
        sc.render.film_transparent=True;sc.render.image_settings.color_mode='RGBA'
        for o in list(bpy.data.objects):
            if o.name.startswith('bg'): bpy.data.objects.remove(o)
    sc.render.engine='CYCLES';sc.cycles.device='CPU';sc.cycles.samples=spp;sc.cycles.use_adaptive_sampling=True;sc.cycles.adaptive_threshold=.03;sc.cycles.use_denoising=True;sc.cycles.denoiser='OPENIMAGEDENOISE';sc.cycles.max_bounces=5
    sc.render.resolution_x=W;sc.render.resolution_y=H;sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - High Contrast' if 'AgX - High Contrast' in [i.identifier for i in sc.view_settings.bl_rna.properties['look'].enum_items] else 'None';sc.render.filepath=out;bpy.ops.render.render(write_still=True)
