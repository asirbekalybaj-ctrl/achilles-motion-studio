"""Inspect one local reference. Produce a timing manifest and evenly spaced review frames.
Uses the actual presentation timestamps. No person is selected automatically.
"""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import statistics
import subprocess as sp
import tempfile


def probe_video(src):
    src=src.expanduser().resolve(strict=True)
    probe=["ffprobe","-v","error","-of","json"]
    streams=json.loads(sp.check_output(probe+["-show_streams",src]))["streams"]
    v=next((s for s in streams if s["codec_type"]=="video" and not s.get("disposition",{}).get("attached_pic")),None)
    a=next((s for s in streams if s["codec_type"]=="audio"),None)
    if v is None:
        raise ValueError("No video track")
    idx=str(v["index"])
    info=json.loads(sp.check_output(probe+["-select_streams",idx,"-show_entries",
            "frame=best_effort_timestamp,duration",src]))
    frames=info.get("frames",[])
    if not frames:
        raise ValueError("No decoded frames")
    times=[int(f["best_effort_timestamp"]) for f in frames]
    delta=[y-x for x,y in zip(times,times[1:])]
    if any(t<=0 for t in delta):
        raise ValueError("Duplicate or reversed presentation timestamps. Inspect the edit first")
    tick=Fraction(v["time_base"])
    last=int(frames[-1].get("duration") or 0) or (statistics.median(delta) if delta else int(v.get("duration_ts",0)))
    duration=float((times[-1]-times[0]+last)*tick)
    if duration<=0:
        raise ValueError("Cannot establish video duration")
    sha=hashlib.sha256()
    with src.open("rb") as handle:
        for block in iter(lambda:handle.read(2**20),b""):
            sha.update(block)
    pts=[round(float((t-times[0])*tick),9) for t in times]
    sample_ids=sorted({round(i*(len(times)-1)/11) for i in range(12)})
    review=[dict(frame=i,video_s=pts[i]) for i in sample_ids]
    metadata=dict(file=src.name,sha256=sha.hexdigest(),stream=int(idx),width=v["width"],height=v["height"],
                  avg_frame_rate=v["avg_frame_rate"],start_s=float(times[0]*tick),frames=len(pts),duration_s=duration,
                  uneven_pts=bool(delta and max(delta)-min(delta)>1),audio=None,review=review)
    if a:
        metadata["audio"]={k:a.get(k) for k in ("index","codec_name","start_time","sample_rate","duration")}
    return metadata, pts


def analyze(src, out):
    src = src.expanduser().resolve(strict=True)
    if out.exists() or out.is_symlink():
        raise FileExistsError("Choose a new review directory")
    metadata, pts = probe_video(src)
    idx = str(metadata['stream'])
    sample_ids = [r['frame'] for r in metadata['review']]
    duration, a = metadata['duration_s'], metadata['audio']
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        tmp=Path(tmp)
        (tmp/"source.json").write_text(json.dumps(metadata,indent=2,ensure_ascii=False)+"\n")
        (tmp/"pts.csv").write_text("frame,video_s\n"+"".join(f"{i},{s:.9f}\n" for i,s in enumerate(pts)))
        select="+".join(f"eq(n,{i})" for i in sample_ids)
        vf=f"select='{select}',scale=384:240:force_original_aspect_ratio=decrease,pad=384:240:(ow-iw)/2:(oh-ih)/2,setsar=1,tile=4x3:nb_frames={len(sample_ids)}"
        sp.run(["ffmpeg","-nostdin","-v","error","-xerror","-n","-i",src,"-map","0:"+idx,
                "-an","-vf",vf,"-frames:v","1","-q:v","2","-update","1",tmp/"review.jpg"],check=True)
        if not (tmp/"review.jpg").stat().st_size:
            raise ValueError("No review frames")
        out.mkdir()
        for f in tmp.iterdir():
            f.rename(out/f.name)
    print(out,len(pts),"frames",round(duration,4),"seconds","audio" if a else "silent")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    try:
        analyze(args.video,args.out.expanduser())
    except (ValueError,OSError,KeyError,sp.CalledProcessError) as e:
        parser.error(str(e))
