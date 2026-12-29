"""Build an editable clock and animate one of three camera/lighting studies in Blender 5."""
import argparse
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

PI = math.pi
RAD = PI/180
Z = 1.107
FPS = 24
WIDTH, HEIGHT = 1280,720


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('mode',choices=['A','B','hero'])
    p.add_argument('--device',choices=['CPU','OPTIX','CUDA'],default='CPU')
    p.add_argument('--samples',type=int,default=24)
    p.add_argument('--render',action='store_true')
    p.add_argument('--frames',type=int,nargs='+',help='Zero-based preview frames')
    p.add_argument('--percent',type=int,default=100)
    return p.parse_args(sys.argv[sys.argv.index('--')+1:])


def material(name, rgb, metal, rough, anis=0):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*rgb,1)
    m.use_nodes=True
    bs=m.node_tree.nodes.get('Principled BSDF')
    for label,value in [('Base Color',(*rgb,1)),('Metallic',metal),('Roughness',rough),('Anisotropic',anis)]:
        if label in bs.inputs:
            bs.inputs[label].default_value=value
    return m


def collection(name):
    global group
    group=bpy.data.collections.new(name)
    scene.collection.children.link(group)


def add(obj):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    group.objects.link(obj)
    return obj


def finish(obj,mat,bevel=0):
    obj.data.materials.append(mat)
    if bevel:
        m=obj.modifiers.new('Edge highlight','BEVEL')
        m.width=bevel
        m.segments=4
        m.harden_normals=True
        m=obj.modifiers.new('Normals','WEIGHTED_NORMAL')
        m.keep_sharp=True
    return obj


def cylinder(name,xyz,r,depth,mat,bevel=0,front=True,steps=160):
    bpy.ops.mesh.primitive_cylinder_add(vertices=steps,radius=r,depth=depth,location=xyz,
                                       rotation=(PI/2 if front else 0,0,0))
    ob=add(bpy.context.object)
    ob.name=name
    for poly in ob.data.polygons:
        poly.use_smooth=len(poly.vertices)==4
    return finish(ob,mat,bevel)


def box(name,xyz,size,mat,bevel=0,angle=0):
    bpy.ops.mesh.primitive_cube_add(size=1,location=xyz)
    o=add(bpy.context.object)
    o.name=name
    for v in o.data.vertices:
        for i,scale in enumerate(size):
            v.co[i]*=scale
    o.rotation_euler[1]=angle
    return finish(o,mat,bevel)


def ring(name,r_outer,r_inner,y,depth,mat,bevel=0,z=Z):
    pts=[]
    quads=[]
    count=224
    for i in range(count):
        a=2*PI*i/count
        for r,v in [(r_outer,depth/2),(r_outer,-depth/2),(r_inner,-depth/2),(r_inner,depth/2)]:
            pts.append((r*math.sin(a),y+v,z+r*math.cos(a)))
        j=i*4
        nxt=(i+1)%count*4
        for k in range(4):
            b=(k+1)%4
            quads.append((j+k,j+b,nxt+b,nxt+k))
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(pts,[],quads)
    mesh.update()
    for i,p in enumerate(mesh.polygons):
        p.use_smooth=i%2==0
    ob=add(bpy.data.objects.new(name,mesh))
    return finish(ob,mat,bevel)


def word(name,text,z,size,mat,y=-.112,space=1.25):
    crv=bpy.data.curves.new(name,'FONT')
    crv.body=text
    crv.align_x='CENTER'
    crv.align_y='CENTER'
    crv.size=size
    crv.space_character=space
    crv.extrude=.0008
    crv.bevel_depth=.00025
    crv.resolution_u=8
    ob=add(bpy.data.objects.new(name,crv))
    ob.rotation_euler[0]=PI/2
    ob.location=(0,y,z)
    return finish(ob,mat)


def raised_hand(name,rad,length,width,y,mat,fill):
    parent=add(bpy.data.objects.new(name+' drive',None))
    parent.empty_display_size=.05
    parent.location=(0,0,Z)
    q=math.sin(rad)
    v=math.cos(rad)
    for i,(w,ln,mid,dy,m) in enumerate([(width,length+.09,(length-.09)*.5,y,mat),
                      (width*.54,length*.68,length*.56,y-.008,fill)]):
        obj=box(name+(' / Inlay' if i else ''),(q*mid,dy,v*mid),(w,.014 if not i else .004,ln),
            m,.004 if not i else .0016,rad)
        obj.parent=parent


