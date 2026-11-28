"""Blender background renderer for validated BodyParts3D collections."""
import argparse, json, math
from pathlib import Path
import bpy
from mathutils import Vector

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--spec",required=True); parser.add_argument("--out",required=True)
    args=parser.parse_args()
    spec=json.loads(Path(args.spec).read_text())
    wanted=set(spec["structures"])
    for col in bpy.data.collections:
        col.hide_render=col.name not in wanted
    look_index=1 if spec.get("look")=="muscle" else 0
    for obj in bpy.data.objects:
        if obj.type=="MESH" and obj.data.materials:
            obj.active_material_index=min(look_index,len(obj.data.materials)-1)
    scene=bpy.context.scene
    scene.render.engine="CYCLES"; scene.cycles.device="CPU"; scene.cycles.samples=40
    scene.cycles.use_denoising=True
    scene.render.resolution_x=540; scene.render.resolution_y=960; scene.render.resolution_percentage=100
    scene.render.fps=30; scene.render.film_transparent=False
    scene.world.color=(0.007,0.017,0.035)
    scene.world.use_nodes=True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value=(0.007,0.017,0.035,1)
    scene.frame_start=1; scene.frame_end=max(2,int(float(spec.get("seconds",5))*30))
    cam=bpy.data.objects.get("FitFuelCamera") or scene.camera
    if cam is None: raise RuntimeError("anatomy_library.blend has no FitFuelCamera")
    scene.camera=cam
    preset=spec.get("camera",{}).get("preset","static")
    degrees=float(spec.get("camera",{}).get("degrees",0))
    target=Vector((0,0,0))
    for frame in (1,scene.frame_end):
        angle=math.radians(degrees)*(frame-1)/(scene.frame_end-1)
        if preset=="orbit":
            cam.location=(4*math.sin(angle),-7*math.cos(angle),2.5)
        elif preset=="dolly": cam.location=(0,-7+1.0*(frame-1)/(scene.frame_end-1),2.2)
        elif preset=="zoom_in": cam.location=(0,-8+2.0*(frame-1)/(scene.frame_end-1),2.2)
        cam.rotation_euler=(Vector(target)-cam.location).to_track_quat("-Z","Y").to_euler()
        cam.keyframe_insert(data_path="location",frame=frame); cam.keyframe_insert(data_path="rotation_euler",frame=frame)
    for f in range(scene.frame_start,scene.frame_end+1): scene.frame_set(f)
    # Deterministic subtle movement; final transforms return to the first frame.
    for structure in wanted:
        col=bpy.data.collections.get(structure)
        if not col: continue
        for obj in col.objects:
            base_scale=obj.scale.copy(); base_loc=obj.location.copy()
            if structure in {"lung_r","lung_l"}:
                for frame,factor in ((1,1.0),(scene.frame_end//2,1.035),(scene.frame_end,1.0)):
                    obj.scale=base_scale*factor; obj.keyframe_insert(data_path="scale",frame=frame)
            elif structure=="diaphragm":
                for frame,offset in ((1,0.0),(scene.frame_end//2,-0.10),(scene.frame_end,0.0)):
                    obj.location=base_loc+Vector((0,0,offset)); obj.keyframe_insert(data_path="location",frame=frame)
            elif structure in {"biceps","quadriceps"}:
                for frame,factor in ((1,1.0),(scene.frame_end//2,1.025),(scene.frame_end,1.0)):
                    obj.scale=base_scale*factor; obj.keyframe_insert(data_path="scale",frame=frame)
    scene.render.image_settings.file_format="PNG"; scene.render.filepath=str(Path(args.out)/"frame_")
    Path(args.out).mkdir(parents=True,exist_ok=True)
    bpy.ops.render.render(animation=True)
if __name__=="__main__": main()
