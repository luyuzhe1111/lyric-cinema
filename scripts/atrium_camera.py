"""An original arcade and five matched camera tests. Use Blender 5 in background mode.

blender -b --factory-startup --python-exit-code 1 -P scripts/atrium_camera.py -- trial --render all
Use a new output folder. The CSV uses 1-based frames and a 1280 x 720 reference raster.
Its 2.8 m portal spans (-1.4,16,1.6) to (+1.4,16,1.6) before occlusion. Pier centres
are at (+/-2.15,7.50,1.6). Compare points on the right pier edge at (1.89,7.24).
"""
from pathlib import Path
import argparse
import csv
import math
import sys

import bpy
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

W, H = 1280, 720
F, SENSOR, DEPTH = 26, 36, 16
SHOTS = [('Dolly', 1, 60), ('Zoom', 61, 120), ('Truck', 121, 204),
         ('Tilt', 205, 252), ('Shift', 253, 300)]
KEYS = [1, 60, 120, 121, 204, 252, 300]


def parse():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('--device', choices=['CPU', 'OPTIX', 'CUDA'], default='CPU')
    p.add_argument('--samples', type=int, default=24)
    p.add_argument('--percent', type=int, default=100)
    p.add_argument('--render', choices=['keys', 'all', 'none'], default='keys')
    return p.parse_args(sys.argv[sys.argv.index('--')+1:])


def setup(a):
    if not bpy.app.background or bpy.data.filepath:
        raise ValueError('Start Blender with -b --factory-startup')
    if not 10 <= a.percent <= 100 or a.samples < 1:
        raise ValueError('Check render size and sample count')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.name = 'The Saffron Gate'
    r = scene.render
    r.engine = 'CYCLES'
    r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, a.percent
    r.fps = 24
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_mode = 'RGB'
    r.image_settings.compression = 20
    r.use_persistent_data = True
    scene.view_settings.look = 'AgX - Medium High Contrast'
    c = scene.cycles
    c.samples, c.max_bounces = a.samples, 4
    c.use_adaptive_sampling = False
    c.use_denoising = True
    c.seed = 327
    c.use_animated_seed = False
    if a.device != 'CPU':
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = a.device
        prefs.refresh_devices()
        for dev in prefs.devices:
            dev.use = dev.type == a.device
        if not any(dev.use for dev in prefs.devices):
            raise ValueError('Device unavailable. Try --device CPU')
        c.device = 'GPU'
        if a.device == 'OPTIX':
            c.denoiser = 'OPTIX'
    scene.frame_start, scene.frame_end = 1, 300
    return scene


def group(name):
    global collection
    collection = bpy.data.collections.new(name)
    scene.collection.children.link(collection)


def add(name, data, pos):
    ob = bpy.data.objects.new(name, data)
    collection.objects.link(ob)
    ob.location = pos
    return ob


def finish(name, pos, v, faces, mat, bevel=0):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(v, [], faces)
    mesh.materials.append(mat)
    ob = add(name, mesh, pos)
    if bevel:
        mod = ob.modifiers.new('Arris', 'BEVEL')
        mod.segments = 3
        mod.width = bevel
        mod.harden_normals = True
    return ob


def block(name, pos, size, mat, bevel=.012):
    a, b, c = [v/2 for v in size]
    v = [(x, y, z) for z in (-c, c) for x, y in [(-a,-b), (a,-b), (a,b), (-a,b)]]
    return finish(name, pos, v, [(3,2,1,0), (4,5,6,7), (0,1,5,4), (1,2,6,5),
                                 (2,3,7,6), (3,0,4,7)], mat, bevel)


def vault(name, pos, depth, r, mat, *, top=None, side=False):
    # One curved band. A flat lintel above the arc when top is supplied.
    v, f = [], []
    for i in range(65):
        a = math.pi * i / 64
        x, z = math.cos(a), math.sin(a)
        hi = (r*x, top) if top else ((r+.10)*x, (r+.10)*z)
        for d in (-depth/2, depth/2):
            v.extend([(x*r,d,z*r), (hi[0],d,hi[1])])
        if i:
            k = i*4
            for u,w in [(0,1),(1,3),(3,2),(2,0)]:
                f.append((k-4+u,k-4+w,k+w,k+u))
    f.extend([(2,3,1,0),(256,257,259,258)])
    ob = finish(name, pos, v, f, mat, .006)
    if side:
        ob.rotation_euler.z = math.pi/2


