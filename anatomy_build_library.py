"""One-time local BodyParts3D OBJ importer; requires requests and Blender Python."""
import json, os, re, sys, zipfile, tempfile
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urljoin

README="https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/README_e.html"
LICENSE="https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html"
ALIASES={
 "lung_r":("right lung","lung right","lung_r"),"lung_l":("left lung","lung left","lung_l"),
 "trachea":("trachea",),"bronchi":("bronch",),"diaphragm":("diaphragm",),"ribs":("rib",),
 "heart":("heart",),"vessels":("arter","vein","blood vessel"),"biceps":("biceps",),
 "humerus":("humerus",),"quadriceps":("quadriceps","rectus femoris","vastus"),
 "femur":("femur",),"patella":("patella",),"muscle_fiber":("muscle fiber","muscle fibre"),
 "sarcomere":("sarcomere",),"spine":("spine",),"vertebrae":("vertebra",),
 "full_body":("whole body","full body"),"muscle_groups":("skeletal muscle","muscle group")}
def main():
    import bpy
    manifest=json.loads(Path("anatomy/loops.json").read_text())
    requested=sorted({s for loop in manifest for s in loop["structures"]})
    html=requests.get(README,timeout=60); html.raise_for_status()
    links=re.findall(r'href=["\']([^"\']+\.(?:zip|tar\.gz))["\']',html.text,re.I)
    if not links: raise SystemExit("Could not locate an official BodyParts3D archive link in README_e.html")
    url=requests.compat.urljoin(README,links[0])
    with tempfile.TemporaryDirectory() as td:
        archive=Path(td)/"bodyparts3d.zip"
        with requests.get(url,stream=True,timeout=120) as r:
            r.raise_for_status()
            with archive.open("wb") as f:
                for chunk in r.iter_content(1024*1024):
                    if chunk: f.write(chunk)
        if not zipfile.is_zipfile(archive): raise SystemExit("Official download is not a ZIP archive; inspect README archive format")
        with zipfile.ZipFile(archive) as z: z.extractall(Path(td)/"obj")
        root=Path(td)/"obj"; found={s:[] for s in requested}
        for path in root.rglob("*.obj"):
            name=path.stem.lower().replace("_"," ").replace("-"," ")
            matches=[s for s,terms in ALIASES.items() if any(t in name for t in terms)]
            if not matches: continue
            bpy.ops.wm.obj_import(filepath=str(path))
            for structure in matches:
                col=bpy.data.collections.get(structure) or bpy.data.collections.new(structure)
                if col.name not in [c.name for c in bpy.context.scene.collection.children]: bpy.context.scene.collection.children.link(col)
                for obj in list(bpy.context.selected_objects):
                    for old in list(obj.users_collection): old.objects.unlink(obj)
                    col.objects.link(obj); obj.name=structure+"_"+obj.name
                found[structure].append(path.name)
    for structure in requested: print(f"{structure}: {'FOUND '+str(len(found[structure])) if found[structure] else 'MISSING'}")
    missing=[s for s in requested if not found[s]]
    if missing: raise SystemExit("Missing required BodyParts3D structures: "+", ".join(missing))
    bpy.ops.wm.save_as_mainfile(filepath="anatomy_library.blend")
    print("Saved anatomy_library.blend. Source: "+README+" | License: "+LICENSE)
if __name__=="__main__": main()
