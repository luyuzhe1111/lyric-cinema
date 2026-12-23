"""Build an original camera-blocking exercise in an isolated Blender 5.2 process."""
import argparse
import csv
import math
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

pi = math.pi


def material(name, rgb, rough=.45, light=0):
    m = bpy.data.materials.new(name)
    if bpy.app.version < (5, 0, 0):
        m.use_nodes = True
    m.diffuse_color = (*rgb, 1)
    p = m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value = (*rgb, 1)
    p.inputs["Roughness"].default_value = rough
    if light:
        p.inputs["Emission Color"].default_value = (*rgb, 1)
        p.inputs["Emission Strength"].default_value = light
    return m


def finish(obj, name, mat, bevel=0):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        b = obj.modifiers.new("Edge", "BEVEL")
        b.width, b.segments = bevel, 4
        b.harden_normals = True
        obj.modifiers.new("Face normals", "WEIGHTED_NORMAL")
    return obj


def box(name, loc, dims, mat, bevel=0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel)


def tube(name, a, b, rad, mat, tip=None):
    a, b = Vector(a), Vector(b)
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=rad, radius2=rad if tip is None else tip,
                                    depth=(b-a).length, location=(a+b)/2)
    o = bpy.context.object
    o.rotation_euler = (b-a).to_track_quat('Z', 'Y').to_euler()
    return finish(o, name, mat, min(.005, rad/4))


def ellipse(name, loc, radius, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=loc)
    o = bpy.context.object
    o.scale = radius
    for f in o.data.polygons:
        f.use_smooth = True
    return finish(o, name, mat)


def light(name, pos, target, rgb, watts, size):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.color, data.shape, data.size = watts, rgb, 'DISK', size
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = pos
    obj.rotation_euler = (Vector(target)-Vector(pos)).to_track_quat('-Z', 'Y').to_euler()


