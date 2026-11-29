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
    scene.world.use_nodes=True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value=(7/255,17/255,29/255,1)
    cam=scene.camera
    if cam is None:
        data=bpy.data.cameras.new("AnatomyCamera"); cam=bpy.data.objects.new("AnatomyCamera",data); scene.collection.objects.link(cam); scene.camera=cam
    preset=spec["camera"].get("preset","static"); duration=float(spec.get("seconds",5)); end=max(2,int(duration*30))
    cam.location=(0,-8,1.5); cam.rotation_euler=(math.radians(78),0,0)
    pivot=bpy.data.objects.new("AnatomyCameraPivot",None); scene.collection.objects.link(pivot); cam.parent=pivot
    if preset=="orbit":
        pivot.rotation_euler.z=0; pivot.keyframe_insert(data_path="rotation_euler",frame=1)
        pivot.rotation_euler.z=math.radians(float(spec["camera"].get("degrees",30))); pivot.keyframe_insert(data_path="rotation_euler",frame=max(2,end//2))
        pivot.rotation_euler.z=0; pivot.keyframe_insert(data_path="rotation_euler",frame=end)
    elif preset in ("dolly","zoom_in"):
        cam.keyframe_insert(data_path="location",frame=1); cam.location.y=-6.5; cam.keyframe_insert(data_path="location",frame=max(2,end//2))
        cam.location.y=-8; cam.keyframe_insert(data_path="location",frame=end)
    scene.frame_start=1; scene.frame_end=end
    look=spec.get("look","xray")
    visible_objects=set()
    for structure in wanted:
        collection=bpy.data.collections.get(structure)
        if collection:
            visible_objects.update(collection.objects)
    for obj in visible_objects:
        if obj.type=="MESH":
            mat=bpy.data.materials.new("FitFuel_"+look); mat.use_nodes=True
            color=(0.18,0.65,0.9,1) if look=="xray" else (0.75,0.16,0.22,1)
            mat.diffuse_color=color
            shader=mat.node_tree.nodes.get("Principled BSDF")
            if shader:
                shader.inputs["Base Color"].default_value=color
                shader.inputs["Metallic"].default_value=0.18 if look=="xray" else 0.05
                shader.inputs["Roughness"].default_value=0.32
                shader.inputs["Emission Color"].default_value=color
                shader.inputs["Emission Strength"].default_value=0.12 if look=="xray" else 0.02
            obj.data.materials.clear(); obj.data.materials.append(mat)
    if not any(obj.type=="LIGHT" for obj in bpy.data.objects):
        light_data=bpy.data.lights.new("AnatomyKeyLight","AREA"); light_data.energy=1400; light_data.shape="DISK"; light_data.size=6
        light=bpy.data.objects.new("AnatomyKeyLight",light_data); scene.collection.objects.link(light); light.location=(0,-5,6); light.rotation_euler=(math.radians(35),0,0)
    out=Path(a.out); out.mkdir(parents=True,exist_ok=True)
    scene.render.image_settings.file_format="PNG"
    scene.render.filepath=str(out/"frame_")
    bpy.ops.render.render(animation=True)
if __name__=="__main__": main()
