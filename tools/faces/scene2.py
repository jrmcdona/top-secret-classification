# The arrest: posed full bodies in a hotel corridor, at the door, and outside in the rain.
import bpy, numpy as np, math, json, os, sys, mathutils
from face2 import V, F, D, tgt, B, mesh, nodes, plain, strands, hairmat, surf, head_only
from cast import CAST
RIG=json.load(open(D+'rigs/default.mhskel'));W8=json.load(open(D+'rigs/default_weights.mhw'))['weights'];BN=RIG['bones'];J=RIG['joints']
ORDER=[]
def visit(b):
    if b in ORDER: return
    if BN[b]['parent']: visit(BN[b]['parent'])
    ORDER.append(b)
for b in BN: visit(b)
def rot(a,b):
    a=a/np.linalg.norm(a);b=np.array(b,float);b/=np.linalg.norm(b);v=np.cross(a,b);c=a@b
    if c<-.9999: return -np.eye(3)
    k=np.array([[0,-v[2],v[1]],[v[2],0,-v[0]],[-v[1],v[0],0]]);return np.eye(3)+k+k@k/(1+c)
def axis(ax,deg):
    return np.array(mathutils.Matrix.Rotation(math.radians(deg),3,mathutils.Vector(ax)))
def shape(f=0,mix=None,old=.3,wt=.15,muscle='maxmuscle'):
    v=V.copy();S='female' if f else 'male'
    def add(n,w):
        i,d=tgt(n);v[i]+=d*w
    for e,w in (mix or {'caucasian':1}).items():
        add(f'macrodetails/{e}-{S}-young',w*(1-old));add(f'macrodetails/{e}-{S}-old',w*old)
    for a,x in(('young',1-old),('old',old)): add(f'macrodetails/universal-{S}-{a}-{muscle}-averageweight',x*(1-wt));add(f'macrodetails/universal-{S}-{a}-{muscle}-maxweight',x*wt)
    return v
def pose(v,dirs,turn=None):
    """dirs: bone -> direction (x left, y up, z forward). turn: bone -> list of (axis, degrees)."""
    R={};P={};jp=lambda n:v[J[n]].mean(0)
    for b in ORDER:
        p=BN[b]['parent'];h,t=jp(BN[b]['head']),jp(BN[b]['tail']);Rp=R[p] if p else np.eye(3);pos=P[p]+Rp@(h-jp(BN[p]['head'])) if p else h
        Rb=Rp
        for ax,dg in (turn or {}).get(b,[]): Rb=axis(ax,dg)@Rb
        if b in dirs: Rb=rot(Rb@(t-h),dirs[b])@Rb
        R[b]=Rb;P[b]=pos
    out=np.zeros_like(v);tot=np.zeros(len(v))
    for b,ws in W8.items():
        if b not in R: continue
        i=np.array([int(x[0]) for x in ws],int);w=np.array([x[1] for x in ws])
        if not len(i): continue
        out[i]+=w[:,None]*((v[i]-jp(BN[b]['head']))@R[b].T+P[b]);tot[i]+=w
    ok=tot>1e-3;out[ok]/=tot[ok][:,None];out[~ok]=v[~ok];return out,R,P
def normals(v,faces):
    n=np.zeros_like(v)
    for f in faces:
        a=np.cross(v[f[1]]-v[f[0]],v[f[2]]-v[f[0]])
        for i in f:n[i]+=a
    return n/(np.linalg.norm(n,axis=1)[:,None]+1e-9)
def fabric(name,c,rough=.8,fold=1.2,amt=.5,wet=0):
    m,t,b=nodes(name);b.inputs['Base Color'].default_value=(*c,1);b.inputs['Roughness'].default_value=rough;N=t.nodes.new
    n=N('ShaderNodeTexNoise');n.inputs['Scale'].default_value=fold;n.inputs['Detail'].default_value=7;n.inputs['Distortion'].default_value=.3;q=N('ShaderNodeTexCoord');t.links.new(q.outputs['Object'],n.inputs['Vector']);k=N('ShaderNodeBump');k.inputs['Strength'].default_value=amt;k.inputs['Distance'].default_value=.5;t.links.new(n.outputs[0],k.inputs['Height']);t.links.new(k.outputs[0],b.inputs['Normal'])
    if wet: b.inputs['Coat Weight'].default_value=wet*.22;b.inputs['Coat Roughness'].default_value=.32
    return m
M={}
def mats(wet=0):
    M.clear();M.update(jacket=fabric('jacket',(.012,.018,.035),.62,.9,.75,wet),pants=fabric('pants',(.045,.040,.032),.85,1.0,.6,wet*.5),boot=plain('boot',(.012,.011,.010),.4),vest=fabric('vest',(.010,.011,.012),.75,2.5,.3),skin=plain('sk',(.36,.20,.13),.5,**{'Subsurface Weight':.4,'Subsurface Radius':(.1,.04,.02),'Subsurface Scale':.3}),yellow=plain('yel',(.95,.62,.03),.55,**{'Emission Color':(.95,.6,.03,1),'Emission Strength':.05}),coat=fabric('coat',(.05,.045,.04),.7,.8,.8,wet),steel=plain('steel',(.6,.6,.62),.25,Metallic=1),glove=plain('glove',(.012,.012,.013),.6))
