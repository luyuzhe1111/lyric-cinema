"""Create a self-contained Blender paper boat and animated water study."""
import argparse
import csv
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

pi=math.pi


def mesh(name,verts,faces,mat,parent=None):
    geo=bpy.data.meshes.new(name)
    geo.from_pydata(verts,[],faces)
    geo.update()
    obj=bpy.data.objects.new(name,geo)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if parent:
        obj.parent=parent
    return obj


def material(name,color,rough=.65,metal=0):
    mat=bpy.data.materials.new(name)
    mat.diffuse_color=(*color,1)
    if bpy.app.version<(5,0,0):
        mat.use_nodes=True
    bs=mat.node_tree.nodes.get("Principled BSDF")
    for key,value in [("Base Color",(*color,1)),("Roughness",rough),("Metallic",metal)]:
        bs.inputs[key].default_value=value
    return mat


def grain(mat,scale,strength,distance):
    tree=mat.node_tree
    noise=tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value=scale
    noise.inputs["Detail"].default_value=2
    tex=tree.nodes.new("ShaderNodeTexCoord")
    tree.links.new(tex.outputs["Object"],noise.inputs["Vector"])
    bump=tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value=strength
    bump.inputs["Distance"].default_value=distance
    tree.links.new(noise.outputs["Fac"],bump.inputs["Height"])
    tree.links.new(bump.outputs[0],tree.nodes["Principled BSDF"].inputs["Normal"])


def boat(scene):
    root=bpy.data.objects.new("Paper boat - drift",None)
    scene.collection.objects.link(root)
    cream=material("Ivory",(.88,.71,.46))
    bright=material("Thin rice paper",(.97,.87,.67))
    shade=material("Fold",(.57,.36,.19))
    seal=material("Vermilion",(.72,.042,.012))
    for m in (cream,bright,shade):
        grain(m,160,.18,.004)
    def sheet(name,pts,m):
        obj=mesh(name,pts,[tuple(range(len(pts)))],m,root)
        th=obj.modifiers.new("Paper edge","SOLIDIFY")
        th.thickness=.005
        th.offset=0
        be=obj.modifiers.new("Fold radius","BEVEL")
        be.width=.0018
        be.segments=2
    for side in (-1,1):
        a=(-.98,0,.36)
        b=(.98,0,.36)
        mid=(0,.29*side,.225)
        l=(-.51,.119*side,-.049)
        r=(.51,.119*side,-.049)
        sheet("Folded bow",[a,mid,l],bright)
        sheet("Folded stern",[mid,b,r],cream)
        sheet("Hull",[l,mid,r],shade if side==1 else cream)
        tip=(.035,0,.79)
        ridge=(.01,.157*side,.12)
        sheet("Canopy L",[(-.615,0,.115),tip,ridge],bright)
        sheet("Canopy R",[ridge,tip,(.615,0,.115)],cream)
        sheet("Tuck",[(-.615,0,.115),ridge,(.615,0,.115)],shade)
        sheet("Inside hull",[l,r,(.51,0,-.049),(-.51,0,-.049)],shade)
    # Stamp on one triangular fold. Work in facet coordinates.
    pts=[]
    for j in range(64):
        t=2*pi*j/64
        x=.191+.00465*16*math.sin(t)**3
        z=.347+.0051*(13*math.cos(t)-5*math.cos(2*t)-2*math.cos(3*t)-math.cos(4*t))
        weights=np.linalg.solve([[.01,.035,.615],[.12,.79,.115],[1,1,1]],[x,z,1])
        pts.append((x,-.157*weights[0]-.004,z))
    mesh("Tiny heart",pts,[tuple(range(len(pts)))],seal,root)
    for sign in (-1,1):
        a,b,c=Vector((sign*.98,0,.36)),Vector((0,-.29,.225)),Vector((sign*.51,-.119,-.049))
        stripe=[]
        for u,v in [(.03,.09),(.88,.09),(.86,.12),(.03,.12)]:
            stripe.append(tuple(a*(1-u-v)+b*u+c*v+Vector((0,-.004,.002))))
        mesh("Fine red line",stripe,[(0,1,2,3)],seal,root)
    return root


# (height, wavelength, direction, phase). SI scale for the surface waves.
waves=[(.024,1.83,1.28,.4),(.017,1.19,1.87,2.7),(.011,.83,2.26,1.7),
       (.008,.51,1.02,1.4),(.006,.36,1.72,2.1),(.0035,.245,2.01,4.1),
       (.002,.17,.92,2.8)]
def components():
    for a,length,angle,phase in waves:
        k=2*pi/length
        yield a,k*math.cos(angle),k*math.sin(angle),math.sqrt(9.81*k),phase


def elevation(x,y,t):
    return sum(a*math.sin(kx*x+ky*y-omega*t+phase) for a,kx,ky,omega,phase in components())


def water(scene,count,rate):
    mat=material("Twilight water",(.019,.061,.087),.19,.54)
    grain(mat,10,.28,.018)
    nx,ny=341,364
    x,y=np.meshgrid(np.linspace(-6.6,6.6,nx),np.linspace(-3,11,ny))
    xyz=np.column_stack([x.ravel(),y.ravel(),np.zeros(x.size)]).astype('float32')
    idx=np.arange(nx*ny).reshape(ny,nx)[:-1,:-1].ravel()
    faces=np.column_stack([idx,idx+1,idx+nx+1,idx+nx])
    sea=mesh("Tide - harmonic surface",xyz.tolist(),faces.tolist(),mat)
    sea.data.polygons.foreach_set("use_smooth",np.ones(len(faces),dtype=bool))
    sea.shape_key_add(name="Flat water")
    for n,(a,kx,ky,omega,phase) in enumerate(components()):
        arg=kx*x.ravel()+ky*y.ravel()+phase
        for func,coef,name in [(np.sin,math.cos,"sin"),(np.cos,lambda v:-math.sin(v),"cos")]:
            key=sea.shape_key_add(name=f"{n+1} {name}",from_mix=False)
            key.slider_min=-1
            xyz[:,2]=a*func(arg)
            key.data.foreach_set("co",xyz.ravel())
            for f in range(1,count+1):
                key.value=coef(omega*(f-1)/rate)
                key.keyframe_insert(data_path="value",frame=f)


