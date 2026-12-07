import subprocess, pathlib, html

OUT = pathlib.Path("/tmp/cine/out")
OUT.mkdir(parents=True, exist_ok=True)
CHROME = ["google-chrome", "--headless=new", "--disable-gpu", "--hide-scrollbars",
          "--force-device-scale-factor=1", "--window-size=1080,1920",
          "--virtual-time-budget=2500", "--default-background-color=00000000"]

SCENES = [
    dict(head="Parked Engine", sub="COOLING MYTH", fig="curves", pose="present",
         cap="A parked car engine cools faster than one idling gently."),
    dict(head="Waste Clearance", sub="MOVEMENT VS STILLNESS", fig="bars", pose="stand",
         cap="Your muscles clear metabolic waste faster with gentle movement"),
    dict(head="Active Recovery", sub="BEATS COUCH TIME", fig="loop", pose="point",
         cap="Learn why active recovery beats couch time"),
    dict(head="Between Sessions", sub="KEEP BLOOD FLOWING", fig="curves", pose="present",
         cap="Light cycling or walking between sessions"),
    dict(head="10-Minute Walk", sub="AFTER LEGS DAY?", fig="bars", pose="stand",
         cap="Will a 10-minute walk after legs day boost recovery?"),
]


def figure(kind):
    if kind == "curves":
        return """<svg viewBox="0 0 520 250" width="760" height="366">
          <line x1="0" y1="230" x2="520" y2="230" stroke="#1b1d22" stroke-width="3"/>
          <line x1="0" y1="230" x2="0" y2="0" stroke="#1b1d22" stroke-width="3"/>
          <path d="M6 24 C 90 40, 150 96, 210 140 C 280 190, 360 214, 508 222" fill="none"
                stroke="#2b2f36" stroke-width="9" stroke-linecap="round"/>
          <path d="M6 24 C 120 60, 220 150, 300 196 C 380 226, 440 228, 508 229" fill="none"
                stroke="#c8202a" stroke-width="9" stroke-linecap="round"/>
          <circle cx="210" cy="140" r="9" fill="#2b2f36"/>
          <circle cx="300" cy="196" r="9" fill="#c8202a"/>
        </svg>"""
    if kind == "bars":
        return """<svg viewBox="0 0 520 250" width="760" height="366">
          <line x1="0" y1="230" x2="520" y2="230" stroke="#1b1d22" stroke-width="3"/>
          <rect x="60" y="96" width="120" height="134" fill="#2b2f36" rx="4"/>
          <rect x="300" y="26" width="120" height="204" fill="#c8202a" rx="4"/>
          <text x="120" y="80" text-anchor="middle" font-size="24" font-weight="700" fill="#1b1d22" font-family="DejaVu Sans">STILL</text>
          <text x="360" y="12" text-anchor="middle" font-size="24" font-weight="700" fill="#1b1d22" font-family="DejaVu Sans">MOVING</text>
        </svg>"""
    return """<svg viewBox="0 0 520 250" width="760" height="366">
      <circle cx="150" cy="125" r="86" fill="none" stroke="#2b2f36" stroke-width="9"/>
      <path d="M150 39 A 86 86 0 0 1 236 125" fill="none" stroke="#c8202a" stroke-width="9"/>
      <path d="M236 125 l -18 -11 l 4 23 z" fill="#c8202a"/>
      <line x1="300" y1="125" x2="430" y2="125" stroke="#1b1d22" stroke-width="6"/>
      <path d="M430 125 l -18 -12 l 0 24 z" fill="#1b1d22"/>
      <text x="150" y="134" text-anchor="middle" font-size="28" font-weight="700" fill="#1b1d22" font-family="DejaVu Sans">FLOW</text>
    </svg>"""