def model():
    steel=material('Satin nickel',(.52,.55,.58),.93,.26,.28)
    polish=material('Polished edge',(.74,.78,.8),.99,.14)
    dark=material('Darkened steel',(.035,.052,.065),.79,.29)
    enamel=material('Petrol enamel',(.009,.067,.077),.51,.32)
    ink=material('Graphite',(.008,.014,.019),.26,.37)
    brass=material('Warm brass',(.85,.435,.145),.86,.20)
    bone=material('Ivory inlays',(.93,.89,.73),.14,.28)
    orange=material('Vermilion',(.98,.073,.014),.30,.26)
    aqua=material('Blue-green print',(.32,.66,.68),.14,.34)
    collection('01 | Case and base')
    cylinder('Case',(0,.186,Z),.978,.536,steel,.047,steps=256)
    cylinder('Back',(0,.46,Z),.876,.042,dark,.016)
    ring('Body relief',.983,.962,.295,.026,dark,.003)
    ring('Rear pinstripe',.981,.954,.361,.012,brass,.002)
    ring('Gasket',.986,.942,-.041,.048,ink,.007)
    ring('Outer shoulder',1,.864,-.140,.16,steel,.021)
    ring('Bright rim',.989,.964,-.216,.018,polish,.006)
    ring('Front satin',.964,.9,-.218,.012,dark,.004)
    bpy.ops.mesh.primitive_torus_add(major_radius=.939,minor_radius=.027,major_segments=256,
             minor_segments=40,location=(0,-.226,Z),rotation=(PI/2,0,0))
    tor=add(bpy.context.object)
    tor.name='Swept bezel'
    for f in tor.data.polygons:
        f.use_smooth=True
    finish(tor,material('Brushed champagne',(.77,.58,.36),.94,.215))
    ring('Gold lip',.904,.878,-.214,.021,brass,.004)
    ring('Rehaut',.878,.841,-.158,.101,dark,.007)
    ring('Fine inner bright edge',.853,.838,-.202,.009,polish,.002)
    for i in range(180):
        a=i*PI/90
        box('Knurl %03d'%i,(.979*math.sin(a),.084,Z+.979*math.cos(a)),
            (.014,.136,.011),dark,.003,a)
    box('Floating foot',(0,.103,.055),(1.29,.595,.108),dark,.049)
    box('Brass line',(0,.103,.089),(1.274,.578,.018),brass,.008)
    for x in (-.284,.284):
        cylinder('Stand',(x,.114,.158),.086,.161,steel,.012,False,64)
    cylinder('Stem',(0,.136,2.095),.075,.062,brass,.009,False)
    cylinder('Knob',(0,.136,2.147),.143,.07,dark,.011,False)
    cylinder('Top cap',(0,.136,2.183),.121,.009,brass,.003,False)
    for i in range(46):
        a=i*2*PI/46
        cylinder('Knob rib',(.142*math.cos(a),.136+.142*math.sin(a),2.146),.0055,.047,steel,0,False,10)
    collection('02 | Dial and applied indices')
    cylinder('Dial',(0,-.092,Z),.856,.034,enamel,.006,steps=256)
    ring('Outer printed track',.809,.805,-.111,.002,aqua)
    ring('Inner track',.637,.635,-.111,.002,aqua)
    for i in range(60):
        a=i*PI/30
        is_hour=i%5==0
        r=.718 if is_hour else .777
        if is_hour:
            for dx in ([-.024,.024] if i==0 else [0]):
                x=r*math.sin(a)+dx
                z=Z+r*math.cos(a)
                box('Hour %02d'%i,(x,-.121,z),(.036,.021,.139),brass,.004,a)
                box('Hour lume %02d'%i,(x,-.134,z),(.021,.006,.114),bone,.002,a)
        else:
            box('Minute %02d'%i,(r*math.sin(a),-.112,Z+r*math.cos(a)),(.009,.004,.038),bone,.001,a)
    word('Signature','I N D E X',Z+.411,.082,bone)
    word('Reference','N O .   0 1',Z+.311,.043,aqua)
    for x in (-.043,0,.043):
        box('Signature mark',(x,-.113,Z+.525),(.018,.005,.077 if x==0 else .042),brass,.002,.21)
    z0=Z-.377
    ring('Seconds trim',.218,.206,-.115,.008,brass,.0016,z0)
    cylinder('Seconds register',(0,-.116,z0),.207,.008,ink,.003)
    for i in range(60):
        a=i*PI/30
        r=.179 if i%5==0 else .19
        box('Seconds division',(r*math.sin(a),-.123,z0+r*math.cos(a)),
            (.006,.003,.035 if i%5==0 else .013),bone if i%5==0 else aqua,0,a)
    collection('03 | Hands')
    raised_hand('Hour',(10+8/60)*30*RAD,.48,.064,-.148,brass,bone)
    raised_hand('Minute',8*6*RAD,.696,.040,-.168,brass,bone)
    for name,r,depth,y,m in [('Axle',.063,.015,-.181,brass),('Pivot',.033,.01,-.190,dark),
                             ('Axle cap',.017,.006,-.197,polish)]:
        cylinder(name,(0,y,Z),r,depth,m,.002,steps=64)
    seconds=add(bpy.data.objects.new('Small seconds · stepped',None))
    seconds.empty_display_size=.06
    seconds.location=(0,-.139,z0)
    for name,dims,pos,m in [('Needle',(.010,.007,.248),(0,0,.058),orange),
                             ('Counterweight',(.023,.01,.043),(0,0,-.046),orange)]:
        ob=box(name,pos,dims,m,.002)
        ob.parent=seconds
    cylinder('Seconds axle',(0,-.146,z0),.026,.013,brass,.002,steps=48)
    cylinder('Seconds pin',(0,-.155,z0),.012,.006,orange,.001,steps=32)
    return seconds