TI=[f for f in F['helper-tights'] if len(f)==4]
def person(at,face,dirs,turn=None,role='agent',seed=0,f=0,lamp=None,mix=None,who=None):
    """at: (x,y) on the floor. face: degrees, 0 looks towards -y (the camera side), 180 away."""
    r=np.random.default_rng(seed);body=F['body'];made=[]
    if who: rest,mine=head_only(CAST[who])
    else: rest=shape(f,mix,r.uniform(.1,.5),r.uniform(0,.3))
    v,R,P=pose(rest,dirs,turn)
    hip=P['upperleg01.L'][1];neck=P['neck01'][1];nb=normals(v,body);nt=normals(v,TI);up=lambda q:v[q].mean(0)
    # which part each cloth vertex follows, so limbs and trunk can be cut apart wherever the pose puts them
    part=np.zeros(len(v),int);best=np.zeros(len(v))
    for b,ws in W8.items():
        k=1 if any(s in b for s in('upperarm','lowerarm','clavicle','shoulder','spine','breast')) else 2 if any(s in b for s in('leg','pelvis','root')) else 3 if any(s in b for s in('foot','toe')) else 4 if any(s in b for s in('wrist','finger','meta')) else 5
        for i,w in ws:
            if w>best[int(i)]: best[int(i)]=w;part[int(i)]=k
    if who: puff=.13+.05*np.sin(v[:,1]*2.6+seed)*np.sin(v[:,0]*1.9+v[:,2])
    top=[q for q in TI if part[q[0]]==1 or part[q[2]]==1];low=[q for q in TI if part[q[0]] in(2,3) or part[q[2]]==2]
    puff=.34+.13*np.sin(v[:,1]*2.6+seed)*np.sin(v[:,0]*1.9+v[:,2])+.07*np.sin(v[:,1]*5.3+v[:,0]*2)
    j=v+nt*puff[:,None];o=mesh('jacket',j,top,M['jacket'] if role=='agent' else M['coat'],2);made.append(o);so=o
    kn=(P['lowerleg01.L'][1]+P['lowerleg01.R'][1])/2;lp=(.30+.16*np.clip((kn+1-v[:,1])/4,0,1)+.07*np.sin(v[:,1]*3.1+seed)*np.sin(v[:,0]*2.5));made.append(mesh('pants',v+nt*lp[:,None],low,M['pants'] if role=='agent' else M['vest'],2))
    made.append(mesh('boots',v+nb*.10,[q for q in body if part[q[0]]==3],M['boot'],1));made.append(mesh('hands',v+nb*.03,[q for q in body if part[q[0]]==4],M['glove'] if role=='agent' else M['skin'],2))
    hd=[q for q in body if part[q[0]]==5]
    if not who: made.append(mesh('head',v,hd,M['skin'],2))
    if not who:
        for n in 'lr':      # eyes, with the iris painted by distance from the front of each one
            ids=sorted({i for q in F[f'helper-{n}-eye'] for i in q});e=v[ids];c0=e.mean(0);r0=np.linalg.norm(e-c0,axis=1).max();fr=B(c0+R['head']@np.array([.05,-.12,.99])*r0);m,t,b=nodes('ey');d=t.nodes.new('ShaderNodeVectorMath');d.operation='DISTANCE';t.links.new(t.nodes.new('ShaderNodeTexCoord').outputs['Object'],d.inputs[0]);d.inputs[1].default_value=fr;q_=t.nodes.new('ShaderNodeMath');q_.operation='DIVIDE';t.links.new(d.outputs['Value'],q_.inputs[0]);q_.inputs[1].default_value=r0;rp=t.nodes.new('ShaderNodeValToRGB');t.links.new(q_.outputs[0],rp.inputs[0]);cr=rp.color_ramp;cr.elements[0].position=.2;cr.elements[0].color=(.002,.002,.002,1);cr.elements[1].position=.56;cr.elements[1].color=(.5,.43,.40,1)
            for ps,cc in((.24,(.05,.035,.02)),(.44,(.035,.022,.012)),(.50,(.42,.36,.33))): el=cr.elements.new(ps);el.color=(*cc,1)
            t.links.new(rp.outputs[0],b.inputs['Base Color']);b.inputs['Roughness'].default_value=.08;made.append(mesh('eye'+n,v,F[f'helper-{n}-eye'],m,2))
        # brows: short hairs over the ridge
        q2,n2=surf(rest,[q for q in hd if rest[q[0]][2]>rest[F['helper-l-eye'][0][0]][2]-.3],160000,r);le=rest[sorted({i for q in F['helper-l-eye'] for i in q})].mean(0);_i,_d=tgt('eyebrows/eyebrows-trans-up');_w=_d[:,1].clip(0);bh=(rest[_i][:,1]*_w).sum()/_w.sum()-.13;ax=abs(q2[:,0]);ex=abs(le[0]);arc=bh+.05*np.sin(np.clip((ax-.13)/(ex*1.75-.13),0,1)*2.3);ok=np.where((ax>.1)&(ax<ex*1.8)&(r.random(len(ax))<np.exp(-((q2[:,1]-arc)/.036)**2)))[0];ok=r.permutation(ok)[:420];g0=q2[ok];dr=np.stack([np.sign(g0[:,0])*.075,.025+0*g0[:,0],.012+0*g0[:,0]],1)+r.normal(0,.014,(len(ok),3));S=np.stack([g0+dr*k+n2[ok]*.012 for k in(0,.5,1)],1);h0=rest[J[BN['head']['head']]].mean(0);S=(S-h0)@R['head'].T+P['head'];before=set(bpy.data.objects);strands('br',B(S),.0026,plain('brw',(.02,.013,.009),.95));made+= [o for o in bpy.data.objects if o not in before]
    Rh=R['head'];hc=v[[i for q in hd for i in q]];eye=v[F['helper-l-eye'][0][0]]
    # a cap, or a hood
    loc=(v-P['head'])@Rh;ys=loc[[i for q in hd for i in q]][:,1];ty=ys.max();br=((eye-P['head'])@Rh)[1]+.38
    if role=='agent':
        cap=[q for q in hd if loc[q].mean(0)[1]>br+ (0.05 if loc[q].mean(0)[2]>.2 else -.18)];made.append(mesh('cap',v+nb*.13,cap,M['jacket'],2))
        fz=loc[[i for q in cap for i in q]][:,2].max();bv=[];K=17
        for d_ in(0,1):
            for i in range(K): a=math.pi*(i/(K-1));bv.append(P['head']+Rh@np.array([math.cos(a)*.78,br+.03-.10*d_-.10*math.cos(2*a)*.4,fz-.62+math.sin(a)*(.62+.72*d_)]))
        made.append(mesh('brim',np.array(bv),[[i,i+1,K+i+1,K+i] for i in range(K-1)],M['jacket'],2));sm=made[-1].modifiers.new('t','SOLIDIFY');sm.thickness=.04
    elif who:
        # the real head, carried by the posed neck
        h0=rest[J[BN['head']['head']]].mean(0);C=np.array([[1,0,0],[0,0,-1],[0,1,0.]]);Mx=mathutils.Matrix((C@Rh@C.T).tolist()).to_4x4();Mx.translation=mathutils.Vector(B(P['head']-Rh@h0));
        for o in mine: o.matrix_world=Mx@o.matrix_world;made.append(o)
        nk=(P['neck01']+P['neck02'])/2;Rn=R['neck01'];K=40;tv=[]   # a collar that hides the join
        for h_,o_ in((-.45,1.22),(-.25,1.06),(.05,.92),(.42,.86),(.50,.80),(.2,.74)):
            for i in range(K): a=6.2832*i/K;tv.append(nk+Rn@np.array([o_*math.cos(a),h_-.22*max(0,math.sin(a)),-.05+o_*1.05*math.sin(a)]))
        made.append(mesh('collar',np.array(tv),[[q*K+i,q*K+(i+1)%K,(q+1)*K+(i+1)%K,(q+1)*K+i] for q in range(5) for i in range(K)],M['coat'],2))
    elif role=='op':      # short hair and a headset, seen from behind
        zz_=loc[:,2];hs=[q for q in hd if (loc[q].mean(0)[1]>br+.28 if loc[q].mean(0)[2]>.35 else loc[q].mean(0)[1]>br-(.95 if loc[q].mean(0)[2]<-.1 else .1))]
        made.append(mesh('hair',v+nb*(.10+.03*np.sin(v[:,0]*9)*np.sin(v[:,1]*8+v[:,2]*7))[:,None],hs,fabric('hr',[(.012,.010,.009),(.030,.018,.010),(.05,.045,.04)][seed%3],.55,6,.6),2))
        if seed%2:
            w_=np.percentile(abs(loc[[i for q in hd for i in q]][:,0]),97)+.16;C_=[P['head']+Rh@np.array([w_*math.cos(a),br+.0+(ty-br+.16)*math.sin(a),-.05]) for a in np.linspace(0,math.pi,24)];cu=bpy.data.curves.new('hs','CURVE');cu.dimensions='3D';cu.bevel_depth=.07;sp_=cu.splines.new('POLY');sp_.points.add(23)
            for k,p in enumerate(C_): sp_.points[k].co=(*B(p),1)
            cu.materials.append(M['boot']);q=bpy.data.objects.new('hs',cu);bpy.context.collection.objects.link(q);made.append(q)
            for sg in(1,-1): bpy.ops.mesh.primitive_uv_sphere_add(radius=.38,location=B(P['head']+Rh@np.array([sg*w_,br-.05,-.05])));q=bpy.context.object;q.scale=(.45,1,1);q.data.materials.append(M['boot']);made.append(q)
    else:
        hv=[];A,Z=36,22;w_=np.percentile(abs(loc[[i for q in hd for i in q]][:,0]),97)+.22;zz=loc[[i for q in hd for i in q]][:,2];cz=(zz.max()+zz.min())/2-.05;dz=(zz.max()-zz.min())/2+.25
        for k in range(Z):
            y_=np.interp(k,[0,6,14,Z-1],[ys.min()-.7,br-1.2,br+.3,ty+.28]);s_=np.interp(k,[0,4,10,15,19,Z-1],[1.6,1.12,1.02,.96,.68,.1])
            for i in range(A):
                a=-math.pi/2+2*math.pi*(.13+.74*i/(A-1));fo=1+.05*math.sin(i*1.3+k*.6);hv.append(P['head']+Rh@np.array([w_*s_*fo*math.cos(a),y_,cz-dz*s_*1.12*fo*math.sin(a)*-1*-1]))
        hv=np.array(hv);made.append(mesh('hood',hv,[[k*A+i,k*A+i+1,(k+1)*A+i+1,(k+1)*A+i] for k in range(Z-1) for i in range(A-1)],M['coat'],1));made[-1].modifiers.new('t','SOLIDIFY').thickness=.08
    if role=='agent':     # armor over the jacket
        ch=P['spine02'];ve=[q for q in top if P['spine04'][1]-.4<up(q)[1]<P['clavicle.L'][1]-.25 and abs(((up(q)-ch)@R['spine02'])[0])<1.75 and part[q[0]]==1 and best[q[0]]>.0]
        ve=[q for q in ve if not any(s in max(((b,w) for b in('upperarm01.L','upperarm01.R','upperarm02.L','upperarm02.R','lowerarm01.L','lowerarm01.R') for i,w in W8[b] if int(i)==q[0]),key=lambda x:x[1],default=('',0))[0] and max((w for b in('upperarm01.L','upperarm01.R','upperarm02.L','upperarm02.R','lowerarm01.L','lowerarm01.R') for i,w in W8[b] if int(i)==q[0]),default=0)>.35 for s in('arm',))]
        if ve: vo=mesh('vest',v+nt*.50,ve,M['vest'],2);vo.modifiers.new('t','SOLIDIFY').thickness=.12;made.append(vo);so=vo
        for side in(1,-1):   # the letters, front and back
            c=bpy.data.curves.new('t','FONT');c.body='FBI';c.size=1.75 if side<0 else .95;c.align_x='CENTER';c.align_y='CENTER';c.font=bpy.data.fonts.load(FONT) if os.path.exists(FONT) else c.font;c.extrude=0;c.resolution_u=3
            t=bpy.data.objects.new('t',c);bpy.context.collection.objects.link(t);dg=bpy.context.evaluated_depsgraph_get();me=bpy.data.meshes.new_from_object(t.evaluated_get(dg));bpy.data.objects.remove(t);a=np.array([x.co[:] for x in me.vertices])
            Rs=R['spine02'];mid=ch+Rs@np.array([(.62 if side>0 else 0),(.55 if side>0 else .75),0]);pts=np.stack([mid+Rs@np.array([side*x[0],x[1],side*2.6]) for x in a]);me.vertices.foreach_set('co',B(pts).reshape(-1));me.materials.clear();me.materials.append(M['yellow'])
            tx=bpy.data.objects.new('txt',me);bpy.context.collection.objects.link(tx);rm=tx.modifiers.new('r','REMESH') if 0 else None;sb=tx.modifiers.new('s','SUBSURF');sb.subdivision_type='SIMPLE';sb.levels=sb.render_levels=2
            sw=tx.modifiers.new('w','SHRINKWRAP');sw.target=so;sw.wrap_method='PROJECT';dv=B(Rs@np.array([0,0,1.]));ax=int(np.argmax(abs(dv)));sw.use_project_x,sw.use_project_y,sw.use_project_z=[ax==i for i in range(3)];sw.use_negative_direction=True;sw.use_positive_direction=True;sw.offset=.03;sw.project_limit=4;sw.wrap_mode='ABOVE_SURFACE';made.append(tx)
    if role not in('agent','op','man'):     # cuffs
        for s in 'LR': bpy.ops.mesh.primitive_torus_add(major_radius=.36,minor_radius=.05,location=B(P[f'wrist.{s}']));q=bpy.context.object;q.data.materials.append(M['steel']);q.rotation_euler=mathutils.Vector(B(R[f'lowerarm02.{s}']@(v[J[BN[f'lowerarm02.{s}']['tail']]].mean(0)*0+np.array([0,-1.,0])))).to_track_quat('Z','Y').to_euler();made.append(q)
    root=bpy.data.objects.new('p',None);bpy.context.collection.objects.link(root);floor=min(v[[i for q in body if part[q[0]]==3 for i in q]][:,1]);cx=P['pelvis.L'] if 'pelvis.L' in P else P['root']
    for o in made: o.parent=root
    root.location=(at[0],at[1],-floor);root.rotation_euler=(0,0,math.radians(face))
    if lamp:              # a flashlight in the right hand: a real cone of light, and the glass itself
        wr=B((P['finger3-1.R']+P['finger2-1.R'])/2);dr=np.array(lamp['dir'],float);L=bpy.data.lights.new('fl','SPOT');L.energy=lamp.get('e',9000);L.spot_size=math.radians(lamp.get('a',26));L.spot_blend=.35;L.shadow_soft_size=.12;L.color=(.86,.94,1);bpy.context.view_layer.update();wp=root.matrix_world@mathutils.Vector(wr);l=bpy.data.objects.new('fl',L);d_=mathutils.Vector(dr).normalized();l.location=wp+d_*.9;l.rotation_euler=d_.to_track_quat('-Z','Y').to_euler();bpy.context.collection.objects.link(l)
        bpy.ops.mesh.primitive_cylinder_add(radius=.17,depth=1.5,location=wp+d_*.05);q=bpy.context.object;q.rotation_euler=d_.to_track_quat('Z','Y').to_euler();q.data.materials.append(M['boot']);bpy.ops.mesh.primitive_cylinder_add(radius=.15,depth=.04,location=wp+d_*.83);q=bpy.context.object;q.rotation_euler=d_.to_track_quat('Z','Y').to_euler();gm=bpy.data.materials.new('gl');gm.use_nodes=True;t=gm.node_tree;t.nodes.clear();e=t.nodes.new('ShaderNodeEmission');e.inputs[1].default_value=lamp.get('g',90);e.inputs[0].default_value=(.86,.94,1,1);o_=t.nodes.new('ShaderNodeOutputMaterial');t.links.new(e.outputs[0],o_.inputs[0]);q.data.materials.append(gm)
    return root,P,R
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
def box(c,s,m,bev=0):
    bpy.ops.mesh.primitive_cube_add(size=1,location=c);o=bpy.context.object;o.scale=s;o.data.materials.append(m)
    if bev: b=o.modifiers.new('b','BEVEL');b.width=bev;b.segments=2
    return o
