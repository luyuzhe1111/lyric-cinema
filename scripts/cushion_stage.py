"""Render a common 120 Hz pool shot into one 30 fps program with four cameras.
Run with Blender 5.0+ and --factory-startup. No linked assets or web access.
"""
from pathlib import Path
import sys, math as m, argparse, json
import bpy
from mathutils import Quaternion, Vector
from bpy_extras.object_utils import world_to_camera_view
import numpy as np

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import cushion_path as path

pi=m.pi
R,X,Y=path.R,path.X,path.Y


def mat(name,col,rough=.34,metal=0):
    p=bpy.data.materials.new(name)
    p.diffuse_color=(*col,1)
    p.use_nodes=True
    sh=p.node_tree.nodes.get('Principled BSDF')
    for key,val in [('Base Color',(*col,1)),('Roughness',rough),('Metallic',metal)]:
        sh.inputs[key].default_value=val
    return p


def weave(p):
    t=p.node_tree
    noise=t.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value=1950
    noise.inputs['Detail'].default_value=2
    t.links.new(t.nodes.new('ShaderNodeTexCoord').outputs['Object'],noise.inputs['Vector'])
    # Colour variation only. Avoid animated high-frequency normal noise.
    mix=t.nodes.new('ShaderNodeMixRGB')
    mix.inputs[1].default_value=(.002,.022,.044,1)
    mix.inputs[2].default_value=(.006,.18,.227,1)
    t.links.new(noise.outputs['Fac'],mix.inputs[0])
    sh=t.nodes.get('Principled BSDF')
    t.links.new(mix.outputs[0],sh.inputs['Base Color'])
    sh.inputs['Sheen Weight'].default_value=.014
    return p


def finish(o,name,p,bevel=0):
    o.name=name
    if p:o.data.materials.append(p)
    if bevel:
        b=o.modifiers.new('Rolled edge','BEVEL')
        b.width=bevel
        b.segments=5
        b.harden_normals=True
        o.modifiers.new('Normals','WEIGHTED_NORMAL')
    return o


def block(name,at,dims,p,bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1,location=at)
    o=bpy.context.object
    o.scale=dims
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    return finish(o,name,p,bevel)


def cyl(name,at,r,h,p,bevel=0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=96,radius=r,depth=h,location=at)
    o=bpy.context.object
    for face in o.data.polygons:
        face.use_smooth=len(face.vertices)==4
    return finish(o,name,p,bevel)


