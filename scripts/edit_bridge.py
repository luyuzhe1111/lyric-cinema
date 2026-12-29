"""Create an editable cut list, video-only media, full-length WAV stems and FCP 7 XML."""
import argparse
import json
import shutil
import subprocess as sp
import wave
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path

from tide_grade import probe

RATES={"24000/1001":(24,"TRUE"),"24":(24,"FALSE"),"25":(25,"FALSE"),
       "30":(30,"FALSE"),"30000/1001":(30,"TRUE"),"50":(50,"FALSE"),
       "60":(60,"FALSE"),"60000/1001":(60,"TRUE")}


def child(parent,name,value=None,**attrs):
    node=ET.SubElement(parent,name,attrs)
    if value is not None:
        node.text=str(value)
    return node


def xml(d,spec,target):
    base,ntsc=RATES[spec["fps"]]
    def rate(parent):
        v=child(parent,"rate")
        child(v,"timebase",base)
        child(v,"ntsc",ntsc)
    def clock(parent):
        v=child(parent,"timecode")
        rate(v)
        child(v,"string","00:00:00:00")
        child(v,"frame",0)
        child(v,"displayformat","NDF")
    def video_format(parent):
        block=child(parent,"samplecharacteristics")
        rate(block)
        for prop in ("width","height"):
            child(block,prop,spec[prop])
        child(block,"anamorphic","FALSE")
        child(block,"pixelaspectratio","square")
        child(block,"fielddominance","none")
    def audio_format(parent):
        block=child(parent,"samplecharacteristics")
        child(block,"depth",16)
        child(block,"samplerate",48000)
    root=ET.Element("xmeml",version="5")
    seq=child(root,"sequence",id="sequence-1")
    child(seq,"name","Lyric Cinema - "+spec["mode"])
    child(seq,"duration",spec["frames"])
    rate(seq)
    clock(seq)
    media=child(seq,"media")
    seen={}
    for kind in ("video","audio"):
        stream=child(media,kind)
        (video_format if kind=="video" else audio_format)(child(stream,"format"))
        if kind=="video":
            track=child(stream,"track")
        else:
            child(stream,"numOutputChannels",2)
        for i,item in enumerate(spec[kind],1):
            if kind=="audio":
                track=child(stream,"track",premiereTrackType="Stereo")
            part=child(track,"clipitem",id=f"{kind}-{i}")
            if kind=="audio":
                part.set("premiereChannelType","stereo")
            path=(d/item["file"]).resolve()
            if not path.is_file() or not path.is_relative_to(d.resolve()):
                raise ValueError(f"Missing package media: {item['file']}")
            child(part,"name",item["name"])
            child(part,"enabled","TRUE")
            child(part,"duration",item["length"])
            rate(part)
            for key in ("start","end","in","out"):
                child(part,key,item[key])
            if path not in seen:
                seen[path]=f"file-{len(seen)+1}"
                file=child(part,"file",id=seen[path])
                child(file,"name",path.name)
                child(file,"pathurl",path.as_uri())
                rate(file)
                child(file,"duration",item["length"])
                clock(file)
                inside=child(child(file,"media"),kind)
                if kind=="video":
                    video_format(inside)
                else:
                    audio_format(inside)
                    child(inside,"channelcount",2)
            else:
                child(part,"file",id=seen[path])
            source=child(part,"sourcetrack")
            child(source,"mediatype",kind)
            child(source,"trackindex",1)
            if kind=="audio":
                child(track,"enabled","TRUE")
                child(track,"locked","FALSE")
        if kind=="video":
            child(track,"enabled","TRUE")
            child(track,"locked","FALSE")
    for m in spec["markers"]:
        mark=child(seq,"marker")
        child(mark,"name",m["name"])
        child(mark,"in",m["frame"])
        child(mark,"out",-1)
    ET.indent(root,space="  ")
    with target.open("xb") as stream:
        stream.write(b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n')
        stream.write(ET.tostring(root,encoding="utf-8"))


def check(spec):
    n=spec["frames"]
    if type(n) is not int or n<=0 or spec["fps"] not in RATES or not spec["audio"]:
        raise ValueError("Check timeline length, frame rate and WAV tracks")
    prev=0
    for v in spec["video"]:
        if (not all(type(v[k]) is int for k in ("in","out","start","end","length")) or
                v["start"]!=prev or not 0<=v["in"]<v["out"]<=v["length"] or
                v["end"]-v["start"]!=v["out"]-v["in"]):
            raise ValueError(f"Gap, overlap, speed change or invalid media range: {v}")
        prev=v["end"]
    if prev!=n or any((a["start"],a["end"],a["in"],a["out"],a["length"])!=(0,n,0,n,n)
                      for a in spec["audio"]):
        raise ValueError("Expected full video coverage and zero-start, full-length audio")
    if any(type(m["frame"]) is not int or not 0<=m["frame"]<n for m in spec["markers"]):
        raise ValueError("Marker out of range")


def build(a):
    plan=json.loads(a.plan.read_text(encoding="utf-8-sig"))
    d=a.dest.resolve()
    if d.exists():
        raise ValueError("Use a new package directory")
    fps=Fraction(str(plan["fps"]))
    n=plan["frames"]
    cuts=plan.get("cuts",[])
    if not all(type(t) is int for t in [n,*cuts]) or cuts!=sorted(set(cuts)) or any(not 0<i<n for i in cuts):
        raise ValueError("Use increasing, interior integer cuts")
    if a.sources and (len(a.sources)!=len(cuts)+1 or len(plan.get("shots",[]))!=len(a.sources)):
        raise ValueError("Sources mode needs one path and one shots entry per interval")
    spec=dict(fps=str(fps),width=plan["width"],height=plan["height"],frames=n,
              mode="master" if a.master else "sources",video=[],audio=[],
              markers=plan.get("markers",[dict(frame=t,name=f"Cut {i+1}") for i,t in enumerate(cuts)]))
    inputs=[a.master] if a.master else a.sources
    counts=[]
    for path in inputs:
        count,hz,w,h=probe(path,a.probe)
        if (hz,w,h)!=(fps,spec["width"],spec["height"]) or (a.master and count!=n):
            raise ValueError(f"Source timing or format mismatch: {path.name}")
        counts.append(count)
    for i,(start,end) in enumerate(zip([0]+cuts,cuts+[n])):
        idx=0 if a.master else i
        if a.master:
            lo,hi=start,end
        else:
            shot=plan["shots"][i]
            if (shot["first"],shot["stop"])!=(start,end):
                raise ValueError("Shot boundaries differ from cuts")
            lo,hi=shot["source_in"],shot["source_out"]
        spec["video"].append(dict(name=f"V{i+1:02} - "+str(plan.get("names",{}).get(str(i+1),f"Shot {i+1}")),
            file=f"media/v{idx+1:02}.mp4",start=start,end=end,length=counts[idx],**{"in":lo,"out":hi}))
    for i,path in enumerate(a.stems,1):
        with wave.open(str(path),"rb") as wav:
            if ((wav.getframerate(),wav.getsampwidth(),wav.getnchannels(),wav.getcomptype())!=(48000,2,2,"NONE")
                    or abs(wav.getnframes()-round(n*48000/fps))>1):
                raise ValueError(f"Expected full-length 48k stereo PCM16: {path.name}")
        spec["audio"].append(dict(name=f"A{i:02} - {path.stem}",file=f"media/a{i:02}.wav",
                                  start=0,end=n,length=n,**{"in":0,"out":n}))
    check(spec)
    (d/"media").mkdir(parents=True)
    for i,path in enumerate(inputs):
        dest=d/f"media/v{i+1:02}.mp4"
        sp.run([a.ffmpeg,"-nostdin","-n","-v","error","-i",str(path),"-map","0:v:0",
                "-c:v","copy","-an","-map_metadata","-1","-map_chapters","-1","-movflags","+faststart",str(dest)],check=True)
        if probe(dest,a.probe)!=(counts[i],fps,spec["width"],spec["height"]):
            raise ValueError("Video-only remux changed the timeline")
    for item,src in zip(spec["audio"],a.stems):
        shutil.copyfile(src,d/item["file"])
    (d/"edit.json").write_text(json.dumps(spec,indent=2,ensure_ascii=False),encoding="utf8")
    xml(d,spec,d/"edit.xml")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    b=sub.add_parser("build")
    b.add_argument("plan",type=Path)
    b.add_argument("dest",type=Path)
    g=b.add_mutually_exclusive_group(required=True)
    g.add_argument("--master",type=Path)
    g.add_argument("--sources",nargs="+",type=Path)
    b.add_argument("--stems",required=True,nargs="+",type=Path)
    b.add_argument("--probe",default="ffprobe")
    b.add_argument("--ffmpeg",default="ffmpeg")
    link=sub.add_parser("relink")
    link.add_argument("project",type=Path)
    link.add_argument("target",type=Path)
    a=p.parse_args()
    if a.mode=="build":
        build(a)
    else:
        spec=json.loads((a.project/"edit.json").read_text(encoding="utf8"))
        check(spec)
        xml(a.project,spec,a.target)
