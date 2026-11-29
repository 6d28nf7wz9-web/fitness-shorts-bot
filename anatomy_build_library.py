"""Build a deterministic BodyParts3D 4.0 anatomy library with Blender 4.2."""
import argparse
import csv
import json
import re
import sys
from pathlib import Path

def parse_mapping(path):
    groups = {}
    with Path(path).open(encoding="utf-8", errors="replace") as handle:
        for row in csv.reader(handle, delimiter="\t"):
            if len(row) < 3:
                continue
            concept, name, element_id = (part.strip() for part in row[:3])
            if element_id and name:
                groups.setdefault(name.casefold(), set()).add(element_id)
    return groups

def resolve(mapping, requested):
    aliases = {
        "heart": ("heart",), "right lung": ("right lung",), "left lung": ("left lung",),
        "trachea": ("trachea",), "diaphragm": ("diaphragm",), "sternum": ("sternum",),
        "right humerus": ("right humerus",), "left humerus": ("left humerus",),
    }
    terms = aliases.get(requested.casefold(), (requested.casefold(),))
    ids = set()
    for name, values in mapping.items():
        if any(term == name for term in terms):
            ids.update(values)
    return sorted(ids)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--structures", default="heart,right lung,left lung,trachea,diaphragm")
    parser.add_argument("--mesh-dir", default="bp3d/obj")
    parser.add_argument("--mapping", default="bp3d/partof_element_parts.txt")
    parser.add_argument("--output", default="anatomy_library.blend")
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    import bpy
    from mathutils import Vector
    structures = [item.strip() for item in args.structures.split(",") if item.strip()]
    mapping = parse_mapping(args.mapping)
    obj_files = {p.stem.casefold(): p for p in Path(args.mesh_dir).rglob("*.obj")}
    missing, rows = [], []
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    colors = {
        "heart": (0.34, 0.025, 0.045, 1), "right lung": (0.82, 0.28, 0.42, 1),
        "left lung": (0.82, 0.28, 0.42, 1), "trachea": (0.88, 0.82, 0.67, 1),
        "diaphragm": (0.55, 0.16, 0.20, 1), "sternum": (0.88, 0.82, 0.67, 1),
        "right humerus": (0.88, 0.82, 0.67, 1), "left humerus": (0.88, 0.82, 0.67, 1),
    }
    for structure in structures:
        element_ids = resolve(mapping, structure)
        paths = [obj_files[x.casefold()] for x in element_ids if x.casefold() in obj_files]
        if not paths:
            missing.append(structure)
            print(f"ERROR: {structure}: 0 meshes (mapping ids={len(element_ids)})")
            continue
        imported = []
        for path in paths:
            before = set(bpy.data.objects)
            bpy.ops.wm.obj_import(filepath=str(path))
            imported.extend(o for o in bpy.data.objects if o not in before and o.type == "MESH")
        if not imported:
            missing.append(structure)
            continue
        bpy.ops.object.select_all(action="DESELECT")
        for obj in imported:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = imported[0]
        if len(imported) > 1:
            bpy.ops.object.join()
        obj = bpy.context.view_layer.objects.active
        obj.name = structure
        obj.rotation_euler.x = 1.5707963267948966
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        material = bpy.data.materials.new("BodyParts3D_" + re.sub(r"[^A-Za-z0-9]+", "_", structure))
        material.diffuse_color = colors.get(structure.casefold(), (0.8, 0.65, 0.55, 1))
        material.use_nodes = True
        material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = material.diffuse_color
        material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.48
        obj.data.materials.clear()
        obj.data.materials.append(material)
        for face in obj.data.polygons:
            face.use_smooth = True
        collection = bpy.data.collections.new(structure)
        bpy.context.scene.collection.children.link(collection)
        for old in list(obj.users_collection):
            old.objects.unlink(obj)
        collection.objects.link(obj)
        coords = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
        mins = [min(v[i] for v in coords) for i in range(3)]
        maxs = [max(v[i] for v in coords) for i in range(3)]
        rows.append({"structure": structure, "elements": len(paths), "verts": len(obj.data.vertices),
                     "bbox_mm": [round(maxs[i]-mins[i], 1) for i in range(3)]})
    print("\nSTRUCTURE | ELEMENTS | VERTS | BBOX (X,Y,Z) mm")
    for row in rows:
        print(f"{row['structure']} | {row['elements']} | {row['verts']} | {row['bbox_mm']}")
    Path("bp3d/build_report.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    if missing:
        raise SystemExit("Refusing to save incomplete anatomy library; missing: " + ", ".join(missing))
    bpy.ops.wm.save_as_mainfile(filepath=args.output)
    print(f"Saved {args.output}")

if __name__ == "__main__":
    main()
