"""Parametric stickman library.

Every drawing is a short keyframe path through one State, solved by the same rig
as the pilots. A base movement is authored once; variants (mirror, tempo, prop)
expand it into separate named entries so a script can pick a different drawing
for every line instead of looping one figure.

    python stickman_library.py --sheet out.png --cols 8 --limit 0
"""
from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, replace
from typing import Iterable

import stickman_rig as rig

FLOOR = 1460.0
ARM = 260.0
LEG = 340.0
TORSO = 280.0

UP = -90.0          # screen angle of a straight-up torso
DOWN = 90.0         # screen angle pointing at the floor


@dataclass(frozen=True)
class State:
    height: float = LEG          # hip height above the floor
    hip_x: float = 540.0
    torso: float = UP            # screen angle of the torso axis, toward the head
    hand_l: tuple = (58.0, 0.86)  # (screen angle, reach as a fraction of ARM)
    hand_r: tuple = (122.0, 0.86)
    foot_l: tuple = (DOWN, 1.0)   # (screen angle, reach as a fraction of LEG) from the hip
    foot_r: tuple = (DOWN, 1.0)
    head: float = 0.0             # extra head tilt, degrees
    arm_bend: float = 1.0
    leg_bend: float = -1.0
    # planting: a planted limb is measured from a fixed anchor instead of the
    # moving hip, so it stays put while the body travels over it. -1 = follow.
    feet_ref: float = -1.0        # hip height the feet are anchored at
    hands_ref: float = -1.0       # hip height the hands are anchored at
    ref_x: float = -1.0           # hip x the anchors use


def to_targets(s: State) -> rig.Targets:
    hip = (s.hip_x, FLOOR - s.height)
    t = math.radians(s.torso)
    shoulder = (hip[0] + TORSO * math.cos(t), hip[1] + TORSO * math.sin(t))

    ax = s.hip_x if s.ref_x < 0 else s.ref_x
    feet_anchor = (ax, FLOOR - (s.height if s.feet_ref < 0 else s.feet_ref))
    hand_anchor = (ax, FLOOR - (s.height if s.hands_ref < 0 else s.hands_ref))
    hand_shoulder = (hand_anchor[0] + TORSO * math.cos(t), hand_anchor[1] + TORSO * math.sin(t))

    def hand(spec):
        a, r = spec
        base = hand_shoulder if s.hands_ref >= 0 else shoulder
        return (base[0] + ARM * r * math.cos(math.radians(a)),
                base[1] + ARM * r * math.sin(math.radians(a)))

    def foot(spec):
        a, r = spec
        base = feet_anchor if s.feet_ref >= 0 else hip
        x = base[0] + LEG * r * math.cos(math.radians(a))
        y = base[1] + LEG * r * math.sin(math.radians(a))
        return (x, min(y, FLOOR) if s.feet_ref >= 0 else y)   # planted feet never sink

    return rig.Targets(
        hip=hip,
        shoulder=shoulder,
        head_dir=math.radians(s.torso + s.head),
        hand_l=hand(s.hand_l),
        hand_r=hand(s.hand_r),
        foot_l=foot(s.foot_l),
        foot_r=foot(s.foot_r),
        arm_bend=s.arm_bend,
        leg_bend=s.leg_bend,
    )


