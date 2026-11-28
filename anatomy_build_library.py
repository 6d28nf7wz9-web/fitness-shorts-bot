"""One-time BodyParts3D mesh import. Run manually with Blender 4.2 in background."""
import argparse, json, os, re, urllib.request, zipfile
from pathlib import Path
import bpy

BASE="https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/"
def main():
    p=argparse.ArgumentParser(); p.add_argument("--data-dir",default="bodyparts3d_source"); a=p.parse_args()
    root=Path(a.data_dir); root.mkdir(parents=True,exist_ok=True)
    files={"parts":"isa_parts_list_e.txt","elements":"isa_element_parts.txt","mesh":"isa_BP3D_4.0_obj_99.zip"}
    for key,name in files.items():
        dest=root/name
        if not dest.exists(): urllib.request.urlretrieve(BASE+name,dest)
    with zipfile.ZipFile(root/files["mesh"]) as z: z.extractall(root/"obj")
    rows=[]
    for line in (root/files["parts"]).read_text(encoding="utf-8",errors="replace").splitlines():
        cols=line.split("\t")
        if len(cols)>=3: rows.append((cols[1].strip(),cols[2].strip()))
    elements={}
    for line in (root/files["elements"]).read_text(encoding="utf-8",errors="replace").splitlines():
        cols=line.split("\t")
        if len(cols)>=3: elements.setdefault(cols[0].strip(),[]).append(cols[2].strip())
    aliases={"lung_r":["right lung"],"lung_l":["left lung"],"trachea":["trachea"],"bronchi":["bronchus","bronchi"],"diaphragm":["diaphragm"],"ribs":["rib"],"heart":["heart"],"vessels":["artery","vein","blood vessel"],"biceps":["biceps brachii"],"humerus":["humerus"],"quadriceps":["quadriceps","rectus femoris","vastus"],"femur":["femur"],"patella":["patella"],"skeletal_muscle":["skeletal muscle","muscle"],"muscle_fiber":["muscle fiber"],"spine":["vertebral column","vertebra"],"lung_r":["right lung"],"lung_l":["left lung"]}
    archive=list((root/"obj").rglob("*.obj")); found={}
    for name,terms in aliases.items():
        matches=[path for path in archive if any(term.replace(" ","_").lower() in path.stem.lower() or term.lower() in path.stem.lower() for term in terms)]
        if not matches:
            matches=[path for path in archive if any(any(term in label.lower() for term in terms) and re.search(r"[A-Za-z0-9]+",path.stem) for label in [x[1] for x in rows])]
        if matches: found[name]=matches[:24]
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
    # Look presets are materials applied to imported mesh objects only.
    for look,color,metal in (("xray",(0.22,0.65,0.86,1),0.18),("muscle",(0.62,0.12,0.16,1),0.05)):
        mat=bpy.data.materials.new("FitFuel_"+look); mat.diffuse_color=color; mat.use_nodes=True
        bs=mat.node_tree.nodes.get("Principled BSDF"); bs.inputs["Base Color"].default_value=color; bs.inputs["Metallic"].default_value=metal
        for name,paths in found.items():
            for obj in bpy.data.collections[name].objects:
                if not obj.data.materials: obj.data.materials.append(mat)
    bpy.ops.wm.save_as_mainfile(filepath="anatomy_library.blend")
if __name__=="__main__": main()