def room(door):
    walnut = material("Oiled walnut", (.14,.047,.022), .32)
    brass = material("Honey", (.76,.36,.073), .34)
    sea = material("Evening teal", (.046,.16,.19), .8)
    dark = material("Blue joinery", (.015,.055,.069), .6)
    rose = material("Vermilion", (.61,.095,.037), .41)
    cream = material("Bone china", (.94,.78,.56), .22)
    tea = material("Black tea", (.048,.012,.002), .13)
    green = material("Olive", (.125,.253,.076), .55)
    jade = material("Celadon", (.19,.55,.48), .23)
    sky = material("Sunlit window", (1,.63,.32), .5, 2.9)
    floor = [material("Oak", (v,v*.52,v*.31)) for v in (.34,.375,.31,.355)]
    for i in range(20):
        box("Oak floor", (0,.15+i*.26,-.041), (9,.259,.08), floor[i%4], .002)
    box("Wall", (-1.6,4.55,1.65), (4.2,.12,3.3), sea)
    box("Sill wall", (1.78,4.55,.32), (2.6,.12,.64), sea)
    box("Skirting", (0,4.46,.075), (7,.08,.15), dark, .009)
    box("Dado", (-1.62,4.46,.62), (4.22,.085,.054), dark, .008)
    for i in range(9):
        box("Wall trim", (.43-i*.41,4.47,.35), (.038,.05,.5), dark, .007)
    box("Window", (1.8,4.7,1.71), (2.75,.04,2.21), sky)
    for x in (.52,1.16,1.8,2.44,3.08):
        box("Mullion", (x,4.48,1.68), (.055,.135,2.16), cream, .005)
    for z in (.64,1.28,1.92):
        box("Transom", (1.8,4.48,z), (2.65,.13,.05), cream, .005)
    box("Window seat", (1.8,4.4,.625), (2.76,.39,.065), walnut, .01)
    for i in range(7):
        o = box("Slat", (1.8,4.36,1.53+.085*i), (2.66,.085,.016), walnut, .004)
        o.rotation_euler.x = .44
    # Back rest is the reference plane. Its front face is at y=2.40 m.
    for x in (-.204,.204):
        for y in (2.04,2.39):
            tube("Chair foot", (x*1.15,y+(.04 if y>2.2 else -.04),-.008),
                 (x,y,.446), .014, walnut, .026)
        tube("Back support", (x,2.39,.44), (x,2.44,1.035), .021, walnut)
    box("Seat", (0,2.21,.454), (.49,.475,.076), rose, .036)
    box("Chair back", (0,2.43,.968), (.48,.06,.186), rose, .029)
    for x in (-.2,.2):
        tube("Brass pin", (x,2.394,.97), (x,2.405,.97), .009, brass)
    for i in range(-2,3):
        tube("Spindle", (i*.065,2.39,.48), (i*.074,2.428,.91), .008, walnut, .011)
    # Still life beside the empty place.
    box("Table edge", (1.17,2.18,.697), (1.49,.91,.067), walnut, .027)
    box("Board", (1.17,2.18,.738), (1.50,.92,.036), floor[1], .014)
    for x in (.53,1.78):
        for y in (1.84,2.52):
            tube("Table leg", (x,y,-.006),(x,y,.69),.03,walnut,.047)
    for x,y,mat in [(.558,1.94,cream),(.879,2.30,jade)]:
        tube("Saucer", (x,y,.758),(x,y,.774),.087,mat,.104)
        tube("Cup", (x,y,.774),(x,y,.87),.046,mat,.067)
        tube("Tea", (x,y,.87),(x,y,.8715),.061,tea)
        bpy.ops.mesh.primitive_torus_add(major_radius=.033, minor_radius=.007,
                 major_segments=36,minor_segments=12,location=(x+.065,y,.826),rotation=(pi/2,0,0))
        finish(bpy.context.object,"Cup handle",mat)
    x,y=1.205,2.24
    ellipse("Vase",(x,y,.866),(.095,.095,.109),jade)
    tube("Vase neck",(x,y,.93),(x,y,0.985),.047,jade,.034)
    for i,(dx,dz) in enumerate([(-.18,.105),(-.076,.132),(.075,.108),(.147,.077)]):
        tube("Stem",(x,y,.975),(x+dx,y+(i-1)*.028,1+dz),.003,green)
        for j in range(3):
            t=.42+j*.205
            sign=1 if (i+j)%2 else -1
            o=ellipse("Leaf",(x+t*dx+sign*.033,y+(i-1)*.028*t,.986+t*dz+.019),(.042,.013,.017),green)
            o.rotation_euler.y=-sign*.48
        ellipse("Bloom",(x+dx,y+(i-1)*.028,1+dz),(.024,.024,.026),brass if i%2 else rose)
    # A thin reveal edge. Its near and far sides have slightly different projections.
    box("Door",(-.643,door+.01,1.34),(1.2,.02,2.70),dark)
    box("Door edge",(-.057,door+.01,1.34),(.034,.02,2.70),walnut)
    box("Inlay",(-.079,door-.001,1.34),(.004,.003,2.70),brass)
    box("Door panel",(-.45,door-.012,1.34),(.64,.024,2.70),sea,.012)
    for i in range(4):
        box("Reed",(-.16-i*.048,door-.028,1.34),(.012,.012,2.70),dark,.004)
    light("Window key",(2.4,3.95,2.3),(0,2.15,.37),(1,.65,.34),320,1.6)
    light("Soft fill",(-1.6,.94,1.94),(0,2.3,.55),(.53,.75,1),75,2.6)
    light("Glint",(.9,.33,1.7),(-.35,.85,.7),(1,.56,.31),16,1.1)
    bpy.ops.object.light_add(type='SUN',location=(3,3,2))
    sun=bpy.context.object
    sun.rotation_euler=Vector((-1,-.68,-.54)).to_track_quat('-Z','Y').to_euler()
    sun.data.energy,sun.data.angle,sun.data.color=3.8,.047,(1,.58,.29)


