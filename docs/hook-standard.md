# Hook standard

Approved 2026-12-07 after the owner watched three hook samples back to back and
picked the parked-engine opening.

## Why it exists

62% of viewers swipe away in the first second. The opening is not an
introduction to the topic, it is the whole reason to stay. The owner's own
pattern, from a reel he sent: open on an everyday fact that has nothing to do
with exercise or food, then pivot suddenly into the fitness point. He rejects
openings that are merely topic-adjacent.

## The rule

1. **The opening line is a plain fact about ordinary life.** No gym, no food, no
   training, no anatomy. Something a viewer has seen happen in a kitchen, a car
   or a room.
2. **The contrast is visible in the drawing, not in the caption.** The frame
   must show two things side by side, one that worked and one that did not. The
   caption names what the viewer is already looking at.
3. **One line, then the pivot.** The pivot names the fitness point directly. No
   second metaphor, no explaining the analogy, no "just like".
4. **Same fitness point, different opening.** The opening fact varies per video;
   the claim it lands on is whatever the video is about.

## The test that settled it

Both samples were built the same way, same voice, same pivot line.

- **Parked car, approved.** Frame shows an engine cooling with heat marks while
  another car sits idle. The viewer sees the comparison before reading a word.
- **Still pond, rejected.** Frame shows one basin of water. Nothing is compared,
  so the caption had to carry the whole contrast, and the hook stopped working.

The drawing brief must name the two things that appear side by side. If it
cannot, the hook is not ready.

## How it is enforced

`hook_standard.py` holds the prompt block the generator receives and a
structural check. The check can verify shape: one line, length, a contrast pair
with exactly two named subjects, and no second-metaphor words. It cannot judge
whether the drawing actually reads, so a human still looks at the frame.
