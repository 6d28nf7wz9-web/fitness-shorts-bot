"""Render a CC0 Mesh2Motion push-up animation with Blender in background mode.

The supplied 3d-visuals reference pipeline builds a muscular MakeHuman body
(CC0) and retargets the Mesh2Motion Pushup clip (CC0) onto it. The resulting
GLB is rendered here with EEVEE; the upstream source is checked out separately
by the manual-only GitHub Actions workflow.

Usage:
  blender -b -noaudio --python-exit-code 1 -P render.py -- --input output/pushup_asset/push_up.glb --output output/pushup.mp4 --duration 21.6
"""
import argparse
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

WIDTH, HEIGHT, FPS = 1080, 1920, 30


def clear_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)


def import_animated_character(glb: Path):
    if not glb.is_file():
        raise FileNotFoundError(f"CC0 push-up GLB not found: {glb}")
    bpy.ops.import_scene.gltf(filepath=str(glb))
    # The source export can include its preview camera; this renderer owns the
    # final studio camera and lighting.
    for obj in list(bpy.context.scene.objects):
        if obj.type in {"CAMERA", "LIGHT"}:
            bpy.data.objects.remove(obj, do_unlink=True)
    armatures = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    if not armatures:
        raise RuntimeError("Imported push-up GLB has no armature.")
    actions = list(bpy.data.actions)
    candidates = [a for a in actions if "pushup" in a.name.lower()
                  or "push_up" in a.name.lower()]
    action = candidates[0] if candidates else (actions[0] if actions else None)
    if action is None:
        raise RuntimeError("Imported push-up GLB has no animation action.")
    armature = next(
        (o for o in armatures
         if o.animation_data and o.animation_data.action),
        armatures[0],
    )
    if armature.animation_data is None:
        armature.animation_data_create()
    armature.animation_data.action = action
    for track in getattr(armature.animation_data, "nla_tracks", []):
        track.mute = True
    action.use_fake_user = True
    print(f"Playing action: {action.name}, frames={tuple(action.frame_range)}")
    return armature, action


def world_bounds(objects):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    points = []
    for obj in objects:
        if obj.type != "MESH":
            continue
        evaluated = obj.evaluated_get(depsgraph)
        points.extend(evaluated.matrix_world @ Vector(corner)
                      for corner in evaluated.bound_box)
    if not points:
        raise RuntimeError("Imported character has no renderable mesh.")
    mins = Vector((min(p[i] for p in points) for i in range(3)))
    maxs = Vector((max(p[i] for p in points) for i in range(3)))
    return mins, maxs


def material(name, color, roughness=0.8, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


def add_box(name, location, scale, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    return obj


def area_light(name, location, target, energy, size, color):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "DISK"
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj


def setup_studio(mins, maxs):
    scene = bpy.context.scene
    center = (mins + maxs) * 0.5
    dims = maxs - mins

    floor_mat = material("Gym | charcoal rubber", (0.018, 0.022, 0.029), 0.92)
    wall_mat = material("Gym | graphite wall", (0.028, 0.035, 0.046), 0.88)
    accent_mat = material("Gym | muted steel", (0.10, 0.13, 0.17), 0.48, 0.55)

    add_box("Gym floor", (center.x, center.y, mins.z - 0.10),
            (max(8.0, dims.x + 5), max(8.0, dims.y + 5), 0.18), floor_mat)
    add_box("Dark gym backdrop", (mins.x - 1.6, center.y, center.z),
            (0.18, max(8.0, dims.y + 5), max(5.0, dims.z + 4)), wall_mat)
    # Restrained wall ribs create depth without competing with the athlete.
    for offset in (-2.0, 0.0, 2.0):
        add_box("Backdrop rib", (mins.x - 1.48, center.y + offset, center.z),
                (0.05, 0.035, max(3.0, dims.z + 2)), accent_mat)

    scene.world.color = (0.012, 0.015, 0.022)
    scene.render.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version >= (4, 2, 0) else "BLENDER_EEVEE"
    if hasattr(scene, "eevee"):
        scene.eevee.taa_render_samples = 32

    target = (center.x, center.y, center.z)
    area_light("Key softbox", (center.x + 3.5, center.y - 2.0, center.z + 3.0),
               target, 1500, 4.0, (0.82, 0.90, 1.0))
    area_light("Cool fill", (center.x + 2.0, center.y + 3.0, center.z + 1.5),
               target, 850, 3.5, (0.48, 0.64, 1.0))
    area_light("Warm rim", (mins.x - 2.0, center.y + 1.0, center.z + 2.6),
               target, 1800, 3.0, (1.0, 0.58, 0.34))

    cam_data = bpy.data.cameras.new("Portrait workout camera")
    cam = bpy.data.objects.new("Portrait workout camera", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (center.x + max(5.0, dims.length * 2.5), center.y, center.z + 0.15)
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    # Roll the side view so the athlete's head-to-heel axis reads vertically.
    cam.rotation_euler.rotate_axis("Z", math.radians(90))
    cam_data.type = "ORTHO"
    # In portrait, the horizontal ortho span is narrower than the vertical span.
    thickness = max(dims.x, dims.z, 0.8)
    body_length = max(dims.y, 1.2)
    cam_data.ortho_scale = max(thickness * 1.35, body_length * WIDTH / HEIGHT * 1.18)
    scene.camera = cam

    scene.render.resolution_x = WIDTH
    scene.render.resolution_y = HEIGHT
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1


def render_loop(glb: Path, output: Path, duration: float):
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fitfuel-pushup-") as temp:
        workdir = Path(temp)
        clear_scene()
        _, action = import_animated_character(glb)
        scene = bpy.context.scene
        first = max(0, int(math.floor(action.frame_range[0])))
        last = max(first + 1, int(math.ceil(action.frame_range[1])))
        cycle_frames = last - first + 1
        scene.frame_start = first
        scene.frame_end = last
        scene.frame_set(first)
        mins, maxs = world_bounds(list(scene.objects))
        setup_studio(mins, maxs)
        frames_dir = workdir / "frames"
        frames_dir.mkdir()
        scene.render.filepath = str(frames_dir / "frame_")
        for index in range(cycle_frames):
            scene.frame_set(first + index)
            scene.render.filepath = str(frames_dir / f"frame_{index:05d}.png")
            bpy.ops.render.render(write_still=True)

        base = workdir / "cycle.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
            "-i", str(frames_dir / "frame_%05d.png"), "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-an", str(base),
        ], check=True)
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1",
            "-i", str(base), "-t", f"{duration:.3f}", "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output),
        ], check=True)

    if not output.exists() or output.stat().st_size < 100_000:
        raise RuntimeError(f"Blender produced an invalid preview: {output}")
    print(f"3D push-up preview ready: {output} ({output.stat().st_size} bytes)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="CC0 animated push_up.glb built from Mesh2Motion sources")
    parser.add_argument("--output", default="output/pushup_3d.mp4")
    parser.add_argument("--duration", type=float, default=21.6)
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    if args.duration <= 0 or args.duration > 180:
        raise ValueError("--duration must be between 0 and 180 seconds")
    render_loop(Path(args.input).resolve(), Path(args.output).resolve(), args.duration)


if __name__ == "__main__":
    main()
