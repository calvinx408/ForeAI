"""Coaching from fixed golf rules: finds the biggest problem in one shot's numbers.

Every fault, cause, and fix is written here, so the advice can't contradict the numbers.
desktop/diagnosis.go must give the same answers; tests/diagnosis_cases.json checks both.

The ranges are broad, chosen by hand for amateur golfers, and not fitted to data. Directions
assume a right-handed golfer. Positive side, start, axis, and path values are to the right.
"""

from __future__ import annotations

import math
from typing import Any, NamedTuple

Shot = dict[str, float | None]


class ClubRange(NamedTuple):
    launch_low: float
    launch_high: float
    spin_low: float
    spin_high: float
    smash_low: float


CLUB_RANGES = {
    "Driver": ClubRange(10, 17, 1800, 3200, 1.40),
    "3 Wood": ClubRange(9, 17, 2500, 4800, 1.37),
    "5 Wood": ClubRange(10, 19, 2800, 5500, 1.35),
    "3 Hybrid": ClubRange(10, 19, 2800, 5500, 1.34),
    "4 Hybrid": ClubRange(11, 20, 3000, 6000, 1.33),
    "5 Hybrid": ClubRange(12, 21, 3200, 6300, 1.32),
    "4 Iron": ClubRange(10, 19, 3000, 6000, 1.31),
    "5 Iron": ClubRange(11, 20, 3300, 6500, 1.29),
    "6 Iron": ClubRange(12, 22, 3600, 7000, 1.27),
    "7 Iron": ClubRange(14, 24, 4000, 8000, 1.24),
    "8 Iron": ClubRange(16, 27, 4700, 9000, 1.20),
    "9 Iron": ClubRange(18, 30, 5300, 9800, 1.15),
    "Pitching Wedge": ClubRange(20, 34, 5600, 10500, 1.07),
    "Gap Wedge": ClubRange(22, 37, 5600, 11000, 1.00),
    "Sand Wedge": ClubRange(23, 40, 5500, 11500, 0.90),
    "Lob Wedge": ClubRange(25, 45, 5000, 12000, 0.80),
}

MISS_DEGREES = 4.0  # About 10 yards offline at 150.
AXIS_DEGREES = 10.0
PATH_DEGREES = 4.0
MAX_SMASH = 1.55  # Higher readings are measuring errors, so they aren't judged.

WEAKER_GRIP = (
    "Turn both hands slightly toward the target on the grip. Look down and check that you see "
    "about two knuckles on your left hand. The ball should curve less to the left."
)
STRONGER_GRIP = (
    "Turn both hands slightly away from the target on the grip. Look down and check that you see "
    "two to three knuckles on your left hand. The ball should curve less to the right."
)
PATH_LESS_RIGHT = (
    "Swing the club toward the target after the ball, not out to the right. Set a headcover just "
    "outside and ahead of the ball, and miss it as you swing through. Feel your chest keep turning "
    "until it faces the target."
)
PATH_LESS_LEFT = (
    "Swing the club down from closer to your body. Set a headcover just outside and behind the "
    "ball, and miss it on the way down. Feel your arms drop before your chest turns."
)
HANDS_AHEAD = (
    "Lower the loft at impact by having your hands slightly ahead of the ball when you hit it. "
    "Make slow half swings and stop just after impact. The grip should be closer to the target "
    "than the clubhead."
)
BALL_FORWARD = (
    "Move the ball about one ball-width closer to the target in your stance. Keep the rest of "
    "your setup the same. The ball should come off a little higher."
)
BALL_FORWARD_SHALLOW = (
    "Move the ball about one ball-width closer to the target in your stance. Keep the rest of "
    "your setup the same. The club should brush the ground after the ball and take a thinner divot."
)
BALL_MIDDLE = (
    "Play the ball near the middle of your stance. Put slightly more weight on your front foot. "
    "Brush the ground just after the ball, not before it."
)
DRIVER_BALL_FORWARD = (
    "Move the ball forward so it lines up with the inside of your front heel. Tilt your shoulders "
    "so the front one is slightly higher. Feel the club sweep up through the ball."
)
TEE_HIGHER = (
    "Tee the ball a little higher, so about half of it sits above the driver. Keep your normal "
    "swing. Try to sweep the ball off the tee without touching the ground."
)
CENTER_TEMPO = (
    "Slow your tempo to about three-quarter speed until you find the middle of the face. Count "
    "one-two going back and three coming down. Hold your finish until the ball lands."
)
GOOD_TEMPO = (
    "Keep the same smooth tempo on every swing. Count one-two going back and three coming down. "
    "Hit five balls that way and compare how far each one carries."
)