def main(args):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output",type=Path)
    cli.add_argument("--travel",type=float,default=.48,help="Camera travel in metres")
    cli.add_argument("--door",type=float,default=.80,help="Near edge depth in metres")
    cli.add_argument("--lens",type=float,default=35)
    cli.add_argument("--samples",type=int,default=8)
    cli.add_argument("--frames",type=int,nargs="+")
    cli.add_argument("--all",action="store_true")
    a=cli.parse_args(args)
    dest=a.output.resolve()
    if dest.exists() or not (.05<=a.travel<=1 and .45<=a.door<=1.6 and 18<=a.lens<=85 and 1<=a.samples<=4096):
        cli.error("Supply a new directory, travel 0.05..1, door 0.45..1.6, lens 18..85 and samples 1..4096")
    if a.frames and (a.all or not all(1<=f<=72 for f in a.frames)):
        cli.error("Choose --all or --frames in 1..72")
    s=bpy.data.scenes.new("After tea")
    bpy.context.window.scene=s
    s.world=bpy.data.worlds.new("Blue hour")
    s.world.color=(.11,.15,.21)
    r=s.render
    r.engine="CYCLES"
    s.cycles.samples=a.samples
    s.cycles.use_denoising=True
    s.cycles.use_adaptive_sampling=False
    s.cycles.use_animated_seed=False
    s.cycles.max_bounces=3
    r.resolution_x,r.resolution_y,r.resolution_percentage=960,540,100
    r.fps,r.fps_base=24,1
    r.image_settings.file_format="PNG"
    r.image_settings.color_mode="RGB"
    r.filepath="//take_####.png"
    s.frame_start,s.frame_end=1,72
    s.view_settings.view_transform="AgX"
    room(a.door)
    cam=bpy.data.cameras.new("Horizontal gate")
    cam.sensor_fit='HORIZONTAL'
    cam.sensor_width,cam.lens=36,a.lens
    c=bpy.data.objects.new("Slide",cam)
    s.collection.objects.link(c)
    s.camera=c
    c.rotation_euler=(pi/2,0,0)
    c.location=(0,0,.531)
    for f in (9,57):
        c.location.x=(-.5 if f==9 else .5)*a.travel
        c.keyframe_insert(data_path="location",index=0,frame=f)
    action=c.animation_data.action
    strip=action.layers[0].strips[0]
    fc=strip.channelbag(c.animation_data.action_slot).fcurves[0]
    for key in fc.keyframe_points:
        key.interpolation='BEZIER'
        key.handle_left_type=key.handle_right_type='FREE'
        key.handle_left=(key.co.x-16,key.co.y)
        key.handle_right=(key.co.x+16,key.co.y)
    fc.update()
    def x(u,y):
        return world_to_camera_view(s,c,Vector((u,y,.968))).x*r.resolution_x
    dest.mkdir(parents=True)
    marks={"Start move":9,"End move":57}
    with (dest/"projection.csv").open("w",newline="",encoding="utf-8-sig") as out:
        writer=csv.writer(out)
        writer.writerow(["Blender","Resolve","x_m","door_px","chair_left_px","chair_right_px","window_px","reveal_fraction"])
        for f in range(1,73):
            s.frame_set(f)
            edge=max(x(-.04,a.door),x(-.04,a.door+.02))
            left,right=x(-.24,2.4),x(.24,2.4)
            exposed=min(1,max(0,(right-edge)/(right-left)))
            writer.writerow([f,f-1,round(c.location.x,6),round(edge,3),round(left,3),round(right,3),round(x(.52,4.48),3),round(exposed,5)])
            for q,label in [(0,"First reveal"),(.5,"Half reveal"),(1,"Clear")]:
                if exposed>0 and exposed>=q:
                    marks.setdefault(label,f)
    for name,f in marks.items():
        s.timeline_markers.new(name,frame=f)
    print("MARKERS",marks,flush=True)
    s.frame_set(1)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=='VIEW_3D':
                area.spaces.active.region_3d.view_perspective='CAMERA'
    bpy.ops.wm.save_as_mainfile(filepath=str(dest/"after-tea.blend"),relative_remap=False)
    if a.all:
        bpy.ops.render.render(animation=True,scene=s.name)
    elif a.frames:
        for f in sorted(set(a.frames)):
            s.frame_set(f)
            r.filepath=str(dest/f"take_{f:04}.png")
            bpy.ops.render.render(write_still=True,scene=s.name)


if __name__=="__main__":
    main(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])


