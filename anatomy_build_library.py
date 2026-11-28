"""One-time BodyParts3D mesh import. Run manually with Blender 4.2 in background."""
import argparse, json, os, re, urllib.request, zipfile
from pathlib import Path
import bpy

BASE="https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/"
def main():
    p=argparse.ArgumentParser(); p.add_argument("--data-dir",default="bodyparts3d_source"); a=p.parse_args()
    root=Path(a.data_dir); root.mkdir(parents=True,exist_ok=True)
    files={"parts":"isa_parts_list_e.txt","elements":"isa_element_parts.txt","mesh":"isa_BP3D_4.0_obj_99.zip","partof_mesh":"partof_BP3D_4.0_obj_99.zip","partof_elements":"partof_element_parts.txt"}
    for key,name in files.items():
        dest=root/name
        if not dest.exists(): urllib.request.urlretrieve(BASE+name,dest)
    with zipfile.ZipFile(root/files["mesh"]) as z: z.extractall(root/"obj")
    with zipfile.ZipFile(root/files["partof_mesh"]) as z: z.extractall(root/"obj")
    labels={}
    for line in (root/files["parts"]).read_text(encoding="utf-8",errors="replace").splitlines():
        cols=line.split(chr(9))
        if len(cols)>=3: labels[cols[1].strip()]=cols[2].strip()
    elements={}
    for line in (root/files["elements"]).read_text(encoding="utf-8",errors="replace").splitlines():
        cols=line.split(chr(9))
        if len(cols)>=3: elements.setdefault(cols[0].strip(),[]).append(cols[2].strip())
    partof_file=root/"partof_parts_list_e.txt"
    if not partof_file.exists():
        urllib.request.urlretrieve(BASE+"partof_parts_list_e.txt",partof_file)
    for line in partof_file.read_text(encoding="utf-8",errors="replace").splitlines():
        cols=line.split(chr(9))
        if len(cols)>=3: labels[cols[1].strip()]=cols[2].strip()
    for line in (root/files["partof_elements"]).read_text(encoding="utf-8",errors="replace").splitlines():
        cols=line.split(chr(9))
        if len(cols)>=3: elements.setdefault(cols[0].strip(),[]).append(cols[2].strip())
    aliases={"lung_r":["right lung"],"lung_l":["left lung"],"trachea":["trachea"],"bronchi":["bronchus","bronchi"],"diaphragm":["diaphragm"],"ribs":["rib"],"heart":["heart"],"vessels":["artery","vein","blood vessel"],"biceps":["biceps brachii"],"humerus":["humerus"],"quadriceps":["quadriceps","rectus femoris","vastus"],"femur":["femur"],"patella":["patella"],"skeletal_muscle":["muscle of upper limb","muscle of lower limb","skeletal muscle"],"spine":["vertebral column","vertebra"]}
    archive=list((root/"obj").rglob("*.obj")); found={}
    for name,terms in aliases.items():
        ids=set()
        for representation_id,label in labels.items():
            if any(term in label.lower() for term in terms): ids.add(representation_id)
        # Include atomic mesh IDs from compound definitions whose compound label matches.
        for compound_id,label in labels.items():
            if any(term in label.lower() for term in terms):
                ids.update(elements.get(compound_id,[]))
        matches=[path for path in archive if path.stem in ids or path.name in ids]
        if matches: found[name]=matches
    # Rebuild named collections from real OBJ files. No procedural anatomy geometry.
    for col in list(bpy.data.collections):
        if col.name!="Collection": bpy.data.collections.remove(col)
    for name,paths in found.items():
        col=bpy.data.collections.new(name); bpy.context.scene.collection.children.link(col)
        for path in paths:
            before=set(bpy.data.objects)
            bpy.ops.wm.obj_import(filepath=str(path))
            for obj in set(bpy.data.objects)-before:
                for old in list(obj.users_collection): old.objects.unlink(obj)
                col.objects.link(obj)
                obj.name=f"{name}_{path.stem}"
    required={s for loop in json.loads(Path("anatomy/loops.json").read_text())["loops"] for s in loop["structures"]}
    missing=sorted(required-set(found))
    print("BodyParts3D structures found:",", ".join(sorted(found)))
    print("BodyParts3D structures missing:",", ".join(missing) if missing else "none")
    if missing: raise SystemExit("Missing required anatomy structures: "+", ".join(missing))
    # Store both authored looks on each imported mesh; the renderer selects
    # the requested material slot for each loop without changing source geometry.
    mats=[]
    for look,color,metal in (("xray",(0.22,0.65,0.86,1),0.18),("muscle",(0.62,0.12,0.16,1),0.05)):
        mat=bpy.data.materials.new("FitFuel_"+look); mat.diffuse_color=color; mat.use_nodes=True
        bs=mat.node_tree.nodes.get("Principled BSDF")
        bs.inputs["Base Color"].default_value=color; bs.inputs["Metallic"].default_value=metal
        mats.append(mat)
    for col in bpy.data.collections:
        for obj in col.objects:
            if obj.type=="MESH":
                obj.data.materials.clear()
                for mat in mats: obj.data.materials.append(mat)
    bpy.ops.wm.save_as_mainfile(filepath="anatomy_library.blend")
if __name__=="__main__": main()
