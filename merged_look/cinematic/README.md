# Cinematic look - sample generator (not wired into the pipeline)

Draft of the cinematic treatment the owner approved from THE SEED sample: the daily
Short's page is lit like a filmed object in a dark room instead of a flat white slide.

What is here:
- `gen_scenes.py` renders one still per scene plus caption strips with headless Chrome,
  and `assemble.py` cuts them into a video with a slow push-in per scene, the caption
  strips timed per beat, and a film grade (teal shadows, amber highlights, vignette,
  grain) plus the counter.

How it was sampled: the 5-line script and the narration were taken from the current
pipeline output (run 47713283793, Natural vs Enhanced | Episode 18) so the only
difference from the published Short is the look.

Not done yet, and needed before this can ship:
- word-level caption timing (the sample shows caption blocks per beat, not the
  pipeline's word-by-word highlight)
- the character asset still carries studio-white shadow and grime on the shirt
- the figures are hand-drawn SVGs here; the pipeline's own figures need the same grade
- nothing is wired into daily.yml, and nothing in this folder runs in Actions