def glow(c,e,n='g'):
    m=bpy.data.materials.new(n);m.use_nodes=True;t=m.node_tree;t.nodes.clear();x=t.nodes.new('ShaderNodeEmission');x.inputs[0].default_value=(*c,1);x.inputs[1].default_value=e;o=t.nodes.new('ShaderNodeOutputMaterial');t.links.new(x.outputs[0],o.inputs[0]);return m
def light(loc,to,e,size,c,spot=None):
    l=bpy.data.lights.new('l','SPOT' if spot else 'AREA');l.energy=e;l.color=c
    if spot:l.spot_size=math.radians(spot);l.spot_blend=.5;l.shadow_soft_size=size
    else:l.size=size
    o=bpy.data.objects.new('l',l);o.location=loc;o.rotation_euler=(mathutils.Vector(to)-mathutils.Vector(loc)).to_track_quat('-Z','Y').to_euler();bpy.context.collection.objects.link(o);return o
def haze(c,s,d,col=(.8,.9,1)):
    m=bpy.data.materials.new('hz');m.use_nodes=True;t=m.node_tree;t.nodes.clear();v=t.nodes.new('ShaderNodeVolumeScatter');v.inputs['Density'].default_value=d;v.inputs['Anisotropy'].default_value=.45;v.inputs['Color'].default_value=(*col,1);o=t.nodes.new('ShaderNodeOutputMaterial');t.links.new(v.outputs[0],o.inputs['Volume']);box(c,s,m)