def bed():
    cloth=weave(mat('Marine wool',(.012,.17,.235),.87))
    ash=mat('Midnight lacquer',(.021,.029,.043),.25)
    steel=mat('Brushed brass',(.49,.31,.135),.29,.85)
    leather=mat('Pocket leather',(.011,.008,.009),.62)
    pearl=mat('Ivory sights',(.82,.77,.59),.21)
    hole=mat('Well',(.002,.002,.003),1.)
    block('Studio floor',(0,0,-.72),(22,22,.08),mat('Carpet',(.008,.013,.024),.92))
    frame=block('Apron',(0,0,-.145),(2*X+.235,2*Y+.235,.18),ash)
    felt=block('Playing surface',(0,0,-.026),(2*X+.13,2*Y+.13,.052),cloth)
    for sx in (-1,0,1):
        for sy in (-1,1):
            xy=((X+.04)*sx,(Y+(.04 if sx else .039))*sy)
            radius=m.dist(path.DROP,(X+.04,-Y-.04)) if sx else .079
            cutter=cyl('Cut',(*xy,0),radius,.75,None)
            for piece in (felt,frame):
                bpy.context.view_layer.objects.active=piece
                mod=piece.modifiers.new('Pocket opening','BOOLEAN')
                mod.operation='DIFFERENCE'
                mod.object=cutter
                bpy.ops.object.modifier_apply(modifier=mod.name)
            bpy.data.objects.remove(cutter,do_unlink=True)
            cyl('Pocket floor',(*xy,-.17),radius,.007,hole)
            # Dark sleeve. Keep the near rim open where the ball enters.
            bpy.ops.mesh.primitive_cylinder_add(vertices=96,radius=radius-.001,
                depth=.172,end_fill_type='NOTHING',location=(*xy,-.08595))
            finish(bpy.context.object,'Pocket liner',leather)
            start=m.atan2(sy,sx) if sx else sy*pi/2
            sweep=1.83 if sx else 1.46
            verts=[]
            faces=[]
            for j in range(65):
                a=start+sweep*(j/32-1)
                for r,z in [(radius,.035),(radius+.03,.042),(radius+.038,-.055),(radius,-.055)]:
                    verts.append((xy[0]+r*m.cos(a),xy[1]+r*m.sin(a),z))
                if j:
                    for k in range(4):
                        g=(k+1)%4
                        faces.append((4*j-4+k,4*j-4+g,4*j+g,4*j+k))
            mesh=bpy.data.meshes.new('Arc')
            mesh.from_pydata(verts,[],faces)
            ob=bpy.data.objects.new('Lip',mesh)
            bpy.context.collection.objects.link(ob)
            finish(ob,'Leather rim',leather,.0035)
    # The rails are separate pieces with open jaws.
    for sign in (-1,1):
        for side in (-1,1):
            x=(X/2+.001)*side
            block('Long rubber',(x,sign*(Y+.021),.018),(X-.159,.042,.036),cloth,.006)
            block('Long rail',(x,sign*(Y+.080),-.002),(X-.133,.082,.095),ash,.009)
            block('Gold fillet',(x,sign*(Y+.108),.0455),(X-.17,.002,.0007),steel)
            for i in (1,2,3):
                a=block('Sight',(side*i*X/4,sign*(Y+.073),.0457),(.011,.011,.0008),pearl)
                a.rotation_euler.z=pi/4
        block('Short rubber',(sign*(X+.021),0,.018),(.042,2*Y-.164,.036),cloth,.006)
        block('Short rail',(sign*(X+.08),0,-.002),(.082,2*Y-.13,.095),ash,.009)
        block('Gold fillet',(sign*(X+.108),0,.0455),(.002,2*Y-.158,.0007),steel)
        for i in (-1,0,1):
            a=block('Sight',(sign*(X+.073),i*Y/2,.0457),(.011,.011,.0008),pearl)
            a.rotation_euler.z=pi/4
        cyl('Spot',(sign*X/2,0,.0001),.006,.0001,pearl)
    # Extend the table body behind the rails.
    block('Base',(0,0,-.29),(2*X+.16,2*Y+.16,.135),ash,.045)


def sphere(gold):
    # Equirectangular texture, packed into the .blend. Both printed faces rotate with the ball.
    name='One' if gold else 'Cue ball'
    p=mat(name+' · polished resin',(1.,.55,.008) if gold else (.95,.93,.87),.155)
    h,w=512,1024
    y,x=np.mgrid[0:h,0:w]
    a=((x+.5)/w-.5)*2*pi
    b=((y+.5)/h-.5)*pi
    dx,dy,dz=np.cos(a)*np.cos(b),np.sin(a)*np.cos(b),np.sin(b)
    pixels=np.ones((h,w,4),np.float32)
    pixels[:,:,:3]=(1.,.633,.004) if gold else (.966,.948,.876)
    if gold:
        pixels[abs(dx)>.887,:3]=(.995,.973,.902)
        u,v=dy*np.sign(dx),dz
        stroke=((abs(u)<.049)&(abs(v)<.264))|((abs(u)<.142)&(v<-.19)&(v>-.267))
        stroke|=(u>-.15)&(u<0)&(abs(v-.232-.61*u)<.047)
        pixels[stroke&(abs(dx)>.887),:3]=(.039,.055,.068)
    else:
        pixels[np.maximum.reduce([abs(dx),abs(dy),abs(dz)])>.987,:3]=(.72,.053,.023)
    img=bpy.data.images.new(name+' artwork',width=w,height=h)
    img.pixels.foreach_set(pixels.ravel())
    img.pack()
    graph=p.node_tree
    tex=graph.nodes.new('ShaderNodeTexImage')
    tex.image=img
    shader=graph.nodes.get('Principled BSDF')
    shader.inputs['Coat Weight'].default_value=.24
    shader.inputs['Coat Roughness'].default_value=.105
    graph.links.new(tex.outputs['Color'],shader.inputs['Base Color'])
    bpy.ops.mesh.primitive_uv_sphere_add(segments=112,ring_count=72,radius=R)
    o=bpy.context.object
    for p0 in o.data.polygons:p0.use_smooth=True
    o.rotation_mode='QUATERNION'
    return finish(o,name,p)


