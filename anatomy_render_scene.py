"""Blender-only deterministic scene renderer; invoked with blender -b ... -P."""
import argparse, json, math, os, sys
from pathlib import Path
import bpy

def args():
    argv=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    p=argparse.ArgumentParser(); p.add_argument("--spec",required=True); p.add_argument("--out",required=True)
    return p.parse_args(argv)

def main():
    a=args(); spec=json.loads(Path(a.spec).read_text()); wanted=set(spec["structures"])
    for col in bpy.data.collections:
        col.hide_render=col.name not in wanted
    scene=bpy.context.scene; scene.render.engine="CYCLES"; scene.cycles.device="CPU"
    scene.cycles.samples=40; scene.cycles.use_denoising=True
    scene.render.resolution_x=540; scene.render.resolution_y=960; scene.render.resolution_percentage=100
    scene.render.fps=30; scene.render.film_transparent=False
    scene.world.color=(7/255,17/255,29/255)
    cam=scene.camera
    if cam is None:
        data=bpy.data.cameras.new("AnatomyCamera"); cam=bpy.data.objects.new("AnatomyCamera",data); scene.collection.objects.link(cam); scene.camera=cam
    preset=spec["camera"].get("preset","static"); duration=float(spec.get("seconds",5)); end=max(2,int(duration*30))
    cam.location=(0,-8,1.5); cam.rotation_euler=(math.radians(78),0,0)
    if preset=="orbit":
        cam.keyframe_insert(data_path="location",frame=1); cam.rotation_euler.z=0; cam.keyframe_insert(data_path="rotation_euler",frame=1)
        cam.rotation_euler.z=math.radians(float(spec["camera"].get("degrees",30))); cam.keyframe_insert(data_path="rotation_euler",frame=max(2,end//2))
        cam.rotation_euler.z=0; cam.keyframe_insert(data_path="rotation_euler",frame=end)
    elif preset in ("dolly","zoom_in"):
        cam.keyframe_insert(data_path="location",frame=1); cam.location.y=-6.5; cam.keyframe_insert(data_path="location",frame=max(2,end//2))
        cam.location.y=-8; cam.keyframe_insert(data_path="location",frame=end)
    scene.frame_start=1; scene.frame_end=end
    look=spec.get("look","xray")
    for obj in bpy.data.objects:
        if obj.type=="MESH" and any(obj.name.lower().startswith(s.lower()) for s in wanted):
            mat=bpy.data.materials.new("FitFuel_"+look); mat.diffuse_color=(0.18,0.65,0.9,1) if look=="xray" else (0.75,0.16,0.22,1)
            obj.data.materials.clear(); obj.data.materials.append(mat)
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    scene.render.image_settings.file_format="PNG"
    scene.render.filepath=str(out/"frame_")
    bpy.ops.render.render(animation=True)
if __name__=="__main__": main()