def tex(m,scale,a,b,kind='noise',bump=.2,rough=None):
    t=m.node_tree;P_=t.nodes['Principled BSDF'];q=t.nodes.new('ShaderNodeTexCoord');n=t.nodes.new({'noise':'ShaderNodeTexNoise','voronoi':'ShaderNodeTexVoronoi','wave':'ShaderNodeTexWave'}[kind]);n.inputs['Scale'].default_value=scale;t.links.new(q.outputs['Object'] if kind!='g' else q.outputs['Generated'],n.inputs['Vector']);r=t.nodes.new('ShaderNodeValToRGB');r.color_ramp.elements[0].position=.35;r.color_ramp.elements[1].position=.65;r.color_ramp.elements[0].color=(*a,1);r.color_ramp.elements[1].color=(*b,1);t.links.new(n.outputs[0],r.inputs[0]);t.links.new(r.outputs[0],P_.inputs['Base Color']);k=t.nodes.new('ShaderNodeBump');k.inputs['Strength'].default_value=bump;t.links.new(n.outputs[0],k.inputs['Height']);t.links.new(k.outputs[0],P_.inputs['Normal']);return m
def start(wet=0):
    bpy.ops.wm.read_factory_settings(use_empty=True);mats(wet);w=bpy.data.worlds.new('w');bpy.context.scene.world=w;w.use_nodes=True;w.node_tree.nodes['Background'].inputs[0].default_value=(.0015,.002,.003,1)