def shaft():
    stick=bpy.data.objects.new('Stroke',None)
    bpy.context.collection.objects.link(stick)
    shaft=mat('Maple',(.65,.394,.16),.35)
    dark=mat('Blue chalk',(.07,.21,.27),.81)
    bone=mat('Ferrule',(.735,.695,.55))
    for n,a,b,rad,p in [('Tip',0,.005,.006,dark),('Ferrule',.005,.025,.006,bone),('Wood',.025,1.25,.0062,shaft)]:
        if n=='Wood':
            bpy.ops.mesh.primitive_cone_add(vertices=48,radius1=rad,radius2=.015,depth=b-a,location=(0,0,(a+b)/2))
            o=finish(bpy.context.object,n,p,.00035)
        else:
            o=cyl(n,(0,0,(a+b)/2),rad,b-a,p,.0005)
        o.parent=stick
    a=path.approach
    vec=Vector((-a[0],-a[1],.19)).normalized()
    stick.rotation_mode='QUATERNION'
    stick.rotation_quaternion=vec.to_track_quat('Z','Y')
    return stick,vec


def aim(o,target):
    o.rotation_mode='QUATERNION'
    o.rotation_quaternion=(Vector(target)-o.location).to_track_quat('-Z','Y')


def strip(name,pos,w,h,watts,c):
    bpy.ops.object.light_add(type='AREA',location=pos)
    o=bpy.context.object
    o.name=name
    o.data.shape='RECTANGLE'
    o.data.size=w
    o.data.size_y=h
    o.data.color=c
    o.data.energy=watts
    aim(o,(0,0,0))



def setup(cli):
    r=scene.render
    r.engine='CYCLES'
    r.resolution_x,r.resolution_y=1280,720
    r.resolution_percentage=cli.percent
    r.fps=30
    r.image_settings.file_format='PNG'
    r.image_settings.color_mode='RGB'
    r.image_settings.compression=14
    r.use_persistent_data=True
    r.filepath='//frames/'
    c=scene.cycles
    c.samples=cli.samples
    c.max_bounces=3
    c.use_denoising=True
    c.use_adaptive_sampling=False
    c.seed=97
    c.use_animated_seed=False
    if cli.device!='CPU':
        prefs=bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type=cli.device
        prefs.refresh_devices()
        for dev in prefs.devices:dev.use=dev.type==cli.device
        if not any(dev.use for dev in prefs.devices):
            raise ValueError('Choose --device CPU or a supported GPU type')
        c.device='GPU'
        if cli.device=='OPTIX':c.denoiser='OPTIX'
    scene.view_settings.view_transform='AgX'
    scene.view_settings.look='AgX - Medium High Contrast'
    scene.frame_start=1
    scene.frame_end=480
    scene.world=bpy.data.worlds.new('Arena')
    scene.world.color=(.025,.029,.032)


def shoot():
    strip('Warm key',(-.45,-.36,1.56),2.7,.37,62,(1.,.89,.74))
    strip('Skylight',(.31,.64,1.34),2.45,.34,46,(.73,.89,1.))
    strip('Left bounce',(-1.98,-.5,.63),.19,.79,9,(.66,.77,1.))
    strip('Right kick',(1.8,.6,.86),.34,.82,14,(1.,.79,.55))
    cams={}
    for key,lens in zip('ABCD',[40,66,53,52]):
        bpy.ops.object.camera_add()
        o=bpy.context.object
        o.name=key+' | '+dict(A='Whole table',B='Contact',C='Cushion',D='Corner')[key]
        o.data.lens=lens
        o.data.clip_start=.008
        if key=='A':
            o.data.type='ORTHO'
            o.data.ortho_scale=3.57
            o.location=(0,0,3)
            o.rotation_euler=(0,0,0)
        cams[key]=o
    return cams


def pose(key,f):
    if key=='B':
        # Lead the collision and follow the object ball.
        t=(f-120)/83
        ctr=Vector((-.702,-.446,R)).lerp(Vector((-.286,-.025,R)),t)
        return ctr+Vector((.464,-.772,.205)),ctr
    if key=='C':
        t=(f-204)/111
        ctr=Vector((-.191+.548*t,.326+.15*m.sin(pi*t),R))
        return ctr+Vector((.037,-.918,.453)),ctr
    if key=='D':
        # Track a little ahead, easing off several frames before the lip.
        lag=max(0,490-f)
        ff=490-lag*lag/(lag+17)
        x,y,z=path.position(ff)['gold']
        ctr=Vector((x,y,R))
        return ctr+Vector((-.305,-.684,.469)),ctr


def keyframe(o,at):
    for key in ('location','rotation_quaternion'):
        o.keyframe_insert(data_path=key,frame=at)