class Finding(NamedTuple):
    severity: float  # 1 is just worth mentioning; the highest wins.
    fault: str
    cause: str
    fix_type: str
    fix: str


def _with_article(club: str) -> str:
    return f"an {club}" if club.startswith("8") else f"a {club}"


def _side(value: float) -> str:
    return "right" if value > 0 else "left"


def _direction(shot: Shot) -> Finding | None:
    side, carry = shot.get("carry_side"), shot.get("carry_distance")
    start, axis, path = shot.get("start_direction"), shot.get("spin_axis"), shot.get("club_path")
    if side is not None and carry is not None and carry > 0:
        miss = math.degrees(math.atan2(side, carry))
        severity = abs(miss) / MISS_DEGREES
        finished = f"The ball finished {abs(side):.0f} yards {_side(side)} of target."
        starts_it = start is not None and start * miss > 0 and abs(start) >= abs(miss - start)
    elif axis is not None:
        miss, severity = axis, abs(axis) / AXIS_DEGREES
        finished = f"The ball's spin was tilted {abs(axis):.0f} degrees to the {_side(axis)}."
        starts_it = False
    else:
        return None
    if severity < 1:
        return None

    way = _side(miss)
    right = miss > 0
    if starts_it:
        fault = f"The ball is starting too far {way}."
        cause = (
            f"{finished} It started {abs(start):.1f} degrees {way}. A ball starts mostly where the "
            f"clubface points, so the face was probably aimed {way} of target at impact."
        )
        path_adds = path is not None and path * miss > 0 and abs(path) > PATH_DEGREES
        if path_adds:
            cause += f" The club was also swinging {abs(path):.1f} degrees to the {way}."
            return Finding(severity, fault, cause, "club path", PATH_LESS_RIGHT if right else PATH_LESS_LEFT)
        return Finding(severity, fault, cause, "grip", STRONGER_GRIP if right else WEAKER_GRIP)

    fault = f"The ball is curving too far {way}."
    relation = "open to the swing path, meaning it pointed right of it" if right else (
        "closed to the swing path, meaning it pointed left of it")
    cause = f"{finished} A curve to the {way} usually means the clubface was {relation}."
    # A path the opposite way from the curve is what widens the gap between face and path.
    if path is not None and path * miss < 0 and abs(path) > PATH_DEGREES:
        cause += f" The club was swinging {abs(path):.1f} degrees to the {_side(path)}, which adds to that curve."
        return Finding(severity, fault, cause, "club path", PATH_LESS_LEFT if right else PATH_LESS_RIGHT)
    return Finding(severity, fault, cause, "grip", STRONGER_GRIP if right else WEAKER_GRIP)


def _smash(shot: Shot) -> float | None:
    ball, club = shot.get("ball_speed"), shot.get("club_speed")
    if ball is None or not club or club <= 0 or ball / club > MAX_SMASH:
        return None
    return ball / club


def _contact(shot: Shot, club: str, limits: ClubRange) -> Finding | None:
    smash = _smash(shot)
    if smash is None or smash >= limits.smash_low:
        return None
    return Finding(
        1 + (limits.smash_low - smash) / 0.08,
        "You're losing ball speed at impact.",
        f"The ball left at {smash:.2f} times your club speed, and at least {limits.smash_low:.2f} is "
        f"normal for {_with_article(club)}. That usually means the ball missed the middle of the clubface.",
        "tempo",
        CENTER_TEMPO,
    )


def _attack(shot: Shot, club: str) -> Finding | None:
    attack = shot.get("angle_of_attack")
    if attack is None:
        return None
    if club == "Driver":
        if attack >= -3:
            return None
        return Finding(
            1 + (-3 - attack) / 3,
            "You're hitting down on your driver.",
            f"The club was moving down {-attack:.1f} degrees at impact. With a driver, that adds spin "
            "and costs distance.",
            "ball position",
            DRIVER_BALL_FORWARD,
        )
    if attack < -9:
        return Finding(
            1 + (-9 - attack) / 3,
            "Your swing is coming down too steeply.",
            f"The club was moving down {-attack:.1f} degrees at impact. That steep a hit makes clean "
            "contact harder and adds spin.",
            "ball position",
            BALL_FORWARD_SHALLOW,
        )
    if attack > 2 and "Wood" not in club and "Hybrid" not in club:
        return Finding(
            1 + (attack - 2) / 2,
            f"You're hitting up on your {club}.",
            f"The club was moving up {attack:.1f} degrees at impact. Hitting up with this club often "
            "leads to thin or heavy shots.",
            "ball position",
            BALL_MIDDLE,
        )
    return None