def shoot(loc,to,lens,out,focus,f=1.6,W=1280,spp=40,roll=0,crop=None):
    sc=bpy.context.scene;c=bpy.data.cameras.new('c');c.lens=lens;c.dof.use_dof=True;c.dof.focus_distance=focus;c.dof.aperture_fstop=f*.1;o=bpy.data.objects.new('c',c);o.location=loc;o.rotation_euler=((mathutils.Vector(to)-mathutils.Vector(loc)).to_track_quat('-Z','Y').to_matrix()@mathutils.Matrix.Rotation(math.radians(roll),3,'Z')).to_euler();bpy.context.collection.objects.link(o);sc.camera=o;c.clip_end=900
    y=sc.cycles if 0 else None;sc.render.engine='CYCLES';y=sc.cycles;y.samples=spp;y.use_adaptive_sampling=True;y.adaptive_threshold=.04;y.use_denoising=True;y.denoiser='OPENIMAGEDENOISE';y.max_bounces=5;y.volume_bounces=0;y.sample_clamp_indirect=4;sc.render.resolution_x=W;sc.render.resolution_y=W*9//16;sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - High Contrast';sc.render.filepath=out
    if crop: sc.render.use_border=True;sc.render.use_crop_to_border=False;sc.render.border_min_x,sc.render.border_max_x,sc.render.border_min_y,sc.render.border_max_y=crop
    bpy.ops.render.render(write_still=True)
