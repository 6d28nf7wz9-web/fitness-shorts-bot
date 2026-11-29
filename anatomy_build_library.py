"""One-time offline BodyParts3D 4.0 OBJ importer. Run with Blender 4.2: blender -b -P anatomy_build_library.py."""
import json
import re
import tempfile
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urljoin

README = "https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/README_e.html"
LICENSE = "https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html"
ALIASES = {
    "lung_r": ("right lung",), "lung_l": ("left lung",),
    "trachea": ("trachea",), "bronchi": ("bronchus", "bronchi"),
    "diaphragm": ("diaphragm",), "ribs": ("rib",),
    "heart": ("heart",), "vessels": ("artery", "vein", "blood vessel", "aorta"),
    "biceps": ("biceps",), "humerus": ("humerus",),
    "quadriceps": ("quadriceps", "vastus", "rectus femoris"),
    "femur": ("femur",), "patella": ("patella",),
    "muscle_fiber": ("muscle fiber", "muscle fibre"),
    "sarcomere": ("sarcomere",), "spine": ("spine",),
    "vertebrae": ("vertebra",), "muscle_groups": ("muscle",),
}

def fetch(url, destination):
    request = Request(url, headers={"User-Agent": "FitFuel-BodyParts3D-builder/1.0"})
    with urlopen(request, timeout=180) as response, Path(destination).open("wb") as output:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            output.write(chunk)

def parse_name_maps(root):
    names = {}
    for path in root.rglob("*.txt"):
        try:
            rows = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for row in rows:
            cols = [x.strip() for x in row.split("\t")]
            if len(cols) >= 3:
                # Current README defines (concept id, representation id, English name)
                names.setdefault(cols[1], set()).add(cols[2].lower())
                # Compound-element maps define (concept id, compound name, element file id)
                if path.name.endswith("element_parts.txt"):
                    names.setdefault(cols[2], set()).add(cols[1].lower())
    return names

def main():
    import bpy
    # Remove Blender's startup cube/camera/light so the library contains only downloaded anatomy meshes.
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    manifest = json.loads(Path("anatomy/loops.json").read_text(encoding="utf-8"))
    requested = sorted({name for loop in manifest for name in loop["structures"]})
    with urlopen(Request(README, headers={"User-Agent": "FitFuel-BodyParts3D-builder/1.0"}), timeout=60) as response:
        html = response.read().decode("utf-8", "replace")
    links = re.findall('href="([^"]+)"', html, re.I)
    zip_links = [urljoin(README, link) for link in links if re.search(r"obj_99\\.zip$", link, re.I)]
    text_links = [urljoin(README, link) for link in links if link.lower().endswith(".txt")]
    if not zip_links:
        raise SystemExit("Official README did not expose the BodyParts3D 4.0 OBJ 99% ZIP link")
    found = {name: [] for name in requested}
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        archive = root / "bodyparts3d_obj_99.zip"
        fetch(zip_links[0], archive)
        for link in text_links:
            target = root / link.rsplit("/", 1)[-1]
            try:
                fetch(link, target)
            except Exception as exc:
                print(f"Optional mapping file skipped: {target.name}: {exc}")
        extract = root / "meshes"
        extract.mkdir()
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(extract)
        name_map = parse_name_maps(root)
        for obj_path in extract.rglob("*.obj"):
            labels = set(name_map.get(obj_path.stem, set()))
            labels.add(obj_path.stem.lower())
            matched = [key for key, terms in ALIASES.items()
                       if any(term in label for term in terms for label in labels)]
            if not matched:
                continue
            bpy.ops.wm.obj_import(filepath=str(obj_path))
            imported = list(bpy.context.selected_objects)
            for obj in imported:
                for old_collection in list(obj.users_collection):
                    old_collection.objects.unlink(obj)
                obj.name = obj_path.stem + "_" + obj.name
            for structure in matched:
                collection = bpy.data.collections.get(structure)
                if collection is None:
                    collection = bpy.data.collections.new(structure)
                    bpy.context.scene.collection.children.link(collection)
                for obj in imported:
                    collection.objects.link(obj)
                found[structure].append(obj_path.name)
        # A full-body overview uses all imported anatomical mesh objects.
        all_meshes = [obj for obj in bpy.data.objects if obj.type == "MESH"]
        if all_meshes:
            collection = bpy.data.collections.get("full_body") or bpy.data.collections.new("full_body")
            if collection.name not in [c.name for c in bpy.context.scene.collection.children]:
                bpy.context.scene.collection.children.link(collection)
            for obj in all_meshes:
                if obj.name not in collection.objects:
                    collection.objects.link(obj)
            found.setdefault("full_body", []).extend(obj.name for obj in all_meshes)
    for structure in requested:
        count = len(found.get(structure, []))
        print(f"{structure}: {'FOUND ' + str(count) if count else 'MISSING'}")
    missing = [structure for structure in requested if not found.get(structure)]
    if missing:
        raise SystemExit("Missing requested BodyParts3D structures: " + ", ".join(missing))
    bpy.ops.wm.save_as_mainfile(filepath="anatomy_library.blend")
    print("Saved anatomy_library.blend")
    print("Source: " + README)
    print("License: " + LICENSE)
    print("Required credit: BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International")

if __name__ == "__main__":
    main()
