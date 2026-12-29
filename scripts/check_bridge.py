"""Independent OTIO readback of an edit_bridge FCP 7 XML. Does not run Resolve."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
from urllib.parse import unquote
import opentimelineio as otio


def require(ok, label):
    if not ok:
        raise ValueError(label)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("project",type=Path)
    p.add_argument("--xml",type=Path)
    p.add_argument("--report",type=Path)
    a=p.parse_args()
    root=a.project.resolve()
    spec=json.loads((root/"edit.json").read_text(encoding="utf8"))
    t=otio.adapters.read_from_file(str(a.xml or root/"edit.xml"),adapter_name="fcp_xml")
    rate=float(Fraction(spec["fps"]))
    def frame(time):
        require(abs(time.rate-rate)<.0001 and abs(time.value-round(time.value))<.0001,"Unexpected clock")
        return round(time.value)
    require(frame(t.duration())==spec["frames"] and frame(t.global_start_time)==0,"Timeline limits")
    marks=[dict(frame=frame(m.marked_range.start_time),name=m.name) for m in t.tracks.markers]
    require(marks==spec["markers"],"Marker list")
    groups=[spec["video"]]+[[item] for item in spec["audio"]]
    require(len(t.tracks)==len(groups),"Track count")
    rows=[]
    for j,(track,group) in enumerate(zip(t.tracks,groups)):
        require(track.kind==("Video" if j==0 else "Audio") and len(track)==len(group),"Track type or cuts")
        for clip,item in zip(track,group):
            expected=(root/item["file"]).resolve()
            require(expected.is_file() and expected.is_relative_to(root) and
                    unquote(clip.media_reference.target_url)==unquote(expected.as_uri()),"Relink "+item["file"])
            src,pos=clip.source_range,clip.range_in_parent()
            row=dict(name=clip.name,file=item["file"],start=frame(pos.start_time),end=frame(pos.end_time_exclusive()))
            row.update({"in":frame(src.start_time),"out":frame(src.end_time_exclusive())})
            require(all(item[k]==v for k,v in row.items()),"Clip mismatch "+clip.name)
            rows.append(row)
    result=dict(reader="OpenTimelineIO fcp_xml",fps=spec["fps"],frames=frame(t.duration()),
                tracks=len(groups),clips=rows,markers=marks)
    if a.report:
        with a.report.open("x",encoding="utf8") as f:
            json.dump(result,f,indent=2,ensure_ascii=False)
    print("OTIO OK",spec["mode"],len(groups),"tracks",len(rows),"clips",len(marks),"markers")


if __name__=="__main__":
    main()