# ---- Poses (x to their left, y up, z forward) ----
def limbs(**k): return {{'ua':'upperarm01.','ub':'upperarm02.','la':'lowerarm01.','lb':'lowerarm02.','ul':'upperleg01.','um':'upperleg02.','ll':'lowerleg01.','lm':'lowerleg02.','ft':'foot.'}[n[:2]]+n[2]:d for n,d in k.items()}
def p_(arms,legs):
    d={}
    for s,(u,l) in arms.items(): d.update({f'upperarm01.{s}':u,f'upperarm02.{s}':u,f'lowerarm01.{s}':l,f'lowerarm02.{s}':l})
    for s,(u,l) in legs.items(): d.update({f'upperleg01.{s}':u,f'upperleg02.{s}':u,f'lowerleg01.{s}':l,f'lowerleg02.{s}':l})
    return d
STACK=lambda k=0:p_({'R':((-.30,-.75,.45),(.25,.12,1)),'L':((.35,-.85,.30),(-.35,-.05,1))},{'L':((.16,-1,.32+k),(.06,-1,-.30)),'R':((-.16,-1,.02-k),(-.06,-1,-.28))})
AIM=p_({'R':((-.18,-.35,1),(.16,.02,1)),'L':((.22,-.45,.95),(-.35,.12,1))},{'L':((.22,-1,.42),(.10,-1,-.25)),'R':((-.24,-1,-.05),(-.12,-1,-.30))})
WALK=lambda s:p_({'R':((-.22,-1,.18*s),(-.05,-.85,.5)),'L':((.22,-1,-.18*s),(.05,-.85,.5))},{'L':((.05,-1,.34*s),(.03,-1,.10*s-.16)),'R':((-.05,-1,-.30*s),(-.03,-1,-.22*s-.18))})
CUFF=p_({'R':((-.30,-1,-.35),(.62,-.55,-.42)),'L':((.30,-1,-.35),(-.62,-.60,-.42))},{'L':((.05,-1,.26),(.03,-1,-.12)),'R':((-.05,-1,-.22),(-.03,-1,-.34))})
def HOLD(s,k):
    d=WALK(k);x=1 if s=='L' else -1;d.update({f'upperarm01.{s}':(x*.55,-.95,.25),f'upperarm02.{s}':(x*.55,-.95,.25),f'lowerarm01.{s}':(x*.75,-.12,.55),f'lowerarm02.{s}':(x*.75,-.12,.55)});return d
