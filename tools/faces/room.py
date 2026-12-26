import sys,time;from scene2 import *
from cast import CAST
W,SPP=int(sys.argv[1]),int(sys.argv[2]);OUT=sys.argv[3];t0=time.time();rng=np.random.default_rng(8)
start();M['coat']=fabric('coat',(.055,.060,.070),.7,.9,.6);M['vest']=fabric('trouser',(.035,.037,.042),.85,1,.5);M['skin']=plain('sk2',(.33,.19,.13),.5)
def pic(path,e):
    m=bpy.data.materials.new('pic');m.use_nodes=True;t=m.node_tree;t.nodes.clear();i=t.nodes.new('ShaderNodeTexImage');i.image=bpy.data.images.load(os.path.abspath(path),check_existing=True);x=t.nodes.new('ShaderNodeEmission');x.inputs[1].default_value=e;o=t.nodes.new('ShaderNodeOutputMaterial');t.links.new(i.outputs[0],x.inputs[0]);t.links.new(x.outputs[0],o.inputs[0]);return m
def sheet(P,mat,nx=1,name='sh'):      # P(u,v) -> point; u,v in 0..1
    vs=[P(i/nx,j) for j in(0,1) for i in range(nx+1)];me=bpy.data.meshes.new(name);me.from_pydata([tuple(p) for p in vs],[],[(i,i+1,nx+2+i,nx+1+i) for i in range(nx)]);uv=me.uv_layers.new()
    for f in me.polygons:
        for l in f.loop_indices: k=me.loops[l].vertex_index;uv.data[l].uv=((k%(nx+1))/nx,k//(nx+1))
    me.materials.append(mat);o=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(o);return o
def tube(pts,rad,mat,cyc=False):
    c=bpy.data.curves.new('tb','CURVE');c.dimensions='3D';c.bevel_depth=rad;s=c.splines.new('POLY');s.points.add(len(pts)-1);s.use_cyclic_u=cyc
    for i,p in enumerate(pts): s.points[i].co=(*p,1)
    c.materials.append(mat);o=bpy.data.objects.new('tb',c);bpy.context.collection.objects.link(o);return o
TEAL,RED,WARM=(.16,.62,.78),(1,.035,.025),(1,.60,.30)
# ---- The room ----
fl=tex(plain('fl',(.012,.013,.015),.12),.25,(.008,.009,.011),(.016,.017,.020),'noise',.015);fl.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value=.11
dark=plain('dk',(.020,.021,.024),.55);panel=tex(plain('pn',(.02,.02,.024),.4),.3,(.013,.014,.017),(.024,.025,.029),'noise',.06);metal=plain('mt',(.03,.032,.036),.32,Metallic=.7);desk=plain('dsk',(.018,.018,.021),.22)
box((0,90,-.5),(400,420,1),fl);box((0,90,84),(400,420,1),dark)
for i in range(-9,10): box((i*18+4,90,.012),(.10,420,.02),plain('ln',(.002,.002,.002),.6))
for j in range(0,16): box((0,-20+j*18,.012),(400,.10,.02),plain('ln',(.002,.002,.002),.6))
for y in range(10,210,26): box((0,y,79),(400,1.6,6),metal)
for x in range(-120,140,30): box((x,90,80.5),(1.4,420,3),metal)
# the curved wall of screens
cx,cy,Rw=-26,28,128
def on(a,z,rd=Rw): return (cx+rd*math.sin(a),cy+rd*math.cos(a),z)
a0,a1=-.70,.56;z0,z1=17,58
sheet(lambda u,v:on(a0+(a1-a0)*u,z0+(z1-z0)*v),pic('room/wall.png',2.1),64)
sheet(lambda u,v:on(a0-.03+(a1-a0+.06)*u,z0-1.6+(z1-z0+3.2)*v,Rw+.8),metal,64);sheet(lambda u,v:on(-1.5+2.12*u,84*v,Rw+3),panel,64)
tube([on(a0+(a1-a0)*u,z0-2.6,Rw-.6) for u in np.linspace(0,1,60)],.22,glow(RED,7))
# rings of light under the ceiling
C=(-14,78);ring=lambda R_,a,b,z:[(C[0]+R_*math.cos(t),C[1]+R_*.82*math.sin(t),z) for t in np.linspace(a,b,90)]
tube(ring(78,-.9,.62*math.pi,70),.75,glow((.55,.90,1),11));tube(ring(78,.64*math.pi,1.70*math.pi,70),.95,glow(RED,15));tube(ring(86,.1,1.9*math.pi,73),.45,glow(RED,6));tube(ring(84,-.5,2*math.pi-.5,74.5),2.6,metal)
for x,y,l,c in((24,40,26,TEAL),(-52,60,22,TEAL),(52,70,40,RED),(66,30,30,RED)): box((x,y,76.4),(4.6,l,.4),glow(c,5 if c is TEAL else 8))
# the red corridor on the right, and someone in it
box((70,196,42),(1.2,90,84),panel);box((60,152,42),(18,2,84),panel);box((110,240,42),(90,2,84),glow((.55,.01,.008),.35))
for y in range(150,240,22): box((87,y,58),(26,1.1,1.1),glow(RED,16));box((71.2,y,29),(.5,1.0,56),glow(RED,6))
box((87,190,60),(34,90,2),dark)
light((86,205,52),(80,120,4),30000,14,RED,64);light((79,176,50),(74,90,0),9000,7,RED,40);light((74,150,44),(80,122,14),9000,2,RED,40)
# the wall with the emblem
ew=box((101,96,42),(2,220,84),panel);
for y in range(0,200,22): box((99.8,y,42),(.4,.5,84),metal)
em=bpy.data.meshes.new('em');
E0=(98.2,124,38);N=72;Q=[(E0[0],E0[1]+17.5*math.cos(k*2*math.pi/N),E0[2]+17.5*math.sin(k*2*math.pi/N)) for k in range(N)];em.from_pydata(Q,[],[tuple(range(N))]);uv=em.uv_layers.new()
for l in em.loops: k=l.vertex_index;uv.data[l.index].uv=(.5-.5*math.cos(k*2*math.pi/N),.5+.5*math.sin(k*2*math.pi/N))
mt=plain('emb',(.5,.5,.5),.38);ti=mt.node_tree.nodes.new('ShaderNodeTexImage');ti.image=bpy.data.images.load(os.path.abspath('room/emblem.png'));P_=mt.node_tree.nodes['Principled BSDF'];mt.node_tree.links.new(ti.outputs[0],P_.inputs['Base Color']);mt.node_tree.links.new(ti.outputs[0],P_.inputs['Emission Color']);P_.inputs['Emission Strength'].default_value=.10;em.materials.append(mt);bpy.context.collection.objects.link(bpy.data.objects.new('em',em))
tube([(98.3,E0[1]+18*math.cos(t),E0[2]+18*math.sin(t)) for t in np.linspace(0,2*math.pi,90)],.55,plain('rim',(.55,.50,.42),.25,Metallic=1),True)
light((80,116,78),(99,124,38),150000,2.0,WARM,40)
for y in(62,92,156): light((97,y,1.5),(99.5,y,26),2600,.8,WARM,60);box((97,y,.5),(1.4,1.4,.8),glow(WARM,30),.2)
# ---- Desks and people ----
def monitor(x,y,z,yaw,k,w=6.2,e=2.6):
    h=w*.62;a=math.radians(yaw);c,s=math.cos(a),math.sin(a);T=lambda u,d,v:(x+u*c-d*s,y+u*s+d*c,z+v)
    o=box(T(0,.22,h/2),(w+.35,.3,h+.35),dark,.08);o.rotation_euler=(0,0,a);sheet(lambda u,v:T((u-.5)*w,0,v*h),pic(k if isinstance(k,str) else f'room/s{k}.png',e));o=box(T(0,.6,-.9),(.5,.4,2),dark);o.rotation_euler=(0,0,a)
SIT=lambda k=0:p_({'R':((-.25,-1,.42+k),(.20,-.12,1)),'L':((.25,-1,.42-k),(-.20,-.10,1))},{'L':((.22,-.10,1),(.05,-1,.05)),'R':((-.22,-.10,1),(-.05,-1,.05))})
CHAIR=lambda x,y,f=0:[box((x,y-1.5,8.4),(4.6,.8,7.2),dark,.5),box((x,y+.9,4.0),(4.9,4.8,.9),dark,.4),box((x,y+.6,2),(.6,.6,3.4),metal),box((x-2.7,y+.7,6.4),(.5,3.4,.5),dark,.2),box((x+2.7,y+.7,6.4),(.5,3.4,.5),dark,.2)]
n=0
for row,(y,xs) in enumerate(((58,(-66,-40,-14,12,36)),(86,(-74,-48,-22,4,30)),(112,(-62,-34,-6,22)))):
    x0,x1=min(xs)-13,max(xs)+13;box(((x0+x1)/2,y+7.5,7.3),(x1-x0,7,.45),desk,.1);box(((x0+x1)/2,y+10.6,3.6),(x1-x0,.5,7.2),panel);box(((x0+x1)/2,y+3.95,7.3),(x1-x0,.10,.16),glow(RED,3.2))
    for x in xs:
        n+=1
        for i,dx in enumerate((-6.7,0,6.7)):
            if (n+i)%7 or i==1: monitor(x+dx,y+8.3+(.0 if i==1 else -.8),8.9,(0,0,0)[i]+(-dx*2.4),int(rng.integers(0,4)))
        if n in(4,9): continue      # an empty chair
        person((x+rng.uniform(-1,1),y),180+rng.uniform(-9,9),SIT(rng.uniform(-.1,.1)),{'head':[((0,1,0),rng.uniform(-24,24)),((1,0,0),rng.uniform(-2,9))],'spine02':[((1,0,0),6)]},role='op',seed=30+n,f=n%3==0,mix=[None,{'african':1},{'asian':1}][n%3]);CHAIR(x,y)
    light((x0*.5+x1*.5-20,y+13,40),(x0*.5+x1*.5-14,y,9),34000,8,TEAL,88);light((x0*.5+x1*.5+34,y+8,36),(x0*.5+x1*.5+8,y,9),11000,5,RED,84)
# the one in front, seen over the shoulder
CAST[30]={**CAST[17],'seed':77,'style':'short','len':.24,'hair':CAST[1]['hair'],'beard':None,'t':{}}
X,Y=19.5,-1
box((X-1,Y+8.2,7.3),(44,8,.5),desk,.12);box((X-1,Y+12,3.6),(44,.5,7.2),panel);box((X-1,Y+4.15,7.3),(44,.10,.18),glow(RED,3))
monitor(X-14.5,Y+7.2,8.9,24,'room/s1.png',8.6,1.9);monitor(X-5.3,Y+9.2,8.9,7,'room/app.png',9.4,2.3);monitor(X+5.0,Y+9.2,8.9,-7,'room/s3.png',9.4,1.9);monitor(X+14.2,Y+7.2,8.9,-24,'room/s2.png',8.6,1.9)
box((X-5,Y+5.6,7.65),(4.6,1.5,.18),dark,.06);o=box((X+8.5,Y+5.8,7.6),(2.1,2.9,.05),plain('pp',(.5,.48,.43),.8));o.rotation_euler=(0,0,.3)
bpy.ops.mesh.primitive_cylinder_add(radius=.42,depth=1.1,location=(X+12.4,Y+6,8.1));bpy.context.object.data.materials.append(plain('cup',(.35,.33,.30),.4))
person((X,Y),186,SIT(.06),{'head':[((0,1,0),20),((1,0,0),3)],'spine02':[((1,0,0),7)]},role='op',seed=61);CHAIR(X,Y)
light((X-12,Y+13,26),(X,Y,12),20000,2.5,TEAL,50);light((X+16,Y+7,28),(X,Y,13),16000,2,RED,44);light((X-16,Y-16,26),(X,Y,12),2200,5,TEAL,40)
person((80,122),4,WALK(.8),None,role='op',seed=70)
# soft light from the screens, and a little haze for the beams
light((-8,-6,72),(-14,72,8),80000,26,(.32,.70,.85));light((-26,146,38),(-20,40,8),16000,44,TEAL);light((0,20,74),(0,70,0),2600,40,(.5,.7,.85));light((-70,40,66),(-30,70,6),7000,14,RED)
haze((0,96,42),(260,236,80),.00055)
print('built',round(time.time()-t0),flush=True)
shoot((7,-31,21.5),(13,60,22.8),22.5,OUT,45,5.0,W=W,spp=SPP);print('done',round(time.time()-t0),flush=True)
