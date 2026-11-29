"""Offline anatomy-loop planner and clip adapter. Blender is never imported here."""
import argparse, hashlib, json, os, shutil, subprocess, sys
from pathlib import Path

MANIFEST = Path("anatomy/loops.json")
CLIPS = Path("output/clips")
FOCUS_WORDS = {
 "lungs_breathing": ("lung", "lungs", "breath", "breathing", "oxygen", "diaphragm"),
 "airway": ("airway", "trachea", "bronchi", "bronch", "windpipe"),
 "heart_circulation": ("heart", "circulation", "blood flow", "bloodstream", "cardiac"),
 "biceps_action": ("biceps", "curl", "upper arm", "elbow flex"),
 "quadriceps": ("quadriceps", "quads", "knee extension", "leg extension"),
 "sarcomere_zoom": ("sarcomere", "muscle fiber", "muscle fibre", "actin", "myosin"),
 "spine_posture": ("spine", "spinal", "vertebra", "posture"),
 "full_body_muscles": ("muscle map", "muscle groups", "skeletal muscles", "musculature"),
}

def load_library():
    try:
        data=json.loads(MANIFEST.read_text(encoding="utf-8"))
        return data if isinstance(data,list) else []
    except (OSError, ValueError): return []

def plan(scenes, loops=None):
    loops=loops if loops is not None else load_library()
    by_id={x["id"]:x for x in loops}
    plans={}
    for i, scene in enumerate(scenes,1):
        requested=scene.get("anatomy_focus")
        chosen=None
        if isinstance(requested,str):
            for item in loops:
                if requested in item.get("focus",[]): chosen=item; break
        if chosen is None:
            text=" ".join(str(scene.get(k,"")) for k in ("narration","visual_instruction","visual_title","visual_subtitle")).lower()
            scores=[]
            for loop_id, words in FOCUS_WORDS.items():
                score=sum(1 for word in words if word in text)
                if score and loop_id in by_id: scores.append((score,loop_id))
            if scores: chosen=by_id[max(scores)[1]]
        if chosen: plans[i]=chosen
    return plans

def _duration(audio, index):
    try: return max(.1,float(audio[index-1].get("seconds",0)))
    except (IndexError,TypeError,ValueError): return 0.0

def _ffmpeg_loop(source, target, seconds, runner=subprocess.run):
    cmd=["ffmpeg","-y","-stream_loop","-1","-i",str(source),"-t",f"{seconds:.3f}",
         "-vf","scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,fps=30",
         "-an","-c:v","libx264","-preset","veryfast","-crf","20","-pix_fmt","yuv420p","-r","30",str(target)]
    runner(cmd,check=True)

def _live(loop, scene, seconds):
    spec={"structures":loop["structures"],"camera":loop["camera"],"look":loop["look"],"seconds":seconds}
    payload=json.dumps(spec,sort_keys=True,separators=(",",":"))
    key=hashlib.sha256(payload.encode()).hexdigest()
    cache=Path("anatomy_cache")/(key+".mp4"); cache.parent.mkdir(parents=True,exist_ok=True)
    if cache.exists(): return cache
    if not shutil.which("blender"): raise RuntimeError("Blender is not on PATH")
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        specfile=Path(td)/"spec.json"; specfile.write_text(payload,encoding="utf-8")
        subprocess.run(["blender","-b","anatomy_library.blend","-P","anatomy_render_scene.py","--","--spec",str(specfile),"--out",td],
                       check=True,timeout=int(os.getenv("ANATOMY_LIVE_TIMEOUT","900")))
        frames=sorted(Path(td).glob("frame_*.png"))
        if not frames: raise RuntimeError("Blender returned no frames")
        subprocess.run(["ffmpeg","-y","-framerate","30","-i",str(Path(td)/"frame_%04d.png"),"-t",str(seconds),"-an","-c:v","libx264","-pix_fmt","yuv420p",str(cache)],check=True)
    return cache

