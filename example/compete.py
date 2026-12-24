import json
import math
import os
from pathlib import Path

from sdk import serve


def policy(obs):
    me = obs["self"]
    target = next((e for e in obs["visible"] if e["type"] == "player"), None)
    if not target:
        return dict(yaw=15)
    x, y, z = [a - b for a, b in zip(target["pos"], me["pos"])]
    distance = math.hypot(x, z)
    turn = (math.degrees(math.atan2(-x, z)) - me["yaw"] + 180) % 360 - 180
    pitch = -math.degrees(math.atan2(y - 0.3, distance)) - me["pitch"]

    def clamp(x):
        return min(90, max(-90, x * gain))

    return dict(
        forward=int(distance > 1.6),
        sprint=True,
        yaw=clamp(turn),
        pitch=clamp(pitch),
        attack=distance < 3 and me["cooldown"] > 0.92,
        strafe=0.25 * direction,
    )


if __name__ == "__main__":
    gain = json.loads(Path("/model").read_bytes())["gain"]
    direction = int(os.getenv("DIRECTION", "1"))
    serve(policy)