def smooth(x):
    x=max(0,min(1,x))
    return x*x*(3-2*x)


def trim(cam,key,f,gold):
    # Translate the entire rig in its image plane. Positive delta moves the image right/down.
    if key=='B':
        w=smooth((f-120)/83)
        dx,dy=-278*w,68*w
    elif key=='C':
        w=1-smooth((f-204)/60)
        v=smooth((f-264)/51)
        dx,dy=114*w-63*v,-150*w
    else:
        w=1-smooth((f-316)/178)
        dx,dy=313*w,76*w
    q=cam.rotation_quaternion
    depth=(Vector(gold)-cam.location).dot(q@Vector((0,0,-1)))
    step=depth*cam.data.sensor_width/(1280*cam.data.lens)
    cam.location+=q@Vector((-dx*step,dy*step,0))


def animate(cams,white,gold,cue,vec):
    shots=[]
    def roll(v,d):
        return Quaternion(Vector((-v[1],v[0],0)),d/R)
    for row in path.schedule():
        f,n,key=row['f'],row['n'],row['cam']
        t=n+1
        cam=cams[key]
        scene.camera=cam
        if n in (0,150,234,346):
            mark=scene.timeline_markers.new('Angle '+key,frame=t)
            mark.camera=cam
        if key!='A':
            loc,ctr=pose(key,f)
            cam.location=loc
            aim(cam,ctr)
            bpy.context.view_layer.update()
            g=world_to_camera_view(scene,cam,Vector(row['gold']))
            row['before']=[round(1280*g.x,2),round(720*(1-g.y),2)]
            if not untrimmed:trim(cam,key,f,row['gold'])
            keyframe(cam,t)
        white.location=row['white']
        gold.location=row['gold']
        a,b,c,d=row['rolls']
        white.rotation_quaternion=roll(path.unit(path.drift),b)@roll(path.approach,a)
        gold.rotation_quaternion=roll(path.after,d)@roll(path.u,c)@Quaternion((0,0,1),-.87)
        # Cue tip touches at F120, the cue is pulled clear after impact.
        off=np.interp(f,[0,47,86,104,115,120,124,136,163,197],
                       [.022,.009,.107,.088,.04,0,-.018,-.016,.25,.83])
        cue.location=Vector((*path.start,R))+vec*(R+off)
        for o in (white,gold,cue):keyframe(o,t)
        bpy.context.view_layer.update()
        for tag,o in [('w',white),('g',gold)]:
            p=world_to_camera_view(scene,cam,o.location)
            row[tag]=[round(p.x*1280,2),round(720*(1-p.y),2)]
        shots.append(row)
    scene.camera=cams['A']
    scene.frame_set(1)
    return shots


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('--unmatched',action='store_true',help='Disable the two cross-cut framing adjustments')
    p.add_argument('--frames',nargs='+',type=int,help='Selected zero-based delivery frames')
    p.add_argument('--render',action='store_true')
    p.add_argument('--device',choices=['CPU','OPTIX','CUDA'],default='CPU')
    p.add_argument('--samples',type=int,default=16)
    p.add_argument('--percent',type=int,default=100)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    if not bpy.app.background or bpy.app.version<(5,0,0) or a.samples<1 or not 10<=a.percent<=100:
        p.error('Use Blender 5 in background mode with positive samples, 10–100 percent')
    dest=a.out.resolve()
    dest.mkdir(parents=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.name='ONE RAIL'
    untrimmed=a.unmatched
    setup(a)
    bed()
    cams=shoot()
    stick,vec=shaft()
    rows=animate(cams,sphere(False),sphere(True),stick,vec)
    for ar in bpy.context.screen.areas:
        if ar.type=='VIEW_3D':
            ar.spaces.active.region_3d.view_perspective='CAMERA'
            ar.spaces.active.overlay.show_overlays=False
    (dest/'camera.json').write_text(json.dumps(rows,separators=(',',':')),'utf8')
    bpy.ops.wm.save_as_mainfile(filepath=str(dest/'cushion.blend'))
    if a.frames or a.render:
        dst=dest/'frames'
        dst.mkdir()
        for n in (a.frames or range(480)):
            if not 0<=n<480:raise ValueError(n)
            scene.frame_set(n+1)
            if scene.camera!=cams[rows[n]['cam']]:raise ValueError('Check active camera')
            scene.render.filepath=str(dst/f'{n:04}.png')
            bpy.ops.render.render(write_still=True)
