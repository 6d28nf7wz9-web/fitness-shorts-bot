"""Deterministic portrait BodyParts3D preview renderer; run inside Blender 4.2."""
import argparse, json, math
from pathlib import Path
import bpy
from mathutils import Vector

def parse_args():
    import sys
    argv = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--spec", required=True); p.add_argument("--out", required=True)
    p.add_argument("--mode", choices=("still","loop"), default="still")
    p.add_argument("--angle", type=float, default=0); p.add_argument("--elevation", type=float, default=8)
    p.add_argument("--frames", type=int, default=12); p.add_argument("--samples", type=int, default=16)
    return p.parse_args(argv)

def main():
    a=parse_args(); spec=json.loads(Path(a.spec).read_text())
    wanted=set(spec["structures"]); scene=bpy.context.scene
    visible=[]
    for col in bpy.data.collections:
        col.hide_render=col.name not in wanted
        if col.name in wanted: visible.extend(o for o in col.objects if o.type=="MESH")
    if not visible: raise RuntimeError("No visible mesh objects for requested structures")
    corners=[o.matrix_world @ Vector(c) for o in visible for c in o.bound_box]
    lo=Vector(tuple(min(v[i] for v in corners) for i in range(3)))
    hi=Vector(tuple(max(v[i] for v in corners) for i in range(3)))
    center=(lo+hi)/2; vertical_extent=max(hi.z-lo.z,1.0); lens=50.0
    distance=(vertical_extent/2)/math.tan(math.atan(12/lens))*1.2
    scene.render.engine="CYCLES"; scene.cycles.device="CPU"
    scene.cycles.samples=a.samples; scene.cycles.use_denoising=True
    scene.render.resolution_percentage=100; scene.render.film_transparent=False
    scene.view_settings.view_transform="AgX"
    scene.world=bpy.data.worlds.new("FitFuelPreviewWorld") if not scene.world else scene.world
    scene.world.use_nodes=True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value=(7/255,17/255,29/255,1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value=0.8
    data=bpy.data.cameras.new("FitFuelPreviewCamera"); data.lens=lens; data.sensor_fit="VERTICAL"
    camera=bpy.data.objects.new("FitFuelPreviewCamera",data); scene.collection.objects.link(camera); scene.camera=camera
    pivot=bpy.data.objects.new("FitFuelCameraPivot",None); scene.collection.objects.link(pivot); pivot.location=center; camera.parent=pivot
    camera.location=(0,-distance,0); camera.rotation_euler=(math.radians(90-a.elevation),0,0)
    def orient(degrees): pivot.rotation_euler=(0,0,math.radians(degrees))
    if not any(o.type=="LIGHT" for o in bpy.data.objects):
        ld=bpy.data.lights.new("FitFuelArea","AREA"); ld.energy=1800; ld.shape="DISK"; ld.size=max(vertical_extent*.8,1)
        light=bpy.data.objects.new("FitFuelArea",ld); scene.collection.objects.link(light)
        light.location=center+Vector((distance*.35,-distance*.65,vertical_extent*.65))
        light.rotation_euler=(Vector(center)-light.location).to_track_quat("-Z","Y").to_euler()
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    if a.mode=="still":
        scene.render.resolution_x=540; scene.render.resolution_y=960
        orient(a.angle); scene.frame_set(1); scene.render.image_settings.file_format="PNG"
        scene.render.filepath=str(out/"still.png"); bpy.ops.render.render(write_still=True)
    else:
        scene.render.resolution_x=270; scene.render.resolution_y=480
        scene.render.image_settings.file_format="PNG"; scene.frame_start=1; scene.frame_end=a.frames
        for frame in range(1,a.frames+1):
            scene.frame_set(frame); orient(30*(frame-1)/max(a.frames-1,1))
            scene.render.filepath=str(out/f"frame_{frame:04d}.png"); bpy.ops.render.render(write_still=True)
if __name__=="__main__": main()