NOD={'spine02':[((1,0,0),4)],'neck01':[((1,0,0),6)],'head':[((1,0,0),7),((0,1,0),9)]}
BOW={'spine02':[((1,0,0),10)],'neck01':[((1,0,0),16)],'head':[((1,0,0),20)]};LEAN={'spine03':[((1,0,0),9)],'head':[((1,0,0),-4)]}
def corridor(out,**k):
    start();wall=tex(plain('wall',(.1,.05,.05),.7),.9,(.05,.020,.018),(.075,.035,.028),'wave',.10);wood=tex(plain('wood',(.05,.025,.012),.35),1.6,(.030,.013,.006),(.060,.028,.013),'noise',.1);car=tex(plain('car',(.1,.02,.02),.95),.55,(.055,.008,.009),(.13,.045,.022),'voronoi',.5);ceil=plain('ce',(.09,.08,.07),.9);brass=plain('br',(.6,.38,.12),.3,Metallic=1)
    box((0,70,-.5),(19,240,1),car);box((0,70,26.5),(19,240,1),ceil);box((-10,70,13),(1,240,27),wall);box((10,70,13),(1,240,27),wall)
    for s in(-1,1):
        box((s*9.4,70,4.2),(.3,240,8.4),wood);box((s*9.3,70,8.5),(.5,240,.35),wood,.08);box((s*9.3,70,.6),(.45,240,1.2),wood,.08)
        for i,y in enumerate(range(-6,190,30)):
            box((s*9.45,y,10.6),(.5,11.4,21.2),wood,.12);box((s*9.2,y,10.2),(.35,9.6,20.4),tex(plain('dr',(.07,.03,.015),.3),1.1,(.045,.018,.008),(.075,.034,.015),'noise',.1),.1);box((s*8.95,y+(-4 if s>0 else 4),9.6),(.35,.4,.4),brass,.1)
            box((s*8.95,y,14.6),(.12,1.7,.9),brass,.05)
            if y>0 and i%1==0: box((s*9.2,y+15,16.5),(.5,.9,1.6),glow((1,.55,.22),5 if i!=2 else .4),.2);light((s*7.9,y+15,17.2),(s*2,y+15,2),620 if i!=2 else 30,1.2,(1,.55,.25))
    for a in range(3): num=0
    light((0,112,24),(0,40,8),9000,6,(.35,.75,.85));haze((0,70,13),(18.8,236,25.8),.0045)
    person((5.4,50,),180,AIM|{},LEAN,seed=1,lamp=dict(dir=(.25,1,-.04),e=60000,a=30,g=0));person((6.1,37),176,STACK(),LEAN,seed=2,mix={'african':1});person((5.0,24),178,STACK(.06),LEAN,seed=3,f=1,lamp=dict(dir=(-.18,1,-.13),e=45000,a=24,g=0));person((-5.6,40),165,AIM,LEAN,seed=4,lamp=dict(dir=(.42,.9,-.03),e=45000,a=24,g=0))
    light((-7,2,22),(4,30,11),3000,3,(.45,.74,.88));light((8,8,24),(0,36,10),1500,2,(1,.20,.10));shoot((-2.6,1,12.2),(2.0,46,11.4),34,out,29,2.2,roll=-1.5,**k)
def door(out,**k):
    start();wall=tex(plain('wall',(.05,.05,.06),.8),.8,(.022,.026,.030),(.036,.042,.046),'noise',.1);wood=plain('wood',(.035,.018,.010),.4);car=tex(plain('car',(.05,.03,.03),.95),1.2,(.020,.013,.013),(.05,.03,.026),'noise',.4);sheet=fabric('sheet',(.32,.33,.34),.9,.5,1.0)
    box((0,0,-.5),(70,80,1),car);box((-20.6,30,14),(29.2,1,28),wall);box((20.6,30,14),(29.2,1,28),wall);box((0,30,25),(13,1,6),wall);box((0,0,28.5),(70,80,1),wall);box((-35,0,14),(1,80,28),wall);box((35,0,14),(1,80,28),wall)
    for x in(-6,6): box((x,29.6,11),(.7,1.6,22),wood,.1)
    box((0,29.6,21.8),(12.6,1.6,.7),wood,.1);d=box((-9.4,24.3,10.8),(.6,11.2,21.4),wood,.1);d.rotation_euler=(0,0,math.radians(-28))
    box((0,62,-.5),(60,60,1),car);box((0,75,14),(60,1,30),wall)
    box((15,2,2.6),(17,20,5),sheet,.9);box((15,-4,5.4),(9,5,1.6),sheet,.7);box((-13,10,3.5),(7,6,7),wood,.2);bpy.ops.mesh.primitive_cylinder_add(radius=.3,depth=4,location=(-13,10,9));bpy.context.object.data.materials.append(wood);bpy.ops.mesh.primitive_cone_add(radius1=2.1,radius2=1.3,depth=2.6,location=(-13.4,10,11.8));bpy.context.object.data.materials.append(fabric('shade',(.25,.18,.10),.9));bpy.context.object.rotation_euler=(0,.35,0)
    person((-1.3,24),-4,AIM,LEAN,seed=11,lamp=dict(dir=(.05,-1,-.05),e=26000,a=30,g=420));person((3.2,30),6,AIM,LEAN,seed=12,mix={'african':1},lamp=dict(dir=(-.26,-1,.0),e=20000,a=26,g=380));person((-3.6,37),-8,STACK(),LEAN,seed=13,f=1);person((2.2,44),2,STACK(.05),LEAN,seed=14)
    light((0,66,20),(0,20,8),26000,7,(.70,.90,1));light((-30,4,24),(0,20,9),1100,4,(.95,.10,.06));light((24,-18,18),(0,24,10),1500,5,(.25,.58,.68));haze((0,20,14),(69,108,28),.0052)
    shoot((3.0,-24,7.4),(-.1,30,11.4),42,out,48,2.6,roll=-3,**k)
