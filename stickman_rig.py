"""Keyframed stickman rig: skeleton, forward kinematics, IK, easing, Pillow render.

Structure borrowed from the MIT-licensed sg9215/stickman-video-skill engine
(segment tree, absolute world angles, keyframes that own the transition to the
next key, shortest-arc interpolation), re-implemented small for our pipeline.

A figure is a tree of segments; each segment has a length, thickness and a
parent. Pose angles are absolute world radians in a y-down space: 0 = +x,
pi/2 = down, -pi/2 = up. The root sits at the hip.

    fig = Figure.default()
    pose = fig.pose("pushup_up")
    pose = fig.solve_arms(pose, hand_left=(...), hand_right=(...))
    joints = fig.joints(pose, hip=(540, 1180), scale=1.0)
    fig.draw(draw, joints)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from PIL import Image, ImageDraw

INK = (22, 22, 24)
ACCENT = (200, 22, 22)
SOFT = (150, 150, 156)


@dataclass
class Segment:
    name: str
    length: float
    thickness: float
    parent: str | None
    kind: str = "line"          # line | circle


@dataclass
class Figure:
    segments: list[Segment]

    @classmethod
    def default(cls) -> "Figure":
        """About a dozen joints: torso, head, two arms, two legs, plus feet/hands."""
        return cls([
            Segment("torso", 280, 26, None),
            Segment("neck", 40, 22, "torso"),
            Segment("head", 104, 104, "neck", kind="circle"),
            Segment("l_upper_arm", 135, 22, "neck"),
            Segment("l_forearm", 125, 20, "l_upper_arm"),
            Segment("r_upper_arm", 135, 22, "neck"),
            Segment("r_forearm", 125, 20, "r_upper_arm"),
            Segment("l_thigh", 175, 24, None),
            Segment("l_shin", 165, 22, "l_thigh"),
            Segment("r_thigh", 175, 24, None),
            Segment("r_shin", 165, 22, "r_thigh"),
        ])

    # ---------------------------------------------------------------- poses
    def pose(self, name: str) -> dict[str, float]:
        return dict(POSES[name])

    def joints(self, pose: dict[str, float], hip=(540, 1180), scale=1.0) -> dict[str, tuple[float, float]]:
        """Forward kinematics from the hip. Returns start and end points per segment."""
        points: dict[str, tuple[float, float]] = {"hip": (float(hip[0]), float(hip[1]))}
        out: dict[str, tuple[tuple[float, float], tuple[float, float]]] = {"hip": (points["hip"], points["hip"])}
        for seg in self._ordered():
            start = points["hip"] if seg.parent is None else points[seg.parent]
            angle = pose.get(seg.name, 0.0)
            length = seg.length * scale
            end = (start[0] + length * math.cos(angle), start[1] + length * math.sin(angle))
            out[seg.name] = (start, end)
            points[seg.name] = end
        return out

    def _ordered(self) -> list[Segment]:
        remaining = list(self.segments)
        ordered: list[Segment] = []
        have = {"hip"}
        while remaining:
            progressed = False
            for seg in list(remaining):
                if seg.parent is None or seg.parent in have:
                    ordered.append(seg)
                    have.add(seg.name)
                    remaining.remove(seg)
                    progressed = True
            if not progressed:
                raise ValueError("segment tree has a cycle or unknown parent")
        return ordered

    # ------------------------------------------------------------------- ik
    @staticmethod
    def two_bone_ik(root, target, l1, l2, bend=1.0):
        """Elbow/knee position for a two-bone chain reaching `target`."""
        rx, ry = target[0] - root[0], target[1] - root[1]
        distance = min(max(math.hypot(rx, ry), 1e-3), l1 + l2 - 0.01)
        base = math.atan2(ry, rx)
        cos_a = (l1 * l1 + distance * distance - l2 * l2) / (2 * l1 * distance)
        angle = math.acos(max(-1.0, min(1.0, cos_a)))
        joint_angle = base + bend * angle
        return (root[0] + l1 * math.cos(joint_angle), root[1] + l1 * math.sin(joint_angle))

    def solve_arm(self, pose: dict[str, float], side: str, hand, bend=1.0, hip=(540, 1180)) -> dict[str, float]:
        """Point one arm at a world-space hand target, keeping the shoulder fixed."""
        joints = self.joints(pose, hip=hip)
        shoulder = joints["neck"][1]
        upper = self._seg(f"{side}_upper_arm")
        fore = self._seg(f"{side}_forearm")
        elbow = self.two_bone_ik(shoulder, hand, upper.length, fore.length, bend=bend)
        pose[f"{side}_upper_arm"] = math.atan2(elbow[1] - shoulder[1], elbow[0] - shoulder[0])
        pose[f"{side}_forearm"] = math.atan2(hand[1] - elbow[1], hand[0] - elbow[0])
        return pose

    def solve_leg(self, pose: dict[str, float], side: str, foot, bend=1.0, hip=(540, 1180)) -> dict[str, float]:
        joints = self.joints(pose, hip=hip)
        hip = joints["hip"][0]
        thigh = self._seg(f"{side}_thigh")
        shin = self._seg(f"{side}_shin")
        knee = self.two_bone_ik(hip, foot, thigh.length, shin.length, bend=bend)
        pose[f"{side}_thigh"] = math.atan2(knee[1] - hip[1], knee[0] - hip[0])
        pose[f"{side}_shin"] = math.atan2(foot[1] - knee[1], foot[0] - knee[0])
        return pose

    def _seg(self, name: str) -> Segment:
        for seg in self.segments:
            if seg.name == name:
                return seg
        raise KeyError(name)

    # ---------------------------------------------------------------- draw
    def draw(self, draw: ImageDraw.ImageDraw, joints, color=INK, squash=1.0, accent=None):
        """Thick rounded strokes. `squash` > 1 stretches, < 1 squashes vertically."""
        for seg in self._ordered():
            if seg.kind == "circle":
                (sx, sy), (ex, ey) = joints[seg.name]
                sx, sy = (sx + ex) / 2, (sy + ey) / 2      # circle sits on its midpoint
                radius = seg.length / 2
                cy = sy * squash + (1 - squash) * joints["hip"][0][1]
                draw.ellipse((sx - radius, cy - radius * squash, sx + radius, cy + radius * squash),
                             outline=color, width=int(seg.thickness))
                for dx in (-radius * 0.34, radius * 0.34):
                    draw.ellipse((sx + dx - 5, cy - 8, sx + dx + 5, cy + 4), fill=color)
                continue
            (sx, sy), (ex, ey) = joints[seg.name]
            cy0 = sy * squash + (1 - squash) * joints["hip"][0][1]
            cy1 = ey * squash + (1 - squash) * joints["hip"][0][1]
            draw.line([(sx, cy0), (ex, cy1)], fill=color, width=int(seg.thickness))
            r = seg.thickness / 2
            for x, y in ((sx, cy0), (ex, cy1)):
                draw.ellipse((x - r, y - r, x + r, y + r), fill=color)
        if accent:
            accent(draw, joints)


# ---------------------------------------------------------------- easing
def linear(x: float) -> float:
    return max(0.0, min(1.0, x))


def ease_in_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 3 * x * x - 2 * x * x * x


def ease_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


EASINGS = {"linear": linear, "in_out": ease_in_out, "out": ease_out}


# ---------------------------------------------------------------- timeline
@dataclass
class Key:
    time: float
    pose: dict[str, float]
    hip: tuple[float, float]
    easing: str = "in_out"
    squash: float = 1.0


@dataclass
class Timeline:
    keys: list[Key] = field(default_factory=list)

    def add(self, time, pose, hip, easing="in_out", squash=1.0):
        self.keys.append(Key(time, dict(pose), tuple(hip), easing, squash))
        self.keys.sort(key=lambda k: k.time)
        return self

    def sample(self, t: float) -> Key:
        if not self.keys:
            raise ValueError("empty timeline")
        if t <= self.keys[0].time:
            return self.keys[0]
        for first, second in zip(self.keys, self.keys[1:]):
            if first.time <= t <= second.time:
                span = max(1e-6, second.time - first.time)
                f = EASINGS[first.easing]((t - first.time) / span)
                pose = {}
                for name in set(first.pose) | set(second.pose):
                    a = first.pose.get(name, 0.0)
                    b = second.pose.get(name, 0.0)
                    delta = ((b - a + math.pi) % (2 * math.pi)) - math.pi   # shortest arc
                    pose[name] = a + delta * f
                hip = (first.hip[0] + (second.hip[0] - first.hip[0]) * f,
                       first.hip[1] + (second.hip[1] - first.hip[1]) * f)
                squash = first.squash + (second.squash - first.squash) * f
                return Key(t, pose, hip, first.easing, squash)
        return self.keys[-1]


@dataclass
class Targets:
    """World-space targets for one pose. IK keeps hands and feet planted."""
    hip: tuple[float, float]
    shoulder: tuple[float, float]
    head_dir: float
    hand_l: tuple[float, float]
    hand_r: tuple[float, float]
    foot_l: tuple[float, float]
    foot_r: tuple[float, float]
    arm_bend: float = 1.0
    leg_bend: float = -1.0
    arm_bend_r: float | None = None
    leg_bend_r: float | None = None

    def lerp(self, other: "Targets", f: float) -> "Targets":
        def mix(a, b):
            return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)

        return Targets(
            hip=mix(self.hip, other.hip),
            shoulder=mix(self.shoulder, other.shoulder),
            head_dir=self.head_dir + (other.head_dir - self.head_dir) * f,
            hand_l=mix(self.hand_l, other.hand_l),
            hand_r=mix(self.hand_r, other.hand_r),
            foot_l=mix(self.foot_l, other.foot_l),
            foot_r=mix(self.foot_r, other.foot_r),
            arm_bend=self.arm_bend,
            leg_bend=self.leg_bend,
            arm_bend_r=self.arm_bend_r,
            leg_bend_r=self.leg_bend_r,
        )


def solve_targets(fig: Figure, t: Targets) -> dict[str, float]:
    """Turn world targets into absolute joint angles."""
    pose: dict[str, float] = {}
    pose["torso"] = math.atan2(t.shoulder[1] - t.hip[1], t.shoulder[0] - t.hip[0])
    pose["neck"] = t.head_dir
    pose["head"] = t.head_dir
    arm_right = t.arm_bend if t.arm_bend_r is None else t.arm_bend_r
    leg_right = t.leg_bend if t.leg_bend_r is None else t.leg_bend_r
    pose = fig.solve_arm(pose, "l", t.hand_l, bend=t.arm_bend, hip=t.hip)
    pose = fig.solve_arm(pose, "r", t.hand_r, bend=arm_right, hip=t.hip)
    pose = fig.solve_leg(pose, "l", t.foot_l, bend=t.leg_bend, hip=t.hip)
    pose = fig.solve_leg(pose, "r", t.foot_r, bend=leg_right, hip=t.hip)
    return pose


ARM = 135.0 + 125.0
LEG = 175.0 + 165.0
TORSO = 280.0


def pushup_targets(dip: float, floor: float = 1440.0) -> Targets:
    """dip 0 = arms straight, 1 = chest just above the floor."""
    foot = (172.0, floor - 8)
    lean = math.radians(-24.0)
    reach = LEG + TORSO
    neck_top = (foot[0] + reach * math.cos(lean), foot[1] + reach * math.sin(lean))
    neck = (neck_top[0], neck_top[1] + dip * 0.40 * ARM)
    dx, dy = neck[0] - foot[0], neck[1] - foot[1]
    span = math.hypot(dx, dy) or 1.0
    hip = (foot[0] + dx / span * LEG, foot[1] + dy / span * LEG)
    return Targets(
        hip=hip,
        shoulder=neck,
        head_dir=math.atan2(dy, dx) - 0.16 - 0.10 * dip,
        hand_l=(neck_top[0] - 6.0, floor),
        hand_r=(neck_top[0] - 46.0, floor + 10),
        foot_l=(foot[0] + 18, foot[1]),
        foot_r=(foot[0] - 18, foot[1] + 6),
        arm_bend=1.0,
        leg_bend=-1.0,
    )


def shift(joints, dx: float, dy: float = 0.0):
    """Translate a joint map, for framing after the pose is solved."""
    return {name: ((a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy))
            for name, (a, b) in joints.items()}


def bounds(fig: "Figure", joints, pad: float = 0.0):
    """Bounding box of a joint map, including head radius and stroke pad."""
    xs, ys = [], []
    for seg in fig._ordered():
        (sx, sy), (ex, ey) = joints[seg.name]
        if seg.kind == "circle":
            r = seg.length / 2 + seg.thickness / 2
            cx, cy = (sx + ex) / 2, (sy + ey) / 2
            xs += [cx - r, cx + r]
            ys += [cy - r, cy + r]
        else:
            r = seg.thickness / 2
            xs += [sx - r, ex + r]
            ys += [sy - r, ey + r]
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def centre_x(fig: "Figure", joints, width: float = 1080.0, margin: float = 70.0):
    """Shift that centres the figure horizontally inside `width`."""
    x0, _, x1, _ = bounds(fig, joints)
    return (width - (x1 - x0)) / 2 - x0


def transform(joints, scale: float = 1.0, origin=(540, 1500), offset=(0, 0)):
    """Scale a joint map about `origin` and shift it, for framing the shot."""
    ox, oy = origin
    dx, dy = offset

    def point(p):
        return ((p[0] - ox) * scale + ox + dx, (p[1] - oy) * scale + oy + dy)

    return {name: (point(a), point(b)) for name, (a, b) in joints.items()}


def squat_targets(depth: float, floor: float = 1440.0) -> Targets:
    """depth 0 = standing tall, 1 = thighs near parallel."""
    foot_x = 540.0
    hip_height = LEG * (1.0 - 0.40 * depth)
    lean = math.radians(-88.0 + 17.0 * depth)
    hip = (foot_x + 22.0 * depth, floor - hip_height)
    shoulder = (hip[0] + TORSO * math.cos(lean), hip[1] + TORSO * math.sin(lean))
    hand = (shoulder[0] + 0.10 * ARM + 0.62 * ARM * depth,
            shoulder[1] + 0.92 * ARM * (1.0 - 0.30 * depth))
    return Targets(
        hip=hip,
        shoulder=shoulder,
        head_dir=lean - 0.10,
        hand_l=(hand[0] + 14, hand[1]),
        hand_r=(hand[0] - 14, hand[1] + 8),
        foot_l=(foot_x + 52, floor),
        foot_r=(foot_x - 52, floor),
        arm_bend=1.0,
        leg_bend=-1.0,
    )


def squat_front_targets(depth: float, floor: float = 1440.0) -> Targets:
    """Front view squat: depth 0 stands tall, 1 is a deep squat.

    Knees track outward, arms swing out for balance, both legs stay visible,
    which is what makes a front view read better than a side view for a stick
    figure. Feet stay planted.
    """
    hip_height = LEG * (1.0 - 0.34 * depth)
    hip = (540.0, floor - hip_height)
    shoulder = (540.0, hip[1] - TORSO)
    hand_x = 540.0 + 0.58 * ARM + 0.30 * ARM * depth
    hand_y = shoulder[1] + 0.92 * ARM - 0.20 * ARM * depth
    return Targets(
        hip=hip,
        shoulder=shoulder,
        head_dir=-math.pi / 2,
        hand_l=(hand_x, hand_y),
        hand_r=(1080.0 - hand_x, hand_y + 6),
        foot_l=(540.0 + 72.0, floor),
        foot_r=(540.0 - 72.0, floor),
        arm_bend=1.0,
        leg_bend=-1.0,
        arm_bend_r=-1.0,
        leg_bend_r=1.0,
    )


def curl_targets(curl: float, floor: float = 1440.0) -> Targets:
    """Standing bicep curl, front view. curl 0 = arms hanging, 1 = fully curled."""
    hip = (540.0, floor - LEG)
    shoulder = (540.0, hip[1] - TORSO)
    elbow_x = 540.0 + 0.20 * ARM
    elbow_y = shoulder[1] + 0.55 * ARM
    hand_x = elbow_x + 0.06 * ARM + 0.14 * ARM * curl
    hand_y = elbow_y + 0.73 * ARM - 1.34 * ARM * curl
    return Targets(
        hip=hip,
        shoulder=shoulder,
        head_dir=-math.pi / 2,
        hand_l=(hand_x, hand_y),
        hand_r=(1080.0 - hand_x, hand_y),
        foot_l=(540.0 + 74.0, floor),
        foot_r=(540.0 - 74.0, floor),
        arm_bend=1.0,
        leg_bend=1.0,
        arm_bend_r=-1.0,
        leg_bend_r=-1.0,
    )


def _standing(floor: float):
    """Hip and shoulder for a figure standing on the floor line."""
    hip = (540.0, floor - LEG)
    return hip, (540.0, hip[1] - TORSO)


def press_targets(drive: float, floor: float = 1440.0) -> Targets:
    """Overhead press, front view. drive 0 = hands at the shoulders, 1 = locked out."""
    hip, shoulder = _standing(floor)
    d = max(0.0, min(1.0, drive))
    y = shoulder[1] - (0.30 + 0.78 * d) * ARM
    spread = 0.34 + 0.12 * d
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(540.0 - spread * ARM, y), hand_r=(540.0 + spread * ARM, y),
                   foot_l=(540.0 + 74.0, floor), foot_r=(540.0 - 74.0, floor),
                   arm_bend=1.0, leg_bend=1.0, arm_bend_r=-1.0, leg_bend_r=-1.0)


def stretch_targets(reach: float, floor: float = 1440.0) -> Targets:
    """Standing reach, arms wide and high."""
    hip, shoulder = _standing(floor)
    y = shoulder[1] - (0.55 + 0.30 * max(0.0, min(1.0, reach))) * ARM
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(540.0 - 0.55 * ARM, y), hand_r=(540.0 + 0.55 * ARM, y),
                   foot_l=(540.0 + 74.0, floor), foot_r=(540.0 - 74.0, floor),
                   arm_bend=1.0, leg_bend=1.0, arm_bend_r=-1.0, leg_bend_r=-1.0)


def row_targets(pull: float, floor: float = 1440.0) -> Targets:
    """Bent-over row: torso forward, hands travel from the floor to the ribs."""
    hip = (560.0, floor - 0.88 * LEG)
    shoulder = (hip[0] + 0.62 * TORSO, hip[1] - 0.78 * TORSO)
    low = floor - 0.22 * ARM
    high = shoulder[1] + 0.42 * ARM
    y = low + (high - low) * max(0.0, min(1.0, pull))
    return Targets(hip=hip, shoulder=shoulder, head_dir=-0.28,
                   hand_l=(shoulder[0] - 14.0, y), hand_r=(shoulder[0] + 26.0, y + 8.0),
                   foot_l=(hip[0] - 40.0, floor), foot_r=(hip[0] + 40.0, floor),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def hinge_targets(bend: float, floor: float = 1440.0) -> Targets:
    """Deadlift hinge: hips back, chest down, arms hanging."""
    hip = (600.0, floor - 0.86 * LEG)
    shoulder = (hip[0] + 0.66 * TORSO, hip[1] - 0.75 * TORSO)
    y = floor - 0.10 * ARM - 0.18 * ARM * max(0.0, min(1.0, bend))
    return Targets(hip=hip, shoulder=shoulder, head_dir=-0.18,
                   hand_l=(shoulder[0] + 10.0, y), hand_r=(shoulder[0] + 46.0, y),
                   foot_l=(hip[0] - 46.0, floor), foot_r=(hip[0] + 34.0, floor),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def lunge_targets(depth: float, floor: float = 1440.0) -> Targets:
    """Split stance: front knee forward, back leg long."""
    drop = 0.20 * LEG * max(0.0, min(1.0, depth))
    hip = (540.0, floor - 0.80 * LEG + drop)
    shoulder = (540.0, hip[1] - TORSO)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(540.0 - 40.0, hip[1] - 30.0), hand_r=(540.0 + 40.0, hip[1] - 30.0),
                   foot_l=(540.0 + 0.34 * LEG, floor), foot_r=(540.0 - 0.40 * LEG, floor - 22.0),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=-1.0, leg_bend_r=-1.0)


def run_targets(stride: float, floor: float = 1440.0) -> Targets:
    """Mid-stride: front foot planted, back foot lifted."""
    s = max(0.0, min(1.0, stride))
    hip = (540.0, floor - 0.84 * LEG)
    shoulder = (540.0 + 22.0, hip[1] - TORSO)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-1.45,
                   hand_l=(540.0 + 0.42 * ARM, hip[1] - 0.34 * ARM),
                   hand_r=(540.0 - 0.34 * ARM, hip[1] - 0.20 * ARM),
                   foot_l=(540.0 + 0.50 * LEG, floor),
                   foot_r=(540.0 - 0.44 * LEG, floor - 40.0 - 60.0 * s),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def lateral_raise_targets(lift: float, floor: float = 1440.0) -> Targets:
    """Front view: arms straight out to the sides, hands at shoulder height."""
    hip, shoulder = _standing(floor)
    y = shoulder[1] + 0.30 * ARM - 0.34 * ARM * _clamp(lift)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(540.0 - 0.94 * ARM, y), hand_r=(540.0 + 0.94 * ARM, y),
                   foot_l=(540.0 + 70.0, floor), foot_r=(540.0 - 70.0, floor),
                   arm_bend=1.0, leg_bend=1.0, arm_bend_r=-1.0, leg_bend_r=-1.0)


def front_raise_targets(lift: float, floor: float = 1440.0) -> Targets:
    """Side view: both arms straight forward at shoulder height."""
    hip = (520.0, floor - LEG)
    shoulder = (520.0, hip[1] - TORSO)
    reach = 0.40 + 0.54 * _clamp(lift)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(520.0 + reach * ARM, shoulder[1] + 16.0),
                   hand_r=(520.0 + reach * ARM, shoulder[1] + 44.0),
                   foot_l=(560.0, floor), foot_r=(496.0, floor),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def tricep_dip_targets(depth: float, floor: float = 1440.0) -> Targets:
    """Side view: hands behind at hip height, knees bent forward, chest up."""
    d = _clamp(depth)
    hip = (560.0, floor - 0.46 * LEG + 0.10 * LEG * d)
    shoulder = (hip[0] - 26.0, hip[1] - TORSO)
    hand_y = hip[1] - 62.0 - 26.0 * d
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(hip[0] - 132.0, hand_y), hand_r=(hip[0] - 96.0, hand_y + 14.0),
                   foot_l=(hip[0] + 0.52 * LEG, floor), foot_r=(hip[0] + 0.42 * LEG, floor),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def jumping_jack_targets(open_: float, floor: float = 1440.0) -> Targets:
    """Front view: arms up in a V, feet wide apart."""
    o = _clamp(open_)
    hip = (540.0, floor - 0.90 * LEG)
    shoulder = (540.0, hip[1] - TORSO)
    hand_y = shoulder[1] + 0.34 * ARM - (0.34 + 0.72) * ARM * o
    hand_x = 0.20 * ARM + 0.10 * ARM * o
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(540.0 - hand_x, hand_y), hand_r=(540.0 + hand_x, hand_y),
                   foot_l=(540.0 + 0.22 * LEG + 0.18 * LEG * o, floor),
                   foot_r=(540.0 - 0.22 * LEG - 0.18 * LEG * o, floor),
                   arm_bend=1.0, leg_bend=1.0, arm_bend_r=-1.0, leg_bend_r=-1.0)


def tuck_jump_targets(height: float, floor: float = 1440.0) -> Targets:
    """Airborne: knees tucked up, arms overhead."""
    h = _clamp(height)
    hip = (540.0, floor - (0.64 + 0.08 * h) * LEG)
    shoulder = (540.0, hip[1] - TORSO)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(540.0 - 0.34 * ARM, shoulder[1] - 0.90 * ARM),
                   hand_r=(540.0 + 0.34 * ARM, shoulder[1] - 0.90 * ARM),
                   foot_l=(540.0 + 0.34 * LEG, hip[1] + 0.22 * LEG),
                   foot_r=(540.0 + 0.16 * LEG, hip[1] + 0.32 * LEG),
                   arm_bend=1.0, leg_bend=1.0, arm_bend_r=-1.0, leg_bend_r=1.0)


def kick_targets(extend: float, floor: float = 1440.0) -> Targets:
    """Side view: standing leg planted, other leg kicked forward."""
    e = _clamp(extend)
    hip = (520.0, floor - 0.88 * LEG)
    shoulder = (520.0, hip[1] - TORSO)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(520.0 - 0.52 * ARM, shoulder[1] + 0.34 * ARM),
                   hand_r=(520.0 + 0.62 * ARM, shoulder[1] + 0.10 * ARM),
                   foot_l=(520.0 + 0.10 * LEG + 0.78 * LEG * e, hip[1] - 0.06 * LEG * e),
                   foot_r=(500.0, floor),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def punch_targets(reach: float, floor: float = 1440.0) -> Targets:
    """Side view: one arm straight out at shoulder height, the other in guard."""
    r = _clamp(reach)
    hip = (500.0, floor - 0.86 * LEG)
    shoulder = (516.0, hip[1] - TORSO)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(516.0 + (0.42 + 0.52 * r) * ARM, shoulder[1] + 10.0),
                   hand_r=(516.0 - 0.10 * ARM, shoulder[1] + 0.34 * ARM),
                   foot_l=(560.0, floor), foot_r=(452.0, floor),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def side_bend_targets(lean: float, floor: float = 1440.0) -> Targets:
    """Front view: torso bent to one side, top arm overhead, other arm down."""
    a = math.radians(-90.0 + 22.0 * _clamp(lean))
    hip = (540.0, floor - LEG)
    shoulder = (hip[0] + TORSO * math.cos(a), hip[1] + TORSO * math.sin(a))
    return Targets(hip=hip, shoulder=shoulder, head_dir=a,
                   hand_l=(shoulder[0] + 0.92 * ARM * math.cos(a + 0.22),
                           shoulder[1] + 0.92 * ARM * math.sin(a + 0.22)),
                   hand_r=(540.0 - 0.34 * ARM, hip[1] - 0.34 * ARM),
                   foot_l=(540.0 + 74.0, floor), foot_r=(540.0 - 74.0, floor),
                   arm_bend=1.0, leg_bend=1.0, arm_bend_r=-1.0, leg_bend_r=-1.0)


def side_lunge_targets(depth: float, floor: float = 1440.0) -> Targets:
    """Front view: wide stance, hips shifted over one bent leg."""
    d = _clamp(depth)
    hip = (540.0 + 0.16 * LEG * d, floor - 0.78 * LEG + 0.10 * LEG * d)
    shoulder = (hip[0], hip[1] - TORSO)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(hip[0] + 0.22 * ARM, shoulder[1] + 0.40 * ARM),
                   hand_r=(hip[0] - 0.22 * ARM, shoulder[1] + 0.44 * ARM),
                   foot_l=(540.0 + 0.50 * LEG, floor), foot_r=(540.0 - 0.50 * LEG, floor),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def reverse_lunge_targets(depth: float, floor: float = 1440.0) -> Targets:
    """Side view: front knee bent, back leg reaching behind with the knee low."""
    d = _clamp(depth)
    hip = (540.0, floor - 0.76 * LEG + 0.10 * LEG * d)
    shoulder = (540.0, hip[1] - TORSO)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(540.0 + 44.0, hip[1] - 26.0),
                   hand_r=(540.0 - 44.0, hip[1] - 16.0),
                   foot_l=(540.0 + 0.42 * LEG, floor),
                   foot_r=(540.0 - 0.50 * LEG, floor - 0.16 * LEG),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def sumo_squat_targets(depth: float, floor: float = 1440.0) -> Targets:
    """Front view: very wide stance, deep squat, hands together at the chest."""
    d = _clamp(depth)
    hip = (540.0, floor - LEG * (1.0 - 0.44 * d))
    shoulder = (540.0, hip[1] - TORSO)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(556.0, shoulder[1] + 0.44 * ARM),
                   hand_r=(524.0, shoulder[1] + 0.44 * ARM),
                   foot_l=(540.0 + 0.56 * LEG, floor), foot_r=(540.0 - 0.56 * LEG, floor),
                   arm_bend=1.0, leg_bend=1.0, arm_bend_r=-1.0, leg_bend_r=-1.0)


def pistol_squat_targets(depth: float, floor: float = 1440.0) -> Targets:
    """Side view: squatting on one leg, the other held out in front."""
    d = _clamp(depth)
    hip = (560.0, floor - LEG * (0.86 - 0.36 * d))
    shoulder = (560.0, hip[1] - TORSO)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(560.0 + 0.52 * ARM, shoulder[1] + 0.50 * ARM),
                   hand_r=(560.0 + 0.42 * ARM, shoulder[1] + 0.58 * ARM),
                   foot_l=(560.0 + 0.90 * LEG, hip[1] + 0.28 * LEG),
                   foot_r=(560.0 - 24.0, floor),
                   arm_bend=1.0, leg_bend=1.0, arm_bend_r=-1.0, leg_bend_r=-1.0)


def single_leg_hinge_targets(bend: float, floor: float = 1440.0) -> Targets:
    """Side view: torso folded forward, one leg reaching straight back."""
    b = _clamp(bend)
    hip = (560.0, floor - 0.82 * LEG)
    a = math.radians(6.0 + 10.0 * b)
    shoulder = (hip[0] + TORSO * math.cos(a), hip[1] + TORSO * math.sin(a))
    return Targets(hip=hip, shoulder=shoulder, head_dir=a - 0.10,
                   hand_l=(shoulder[0] + 16.0, floor - 18.0),
                   hand_r=(shoulder[0] + 52.0, floor - 6.0),
                   foot_l=(hip[0] - 0.94 * LEG, hip[1] - 0.16 * LEG),
                   foot_r=(hip[0] - 18.0, floor),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def skater_targets(push: float, floor: float = 1440.0) -> Targets:
    """Side view: weight on one leg, the other swept back, arms swinging."""
    p = _clamp(push)
    hip = (540.0, floor - 0.82 * LEG)
    shoulder = (540.0 + 26.0, hip[1] - TORSO)
    return Targets(hip=hip, shoulder=shoulder, head_dir=-1.42,
                   hand_l=(540.0 + 0.56 * ARM, hip[1] - 0.22 * ARM),
                   hand_r=(540.0 - 0.48 * ARM, hip[1] - 0.02 * ARM),
                   foot_l=(540.0 + 0.58 * LEG, floor),
                   foot_r=(540.0 - 0.66 * LEG - 0.14 * LEG * p, floor - 0.26 * LEG),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def sprint_start_targets(drive: float, floor: float = 1440.0) -> Targets:
    """Side view: crouched at the line, hands down, one leg reaching back."""
    d = _clamp(drive)
    hip = (430.0, floor - 0.56 * LEG)
    a = math.radians(-12.0)
    shoulder = (hip[0] + TORSO * math.cos(a), hip[1] + TORSO * math.sin(a))
    return Targets(hip=hip, shoulder=shoulder, head_dir=a - 0.20,
                   hand_l=(shoulder[0] + 40.0, floor),
                   hand_r=(shoulder[0] + 74.0, floor - 10.0),
                   foot_l=(hip[0] + 0.62 * LEG, floor),
                   foot_r=(hip[0] - 0.52 * LEG - 0.10 * LEG * d, floor - 26.0),
                   arm_bend=1.0, leg_bend=-1.0, arm_bend_r=1.0, leg_bend_r=-1.0)


def wood_chop_targets(drive: float, floor: float = 1440.0) -> Targets:
    """Front view: both arms swung up and across to one side."""
    d = _clamp(drive)
    hip = (540.0, floor - 0.94 * LEG)
    shoulder = (540.0, hip[1] - TORSO)
    x = shoulder[0] + 0.46 * ARM + 0.26 * ARM * d
    y = shoulder[1] - 0.26 * ARM - 0.40 * ARM * d
    return Targets(hip=hip, shoulder=shoulder, head_dir=-math.pi / 2,
                   hand_l=(x, y), hand_r=(x + 16.0, y + 26.0),
                   foot_l=(540.0 + 76.0, floor), foot_r=(540.0 - 76.0, floor),
                   arm_bend=1.0, leg_bend=1.0, arm_bend_r=-1.0, leg_bend_r=-1.0)
