"""Open the reaction lesson as editable Blender VSE strips. Run in a fresh background process."""
from pathlib import Path
import argparse
import json
import sys
import bpy


def props(strip):
    # Blender 5.0 uses frame_final_start/end. Later versions expose strip handles.
    if hasattr(strip,'frame_final_start'):
        return 'frame_final_start','frame_final_end','frame_duration','frame_offset_start'
    return 'left_handle','right_handle','content_duration','left_handle_offset'


def build(folder):
    d=folder.resolve()
    target=d/'reaction.blend'
    if target.exists():
        raise FileExistsError(target)
    if not bpy.app.background or bpy.app.version<(5,0,0):
        raise ValueError('Use a clean Blender 5+ background process')
    for name,at,word in [('A',136,'睡着啦。'),('B',184,'睡着啦。'),('C',136,'在等你。')]:
        info=json.loads((d/(name+'.json')).read_text('utf8'))
        if (info['frames'],info['fps'],info['edit'])!=(336,24,{'start':at,'reply':word}):
            raise ValueError('Expected the unmodified three standard edits')
    bpy.ops.wm.read_factory_settings(app_template='Video_Editing')
    scene=bpy.context.scene
    scene.name='爸，睡了吗？'
    scene.frame_start=1
    scene.frame_end=336
    scene.sync_mode='AUDIO_SYNC'
    scene.view_settings.view_transform='Standard'
    r=scene.render
    r.fps=24
    r.fps_base=1.0
    r.resolution_x=1280
    r.resolution_y=720
    r.resolution_percentage=100
    r.pixel_aspect_x=r.pixel_aspect_y=1
    r.use_sequencer=True
    r.use_overwrite=False
    r.image_settings.file_format='FFMPEG'
    r.ffmpeg.format='MPEG4'
    r.ffmpeg.codec='H264'
    r.ffmpeg.audio_codec='AAC'
    r.ffmpeg.audio_mixrate=48000
    r.ffmpeg.constant_rate_factor='HIGH'
    r.filepath='//renders/reaction'
    seq=scene.sequence_editor_create()
    def movie(label,name,channel,first,last,src,tag,mute=False):
        m=seq.strips.new_movie(label,str(d/name),channel,1+first-src)
        left,right,duration,offset=props(m)
        setattr(m,left,1+first)
        setattr(m,right,1+last)
        m.filepath='//'+name
        m.channel=channel
        m.color_tag=tag
        m.mute=mute
        m.select=False
        actual=(getattr(m,left),getattr(m,right),getattr(m,duration),getattr(m,offset),m.channel)
        if actual!=(1+first,1+last,336,src,channel):
            raise ValueError(f'Trim mismatch in {name}: {actual}')
        return m
    # Neither underlying performance is paused. At N180 both versions show identical video.
    movie('底片前半 · B','B.mp4',2,0,180,0,'COLOR_05')
    movie('底片后半 · A','A.mp4',2,180,336,180,'COLOR_05')
    m=movie('睡着啦。','A.mp4',3,136,178,136,'COLOR_02')
    movie('在等你。 · 默认静音','C.mp4',4,136,178,136,'COLOR_04',True)
    a=seq.strips.new_sound('环境与衣料 · 48 kHz',str(d/'room.wav'),1,1)
    a.sound.filepath='//room.wav'
    a.show_waveform=True
    a.select=False
    a.color_tag='COLOR_03'
    if getattr(a,props(a)[1])!=337:
        raise ValueError('Wrong sound length')
    for i,label in enumerate(['A1 环境声','V1 人物','V2 回复','V3 备选回复'],1):
        seq.channels[i].name=label
        seq.channels[i].lock=i<=2
    for n,note in [(48,'发问'),(96,'人物'),(136,'A'),(162,'微笑'),(184,'B'),(228,'抬手')]:
        scene.timeline_markers.new(note,frame=n+1)
    m.select=True
    seq.active_strip=m
    scene.frame_set(163)
    for area in bpy.context.screen.areas:
        if area.type=='SEQUENCE_EDITOR':
            space=area.spaces.active
            if space.view_type=='SEQUENCER':
                space.show_region_channels=True
                space.show_markers=True
                space.show_seconds=False
            else:
                space.use_zoom_to_fit=True
    bpy.ops.wm.save_as_mainfile(filepath=str(target),relative_remap=False)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    build(p.parse_args(sys.argv[sys.argv.index('--')+1:]).folder)