def walk(out,who=0,**k):
    start(1)
    EY=14.6 if who and CAST[who]['f'] else 15.6
    if who: M['coat']=fabric('coat',[(.030,.028,.026),(.020,.026,.034),(.050,.032,.022),(.022,.030,.024),(.040,.018,.018)][who%5],.92,1.6,.5,.15);M['skin']=plain('hs',tuple(np.array(CAST[who]['skin'])*.9),.5)
    asp=tex(plain('asp',(.02,.02,.02),.12),.35,(.010,.011,.012),(.022,.023,.024),'noise',.12);P_=asp.node_tree.nodes['Principled BSDF'];P_.inputs['Roughness'].default_value=.13;br=tex(plain('br',(.05,.03,.025),.7),.8,(.030,.017,.014),(.052,.030,.024),'noise',.3);fr=plain('fr',(.02,.02,.022),.3,Metallic=.8)
    box((0,40,-.5),(400,300,1),asp);box((-34,62,30),(56,2,60),br);box((34,62,30),(56,2,60),br);box((0,62,45),(14,2,40),br);box((0,59.5,19.6),(26,6,.8),fr,.1);box((0,64,9.6),(12,.4,19.2),glow((1,.62,.30),.8))
    for x in(-6,0,6): box((x,62.5,12.5),(.6,1,25),fr)
    for i,ch in enumerate('HOTEL'):
        c=bpy.data.curves.new('h','FONT');c.body=ch;c.size=7;c.align_x='CENTER';c.extrude=.12;c.bevel_depth=.05;c.font=bpy.data.fonts.load(FONT);o=bpy.data.objects.new('h',c);o.location=((i-2)*6.4,56,22.6);o.rotation_euler=(math.pi/2,0,0);bpy.context.collection.objects.link(o);c.materials.append(glow((1,.05,.03),14 if i!=3 else .8))
    light((0,55,24),(0,20,10),1300,8,(1,.10,.06));light((0,60,20),(0,30,2),2600,8,(1,.60,.30))
    for s,c in((-1,(.05,.18,1)),(1,(1,.05,.03))):
        box((s*22,36,5.0),(9,20,6),plain('car',(.006,.007,.010),.25));box((s*22,38,10.0),(7.6,9,4.2),plain('car2',(.004,.005,.007),.15));box((s*20.6,33,13.2),(2.6,1.6,1),glow(c,60),.2);box((s*23.6,33,13.2),(2.6,1.6,1),glow((.05,.18,1) if s>0 else (1,.05,.03),9),.2);light((s*17,19,15),(0,13,12),5200,1.6,c)
        for x in(-2.8,2.8): box((s*22+x,23.7,5.2),(1.7,.3,1.1),glow((.95,.97,1),20),.2)
    person((-4.1,13.6),9,HOLD('L',1),{'head':[((0,1,0),-14)]},seed=21);person((4.1,14.2),-9,HOLD('R',-1),{'head':[((0,1,0),18)]},seed=22,mix={'african':1});person((0,11.6),-3,CUFF,NOD if who else BOW,role='caught',seed=23,who=who);person((-10.5,30),16,STACK(),None,seed=24,f=1)
    light((-9,-12,26),(0,12,12),4200,4,(.62,.80,.90))
    if who: light((-6.5,-7,19),(0,11,EY),(3900 if CAST[who]['skin'][0]<.2 else 1900),1.2,(.80,.89,1),13);light((7,-2,16),(0,11,EY),(900 if CAST[who]['skin'][0]<.2 else 420),1.0,(1,.22,.14),14);haze((0,40,20),(120,120,40),.0011)
    r=np.random.default_rng(5);n=2600;q=np.stack([r.uniform(-34,34,n),r.uniform(2,58,n),r.uniform(0,42,n)],1);ln=r.uniform(.8,2.4,n);strands('rain',np.stack([q,q+np.stack([ln*.05,0*ln,ln],1)],1),.0065,glow((.75,.86,.95),.34))
    shoot((1.0,-9.5,EY-1.1),(.1,14,EY-.55),66,out,20.6,1.7,roll=1.6,**k)