def _launch(shot: Shot, club: str, limits: ClubRange) -> Finding | None:
    launch = shot.get("launch_angle")
    if launch is None:
        return None
    normal = f"{limits.launch_low:.0f} to {limits.launch_high:.0f} is normal for {_with_article(club)}"
    if launch < limits.launch_low:
        driver = club == "Driver"
        return Finding(
            1 + (limits.launch_low - launch) / 3,
            "The ball is coming off too low.",
            f"It launched at {launch:.1f} degrees, and {normal}. That usually means too little loft "
            "on the clubface at impact, or a strike low on the face.",
            "tee height" if driver else "ball position",
            TEE_HIGHER if driver else BALL_FORWARD,
        )
    if launch > limits.launch_high:
        return Finding(
            1 + (launch - limits.launch_high) / 4,
            "The ball is coming off too high.",
            f"It launched at {launch:.1f} degrees, and {normal}. That usually means extra loft on the "
            "clubface at impact, which costs distance.",
            "dynamic loft",
            HANDS_AHEAD,
        )
    return None


def _spin(shot: Shot, club: str, limits: ClubRange) -> Finding | None:
    spin, attack = shot.get("spin_rate"), shot.get("angle_of_attack")
    if spin is None:
        return None
    normal = f"{limits.spin_low:.0f} to {limits.spin_high:.0f} is normal for {_with_article(club)}"
    if spin > limits.spin_high:
        severity = 1 + (spin - limits.spin_high) / (0.15 * limits.spin_high)
        fault = "The ball is spinning too much."
        cause = f"It spun at {spin:.0f} rpm, and {normal}. Extra spin makes the ball climb and costs distance."
        if club == "Driver":
            if attack is not None and attack < 0:
                cause += " Hitting down on the ball adds spin."
                return Finding(severity, fault, cause, "ball position", DRIVER_BALL_FORWARD)
            cause += " A strike low on the face often adds spin."
            return Finding(severity, fault, cause, "tee height", TEE_HIGHER)
        if attack is not None and attack < -6:
            cause += f" The club was moving down {-attack:.1f} degrees, which adds spin."
            return Finding(severity, fault, cause, "ball position", BALL_FORWARD_SHALLOW)
        cause += " Too much loft on the clubface at impact is a common reason."
        return Finding(severity, fault, cause, "dynamic loft", HANDS_AHEAD)
    if spin < limits.spin_low:
        severity = 1 + (limits.spin_low - spin) / (0.2 * limits.spin_low)
        if club == "Driver":
            return Finding(
                severity,
                "The ball isn't spinning enough to stay in the air.",
                f"It spun at {spin:.0f} rpm, and {normal}. A strike high on the face often lowers spin.",
                "tempo",
                CENTER_TEMPO,
            )
        return Finding(
            severity,
            "The ball isn't spinning enough to stop well.",
            f"It spun at {spin:.0f} rpm, and {normal}. That often means the club hit the ground or "
            "caught grass before the ball.",
            "ball position",
            BALL_MIDDLE,
        )
    return None


def _good(shot: Shot, club: str) -> dict[str, Any]:
    parts = []
    side, launch, spin = shot.get("carry_side"), shot.get("launch_angle"), shot.get("spin_rate")
    if side is not None:
        parts.append(f"it finished {abs(side):.0f} yards {_side(side)}" if abs(side) >= 0.5 else "it finished on line")
    if launch is not None:
        parts.append(f"launched at {launch:.1f} degrees")
    if spin is not None:
        parts.append(f"spun at {spin:.0f} rpm")
    return {
        "fault": f"Already in a good range for your {club}.",
        "cause": f"Nothing stands out as a problem: {', '.join(parts)}.",
        "fix_type": "tempo",
        "fix": GOOD_TEMPO,
        "good_range": True,
        "next_gain": "A repeatable tempo makes your distances more consistent.",
    }