def _mix(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


def lerp_state(a: State, b: State, u: float) -> State:
    def pair(x, y):
        return (_mix(x[0], y[0], u), _mix(x[1], y[1], u))

    return State(
        height=_mix(a.height, b.height, u),
        hip_x=_mix(a.hip_x, b.hip_x, u),
        torso=_mix(a.torso, b.torso, u),
        hand_l=pair(a.hand_l, b.hand_l),
        hand_r=pair(a.hand_r, b.hand_r),
        foot_l=pair(a.foot_l, b.foot_l),
        foot_r=pair(a.foot_r, b.foot_r),
        head=_mix(a.head, b.head, u),
        arm_bend=_mix(a.arm_bend, b.arm_bend, u),
        leg_bend=_mix(a.leg_bend, b.leg_bend, u),
        feet_ref=a.feet_ref if a.feet_ref >= 0 else b.feet_ref,
        hands_ref=a.hands_ref if a.hands_ref >= 0 else b.hands_ref,
        ref_x=a.ref_x if a.ref_x >= 0 else b.ref_x,
    )


def mirror(s: State) -> State:
    """Same drawing facing the other way."""
    def flip(spec):
        return (180.0 - spec[0], spec[1])

    return replace(
        s,
        hip_x=1080.0 - s.hip_x,
        torso=180.0 - s.torso,
        hand_l=flip(s.hand_r),
        hand_r=flip(s.hand_l),
        foot_l=flip(s.foot_r),
        foot_r=flip(s.foot_l),
        head=-s.head,
        arm_bend=s.arm_bend,
        leg_bend=-s.leg_bend,
    )


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    group: str
    angle: str
    tempo: float
    props: tuple
    keys: tuple
    keywords: tuple

    def targets(self, t: float) -> rig.Targets:
        cycle = self.tempo
        phase = (t % cycle) / cycle if cycle else 0.0
        keys = self.keys
        for (t0, s0), (t1, s1) in zip(keys, keys[1:]):
            if t0 <= phase <= t1:
                u = 0.0 if t1 <= t0 else (phase - t0) / (t1 - t0)
                return to_targets(lerp_state(s0, s1, rig.ease_in_out(u)))
        return to_targets(keys[-1][1])


# --- authoring shorthands ---------------------------------------------------

def S(height=LEG, hip_x=540.0, torso=UP, hand_l=(58.0, 0.86), hand_r=(122.0, 0.86),
      foot_l=(DOWN, 1.0), foot_r=(DOWN, 1.0), head=0.0, arm_bend=1.0, leg_bend=-1.0) -> State:
    return State(height, hip_x, torso, hand_l, hand_r, foot_l, foot_r, head, arm_bend, leg_bend)


STAND = S()
STAND_OPEN = S(hand_l=(70.0, 0.95), hand_r=(110.0, 0.95))


def keys(*frames) -> tuple:
    """(phase, State) pairs; the last phase is the loop point."""
    return tuple(frames)


# --- the base movements -----------------------------------------------------
# name -> (group, props, keywords, keyframes)

BASE = {}


def base(name, group, props=(), keywords=(), tempo=2.4):
    def wrap(fn):
        BASE[name] = (group, tuple(props), tuple(keywords), fn(), tempo)
        return fn

    return wrap


@base("pushup", "press", keywords=("pushup", "push-up", "push ups", "push", "press", "chest", "floor"))
def _pushup():
    top = S(height=170.0, hip_x=470.0, torso=-24.0, hand_l=(88.0, 1.0), hand_r=(88.0, 1.0),
            foot_l=(156.0, 0.99), foot_r=(156.0, 0.99), head=-6.0)
    bottom = S(height=95.0, hip_x=470.0, torso=-18.0, hand_l=(88.0, 1.0), hand_r=(88.0, 1.0),
               foot_l=(162.0, 0.99), foot_r=(162.0, 0.99), head=-8.0)
    return keys((0.0, top), (0.5, bottom), (1.0, top))


@base("incline_pushup", "press", props=("bench",), keywords=("incline", "bench", "pushup"))
def _incline():
    top = S(height=250.0, hip_x=470.0, torso=-32.0, hand_l=(88.0, 1.0), hand_r=(88.0, 1.0),
            foot_l=(148.0, 0.99), foot_r=(148.0, 0.99), head=-6.0)
    low = S(height=205.0, hip_x=470.0, torso=-26.0, hand_l=(88.0, 1.0), hand_r=(88.0, 1.0),
            foot_l=(154.0, 0.99), foot_r=(154.0, 0.99), head=-8.0)
    return keys((0.0, top), (0.5, low), (1.0, top))


@base("pike_pushup", "press", keywords=("pike", "shoulder", "pushup", "overhead"))
def _pike():
    top = S(height=330.0, hip_x=560.0, torso=-52.0, hand_l=(96.0, 0.95), hand_r=(96.0, 0.95),
            foot_l=(128.0, 0.99), foot_r=(128.0, 0.99), head=6.0)
    low = S(height=300.0, hip_x=560.0, torso=-40.0, hand_l=(96.0, 0.95), hand_r=(96.0, 0.95),
            foot_l=(140.0, 0.99), foot_r=(140.0, 0.99), head=4.0)
    return keys((0.0, top), (0.5, low), (1.0, top))


@base("plank", "core", keywords=("plank", "core", "hold", "brace"))
def _plank():
    hold = S(height=165.0, hip_x=470.0, torso=-22.0, hand_l=(90.0, 0.95), hand_r=(90.0, 0.95),
             foot_l=(158.0, 0.99), foot_r=(158.0, 0.99), head=-4.0)
    sag = S(height=155.0, hip_x=470.0, torso=-20.0, hand_l=(90.0, 0.95), hand_r=(90.0, 0.95),
            foot_l=(160.0, 0.99), foot_r=(160.0, 0.99), head=-2.0)
    return keys((0.0, hold), (0.5, sag), (1.0, hold))


@base("mountain_climber", "core", keywords=("mountain climber", "core", "cardio"))
def _climber():
    a = S(height=175.0, hip_x=470.0, torso=-24.0, hand_l=(90.0, 0.98), hand_r=(90.0, 0.98),
          foot_l=(150.0, 0.98), foot_r=(178.0, 0.6), head=-4.0)
    b = S(height=175.0, hip_x=470.0, torso=-24.0, hand_l=(90.0, 0.98), hand_r=(90.0, 0.98),
          foot_l=(178.0, 0.6), foot_r=(150.0, 0.98), head=-4.0)
    return keys((0.0, a), (0.5, b), (1.0, a))


@base("bench_press", "press", props=("bench", "barbell"), keywords=("bench", "press", "barbell", "chest"))
def _bench():
    down = S(height=250.0, hip_x=470.0, torso=0.0, hand_l=(-20.0, 0.85), hand_r=(-20.0, 0.85),
             foot_l=(70.0, 0.95), foot_r=(70.0, 0.95), head=-8.0)
    up = S(height=250.0, hip_x=470.0, torso=0.0, hand_l=(-88.0, 0.95), hand_r=(-88.0, 0.95),
           foot_l=(70.0, 0.95), foot_r=(70.0, 0.95), head=-8.0)
    return keys((0.0, down), (0.5, up), (1.0, down))


@base("dip", "press", props=("bench",), keywords=("dip", "triceps", "bench"))
def _dip():
    up = S(height=330.0, hip_x=540.0, torso=-88.0, hand_l=(88.0, 0.95), hand_r=(88.0, 0.95),
           foot_l=(70.0, 0.8), foot_r=(70.0, 0.8), head=-4.0)
    low = S(height=270.0, hip_x=540.0, torso=-86.0, hand_l=(92.0, 0.6), hand_r=(92.0, 0.6),
            foot_l=(70.0, 0.8), foot_r=(70.0, 0.8), head=-2.0)
    return keys((0.0, up), (0.5, low), (1.0, up))


@base("squat", "legs", keywords=("squat", "legs", "quad", "glute"))
def _squat():
    tall = S(height=LEG, torso=-88.0, hand_l=(80.0, 0.95), hand_r=(100.0, 0.95))
    deep = S(height=215.0, hip_x=565.0, torso=-72.0, hand_l=(20.0, 0.95), hand_r=(20.0, 0.95),
             foot_l=(96.0, 0.62), foot_r=(84.0, 0.62), head=4.0)
    return keys((0.0, tall), (0.5, deep), (1.0, tall))


@base("goblet_squat", "legs", props=("dumbbell",), keywords=("goblet", "squat", "dumbbell"))
def _goblet():
    tall = S(height=LEG, torso=-88.0, hand_l=(20.0, 0.75), hand_r=(20.0, 0.75))
    deep = S(height=215.0, hip_x=565.0, torso=-72.0, hand_l=(0.0, 0.7), hand_r=(0.0, 0.7),
             foot_l=(96.0, 0.62), foot_r=(84.0, 0.62), head=4.0)
    return keys((0.0, tall), (0.5, deep), (1.0, tall))


@base("lunge", "legs", keywords=("lunge", "legs", "balance"))
def _lunge():
    up = S(height=LEG, torso=-88.0, hand_l=(84.0, 0.95), hand_r=(96.0, 0.95))
    low = S(height=250.0, hip_x=580.0, torso=-82.0, hand_l=(88.0, 0.9), hand_r=(92.0, 0.9),
            foot_l=(84.0, 0.95), foot_r=(46.0, 0.55), head=2.0)
    return keys((0.0, up), (0.5, low), (1.0, up))


@base("step_up", "legs", props=("box",), keywords=("step up", "box", "stair", "legs"))
def _step_up():
    low = S(height=LEG, hip_x=500.0, torso=-88.0, hand_l=(84.0, 0.95), hand_r=(96.0, 0.95),
            foot_l=(88.0, 1.0), foot_r=(92.0, 1.0))
    high = S(height=LEG + 120.0, hip_x=560.0, torso=-86.0, hand_l=(84.0, 0.9), hand_r=(96.0, 0.9),
             foot_l=(80.0, 0.5), foot_r=(92.0, 1.0), head=2.0)
    return keys((0.0, low), (0.5, high), (1.0, low))


@base("deadlift", "pull", props=("barbell",), keywords=("deadlift", "barbell", "back", "hinge"))
def _deadlift():
    down = S(height=230.0, hip_x=560.0, torso=-30.0, hand_l=(96.0, 0.98), hand_r=(96.0, 0.98),
             foot_l=(88.0, 1.0), foot_r=(92.0, 1.0), head=-4.0)
    up = S(height=LEG, torso=-88.0, hand_l=(88.0, 0.9), hand_r=(88.0, 0.9))
    return keys((0.0, down), (0.5, up), (1.0, down))


@base("romanian_deadlift", "pull", props=("barbell",), keywords=("romanian", "hinge", "hamstring", "deadlift"))
def _rdl():
    down = S(height=330.0, hip_x=590.0, torso=-14.0, hand_l=(92.0, 0.98), hand_r=(92.0, 0.98),
             foot_l=(88.0, 1.0), foot_r=(92.0, 1.0), head=2.0)
    up = S(height=LEG, torso=-88.0, hand_l=(88.0, 0.92), hand_r=(88.0, 0.92))
    return keys((0.0, down), (0.5, up), (1.0, down))


@base("bent_row", "pull", props=("dumbbell",), keywords=("row", "back", "dumbbell", "pull"))
def _row():
    hang = S(height=330.0, hip_x=590.0, torso=-16.0, hand_l=(90.0, 0.98), hand_r=(90.0, 0.98),
             foot_l=(88.0, 1.0), foot_r=(92.0, 1.0), head=2.0)
    pull = S(height=330.0, hip_x=590.0, torso=-16.0, hand_l=(70.0, 0.5), hand_r=(70.0, 0.5),
             foot_l=(88.0, 1.0), foot_r=(92.0, 1.0), head=2.0)
    return keys((0.0, hang), (0.5, pull), (1.0, hang))


@base("pullup", "pull", props=("bar",), keywords=("pullup", "pull-up", "bar", "back", "lats"))
def _pullup():
    hang = S(height=430.0, torso=-90.0, hand_l=(-88.0, 1.0), hand_r=(-88.0, 1.0),
             foot_l=(92.0, 1.0), foot_r=(88.0, 1.0), head=0.0)
    top = S(height=560.0, torso=-90.0, hand_l=(-88.0, 0.45), hand_r=(-88.0, 0.45),
            foot_l=(92.0, 0.9), foot_r=(88.0, 0.9), head=0.0)
    return keys((0.0, hang), (0.5, top), (1.0, hang))


@base("curl", "arms", props=("dumbbell",), keywords=("curl", "biceps", "dumbbell", "arms"))
def _curl():
    low = S(height=LEG, torso=-90.0, hand_l=(88.0, 0.95), hand_r=(92.0, 0.95))
    top = S(height=LEG, torso=-90.0, hand_l=(-40.0, 0.55), hand_r=(-40.0, 0.55))
    return keys((0.0, low), (0.5, top), (1.0, low))


@base("hammer_curl", "arms", props=("dumbbell",), keywords=("hammer", "curl", "arms", "biceps"))
def _hammer():
    low = S(height=LEG, torso=-90.0, hand_l=(84.0, 0.95), hand_r=(96.0, 0.95))
    top = S(height=LEG, torso=-90.0, hand_l=(-30.0, 0.5), hand_r=(-50.0, 0.5))
    return keys((0.0, low), (0.5, top), (1.0, low))


@base("overhead_press", "press", props=("dumbbell",), keywords=("overhead", "press", "shoulder", "dumbbell"))
def _ohp():
    rack = S(height=LEG, torso=-90.0, hand_l=(-10.0, 0.55), hand_r=(-10.0, 0.55))
    up = S(height=LEG, torso=-90.0, hand_l=(-88.0, 0.95), hand_r=(-88.0, 0.95))
    return keys((0.0, rack), (0.5, up), (1.0, rack))


@base("lateral_raise", "arms", props=("dumbbell",), keywords=("lateral", "raise", "shoulder", "delts"))
def _lateral():
    down = S(height=LEG, torso=-90.0, hand_l=(88.0, 0.95), hand_r=(92.0, 0.95))
    out = S(height=LEG, torso=-90.0, hand_l=(-6.0, 0.95), hand_r=(-6.0, 0.95))
    return keys((0.0, down), (0.5, out), (1.0, down))


@base("front_raise", "arms", props=("dumbbell",), keywords=("front raise", "shoulder", "dumbbell"))
def _front_raise():
    down = S(height=LEG, torso=-90.0, hand_l=(88.0, 0.95), hand_r=(92.0, 0.95))
    out = S(height=LEG, torso=-90.0, hand_l=(-2.0, 0.9), hand_r=(-2.0, 0.9))
    return keys((0.0, down), (0.5, out), (1.0, down))


@base("fly", "arms", props=("dumbbell", "bench"), keywords=("fly", "chest", "dumbbell"))
def _fly():
    open_ = S(height=250.0, hip_x=470.0, torso=0.0, hand_l=(-6.0, 0.95), hand_r=(-6.0, 0.95),
              foot_l=(70.0, 0.95), foot_r=(70.0, 0.95), head=-6.0)
    close = S(height=250.0, hip_x=470.0, torso=0.0, hand_l=(-84.0, 0.6), hand_r=(-84.0, 0.6),
              foot_l=(70.0, 0.95), foot_r=(70.0, 0.95), head=-6.0)
    return keys((0.0, open_), (0.5, close), (1.0, open_))


@base("shrug", "arms", props=("dumbbell",), keywords=("shrug", "traps", "shoulders"))
def _shrug():
    low = S(height=LEG, torso=-90.0, hand_l=(88.0, 0.9), hand_r=(92.0, 0.9))
    high = S(height=LEG + 22.0, torso=-90.0, hand_l=(88.0, 0.9), hand_r=(92.0, 0.9), head=-3.0)
    return keys((0.0, low), (0.5, high), (1.0, low))


@base("run", "cardio", keywords=("run", "running", "sprint", "cardio", "fast"))
def _run():
    a = S(height=LEG - 20.0, hip_x=540.0, torso=-84.0, hand_l=(-30.0, 0.8), hand_r=(60.0, 0.8),
          foot_l=(40.0, 0.75), foot_r=(120.0, 0.7), head=0.0)
    b = S(height=LEG - 10.0, hip_x=540.0, torso=-84.0, hand_l=(60.0, 0.8), hand_r=(-30.0, 0.8),
          foot_l=(120.0, 0.7), foot_r=(40.0, 0.75), head=0.0)
    return keys((0.0, a), (0.5, b), (1.0, a))


@base("jog", "cardio", keywords=("jog", "run", "warm up", "cardio"))
def _jog():
    a = S(height=LEG - 12.0, torso=-86.0, hand_l=(-10.0, 0.85), hand_r=(50.0, 0.85),
          foot_l=(60.0, 0.85), foot_r=(110.0, 0.75))
    b = S(height=LEG - 6.0, torso=-86.0, hand_l=(50.0, 0.85), hand_r=(-10.0, 0.85),
          foot_l=(110.0, 0.75), foot_r=(60.0, 0.85))
    return keys((0.0, a), (0.5, b), (1.0, a))


@base("walk", "cardio", keywords=("walk", "walking", "steps", "daily"))
def _walk():
    a = S(height=LEG - 6.0, torso=-88.0, hand_l=(30.0, 0.95), hand_r=(70.0, 0.95),
          foot_l=(70.0, 0.95), foot_r=(105.0, 0.85))
    b = S(height=LEG - 3.0, torso=-88.0, hand_l=(70.0, 0.95), hand_r=(30.0, 0.95),
          foot_l=(105.0, 0.85), foot_r=(70.0, 0.95))
    return keys((0.0, a), (0.5, b), (1.0, a))


@base("jump", "cardio", keywords=("jump", "hop", "explode", "power"))
def _jump():
    load = S(height=250.0, hip_x=560.0, torso=-76.0, hand_l=(30.0, 0.9), hand_r=(30.0, 0.9),
             foot_l=(96.0, 0.6), foot_r=(84.0, 0.6), head=4.0)
    air = S(height=LEG + 90.0, hip_x=560.0, torso=-92.0, hand_l=(-80.0, 0.95), hand_r=(-80.0, 0.95),
            foot_l=(100.0, 0.7), foot_r=(80.0, 0.7), head=-2.0)
    return keys((0.0, load), (0.45, air), (1.0, load))


@base("jump_squat", "legs", keywords=("jump squat", "explosive", "legs", "plyo"))
def _jump_squat():
    load = S(height=220.0, hip_x=565.0, torso=-72.0, hand_l=(20.0, 0.9), hand_r=(20.0, 0.9),
             foot_l=(96.0, 0.62), foot_r=(84.0, 0.62), head=4.0)
    air = S(height=LEG + 70.0, torso=-90.0, hand_l=(-84.0, 0.95), hand_r=(-84.0, 0.95),
            foot_l=(94.0, 0.8), foot_r=(86.0, 0.8))
    return keys((0.0, load), (0.45, air), (1.0, load))


@base("toe_touch", "stretch", keywords=("stretch", "hamstring", "toe touch", "flexibility"))
def _toe_touch():
    tall = S(height=LEG, torso=-90.0)
    fold = S(height=LEG - 6.0, torso=-8.0, hand_l=(88.0, 0.95), hand_r=(88.0, 0.95), head=10.0)
    return keys((0.0, tall), (0.5, fold), (1.0, tall))


@base("quad_stretch", "stretch", keywords=("quad", "stretch", "legs"))
def _quad_stretch():
    tall = S(height=LEG, torso=-90.0, hand_l=(88.0, 0.9), hand_r=(92.0, 0.9))
    pull = S(height=LEG - 10.0, torso=-88.0, hand_l=(88.0, 0.9), hand_r=(150.0, 0.55),
             foot_l=(92.0, 1.0), foot_r=(150.0, 0.55), head=2.0)
    return keys((0.0, tall), (0.5, pull), (1.0, tall))


@base("shoulder_stretch", "stretch", keywords=("shoulder", "stretch", "arms", "mobility"))
def _shoulder_stretch():
    tall = S(height=LEG, torso=-90.0)
    pull = S(height=LEG, torso=-90.0, hand_l=(-20.0, 0.6), hand_r=(20.0, 0.9), head=-2.0)
    return keys((0.0, tall), (0.5, pull), (1.0, tall))


@base("cat_cow", "stretch", keywords=("cat cow", "spine", "mobility", "back"))
def _cat_cow():
    arch = S(height=210.0, hip_x=470.0, torso=-40.0, hand_l=(88.0, 0.98), hand_r=(88.0, 0.98),
             foot_l=(140.0, 0.85), foot_r=(140.0, 0.85), head=14.0)
    round_ = S(height=210.0, hip_x=470.0, torso=-20.0, hand_l=(88.0, 0.98), hand_r=(88.0, 0.98),
               foot_l=(160.0, 0.85), foot_r=(160.0, 0.85), head=-16.0)
    return keys((0.0, arch), (0.5, round_), (1.0, arch))


@base("child_pose", "stretch", keywords=("child pose", "rest", "yoga", "calm"))
def _child():
    rest = S(height=150.0, hip_x=470.0, torso=-14.0, hand_l=(-20.0, 0.98), hand_r=(-20.0, 0.98),
             foot_l=(60.0, 0.5), foot_r=(60.0, 0.5), head=8.0)
    breathe = S(height=160.0, hip_x=470.0, torso=-14.0, hand_l=(-20.0, 0.98), hand_r=(-20.0, 0.98),
                foot_l=(60.0, 0.5), foot_r=(60.0, 0.5), head=8.0)
    return keys((0.0, rest), (0.5, breathe), (1.0, rest))


@base("cobra", "stretch", keywords=("cobra", "yoga", "chest", "back"))
def _cobra():
    down = S(height=90.0, hip_x=470.0, torso=-10.0, hand_l=(70.0, 0.7), hand_r=(70.0, 0.7),
             foot_l=(70.0, 0.95), foot_r=(70.0, 0.95), head=0.0)
    up = S(height=110.0, hip_x=470.0, torso=-60.0, hand_l=(80.0, 0.75), hand_r=(80.0, 0.75),
           foot_l=(70.0, 0.95), foot_r=(70.0, 0.95), head=10.0)
    return keys((0.0, down), (0.5, up), (1.0, down))


@base("sit_chair", "daily", props=("chair",), keywords=("sit", "chair", "desk", "work"))
def _sit_chair():
    sit = S(height=190.0, hip_x=520.0, torso=-84.0, hand_l=(70.0, 0.75), hand_r=(110.0, 0.75),
            foot_l=(90.0, 0.62), foot_r=(90.0, 0.62), head=0.0)
    lean = S(height=190.0, hip_x=520.0, torso=-78.0, hand_l=(70.0, 0.75), hand_r=(110.0, 0.75),
             foot_l=(90.0, 0.62), foot_r=(90.0, 0.62), head=2.0)
    return keys((0.0, sit), (0.5, lean), (1.0, sit))


@base("sit_floor", "daily", keywords=("sit", "floor", "rest", "stretch"))
def _sit_floor():
    sit = S(height=60.0, hip_x=520.0, torso=-80.0, hand_l=(60.0, 0.6), hand_r=(120.0, 0.6),
            foot_l=(10.0, 0.6), foot_r=(10.0, 0.6), head=0.0)
    breathe = S(height=66.0, hip_x=520.0, torso=-80.0, hand_l=(60.0, 0.6), hand_r=(120.0, 0.6),
                foot_l=(10.0, 0.6), foot_r=(10.0, 0.6), head=1.0)
    return keys((0.0, sit), (0.5, breathe), (1.0, sit))


@base("drink", "daily", props=("bottle",), keywords=("drink", "water", "hydration", "bottle"))
def _drink():
    low = S(height=LEG, torso=-90.0, hand_l=(88.0, 0.95), hand_r=(92.0, 0.95))
    sip = S(height=LEG, torso=-90.0, hand_l=(88.0, 0.95), hand_r=(-60.0, 0.5), head=-8.0)
    return keys((0.0, low), (0.5, sip), (1.0, low))


@base("eat", "daily", props=("plate",), keywords=("eat", "food", "meal", "plate", "protein"))
def _eat():
    low = S(height=190.0, hip_x=520.0, torso=-84.0, hand_l=(80.0, 0.7), hand_r=(100.0, 0.7),
            foot_l=(90.0, 0.62), foot_r=(90.0, 0.62))
    bite = S(height=190.0, hip_x=520.0, torso=-84.0, hand_l=(80.0, 0.7), hand_r=(-50.0, 0.45),
             foot_l=(90.0, 0.62), foot_r=(90.0, 0.62), head=-4.0)
    return keys((0.0, low), (0.5, bite), (1.0, low))


@base("sleep", "daily", props=("bed",), keywords=("sleep", "rest", "bed", "recovery", "night"))
def _sleep():
    lie = S(height=88.0, hip_x=470.0, torso=0.0, hand_l=(70.0, 0.9), hand_r=(70.0, 0.9),
            foot_l=(70.0, 0.95), foot_r=(70.0, 0.95), head=-4.0)
    breathe = S(height=96.0, hip_x=470.0, torso=0.0, hand_l=(70.0, 0.9), hand_r=(70.0, 0.9),
                foot_l=(70.0, 0.95), foot_r=(70.0, 0.95), head=-4.0)
    return keys((0.0, lie), (0.5, breathe), (1.0, lie))


@base("check_watch", "daily", props=("watch",), keywords=("watch", "time", "rest", "timer"))
def _watch():
    low = S(height=LEG, torso=-90.0, hand_l=(88.0, 0.95), hand_r=(92.0, 0.95))
    look = S(height=LEG, torso=-90.0, hand_l=(30.0, 0.4), hand_r=(92.0, 0.95), head=-10.0)
    return keys((0.0, low), (0.5, look), (1.0, low))


@base("step_scale", "daily", props=("scale",), keywords=("scale", "weight", "weigh", "progress"))
def _scale():
    on = S(height=LEG, torso=-90.0, hand_l=(80.0, 0.95), hand_r=(100.0, 0.95), head=-6.0)
    read = S(height=LEG - 4.0, torso=-78.0, hand_l=(70.0, 0.95), hand_r=(110.0, 0.95), head=8.0)
    return keys((0.0, on), (0.5, read), (1.0, on))


@base("phone", "daily", props=("phone",), keywords=("phone", "scroll", "screen", "app"))
def _phone():
    low = S(height=LEG, torso=-90.0, hand_l=(88.0, 0.95), hand_r=(92.0, 0.95))
    hold = S(height=LEG, torso=-88.0, hand_l=(30.0, 0.45), hand_r=(30.0, 0.45), head=6.0)
    return keys((0.0, low), (0.5, hold), (1.0, low))


@base("point", "gesture", keywords=("point", "explain", "look", "this", "note"))
def _point():
    rest = S(height=LEG, torso=-90.0)
    out = S(height=LEG, torso=-88.0, hand_l=(-10.0, 0.95), hand_r=(92.0, 0.9), head=-2.0)
    return keys((0.0, rest), (0.5, out), (1.0, rest))


@base("count", "gesture", keywords=("count", "number", "reps", "tally"))
def _count():
    one = S(height=LEG, torso=-90.0, hand_l=(-40.0, 0.6), hand_r=(92.0, 0.9))
    two = S(height=LEG, torso=-90.0, hand_l=(-70.0, 0.7), hand_r=(92.0, 0.9), head=-2.0)
    return keys((0.0, one), (0.5, two), (1.0, one))


@base("think", "gesture", keywords=("think", "wonder", "consider", "question"))
def _think():
    rest = S(height=LEG, torso=-90.0)
    pondering = S(height=LEG, torso=-88.0, hand_l=(-20.0, 0.45), hand_r=(92.0, 0.9), head=6.0)
    return keys((0.0, rest), (0.5, pondering), (1.0, rest))


@base("wave", "gesture", keywords=("wave", "hello", "hi", "welcome"))
def _wave():
    down = S(height=LEG, torso=-90.0)
    up = S(height=LEG, torso=-90.0, hand_l=(-70.0, 0.85), hand_r=(92.0, 0.9), head=-2.0)
    up2 = S(height=LEG, torso=-90.0, hand_l=(-110.0, 0.85), hand_r=(92.0, 0.9), head=-2.0)
    return keys((0.0, down), (0.35, up), (0.7, up2), (1.0, down))


@base("thumbs_up", "gesture", keywords=("thumb", "good", "approve", "yes"))
def _thumbs():
    rest = S(height=LEG, torso=-90.0)
    yes = S(height=LEG, torso=-90.0, hand_l=(-30.0, 0.5), hand_r=(92.0, 0.9), head=-3.0)
    return keys((0.0, rest), (0.5, yes), (1.0, rest))


@base("nod", "gesture", keywords=("nod", "agree", "yes", "understand"))
def _nod():
    up = S(height=LEG, torso=-90.0, head=-4.0)
    down = S(height=LEG, torso=-90.0, head=10.0)
    return keys((0.0, up), (0.5, down), (1.0, up))


@base("carry_box", "daily", props=("box",), keywords=("carry", "box", "move", "lift"))
def _carry():
    hold = S(height=LEG, torso=-88.0, hand_l=(20.0, 0.6), hand_r=(20.0, 0.6), head=2.0)
    step = S(height=LEG - 6.0, torso=-88.0, hand_l=(20.0, 0.6), hand_r=(20.0, 0.6),
             foot_l=(70.0, 0.95), foot_r=(105.0, 0.85), head=2.0)
    return keys((0.0, hold), (0.5, step), (1.0, hold))


@base("climb_stairs", "cardio", keywords=("stairs", "climb", "steps", "cardio"))
def _stairs():
    a = S(height=LEG + 40.0, torso=-86.0, hand_l=(20.0, 0.9), hand_r=(60.0, 0.9),
          foot_l=(80.0, 0.5), foot_r=(92.0, 1.0))
    b = S(height=LEG + 80.0, torso=-86.0, hand_l=(60.0, 0.9), hand_r=(20.0, 0.9),
          foot_l=(92.0, 1.0), foot_r=(80.0, 0.5))
    return keys((0.0, a), (0.5, b), (1.0, a))


@base("side_plank", "core", keywords=("side plank", "oblique", "core", "balance"))
def _side_plank():
    hold = S(height=150.0, hip_x=470.0, torso=-14.0, hand_l=(90.0, 0.98), hand_r=(-80.0, 0.95),
             foot_l=(166.0, 0.99), foot_r=(166.0, 0.99), head=-4.0)
    sag = S(height=138.0, hip_x=470.0, torso=-12.0, hand_l=(90.0, 0.98), hand_r=(-70.0, 0.95),
            foot_l=(168.0, 0.99), foot_r=(168.0, 0.99), head=-2.0)
    return keys((0.0, hold), (0.5, sag), (1.0, hold))


@base("glute_bridge", "legs", keywords=("glute bridge", "hip", "floor", "core"))
def _bridge():
    down = S(height=80.0, hip_x=470.0, torso=0.0, hand_l=(80.0, 0.9), hand_r=(80.0, 0.9),
             foot_l=(20.0, 0.75), foot_r=(20.0, 0.75), head=-4.0)
    up = S(height=190.0, hip_x=470.0, torso=-8.0, hand_l=(80.0, 0.9), hand_r=(80.0, 0.9),
           foot_l=(40.0, 0.75), foot_r=(40.0, 0.75), head=-6.0)
    return keys((0.0, down), (0.5, up), (1.0, down))


@base("kettlebell_swing", "pull", props=("dumbbell",), keywords=("kettlebell", "swing", "hinge", "glute"))
def _swing():
    back = S(height=300.0, hip_x=580.0, torso=-18.0, hand_l=(20.0, 0.95), hand_r=(20.0, 0.95),
             foot_l=(88.0, 1.0), foot_r=(92.0, 1.0), head=2.0)
    front = S(height=LEG, hip_x=540.0, torso=-88.0, hand_l=(-10.0, 0.95), hand_r=(-10.0, 0.95))
    return keys((0.0, back), (0.5, front), (1.0, back))


@base("push_press", "press", props=("barbell",), keywords=("push press", "overhead", "barbell", "shoulder"))
def _push_press():
    dip = S(height=290.0, torso=-84.0, hand_l=(-20.0, 0.6), hand_r=(-20.0, 0.6),
            foot_l=(92.0, 0.7), foot_r=(88.0, 0.7), head=2.0)
    up = S(height=LEG + 30.0, torso=-90.0, hand_l=(-88.0, 0.98), hand_r=(-88.0, 0.98))
    return keys((0.0, dip), (0.5, up), (1.0, dip))


@base("calf_raise", "legs", keywords=("calf raise", "calves", "standing", "legs"))
def _calf():
    down = S(height=LEG, torso=-90.0, hand_l=(80.0, 0.95), hand_r=(100.0, 0.95))
    up = S(height=LEG + 34.0, torso=-90.0, hand_l=(80.0, 0.95), hand_r=(100.0, 0.95),
           foot_l=(86.0, 0.99), foot_r=(94.0, 0.99), head=-2.0)
    return keys((0.0, down), (0.5, up), (1.0, down))


@base("high_knees", "cardio", keywords=("high knees", "cardio", "run", "warm up"))
def _high_knees():
    a = S(height=LEG - 16.0, torso=-88.0, hand_l=(20.0, 0.75), hand_r=(140.0, 0.75),
          foot_l=(92.0, 1.0), foot_r=(20.0, 0.6), head=0.0)
    b = S(height=LEG - 10.0, torso=-88.0, hand_l=(140.0, 0.75), hand_r=(20.0, 0.75),
          foot_l=(20.0, 0.6), foot_r=(92.0, 1.0), head=0.0)
    return keys((0.0, a), (0.5, b), (1.0, a))


@base("burpee", "cardio", keywords=("burpee", "cardio", "full body", "explosive"))
def _burpee():
    squat = S(height=240.0, hip_x=560.0, torso=-74.0, hand_l=(40.0, 0.9), hand_r=(40.0, 0.9),
              foot_l=(96.0, 0.62), foot_r=(84.0, 0.62), head=4.0)
    plank = S(height=165.0, hip_x=470.0, torso=-22.0, hand_l=(90.0, 0.98), hand_r=(90.0, 0.98),
              foot_l=(158.0, 0.99), foot_r=(158.0, 0.99), head=-4.0)
    air = S(height=LEG + 60.0, torso=-90.0, hand_l=(-84.0, 0.95), hand_r=(-84.0, 0.95),
            foot_l=(94.0, 0.85), foot_r=(86.0, 0.85))
    return keys((0.0, squat), (0.4, plank), (0.75, air), (1.0, squat))


@base("shadow_box", "cardio", keywords=("box", "punch", "shadow", "cardio"))
def _box():
    guard = S(height=LEG - 8.0, torso=-86.0, hand_l=(-30.0, 0.45), hand_r=(-30.0, 0.45),
              foot_l=(76.0, 0.95), foot_r=(104.0, 0.9), head=0.0)
    jab = S(height=LEG - 8.0, torso=-84.0, hand_l=(-4.0, 0.98), hand_r=(-40.0, 0.45),
            foot_l=(76.0, 0.95), foot_r=(104.0, 0.9), head=-2.0)
    return keys((0.0, guard), (0.5, jab), (1.0, guard))


@base("downward_dog", "stretch", keywords=("downward dog", "yoga", "hamstring", "shoulder"))
def _down_dog():
    fold = S(height=330.0, hip_x=560.0, torso=-46.0, hand_l=(96.0, 0.95), hand_r=(96.0, 0.95),
             foot_l=(134.0, 0.99), foot_r=(134.0, 0.99), head=6.0)
    deep = S(height=310.0, hip_x=560.0, torso=-40.0, hand_l=(96.0, 0.95), hand_r=(96.0, 0.95),
             foot_l=(140.0, 0.99), foot_r=(140.0, 0.99), head=8.0)
    return keys((0.0, fold), (0.5, deep), (1.0, fold))


@base("tree_pose", "stretch", keywords=("tree pose", "balance", "yoga", "calm"))
def _tree():
    tall = S(height=LEG, torso=-90.0, hand_l=(60.0, 0.9), hand_r=(120.0, 0.9))
    hold = S(height=LEG, torso=-90.0, hand_l=(-80.0, 0.9), hand_r=(-80.0, 0.9),
             foot_l=(92.0, 1.0), foot_r=(20.0, 0.55), head=-2.0)
    return keys((0.0, tall), (0.5, hold), (1.0, tall))


@base("meditate", "daily", keywords=("meditate", "calm", "breathe", "mind"))
def _meditate():
    sit = S(height=150.0, hip_x=520.0, torso=-88.0, hand_l=(60.0, 0.55), hand_r=(120.0, 0.55),
            foot_l=(20.0, 0.6), foot_r=(20.0, 0.6), head=0.0)
    breathe = S(height=158.0, hip_x=520.0, torso=-88.0, hand_l=(60.0, 0.55), hand_r=(120.0, 0.55),
                foot_l=(20.0, 0.6), foot_r=(20.0, 0.6), head=1.0)
    return keys((0.0, sit), (0.5, breathe), (1.0, sit))


@base("typing", "daily", props=("chair",), keywords=("type", "laptop", "work", "desk"))
def _typing():
    sit = S(height=190.0, hip_x=520.0, torso=-84.0, hand_l=(20.0, 0.6), hand_r=(20.0, 0.6),
            foot_l=(90.0, 0.62), foot_r=(90.0, 0.62), head=4.0)
    tap = S(height=190.0, hip_x=520.0, torso=-84.0, hand_l=(14.0, 0.55), hand_r=(26.0, 0.55),
            foot_l=(90.0, 0.62), foot_r=(90.0, 0.62), head=4.0)
    return keys((0.0, sit), (0.5, tap), (1.0, sit))


@base("read_book", "daily", props=("phone",), keywords=("read", "book", "study", "learn"))
def _read():
    sit = S(height=190.0, hip_x=520.0, torso=-82.0, hand_l=(30.0, 0.5), hand_r=(30.0, 0.5),
            foot_l=(90.0, 0.62), foot_r=(90.0, 0.62), head=8.0)
    page = S(height=190.0, hip_x=520.0, torso=-82.0, hand_l=(24.0, 0.5), hand_r=(36.0, 0.5),
             foot_l=(90.0, 0.62), foot_r=(90.0, 0.62), head=8.0)
    return keys((0.0, sit), (0.5, page), (1.0, sit))


@base("cook", "daily", props=("plate",), keywords=("cook", "kitchen", "meal prep", "food"))
def _cook():
    stir = S(height=LEG, torso=-84.0, hand_l=(30.0, 0.6), hand_r=(30.0, 0.6), head=6.0)
    lift = S(height=LEG, torso=-84.0, hand_l=(20.0, 0.5), hand_r=(-40.0, 0.45), head=4.0)
    return keys((0.0, stir), (0.5, lift), (1.0, stir))


@base("tie_shoe", "daily", keywords=("tie shoe", "lace", "prepare", "shoes"))
def _tie():
    down = S(height=200.0, hip_x=540.0, torso=-50.0, hand_l=(60.0, 0.6), hand_r=(60.0, 0.6),
             foot_l=(96.0, 0.62), foot_r=(84.0, 0.62), head=10.0)
    pull = S(height=200.0, hip_x=540.0, torso=-46.0, hand_l=(40.0, 0.5), hand_r=(40.0, 0.5),
             foot_l=(96.0, 0.62), foot_r=(84.0, 0.62), head=10.0)
    return keys((0.0, down), (0.5, pull), (1.0, down))


@base("open_door", "daily", keywords=("door", "enter", "leave", "start"))
def _door():
    reach = S(height=LEG, torso=-88.0, hand_l=(-4.0, 0.95), hand_r=(92.0, 0.9), head=-2.0)
    step = S(height=LEG - 6.0, torso=-88.0, hand_l=(10.0, 0.9), hand_r=(80.0, 0.9),
             foot_l=(70.0, 0.95), foot_r=(104.0, 0.85), head=0.0)
    return keys((0.0, reach), (0.5, step), (1.0, reach))


@base("push_cart", "daily", keywords=("cart", "shop", "groceries", "push"))
def _cart():
    push = S(height=LEG - 10.0, hip_x=520.0, torso=-76.0, hand_l=(-6.0, 0.9), hand_r=(-6.0, 0.9),
             foot_l=(70.0, 0.95), foot_r=(104.0, 0.85), head=2.0)
    step = S(height=LEG - 4.0, hip_x=520.0, torso=-76.0, hand_l=(-6.0, 0.9), hand_r=(-6.0, 0.9),
             foot_l=(104.0, 0.85), foot_r=(70.0, 0.95), head=2.0)
    return keys((0.0, push), (0.5, step), (1.0, push))


@base("farmer_carry", "daily", props=("dumbbell",), keywords=("farmer", "carry", "grip", "walk"))
def _farmer():
    a = S(height=LEG - 4.0, torso=-89.0, hand_l=(84.0, 0.95), hand_r=(96.0, 0.95),
          foot_l=(74.0, 0.95), foot_r=(104.0, 0.85))
    b = S(height=LEG - 4.0, torso=-89.0, hand_l=(84.0, 0.95), hand_r=(96.0, 0.95),
          foot_l=(104.0, 0.85), foot_r=(74.0, 0.95))
    return keys((0.0, a), (0.5, b), (1.0, a))


@base("wash_hands", "daily", keywords=("wash", "hands", "clean", "habit"))
def _wash():
    rub = S(height=LEG, torso=-84.0, hand_l=(20.0, 0.5), hand_r=(20.0, 0.5), head=6.0)
    rub2 = S(height=LEG, torso=-84.0, hand_l=(30.0, 0.55), hand_r=(10.0, 0.5), head=6.0)
    return keys((0.0, rub), (0.5, rub2), (1.0, rub))


@base("stretch_arms", "stretch", keywords=("stretch arms", "overhead", "wake", "reach"))
def _stretch_arms():
    down = S(height=LEG, torso=-90.0)
    up = S(height=LEG + 10.0, torso=-90.0, hand_l=(-84.0, 0.95), hand_r=(-96.0, 0.95), head=-4.0)
    return keys((0.0, down), (0.5, up), (1.0, down))


PLANT_FEET = {
    "squat", "goblet_squat", "deadlift", "romanian_deadlift", "kettlebell_swing",
    "push_press", "calf_raise", "quad_stretch", "downward_dog", "side_plank",
    "glute_bridge", "carry_box", "farmer_carry", "open_door", "push_cart",
    "cat_cow", "sit_chair", "eat", "typing", "read_book", "tie_shoe",
}


def _plant_feet(name, frames):
    """Feet stay where they started; the legs bend instead of the feet sliding."""
    if name not in PLANT_FEET:
        return frames
    first = frames[0][1]
    return tuple((phase, replace(state, foot_l=first.foot_l, foot_r=first.foot_r))
                 for phase, state in frames)


def _plant(frames):
    """A limb whose polar spec never changes across the keys is planted.

    Anchor it at the first key's hip so it cannot slide while the body travels.
    """
    def same(attr):
        first = getattr(frames[0][1], attr)
        return all(getattr(state, attr) == first for _, state in frames)

    first = frames[0][1]
    out = []
    for phase, state in frames:
        state = replace(state,
                        feet_ref=first.height if same("foot_l") and same("foot_r") else state.feet_ref,
                        hands_ref=first.height if same("hand_l") and same("hand_r") else state.hands_ref,
                        ref_x=first.hip_x)
        out.append((phase, state))
    return tuple(out)


# --- variants ---------------------------------------------------------------

VARIANT_TEMPOS = (("steady", 1.0), ("slow", 1.5), ("fast", 0.65))


def build_entries() -> list[Entry]:
    entries: list[Entry] = []
    for name, (group, props, keywords, frames, tempo) in BASE.items():
        frames = _plant(_plant_feet(name, frames))
        entries.append(Entry(
            id=name, name=name.replace("_", " "), group=group, angle="side",
            tempo=tempo, props=props, keys=frames, keywords=keywords,
        ))
        entries.append(Entry(
            id=f"{name}__mirror", name=f"{name.replace('_', ' ')} (mirrored)", group=group,
            angle="mirrored", tempo=tempo, props=props,
            keys=tuple((t, mirror(s)) for t, s in frames), keywords=keywords,
        ))
        entries.append(Entry(
            id=f"{name}__slow", name=f"{name.replace('_', ' ')} (slow)", group=group,
            angle="side", tempo=round(tempo * 1.6, 2), props=props, keys=frames, keywords=keywords,
        ))
        entries.append(Entry(
            id=f"{name}__fast", name=f"{name.replace('_', ' ')} (fast)", group=group,
            angle="side", tempo=round(tempo * 0.62, 2), props=props, keys=frames, keywords=keywords,
        ))
    return entries


ENTRIES = build_entries()
BY_ID = {e.id: e for e in ENTRIES}


# --- drawing ----------------------------------------------------------------

PAPER = (252, 251, 249)
INK = (22, 24, 28)
RED = (214, 32, 39)
MUTED = (120, 120, 128)
PROP = (60, 62, 70)

FIGURE = rig.Figure.default()
WORLD = (40.0, 540.0, 1040.0, 1500.0)


def _font(size: int, bold: bool = True):
    from PIL import ImageFont
    for name in (("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
                 ("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _dumbbell(d, x, y, sc, size=1.0):
    bar = 30 * sc * size
    r = 8 * sc * size
    d.line([(x - bar / 2, y), (x + bar / 2, y)], fill=PROP, width=max(2, int(7 * sc * size)))
    for dx in (-bar / 2, bar / 2):
        d.ellipse((x + dx - r, y - r, x + dx + r, y + r), fill=PROP)


def _barbell(d, x, y, sc):
    bar = 170 * sc
    d.line([(x - bar / 2, y), (x + bar / 2, y)], fill=PROP, width=max(2, int(6 * sc)))
    for dx in (-bar / 2 + 10 * sc, -bar / 2 + 26 * sc, bar / 2 - 26 * sc, bar / 2 - 10 * sc):
        d.ellipse((x + dx - 11 * sc, y - 11 * sc, x + dx + 11 * sc, y + 11 * sc), fill=PROP)


def _props(d, props, joints, pt, sc):
    hands = {"l": pt(joints["l_forearm"][1]), "r": pt(joints["r_forearm"][1])}
    feet = {"l": pt(joints["l_shin"][1]), "r": pt(joints["r_shin"][1])}
    hip = pt(joints["hip"][0])
    for name in props:
        if name == "dumbbell":
            for side in ("l", "r"):
                _dumbbell(d, *hands[side], sc)
        elif name == "barbell":
            _barbell(d, *hands["r"], sc)
        elif name == "bottle":
            x, y = hands["r"]
            d.rounded_rectangle((x - 7 * sc, y - 26 * sc, x + 7 * sc, y + 6 * sc), radius=4, fill=PROP)
        elif name == "phone":
            x, y = hands["r"]
            d.rounded_rectangle((x - 8 * sc, y - 18 * sc, x + 8 * sc, y + 6 * sc), radius=3, fill=PROP)
        elif name == "plate":
            x, y = hands["r"]
            d.ellipse((x - 26 * sc, y - 6 * sc, x + 26 * sc, y + 10 * sc), outline=PROP, width=max(2, int(4 * sc)))
        elif name == "watch":
            x, y = hands["l"]
            d.ellipse((x - 9 * sc, y - 9 * sc, x + 9 * sc, y + 9 * sc), fill=PROP)
            d.ellipse((x - 4 * sc, y - 4 * sc, x + 4 * sc, y + 4 * sc), fill=PAPER)
        elif name == "scale":
            y = pt((0, 1460))[1]
            d.rounded_rectangle((hip[0] - 70 * sc, y - 16 * sc, hip[0] + 70 * sc, y + 6 * sc), radius=3, fill=PROP)
        elif name == "chair":
            y = pt((0, 1460))[1]
            d.rectangle((hip[0] - 20 * sc, hip[1] - 4 * sc, hip[0] + 90 * sc, hip[1] + 8 * sc), fill=PROP)
            d.rectangle((hip[0] + 74 * sc, hip[1] - 110 * sc, hip[0] + 90 * sc, hip[1] + 8 * sc), fill=PROP)
        elif name == "bench":
            y = pt((0, 1460))[1]
            d.rectangle((hip[0] - 130 * sc, hip[1] + 6 * sc, hip[0] + 120 * sc, hip[1] + 20 * sc), fill=PROP)
            d.rectangle((hip[0] - 120 * sc, hip[1] + 20 * sc, hip[0] - 108 * sc, y), fill=PROP)
            d.rectangle((hip[0] + 96 * sc, hip[1] + 20 * sc, hip[0] + 108 * sc, y), fill=PROP)
        elif name == "box":
            y = pt((0, 1460))[1]
            d.rectangle((hip[0] - 90 * sc, hip[1] - 40 * sc, hip[0] + 20 * sc, hip[1] + 30 * sc), fill=PROP)
        elif name == "bed":
            body = [p for seg in joints.values() for p in seg]
            xmin = min(p[0] for p in body)
            xmax = max(p[0] for p in body)
            ymax = max(p[1] for p in body)
            top = ymax + 5 * sc
            d.rectangle((xmin - 34 * sc, top, xmax + 34 * sc, top + 22 * sc), fill=PROP)
            head = joints["head"][0]
            if head[0] > (xmin + xmax) / 2:
                d.rectangle((xmax + 18 * sc, top - 64 * sc, xmax + 34 * sc, top + 22 * sc), fill=PROP)
            else:
                d.rectangle((xmin - 34 * sc, top - 64 * sc, xmin - 18 * sc, top + 22 * sc), fill=PROP)
        elif name == "bar":
            x, y = hands["r"]
            d.line([(x - 110 * sc, y), (x + 110 * sc, y)], fill=PROP, width=max(2, int(7 * sc)))


def render_tile(entry: Entry, phase: float = 0.5, w: int = 240, h: int = 300,
                label: bool = True) -> "Image.Image":
    from PIL import Image, ImageDraw

    targets = entry.targets(phase * entry.tempo)
    pose = rig.solve_targets(FIGURE, targets)
    joints = FIGURE.joints(pose, hip=targets.hip)
    x0, y0, x1, y1 = WORLD
    sc = min((w - 8) / (x1 - x0), (h - 34) / (y1 - y0))

    image = Image.new("RGB", (w, h), PAPER)
    draw = ImageDraw.Draw(image)

    def pt(p):
        return (4 + (p[0] - x0) * sc, 6 + (p[1] - y0) * sc)

    draw.line([pt((x0 + 20, 1460)), pt((x1 - 20, 1460))], fill=(216, 214, 208), width=2)
    for seg in FIGURE._ordered():
        (sx, sy), (ex, ey) = joints[seg.name]
        a, b = pt((sx, sy)), pt((ex, ey))
        if seg.kind == "circle":
            r = seg.length * sc / 2
            cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=INK)
        else:
            draw.line([a, b], fill=INK, width=max(2, int(seg.thickness * sc)), joint="curve")
    _props(draw, entry.props, joints, pt, sc)
    if label:
        f = _font(15)
        name = entry.name
        while draw.textlength(name, font=f) > w - 12 and len(name) > 4:
            name = name[:-2]
        draw.text((6, h - 20), name, font=f, fill=MUTED)
    return image


def contact_sheets(entries: Iterable[Entry], out_prefix: str, cols: int = 8,
                   tile=(230, 290), per_sheet: int = 48) -> list[str]:
    from PIL import Image

    entries = list(entries)
    paths = []
    tw, th = tile
    for page in range(0, len(entries), per_sheet):
        chunk = entries[page: page + per_sheet]
        rows = (len(chunk) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * tw, rows * th), (255, 255, 255))
        for i, entry in enumerate(chunk):
            tile_img = render_tile(entry, w=tw, h=th)
            sheet.paste(tile_img, ((i % cols) * tw, (i // cols) * th))
        path = f"{out_prefix}-{page // per_sheet + 1:02d}.png"
        sheet.save(path)
        paths.append(path)
    return paths


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", default="")
    ap.add_argument("--cols", type=int, default=8)
    ap.add_argument("--per-sheet", type=int, default=48)
    ap.add_argument("--group", default="")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    entries = [e for e in ENTRIES if not args.group or e.group == args.group]
    if args.list:
        for e in entries:
            print(f"{e.id}\t{e.group}\t{e.tempo}s\t{','.join(e.props) or '-'}")
        print(f"{len(entries)} entries")
    if args.sheet:
        for path in contact_sheets(entries, args.sheet, cols=args.cols, per_sheet=args.per_sheet):
            print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# --- script-driven selection ------------------------------------------------

import re as _re


def score(entry: Entry, text: str) -> float:
    """How well a drawing fits a line of narration."""
    low = text.lower().replace("-", " ")
    words = set(_re.findall(r"[a-z]+", low))
    total = 0.0
    if entry.name.split()[0] in words:
        total += 3.0
    for kw in entry.keywords:
        if " " in kw:
            if kw in low:
                total += 4.0
        elif kw in words:
            total += 2.0
    return total


MOVEMENT_GROUPS = ("press", "pull", "legs", "arms", "core", "cardio")
TRAINING_WORDS = ("rep", "reps", "set", "sets", "burn", "muscle", "muscles", "workout",
                  "train", "training", "lift", "lifts", "weight", "weights", "strength")


def rank(text: str, entries: Iterable[Entry] = None) -> list[tuple[float, Entry]]:
    pool = list(entries if entries is not None else ENTRIES)
    low = text.lower()
    training = any(w in low for w in TRAINING_WORDS)
    scored = []
    for e in pool:
        s = score(e, text)
        if training and e.group in MOVEMENT_GROUPS and s > 0:
            s += 1.5
        scored.append((s, e))
    scored.sort(key=lambda pair: (-pair[0], pair[1].id))
    return scored


def pick_for_scenes(texts: Iterable[str], avoid: Iterable[str] = ()) -> list[Entry]:
    """One drawing per line: best keyword fit, never the same drawing twice.

    On a line about training, an exercise drawing wins over a daily-life one, so
    "chest and triceps burn" cannot land on someone asleep. When nothing matches,
    cycle through the movement groups so consecutive scenes still change.
    """
    used = set(avoid)
    chosen: list[Entry] = []
    bases = [e for e in ENTRIES if "__" not in e.id]
    movement = [e for e in bases if e.group in MOVEMENT_GROUPS]
    groups = sorted({e.group for e in ENTRIES})
    gi = 0
    for text in texts:
        low = text.lower()
        training = any(w in low for w in TRAINING_WORDS)
        pools = [movement, bases] if training else [bases]
        best = None
        for pool in pools:
            for s, entry in rank(text, pool):
                if s <= 0:
                    break
                if entry.id in used:
                    continue
                best = entry
                break
            if best is not None:
                break
        if best is None:
            order = [g for g in groups if g in MOVEMENT_GROUPS] + [g for g in groups if g not in MOVEMENT_GROUPS]
            for _ in range(len(order)):
                group = order[gi % len(order)]
                gi += 1
                pool = [e for e in bases if e.group == group and e.id not in used]
                if pool:
                    best = pool[0]
                    break
        if best is None:
            best = bases[0]
        used.add(best.id)
        chosen.append(best)
    return chosen
