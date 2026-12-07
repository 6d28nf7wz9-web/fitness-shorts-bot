import subprocess, pathlib, json, os

OUT = pathlib.Path("/tmp/cine/out")
CH = ["ffmpeg", "-y", "-v", "error"]
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# durations proportional to spoken words, total 23.2s
words = [10, 12, 10, 12, 14]
total = 23.2
durs = [round(total * w / sum(words), 2) for w in words]
durs[-1] = round(total - sum(durs[:-1]), 2)
print("durations", durs, sum(durs))

segs = []
for i, D in enumerate(durs):
    chunk = D / 3.0
    cmd = CH + ["-loop", "1", "-framerate", "30", "-i", str(OUT / f"scene{i}.png")]
    for j in range(3):
        cmd += ["-i", str(OUT / f"cap{i}_{j}.png")]
    fc = ("[0:v]scale=1296:2304,"
          f"zoompan=z='1+0.09*on/{int(30*D)}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d=1:s=1080x1920:fps=30[base];")
    prev = "base"
    for j in range(3):
        a, b = round(j * chunk, 3), round((j + 1) * chunk, 3)
        outl = f"o{j}"
        fc += (f"[{prev}][{j+1}:v]overlay=x=0:y=1410:enable='between(t,{a},{b})'[{outl}];")
        prev = outl
    fc = fc.rstrip(";")
    seg = OUT / f"seg{i}.mp4"
    cmd += ["-t", str(D), "-filter_complex", fc, "-map", f"[{prev}]",
            "-c:v", "libx264", "-crf", "20", "-preset", "ultrafast",
            "-pix_fmt", "yuv420p", "-r", "30", str(seg)]
    subprocess.run(cmd, check=True, capture_output=True)
    segs.append(seg)
    print("seg", i, D)

lst = OUT / "list.txt"
import sys
if "--segments" in sys.argv:
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    raise SystemExit(0)
lst.write_text("".join(f"file '{s}'\n" for s in segs))

grade = ("eq=contrast=1.10:brightness=-0.015:saturation=0.92,"
         "colorbalance=rs=-0.05:gs=-0.01:bs=0.07:rm=0.02:bm=-0.02:rh=0.06:bh=-0.05,"
         "vignette=angle=PI/4.6,"
         "noise=alls=6:allf=t+u,"
         "drawtext=fontfile=" + FONT +
         ":text='%{eif\\:min(30\\,floor(t*1.35))\\:d\\:2}':x=70:y=1738:fontsize=60:fontcolor=0xff5a52")

final = OUT / "cinematic-sample.mp4"
cmd = CH + ["-f", "concat", "-safe", "0", "-i", str(lst), "-i", "/tmp/cine/vo.wav",
            "-filter_complex", f"[0:v]{grade}[v]", "-map", "[v]", "-map", "1:a",
            "-t", "23.2", "-c:v", "libx264", "-crf", "20", "-preset", "medium",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", str(final)]
r = subprocess.run(cmd, capture_output=True, text=True)
print("final rc", r.returncode, r.stderr[-800:] if r.returncode else "")
print("out", final, final.stat().st_size if final.exists() else "missing")