def aim(o,where):
    o.rotation_mode='QUATERNION'
    o.rotation_quaternion=(Vector(where)-o.location).to_track_quat('-Z','Y')


def area(name,xyz,w,h,watts,color,target=(0,0,Z)):
    data=bpy.data.lights.new(name,'AREA')
    data.shape='RECTANGLE'
    data.size=w
    data.size_y=h
    data.energy=watts
    data.color=color
    ob=add(bpy.data.objects.new(name,data))
    ob.location=xyz
    aim(ob,target)
    return ob


def studio():
    collection('04 | Studio')
    floor=material('Slate backdrop',(.011,.035,.041),.08,.53)
    path=[(-20,0)]+[(2.95+2*math.sin(i*PI/64),2*(1-math.cos(i*PI/64))) for i in range(33)]+[(4.95,18)]
    mesh=bpy.data.meshes.new('Cyclorama')
    mesh.from_pydata([(x,y,z) for y,z in path for x in (-30,30)],[],
                     [(2*i,2*i+1,2*i+3,2*i+2) for i in range(len(path)-1)])
    mesh.update()
    for f in mesh.polygons:
        f.use_smooth=True
    finish(add(bpy.data.objects.new('Cyclorama',mesh)),floor)
    scene.world=bpy.data.worlds.new('Night')
    scene.world.use_nodes=True
    scene.world.node_tree.nodes['Background'].inputs[0].default_value=(.014,.025,.048,1)
    scene.world.node_tree.nodes['Background'].inputs[1].default_value=.20
    area('Key · soft box',(-3.3,-3.8,5.8),3.0,2.8,410,(1,.84,.67))
    area('Overhead · thin',(0,.95,5.4),3.6,.58,270,(.69,.88,1))
    area('Rim · cool',(3.1,2,2.8),.5,3.3,430,(.50,.80,1))
    area('Backdrop',(0,2.6,2.1),2.6,1.8,235,(.25,.74,.74),(0,4.9,1.6))
    area('Fill',(0,-4,1.4),4.5,3,53,(.55,.75,.95))
    sweep=area('Strip · sweep',(0,-3,Z),.54,3.8,318,(1,.80,.52))
    cam=add(bpy.data.objects.new('Camera · 72 mm',bpy.data.cameras.new('Product camera')))
    cam.data.lens=72
    cam.data.sensor_width=36
    cam.data.clip_start=.025
    scene.camera=cam
    return cam,sweep


def setup(args):
    r=scene.render
    r.engine='CYCLES'
    r.resolution_x=WIDTH
    r.resolution_y=HEIGHT
    r.resolution_percentage=args.percent
    r.fps=FPS
    r.image_settings.file_format='PNG'
    r.image_settings.color_mode='RGB'
    r.image_settings.compression=20
    r.use_persistent_data=True
    r.filepath='//frames/'
    scene.view_settings.view_transform='AgX'
    scene.view_settings.look='AgX - Medium High Contrast'
    c=scene.cycles
    c.samples=args.samples
    c.max_bounces=3
    c.use_adaptive_sampling=False
    c.use_denoising=True
    c.seed=121
    c.use_animated_seed=False
    if args.device!='CPU':
        prefs=bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type=args.device
        prefs.refresh_devices()
        for dev in prefs.devices:
            dev.use=dev.type==args.device
        if not any(dev.use for dev in prefs.devices):
            raise ValueError('Device unavailable. Choose --device CPU or an installed Cycles backend.')
        c.device='GPU'
        if args.device=='OPTIX':
            c.denoiser='OPTIX'
    else:
        c.device='CPU'
    scene.frame_start=1
    scene.frame_end=240 if args.mode=='hero' else 72