TPL = """<!doctype html><html><head><meta charset="utf-8"><style>
:root{{--paper:#ded1ba;--ink:#14161a;--red:#c8202a;--muted:#6a655d;--font:"DejaVu Sans",Arial,sans-serif}}
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{width:1080px;height:1920px;overflow:hidden;background:transparent}}
#root{{position:relative;width:1080px;height:1920px;background:#06070a;font-family:var(--font);overflow:hidden}}
.set{{position:absolute;inset:0;background:
  radial-gradient(760px 620px at 16% 10%, rgba(255,186,104,.34), rgba(255,186,104,0) 60%),
  radial-gradient(900px 700px at 92% 84%, rgba(28,120,140,.20), rgba(28,120,140,0) 62%),
  radial-gradient(1500px 1300px at 50% 42%, #171a1f 0%, #0d0f13 52%, #050609 100%)}}
.bokeh{{position:absolute;inset:0;opacity:.55;filter:blur(26px)}}
.b{{position:absolute;border-radius:50%}}
.floor{{position:absolute;left:0;right:0;top:1180px;height:740px;
  background:linear-gradient(180deg, rgba(255,180,110,.06), rgba(0,0,0,0) 60%)}}
.sheet-wrap{{position:absolute;left:-30px;top:110px;width:1010px;height:1500px;transform:rotate(-1.5deg)}}
.sheet{{position:relative;width:100%;height:100%;padding:96px 84px 60px;border-radius:4px;overflow:hidden;
  background:radial-gradient(120% 90% at 6% 0%, #fdf6e8 0%, var(--paper) 40%, #cfc2ac 100%);
  box-shadow:0 1px 0 rgba(255,255,255,.5) inset, 0 24px 40px rgba(0,0,0,.75), 0 70px 130px rgba(0,0,0,.65),
             0 0 120px rgba(255,168,96,.13)}}
.sheet:before{{content:"";position:absolute;inset:0;background:
  linear-gradient(126deg, rgba(255,255,255,.45) 0%, rgba(255,255,255,0) 32%, rgba(90,70,50,.12) 100%)}}
.sheet:after{{content:"";position:absolute;inset:0;opacity:.26;mix-blend-mode:multiply;
  background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='220' height='220'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='3'/><feColorMatrix type='saturate' values='0'/></filter><rect width='220' height='220' filter='url(%23n)' opacity='0.4'/></svg>")}}
.sheetlight{{position:absolute;inset:0;pointer-events:none;mix-blend-mode:multiply;background:radial-gradient(115% 95% at 6% -2%, rgba(255,255,255,0) 0%, rgba(46,32,18,.34) 52%, rgba(8,6,4,.78) 100%)}}
.kicker{{position:relative;font-size:30px;letter-spacing:.26em;font-weight:700;color:var(--red)}}
.series{{margin-top:10px;font-size:24px;letter-spacing:.17em;color:var(--muted)}}
.head{{margin-top:52px;font-size:96px;line-height:1.07;font-weight:700;letter-spacing:-.02em;color:var(--ink)}}
.sub{{margin-top:24px;font-size:38px;font-weight:700;letter-spacing:.05em;color:var(--red)}}
.fig{{position:relative;margin-top:66px;width:760px}}
.char{{position:absolute;right:{char_right}px;top:{char_top}px;height:{char_h}px;z-index:3;
  filter:drop-shadow(-26px 20px 24px rgba(0,0,0,.85))}}
.char img{{height:100%;display:block;
  filter:brightness(.88) contrast(1.04) saturate(.96)}}
.char:after{{display:none;content:"";position:absolute;inset:0;pointer-events:none;
  background:linear-gradient(102deg, rgba(255,186,120,.55) 0%, rgba(255,186,120,.14) 28%,
             rgba(16,14,20,.35) 60%, rgba(4,6,10,.80) 100%);
  mix-blend-mode:multiply;
  -webkit-mask-image:url("{pose}.png");mask-image:url("{pose}.png");
  -webkit-mask-size:100% 100%;mask-size:100% 100%}}
.char:before{{display:none;content:"";position:absolute;inset:0;z-index:2;pointer-events:none;
  background:linear-gradient(94deg, rgba(255,204,150,.35) 0%, rgba(255,204,150,0) 30%);
  mix-blend-mode:screen;
  -webkit-mask-image:url("{pose}.png");mask-image:url("{pose}.png");
  -webkit-mask-size:100% 100%;mask-size:100% 100%}}
.charshadow{{position:absolute;z-index:1;right:0px;top:{shadow_top}px;width:520px;height:120px;border-radius:50%;
  background:radial-gradient(closest-side, rgba(0,0,0,.8), rgba(0,0,0,0) 72%);filter:blur(12px)}}
.rail{{position:absolute;z-index:1;top:330px;right:26px;width:6px;height:1080px;background:rgba(255,255,255,.10)}}
.rail-fill{{width:6px;height:{rail}px;background:#e8dfd0}}
.rail-cap{{position:absolute;top:-34px;right:-16px;font-size:19px;font-weight:700;letter-spacing:.12em;color:#b9b2a6}}
.reps{{position:absolute;left:70px;bottom:96px}}
.reps-num{{display:block;font-size:60px;line-height:1;font-weight:700;color:#ff5a52;letter-spacing:-.03em}}
.reps-label{{display:block;font-size:19px;letter-spacing:.20em;color:#a9a29a;font-weight:700;margin-top:7px}}
.cap{{position:absolute;left:60px;right:60px;bottom:230px;font-size:60px;line-height:1.16;font-weight:700;
  color:#fdfaf4;text-shadow:0 3px 16px rgba(0,0,0,.9),0 0 40px rgba(0,0,0,.7)}}
.vig{{position:absolute;inset:0;background:radial-gradient(118% 88% at 46% 42%, rgba(0,0,0,0) 38%, rgba(0,0,0,.62) 76%, rgba(0,0,0,.9) 100%)}}
.grain{{display:none;position:absolute;inset:-30px;opacity:.20;mix-blend-mode:overlay;
  background-image:url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='300' height='300'><filter id='g'><feTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2'/><feColorMatrix type='saturate' values='0'/></filter><rect width='300' height='300' filter='url(%23g)' opacity='0.55'/></svg>")}}
</style></head><body><div id="root">
<div class="set"></div>
<div class="bokeh">
  <div class="b" style="left:120px;top:120px;width:120px;height:120px;background:rgba(255,180,100,.55)"></div>
  <div class="b" style="left:860px;top:220px;width:90px;height:90px;background:rgba(255,150,90,.35)"></div>
  <div class="b" style="left:760px;top:1180px;width:150px;height:150px;background:rgba(60,160,180,.30)"></div>
  <div class="b" style="left:40px;top:1500px;width:110px;height:110px;background:rgba(255,170,90,.22)"></div>
</div>
<div class="floor"></div>
<div class="sheet-wrap"><div class="sheet"><div class="sheetlight"></div>
  <div class="kicker">FITFUEL</div>
  <div class="series">30-DAY BODY</div>
  <div class="head">{head}</div>
  <div class="sub">{sub}</div>
  <div class="fig">{fig}</div>
</div></div>
<div class="charshadow"></div>
<div class="char"><img src="{pose}.png" alt=""></div>
<div class="rail"><div class="rail-fill"></div><div class="rail-cap">D30</div></div>
<div class="reps"><span class="reps-num"></span><span class="reps-label">DAYS</span></div>
<div class="cap">{caption}</div>
<div class="vig"></div><div class="grain"></div>
</div></body></html>"""