def _run(fixture=False):
    if os.getenv("ANATOMY_ENABLED", "1").strip().lower() in {"0", "false", "no", "off"}:
        Path("output").mkdir(exist_ok=True)
        Path("output/anatomy_info.json").write_text("[]", encoding="utf-8")
        return []
    Path("output").mkdir(exist_ok=True); CLIPS.mkdir(parents=True,exist_ok=True)
    script=json.loads(Path("output/script.json").read_text(encoding="utf-8"))
    audio=json.loads(Path("output/audio_info.json").read_text(encoding="utf-8"))
    scenes=script.get("scenes",[]); loops=load_library(); planned=plan(scenes,loops)
    mode=os.getenv("ANATOMY_RENDER_MODE","library").lower()
    info=[]
    for i,scene in enumerate(scenes,1):
        loop=planned.get(i); seconds=_duration(audio,i)
        if not loop or seconds<=0: continue
        target=CLIPS/f"scene_{i}.mp4"
        try:
            source=Path(loop["file"])
            if fixture and not source.exists():
                source=Path("anatomy_loops")/"__fixture_colourbars.mp4"
                source.parent.mkdir(exist_ok=True)
                subprocess.run(["ffmpeg","-y","-f","lavfi","-i","smptebars=size=540x960:rate=30","-t","5","-an","-c:v","libx264","-pix_fmt","yuv420p",str(source)],check=True)
            elif mode=="live":
                try: source=_live(loop,scene,seconds)
                except Exception as exc:
                    print(f"Live anatomy failed for scene {i}; trying library: {exc}")
            if not source.exists(): continue
            _ffmpeg_loop(source,target,seconds)
            info.append({"scene":i,"source":"anatomy","file":str(target),"seconds":seconds,
              "clips":[{"source":"anatomy","keyword":loop["id"],"pixabay_id":"anatomy:"+loop["id"],"seconds":seconds}],
              "loop":loop["id"],"credit":loop.get("credit","")})
        except Exception as exc:
            print(f"Anatomy skipped for scene {i}: {exc}")
    Path("output/anatomy_info.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf-8")
    return info

def run(fixture=False):
    try:
        return _run(fixture=fixture)
    except Exception as exc:
        print(f"Anatomy adapter disabled for this run; continuing with stock fallback: {exc}")
        try:
            Path("output").mkdir(exist_ok=True)
            Path("output/anatomy_info.json").write_text("[]", encoding="utf-8")
        except OSError:
            pass
        return []