def smooth(t):
    t=max(0,min(1,t))
    return t*t*(3-2*t)


def pose(mode,n):
    if mode!='hero':
        u=smooth(n/71)
        return (32-56*u if mode=='A' else 32,-66+113*u if mode=='B' else -66,9.65,9,(0,0,1.09))
    if n<72:
        u=smooth(n/71)
        return (-26+21*u,-56+34*u,2.18+2.31*u,16-8*u,(0,-.13,.776+.363*u))
    if n<144:
        u=smooth((n-72)/71)
        return (64-30*u,-32+74*u,5.5+1.05*u,13-7*u,(.4-.18*u,0,1.31-.10*u))
    u=smooth((n-144)/80)
    return (32-18*u,-66+13*u,9.90+.79*u,9-3*u,(-.91,0,1.08))


def animate(mode,clock,cam,light):
    meta=[]
    points=[(-.718,-.137,Z),(0,-.137,Z+.718),(.718,-.137,Z)]
    perimeter=[(r*math.sin(i*RAD),-.252,Z+r*math.cos(i*RAD)) for r in (.939,.951) for i in range(360)]
    for n in range(scene.frame_end):
        angle,az,dist,tilt,target=pose(mode,n)
        v=dist*math.cos(tilt*RAD)
        cam.location=Vector(target)+Vector((v*math.sin(angle*RAD),-v*math.cos(angle*RAD),dist*math.sin(tilt*RAD)))
        aim(cam,target)
        light.location=(3.7*math.sin(az*RAD),-3.7*math.cos(az*RAD),1.97)
        aim(light,(0,0,Z))
        sec=37+(n+12)//24 if mode=='hero' else 37
        clock.rotation_euler[1]=sec*6*RAD
        for name,period in [('Minute drive',3600),('Hour drive',43200)]:
            shaft=bpy.data.objects[name]
            shaft.rotation_euler[1]=sec*2*PI/period
            shaft.keyframe_insert(data_path='rotation_euler',frame=n+1)
        for ob in (cam,light):
            for attr in ('location','rotation_quaternion'):
                ob.keyframe_insert(data_path=attr,frame=n+1)
        clock.keyframe_insert(data_path='rotation_euler',frame=n+1)
        bpy.context.view_layer.update()
        # Projection in reference 1280x720 pixels, independent of preview scaling.
        def project(pt):
            v=world_to_camera_view(scene,cam,Vector(pt))
            return [round(v.x*WIDTH,3),round((1-v.y)*HEIGHT,3)]
        item=dict(n=n,camera=round(angle,5),light=round(az,5),radius=round(dist,5),
                  elevation=round(tilt,5),seconds=sec,marks=list(map(project,points)))
        if mode!='hero':
            item['rim']=list(map(project,perimeter))
        meta.append(item)
    return meta


if __name__=='__main__':
    a=cli()
    if not bpy.app.background or bpy.app.version<(5,0,0):
        raise ValueError('Start a fresh Blender 5+ process with -b --factory-startup')
    if a.samples<1 or not (10<=a.percent<=100):
        raise ValueError('Check sample count and preview percent')
    dest=a.out.resolve()/a.mode
    dest.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.name='INDEX 01 · '+a.mode
    setup(a)
    clock=model()
    cam,strip=studio()
    metadata=animate(a.mode,clock,cam,strip)
    for n,name in ([(0,'Dial'),(72,'Profile'),(144,'Packshot'),(224,'Settle')] if a.mode=='hero'
                   else [(0,'Reference'),(35,'Half'),(71,'Finish')]):
        scene.timeline_markers.new(name,frame=n+1)
    scene.frame_set(1)
    for ar in bpy.context.screen.areas:
        if ar.type=='VIEW_3D':
            ar.spaces.active.region_3d.view_perspective='CAMERA'
            ar.spaces.active.overlay.show_overlays=False
    (dest/'camera.json').write_text(json.dumps(metadata,separators=(',',':')),'utf8')
    bpy.ops.wm.save_as_mainfile(filepath=str(dest/'dial.blend'))
    if a.frames or a.render:
        frames=dest/'frames'
        frames.mkdir()
        if a.frames:
            for n in a.frames:
                if not 0<=n<scene.frame_end:
                    raise ValueError(f'Invalid N{n}')
                scene.frame_set(n+1)
                scene.render.filepath=str(frames/f'{n+1:04}.png')
                bpy.ops.render.render(write_still=True)
        else:
            bpy.ops.render.render(animation=True)