CAPTPL = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{width:1080px;height:300px;overflow:hidden;background:transparent;margin:0}}
.cap{{position:absolute;left:60px;right:60px;bottom:20px;font-size:56px;line-height:1.16;font-weight:700;
  font-family:"DejaVu Sans",Arial,sans-serif;color:#fdfaf4;
  text-shadow:0 3px 16px rgba(0,0,0,.95),0 0 40px rgba(0,0,0,.8)}}
.hot{{color:#ff5a52}}
</style></head><body><div class="cap">{body}</div></body></html>"""


def render(html_path, png_path, size=None):
    args = list(CHROME)
    if size:
        args[args.index("--window-size=1080,1920")] = f"--window-size={size}"
    subprocess.run(args + [f"--screenshot={png_path}", f"file://{html_path}"],
                   check=True, capture_output=True)


def chunks(text, n=3):
    w = text.split()
    per = max(1, (len(w) + n - 1) // n)
    return [" ".join(w[i:i + per]) for i in range(0, len(w), per)]


if __name__ == "__main__":
    for i, s in enumerate(SCENES):
        tpl = TPL.format(head=html.escape(s["head"]), sub=html.escape(s["sub"]),
                         fig=figure(s["fig"]), pose=s["pose"],
                         caption="",
                         char_top=760, char_h=960, shadow_top=1660, rail=1500, char_right=18)
        p = OUT / f"scene{i}.html"
        p.write_text(tpl)
        render(p, OUT / f"scene{i}.png")
        # caption chunks for this line
        for j, c in enumerate(chunks(s["cap"])):
            words = c.split()
            body = " ".join(f'<span>{html.escape(w)}</span>' for w in words)
            cp = OUT / f"cap{i}_{j}.html"
            cp.write_text(CAPTPL.format(body=body))
            render(cp, OUT / f"cap{i}_{j}.png", size="1080,300")
        print("scene", i, "chunks", len(chunks(s["cap"])))