def material(name, rgb, rough=.6, metal=0, stone=False):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    bs = nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value = (*rgb, 1)
    bs.inputs['Roughness'].default_value = rough
    bs.inputs['Metallic'].default_value = metal
    if stone:
        xyz = nodes.new('ShaderNodeTexCoord')
        noise = nodes.new('ShaderNodeTexNoise')
        xyz.location, noise.location = (-900, 40), (-640, 40)
        noise.inputs['Scale'].default_value = 6.5
        noise.inputs['Detail'].default_value = 6
        links.new(xyz.outputs['Object'], noise.inputs['Vector'])
        bump = nodes.new('ShaderNodeBump')
        bump.location = (-380, -50)
        bump.inputs['Strength'].default_value = .22
        bump.inputs['Distance'].default_value = .04
        links.new(noise.outputs['Fac'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'], bs.inputs['Normal'])
    return m


def arcade():
    plaster = material('Chalk', (.69,.58,.45), stone=True)
    ledge = material('Travertine', (.45,.32,.22), stone=True)
    tile = material('Honed slabs', (.28,.22,.18), .26, stone=True)
    dark = material('Bronze', (.066,.032,.015), .28, .72)
    gold = material('Brass', (.85,.48,.16), .27, .72)
    orange = material('Saffron', (.83,.116,.014), .35)
    vermilion = material('Lacquer', (.40,.035,.01), .31)
    blue = material('Peacock', (.017,.112,.132), stone=True)
    group('01 . Paving')
    block('Bed', (0,6,-.16), (24,28,.2), dark)
    for u in range(-5,6):
        for j in range(-2,11):
            block('Flagstone', (u*1.38, j*1.6+.80, -.05), (1.376,1.596,.10), tile,.004)
    for sign in (-1,1):
        block('Inlay', (sign*1.54,7,.001), (.019,18,.002),gold,0)
    group('02 . Sun court')
    for sign in (-1,1):
        block('Gallery wall', (sign*7.5,8,2.4), (.3,20,4.8), ledge)
        for j in range(13):
            block('Fin', (sign*7.26, 1.4*j, 2.40), (.35,.18,4.8), plaster)
        x = sign*2.15
        for j in range(6):
            y = .30+3.6*j
            if j != 0:  # The camera crosses under the entrance beam.
                block('Pier', (x,y,1.42), (.52,.52,2.84), plaster, .024)
                block('Base', (x,y,.15), (.64,.64,.30), ledge)
                block('Foot', (x,y,.035), (.74,.74,.07), ledge)
                block('Collar', (x,y,2.67), (.56,.56,.046), dark)
                block('Cap', (x,y,2.77), (.63,.63,.115), ledge)
            block('Crown', (x,y,3.74), (.52,.52,1.8), plaster)
            if j != 5:
                vault('Arcade', (x,y+1.8,2.84), .52,1.54,plaster,top=1.8,side=True)
                vault('Border', (sign*1.89,y+1.8,2.84), .05,1.54,ledge,side=True)
        block('Cornice', (x,8,4.62), (.72,20,.21), ledge)
    for j in range(10):
        block('Rafter', (0,.30+1.8*j,4.88), (5,.22,.30), dark)
    group('03 . Portal')
    block('Backdrop', (0,16.30,3.31), (17,.3,6.62),blue)
    block('Lintel', (0,16.29,6.60), (17.1,.51,.12), ledge)
    block('Cornice', (0,16.23,6.43), (17,.33,.055), gold)
    for sign in (-1,1):
        block('Skirt', (sign*4.6,16.14,.15), (5.7,.16,.3), dark)
        for i in range(15):
            x = sign*(3.70+.148*i)
            h = 3.7+math.sqrt(1.16**2-(x-sign*4.736)**2)
            block('Flute', (x,16.07,h/2), (.098,.22,h), blue)
        for x in (3.45,6.022):
            block('Seam', (sign*x,16.11,1.85), (.025,.12,3.7), gold,.004)
        vault('Niche', (sign*4.736,16.12,3.7), .18,1.27,dark)
    for sign in (-1,1):
        block('Leaf', (sign*.705,16.065,1.55), (1.39,.13,3.10), vermilion)
        block('Panel', (sign*.705,15.979,1.55), (1.27,.038,2.95), orange)
        block('Jamb', (sign*1.49,15.94,1.55), (.18,.28,3.10), ledge)
        block('Glint', (sign*1.398,15.91,1.55), (.025,.3,3.10), gold,.006)
        block('Handle', (sign*.114,15.875,1.48), (.044,.08,1.32), gold,.015)
        block('Edge', (sign*1.69,15.91,1.55), (.026,.28,3.10), gold,.005)
    for i in range(-22,23):
        x = i*.061
        h = math.sqrt(1.39**2-x*x)
        block('Fan', (x,16.05,3.1+h/2), (.057,.11,h), orange if i%2 else vermilion,.004)
    vault('Ring', (0,15.94,3.10),.30,1.40,ledge)
    vault('Mask', (0,15.94,3.10),.28,1.48,ledge)
    vault('Glint', (0,15.87,3.10),.14,1.385,gold)
    vault('Outer ring', (0,15.95,3.10),.20,1.67,gold)
    block('Fan sill', (0,15.94,3.10), (2.84,.20,.047), gold)


def light():
    group('04 . Afternoon')
    world = bpy.data.worlds.new('Clear sky')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (.53,.72,1,1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = .58
    scene.world = world
    data = bpy.data.lights.new('Afternoon', 'SUN')
    data.angle, data.energy, data.color = math.radians(1.6), 7.0, (1,.79,.54)
    ob = add('Sun', data, (-7,-5,7))
    ob.rotation_euler = Vector((7,5,-7)).to_track_quat('-Z','Y').to_euler()
    data = bpy.data.lights.new('Bounce', 'AREA')
    data.size, data.energy, data.color = 3.0, 285, (1,.75,.48)
    ob = add('Bounce card',data,(.3,12.1,4.5))
    ob.rotation_euler = Vector((-.3,3.9,-2.4)).to_track_quat('-Z','Y').to_euler()

def cameras():
    group('05 . Camera studies')
    for label, first, last in SHOTS:
        cam = bpy.data.cameras.new(label)
        cam.sensor_fit = 'HORIZONTAL'
        cam.sensor_width = SENSOR
        eye = add(label, cam, (0,0,1.6))
        scene.timeline_markers.new(label, frame=first).camera = eye
        for frame in range(first,last+1):
            u = (frame-first)/(last-first)
            u = u*u*(3-2*u)
            eye.location.x = -2.8+4.5*u if label == 'Truck' else 0
            eye.location.y = 5.5*u if label == 'Dolly' else 0
            cam.lens = F*DEPTH/(DEPTH-5.5*u) if label == 'Zoom' else F
            tilt = math.radians(15)*u
            cam.shift_y = F/SENSOR*math.tan(tilt) if label == 'Shift' else 0 if label == 'Tilt' else .055
            eye.rotation_euler.x = math.pi/2+(tilt if label == 'Tilt' else 0)
            if label in ('Truck','Dolly'):
                eye.keyframe_insert(data_path='location', frame=frame)
            elif label == 'Tilt':
                eye.keyframe_insert(data_path='rotation_euler', frame=frame)
            else:
                cam.keyframe_insert(data_path='lens' if label == 'Zoom' else 'shift_y', frame=frame)
    scene.camera = bpy.data.objects['Dolly']


def measure(folder):
    # Geometric projections at 1280 x 720, including hidden and out-of-frame points.
    def xy(x,y,z):
        p = world_to_camera_view(scene,scene.camera,Vector((x,y,z)))
        return p.x*W,(1-p.y)*H
    with (folder/'camera.csv').open('x', encoding='utf8', newline='') as f:
        w = csv.writer(f)
        w.writerow(('frame','shot','x_m','y_m','pitch_deg','lens_mm','shift_y','portal_width_px',
                    'portal_center_x','pier_L_x','pier_R_x','pier_R_top_minus_base_x'))
        for frame in range(1,301):
            scene.frame_set(frame)
            eye = scene.camera
            values = [eye.location.x,eye.location.y,math.degrees(eye.rotation_euler.x)-90,
                      eye.data.lens,eye.data.shift_y,
                      xy(1.4,16,1.6)[0]-xy(-1.4,16,1.6)[0],xy(0,16,1.6)[0],
                      xy(-2.15,7.5,1.6)[0],xy(2.15,7.5,1.6)[0],
                      xy(1.89,7.24,2.6)[0]-xy(1.89,7.24,.35)[0]]
            w.writerow([frame,eye.name]+[round(q,5) for q in values])


if __name__ == '__main__':
    a = parse()
    scene = setup(a)
    arcade()
    light()
    cameras()
    folder = a.folder.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    measure(folder)
    scene.frame_set(1)
    scene.render.filepath = '//animation/'
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                area.spaces.active.region_3d.view_perspective = 'CAMERA'
                area.spaces.active.overlay.show_overlays = False
                area.spaces.active.shading.color_type = 'MATERIAL'
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'arcade.blend'), relative_remap=False)
    frames = KEYS if a.render == 'keys' else range(1,301) if a.render == 'all' else []
    for frame in frames:
        scene.frame_set(frame)
        scene.render.filepath = str(folder/f'{frame:04}.png')
        bpy.ops.render.render(write_still=True)
