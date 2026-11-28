"""Offline BodyParts3D loop selector/renderer; never imports bpy."""
import argparse, hashlib, json, os, shutil, subprocess, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent
MANIFEST=ROOT/"anatomy/loops.json"
CLIPS=ROOT/"output/clips"
INFO=ROOT/"output/anatomy_info.json"
W,H,FPS=1080,1920,30

def load_loops():
    data=json.loads(MANIFEST.read_text(encoding="utf-8"))
    return data.get("loops",[])

def scene_text(scene):
    return " ".join(str(scene.get(k,"")) for k in ("narration","keyword","visual_instruction","visual_title","visual_subtitle")).lower()

def plan(scenes, loops=None):
    loops=loops or load_loops()
    result={}
    for index,scene in enumerate(scenes,1):
        explicit=scene.get("anatomy_focus")
        if isinstance(explicit,str):
            match=next((x for x in loops if explicit in x.get("focus",[])),None)
            if match: result[index]=match; continue
        text=scene_text(scene)
        scored=[]
        for loop in loops:
            score=sum(1 for term in loop.get("focus",[]) if term.replace("_"," ") in text or term in text)
            if score: scored.append((score,loop["id"],loop))
        if scored: result[index]=sorted(scored,key=lambda x:(-x[0],x[1]))[0][2]
    return result

def _ffmpeg_args(source,out,seconds):
    return ["ffmpeg","-y","-loglevel","error","-stream_loop","-1","-i",str(source),"-t",str(seconds),
            "-vf",f"scale={W}:{H}:flags=lanczos:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},format=yuv420p",
            "-an","-c:v","libx264","-preset","veryfast","-crf","20","-pix_fmt","yuv420p",str(out)]

def _render_live(loop, seconds, out):
    spec={"structures":loop["structures"],"camera":loop["camera"],"look":loop["look"],"seconds":seconds,"width":540,"height":960,"fps":30}
    digest=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
    cache=ROOT/"anatomy_cache"/(digest+".mp4")
    if cache.is_file() and cache.stat().st_size>10000:
        shutil.copy2(cache,out); return True
    blender=os.getenv("BLENDER_BIN","blender")
    specfile=ROOT/"output"/"anatomy_spec.json"; specfile.parent.mkdir(parents=True,exist_ok=True)
    specfile.write_text(json.dumps(spec),encoding="utf-8")
    tmp=ROOT/"output"/"anatomy_live"; tmp.mkdir(parents=True,exist_ok=True)
    try:
        subprocess.run([blender,"-b",str(ROOT/"anatomy_library.blend"),"-P",str(ROOT/"anatomy_render_scene.py"),"--","--spec",str(specfile),"--out",str(tmp)],
                       check=True,timeout=int(os.getenv("ANATOMY_LIVE_TIMEOUT","240")))
        frames=sorted(tmp.glob("frame_*.png"))
        if not frames: return False
        mp4=tmp/"live.mp4"
        subprocess.run(["ffmpeg","-y","-loglevel","error","-framerate","30","-i",str(tmp/"frame_%04d.png"),"-c:v","libx264","-pix_fmt","yuv420p",str(mp4)],check=True,timeout=120)
        cache.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(mp4,cache); shutil.copy2(cache,out)
        return True
    except Exception as exc:
        print("Anatomy live render fallback:",str(exc)[:240]); return False