def diagnose(shot: Shot, club: str) -> dict[str, Any] | None:
    """The one thing to work on for this shot, or None if there are too few numbers to judge."""
    limits = CLUB_RANGES[club]
    has_direction = (
        shot.get("carry_side") is not None and bool(shot.get("carry_distance"))
    ) or shot.get("spin_axis") is not None
    checks = [
        has_direction, _smash(shot) is not None, shot.get("angle_of_attack") is not None,
        shot.get("launch_angle") is not None, shot.get("spin_rate") is not None,
    ]
    if sum(checks) < 2 or (shot.get("launch_angle") is None and shot.get("spin_rate") is None):
        return None
    findings = [
        _direction(shot), _contact(shot, club, limits), _attack(shot, club),
        _launch(shot, club, limits), _spin(shot, club, limits),
    ]
    worst = max((f for f in findings if f), key=lambda f: f.severity, default=None)
    if worst is None:
        return _good(shot, club)
    return {
        "fault": worst.fault,
        "cause": worst.cause,
        "fix_type": worst.fix_type,
        "fix": worst.fix,
        "good_range": False,
        "next_gain": "",
    }


def _within(name: str, text: str, value: float, low: float, high: float, normal: str) -> str:
    if value < low:
        return f"{name} was {text}, which is low: {normal}."
    if value > high:
        return f"{name} was {text}, which is high: {normal}."
    return f"{name} was {text}, which is normal: {normal}. It is not a problem."


def shot_facts(shot: dict[str, float | None], club: str) -> str:
    """The shot in plain words, for the question model, which gets the golf wrong from raw numbers."""
    facts: list[str] = []
    start, axis = shot.get("start_direction"), shot.get("spin_axis")
    side, path = shot.get("carry_side"), shot.get("club_path")
    if start is not None:
        if abs(start) < 1:
            facts.append("The ball started almost straight at the target.")
        else:
            facts.append(f"The ball started {abs(start):.1f} degrees {_side(start)} of target, so the clubface pointed roughly that way at impact.")
    if axis is not None:
        if abs(axis) < 2:
            facts.append("The ball flew almost straight, with very little curve, so the clubface and swing path nearly matched.")
        elif axis > 0:
            facts.append("The ball curved right, so the clubface was open to the swing path, meaning it pointed right of the path. To curve it less, the face should be a little more closed, for example with a slightly stronger grip.")
        else:
            facts.append("The ball curved left, so the clubface was closed to the swing path, meaning it pointed left of the path. To curve it less, the face should be a little less closed, for example with a slightly weaker grip.")
    if side is not None:
        facts.append(f"The ball landed {abs(side):.0f} yards {_side(side)} of the target line." if abs(side) >= 0.5 else "The ball landed on the target line.")
    if path is not None:
        facts.append(f"The club was swinging {abs(path):.1f} degrees to the {_side(path)}." if abs(path) >= 1 else "The club was swinging almost straight at the target.")
    limits = CLUB_RANGES.get(club)
    if limits is None:
        return "\n".join(f"- {fact}" for fact in facts)
    launch, spin, attack, smash = shot.get("launch_angle"), shot.get("spin_rate"), shot.get("angle_of_attack"), _smash(shot)
    if launch is not None:
        facts.append(_within("Launch angle", f"{launch:.1f} degrees", launch, limits.launch_low, limits.launch_high,
                             f"{limits.launch_low:.0f} to {limits.launch_high:.0f} is normal for {_with_article(club)}"))
    if spin is not None:
        facts.append(_within("Spin", f"{spin:.0f} rpm", spin, limits.spin_low, limits.spin_high,
                             f"{limits.spin_low:.0f} to {limits.spin_high:.0f} is normal for {_with_article(club)}"))
    if smash is not None:
        if smash < limits.smash_low:
            facts.append(f"Ball speed was {smash:.2f} times club speed, which is low: at least {limits.smash_low:.2f} is normal for {_with_article(club)}. The ball probably missed the middle of the face.")
        else:
            facts.append(f"Ball speed was {smash:.2f} times club speed, which is normal for {_with_article(club)}. It is not a problem.")
    if attack is not None:
        moving = f"The club was moving {'down' if attack < 0 else 'up'} {abs(attack):.1f} degrees at impact"
        if _attack(shot, club) is None:
            facts.append(f"{moving}, which is fine for {_with_article(club)}.")
        else:
            facts.append(f"{moving}, which is too {'steep' if attack < 0 else 'much upward'} for {_with_article(club)}.")
    return "\n".join(f"- {fact}" for fact in facts)