def preview(structures, frames=12, samples=16):
    """Render an isolated, watchable preview; never touches production clip paths."""
    import time
    root=Path("output/anatomy_preview")
    root.mkdir(parents=True,exist_ok=True)
    spec=Path("bp3d/preview_spec.json")
    spec.write_text(json.dumps({"structures":structures},indent=2),encoding="utf-8")
    blender=shutil.which("blender")
    if not blender:
        raise RuntimeError("Blender 4.2.23 is required on PATH")
    version=subprocess.run([blender,"--version"],capture_output=True,text=True,check=True).stdout.splitlines()[0]
    started=time.monotonic()
    with __import__("tempfile").TemporaryDirectory(prefix="fitfuel-anatomy-") as td:
        tmp=Path(td)
        def render(mode, name, angle=0, elevation=8):
            out=tmp/name
            subprocess.run([blender,"-b","-t","4","anatomy_library.blend","-P","anatomy_render_scene.py","--",
                "--spec",str(spec),"--out",str(out),"--mode",mode,"--angle",str(angle),
                "--elevation",str(elevation),"--frames",str(frames),"--samples",str(samples)],
                check=True,timeout=1200)
            return out
        front=render("still","front",0,8)/"still.png"
        three=render("still","threequarter",30,8)/"still.png"
        shutil.copy2(front,root/"still_front.png")
        shutil.copy2(three,root/"still_three_quarter.png")
        loopdir=render("loop","loop",0,8)
        base=tmp/"loop_base.mp4"
        subprocess.run(["ffmpeg","-y","-framerate","12","-i",str(loopdir/"frame_%04d.png"),
            "-frames:v",str(frames),"-an","-c:v","libx264","-preset","veryfast","-crf","19",
            "-pix_fmt","yuv420p",str(base)],check=True)
        subprocess.run(["ffmpeg","-y","-stream_loop","2","-i",str(base),"-c","copy",
            "-movflags","+faststart",str(root/"loop.mp4")],check=True)
        angle_files=[]
        for elevation in (0,15,30):
            angle_files.append(render("still",f"elev{elevation}",0,elevation)/"still.png")
        subprocess.run(["ffmpeg","-y","-i",str(angle_files[0]),"-i",str(angle_files[1]),"-i",str(angle_files[2]),
            "-filter_complex","[0:v][1:v][2:v]hstack=inputs=3[v]","-map","[v]","-frames:v","1",
            str(root/"angles.png")],check=True)
    elapsed=time.monotonic()-started
    build=json.loads(Path("bp3d/build_report.json").read_text(encoding="utf-8"))
    selected=[x for x in build if x["structure"] in structures]
    lines=["FitFuel BodyParts3D Preview",f"Structures: {', '.join(structures)}",
        f"Mesh counts (elements): {sum(x['elements'] for x in selected)}",
        f"Vertex count: {sum(x['verts'] for x in selected)}",
        f"Frames: {frames} unique frames, 12 fps, repeated 3x",
        f"Samples: {samples}",f"Render seconds: {elapsed:.2f}",f"Blender: {version}","",
        "Per structure:","structure | elements | verts | bbox_mm"]
    lines.extend(f"{x['structure']} | {x['elements']} | {x['verts']} | {x['bbox_mm']}" for x in selected)
    (root/"report.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("\n".join(lines))
    return root

if __name__=="__main__":
    if "--preview" in sys.argv:
        parser=argparse.ArgumentParser()
        parser.add_argument("--preview",action="store_true")
        parser.add_argument("--structures",default="heart,right lung,left lung,trachea,diaphragm")
        parser.add_argument("--frames",type=int,default=12)
        parser.add_argument("--samples",type=int,default=16)
        args=parser.parse_args()
        preview([x.strip() for x in args.structures.split(",") if x.strip()],args.frames,args.samples)
    elif "--build-loop" in sys.argv:
        idx=sys.argv.index("--build-loop"); loop_id=sys.argv[idx+1]
        loops=load_library(); loop=next((x for x in loops if x["id"]==loop_id),None)
        if not loop: raise SystemExit(f"Unknown loop id: {loop_id}")
        spec={"structures":loop["structures"],"camera":loop["camera"],"look":loop["look"],"seconds":loop["camera"].get("seconds",5)}
        Path("output").mkdir(exist_ok=True)
        specfile=Path("output")/"anatomy_build_spec.json"; specfile.write_text(json.dumps(spec),encoding="utf-8")
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            outdir=Path(td)/"frames"; outdir.mkdir()
            subprocess.run(["blender","-b","anatomy_library.blend","-P","anatomy_render_scene.py","--","--spec",str(specfile),"--out",str(outdir)],check=True,timeout=1800)
            target=Path(loop["file"]); target.parent.mkdir(parents=True,exist_ok=True)
            subprocess.run(["ffmpeg","-y","-framerate","30","-i",str(outdir/"frame_%04d.png"),"-frames:v",str(int(spec["seconds"]*30)),"-vf","scale=1080:1920:flags=lanczos","-an","-c:v","libx264","-preset","veryfast","-crf","20","-pix_fmt","yuv420p","-r","30",str(target)],check=True)
            print(f"Built {target}")
    else:
        run(fixture=os.getenv("ANATOMY_FIXTURE")=="1")