def _fixture_loop(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(["ffmpeg","-y","-loglevel","error","-f","lavfi","-i","color=c=0x176b87:s=540x960:r=30:d=2",
                    "-vf","drawbox=x=100:y=200:w=340:h=560:color=white@0.25:t=fill","-c:v","libx264","-pix_fmt","yuv420p",str(path)],check=True)

def build_loop(loop_id):
    loops=load_loops()
    loop=next((x for x in loops if x["id"]==loop_id),None)
    if not loop: raise SystemExit("Unknown anatomy loop: "+loop_id)
    spec={"structures":loop["structures"],"camera":loop["camera"],"look":loop["look"],
          "seconds":float(loop["camera"]["seconds"]),"width":540,"height":960,"fps":30}
    specfile=ROOT/"output"/("anatomy_"+loop_id+".json")
    outdir=ROOT/"output"/("anatomy_frames_"+loop_id)
    specfile.parent.mkdir(parents=True,exist_ok=True)
    specfile.write_text(json.dumps(spec),encoding="utf-8")
    subprocess.run([os.getenv("BLENDER_BIN","blender"),"-b",str(ROOT/"anatomy_library.blend"),
                    "-P",str(ROOT/"anatomy_render_scene.py"),"--","--spec",str(specfile),"--out",str(outdir)],
                   check=True,timeout=2400)
    frames=outdir/"frame_%04d.png"
    target=ROOT/loop["file"]; target.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(["ffmpeg","-y","-loglevel","error","-framerate","30","-i",str(frames),
                    "-vf","scale=1080:1920:flags=lanczos","-c:v","libx264","-crf","20",
                    "-pix_fmt","yuv420p","-an",str(target)],check=True,timeout=900)
    print("Built BodyParts3D loop:",target)

def main(argv=None):
    parser=argparse.ArgumentParser()
    parser.add_argument("--build-loop",help="Build one manifest loop using an installed Blender runtime")
    args=parser.parse_args(argv)
    if args.build_loop:
        build_loop(args.build_loop)
        return
    if os.getenv("ANATOMY_ENABLED","1").lower() in {"0","false","no","off"}:
        INFO.parent.mkdir(parents=True,exist_ok=True); INFO.write_text("[]",encoding="utf-8"); return
    script=json.loads((ROOT/"output/script.json").read_text(encoding="utf-8"))
    audio=json.loads((ROOT/"output/audio_info.json").read_text(encoding="utf-8"))
    if len(script.get("scenes",[]))!=len(audio): raise ValueError("script/audio scene count mismatch")
    plans=plan(script["scenes"]); CLIPS.mkdir(parents=True,exist_ok=True); INFO.parent.mkdir(parents=True,exist_ok=True)
    fixture=os.getenv("ANATOMY_FIXTURE")=="1"
    if fixture and not any(Path(x["file"]).is_file() for x in load_loops()):
        _fixture_loop(ROOT/"anatomy_loops"/"fixture.mp4")
        loops=load_loops()
        for item in loops: item["file"]="anatomy_loops/fixture.mp4"
    else: loops=load_loops()
    entries=[]
    for i,(scene,voice) in enumerate(zip(script["scenes"],audio),1):
        loop=plans.get(i)
        if not loop: continue
        loop=next((x for x in loops if x["id"]==loop["id"]),loop)
        source=ROOT/loop["file"]; out=CLIPS/f"scene_{i}.mp4"; seconds=float(voice.get("seconds",0))
        if seconds<=0: continue
        ok=False
        mode=os.getenv("ANATOMY_RENDER_MODE","library").lower()
        if mode=="live": ok=_render_live(loop,seconds,out)
        if not ok and source.is_file():
            try: subprocess.run(_ffmpeg_args(source,out,seconds),check=True,timeout=max(90,int(seconds*15)))
            except Exception as exc: print(f"Anatomy library fallback failed for scene {i}: {exc}"); out.unlink(missing_ok=True); continue
            ok=True
        if ok:
            entries.append({"scene":i,"source":"anatomy","file":f"output/clips/scene_{i}.mp4","seconds":seconds,
             "clips":[{"source":"anatomy","keyword":loop["id"],"pixabay_id":"anatomy:"+loop["id"],"seconds":seconds}],
             "loop":loop["id"],"credit":loop["credit"]})
    INFO.write_text(json.dumps(entries,indent=2),encoding="utf-8")
    print(f"Anatomy loops: {len(entries)} scene(s) selected; stock remains fallback.")
if __name__=="__main__":
    try: main()
    except Exception as exc:
        print("Anatomy disabled after non-fatal error:",str(exc)[:300])
        try: INFO.parent.mkdir(parents=True,exist_ok=True); INFO.write_text("[]",encoding="utf-8")
        except Exception: pass