def area(scene,name,pos,focus,color,power,width,height):
    data=bpy.data.lights.new(name,"AREA")
    data.shape="RECTANGLE"
    data.size=width
    data.size_y=height
    data.energy=power
    data.color=color
    obj=bpy.data.objects.new(name,data)
    scene.collection.objects.link(obj)
    obj.location=pos
    obj.rotation_euler=(Vector(focus)-Vector(pos)).to_track_quat("-Z","Y").to_euler()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--samples",type=int,default=8)
    p.add_argument("--render",action="store_true")
    p.add_argument("--test",type=int,nargs="+")
    p.add_argument("--scale",type=int,default=100)
    opt=p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
    d=opt.output.resolve()
    count,rate=60,24000/1001
    if d.exists() or opt.samples<1 or opt.scale not in (50,75,100) or (opt.render and opt.test):
        p.error("New directory, positive samples, scale 50/75/100, choose test or render")
    if opt.test and not all(1<=n<=count for n in opt.test):
        p.error("Use Blender frames 1..60")
    scene=bpy.data.scenes.new("The unsent letter")
    bpy.context.window.scene=scene
    scene.world=bpy.data.worlds.new("Evening")
    scene.world.color=(.29,.36,.49)
    scene.frame_start=1
    scene.frame_end=count
    out=scene.render
    out.engine="CYCLES"
    scene.cycles.samples=opt.samples
    scene.cycles.max_bounces=3
    scene.cycles.use_denoising=True
    scene.cycles.use_animated_seed=False
    scene.cycles.use_adaptive_sampling=False
    out.resolution_x,out.resolution_y=1280,720
    out.resolution_percentage=opt.scale
    out.fps,out.fps_base=24,1.001
    out.image_settings.file_format="PNG"
    out.image_settings.color_mode="RGB"
    out.image_settings.color_depth="8"
    out.filepath="//boat_####"
    out.use_overwrite=False
    scene.view_settings.view_transform="AgX"
    cam=bpy.data.objects.new("Camera",bpy.data.cameras.new("Lens"))
    scene.collection.objects.link(cam)
    scene.camera=cam
    cam.data.lens=48
    cam.data.sensor_fit="HORIZONTAL"
    cam.location=(0,-5.8,3.65)
    cam.rotation_euler=(Vector((0,0,.741))-cam.location).to_track_quat("-Z","Y").to_euler()
    water(scene,count,rate)
    body=boat(scene)
    area(scene,"Amber sky",(-.7,4.7,2.35),(0,0,.1),(1,.39,.125),335,2.4,.66)
    area(scene,"Gold path",(-.5,3.25,2.28),(0,0,0),(1,.52,.20),210,.38,.4)
    area(scene,"Cool bounce",(-3,-2,4),(0,0,0),(.85,.82,1),134,3,3)
    area(scene,"Rim",(3,-2,3),(0,0,0),(1,.69,.43),99,2,2)
    d.mkdir(parents=True)
    with (d/"projection.csv").open("x",encoding="utf8",newline="") as file:
        writer=csv.writer(file)
        writer.writerow(["B","N","x_m","y_m","z_m","roll_deg","pitch_deg","yaw_deg","center_x","center_y","bow_x","bow_y","base_x","base_y","heart_x","heart_y"])
        for f in range(1,count+1):
            t=(f-1)/rate
            u=(f-1)/(count-1)
            x=-1.21+.995*(1-(1-u)**2)
            y=.18*(1-u)
            yaw=.17-.13*u+.04*math.sin(1.54*t)
            def height(a,b):
                return elevation(x+a*math.cos(yaw)-b*math.sin(yaw),y+a*math.sin(yaw)+b*math.cos(yaw),t)
            left,right=height(-.48,0),height(.48,0)
            near,far=height(0,-.17),height(0,.17)
            z=(left+right+near+far+2*height(0,0))/6
            roll=.56*math.atan2(far-near,.34)
            pitch=-.76*math.atan2(right-left,.96)
            body.location=(x,y,z)
            body.rotation_euler=(roll,pitch,yaw)
            for prop in ("location","rotation_euler"):
                body.keyframe_insert(data_path=prop,frame=f)
            scene.frame_set(f)
            bpy.context.view_layer.update()
            def uv(pt):
                a=world_to_camera_view(scene,cam,body.matrix_world@Vector(pt))
                return round(a.x*1280,3),round((1-a.y)*720,3)
            writer.writerow([f,f-1,x,y,z,*map(math.degrees,(roll,pitch,yaw)),*uv((0,0,.35)),*uv((.98,0,.36)),*uv((0,-.12,0)),*uv((.191,-.07,.347))])
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(d/"boat.blend"),relative_remap=False)
    if opt.render:
        bpy.ops.render.render(animation=True,scene=scene.name)
    for f in opt.test or []:
        scene.frame_set(f)
        out.filepath=str(d/f"boat_{f:04}.png")
        bpy.ops.render.render(write_still=True,scene=scene.name)


if __name__=="__main__":
    main()
