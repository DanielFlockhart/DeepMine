"""A basic melee policy that aims from the same screen used in practice."""

import json
import math
import os
from pathlib import Path

from sdk import serve


def target(view):
    pixels = [(x, y) for y, row in enumerate(view) for x, mark in enumerate(row) if mark == "P"]
    if not pixels:
        return None
    top, bottom = pixels[0][1], pixels[-1][1]
    # Aim just below the highest visible point, even if the legs are off screen.
    x = sum(x for x, _ in pixels) / len(pixels)
    y = top + min(3, (bottom - top) / 3)
    return x - 16, y - 9, bottom - top + 1


def policy(obs, gain, direction=1):
    if obs["screen"] == "inventory":
        return {"inventory": True}
    mark = target(obs["view"])
    if mark is None:
        return {"mouseX": 80 * direction}
    x, y, height = mark

    def aim(offset):
        return round(gain * math.degrees(math.atan(offset / 17)) / 0.15)

    return {
        "forward": int(height < 11),
        "sprint": height < 7,
        "mouseX": aim(x),
        "mouseY": aim(y),
        "attack": height >= 8 and obs["hud"]["charged"],
    }


if __name__ == "__main__":
    gain = json.loads(Path("/model").read_bytes())["gain"]
    direction = int(os.getenv("DIRECTION", "1"))
    serve(lambda obs: policy(obs, gain, direction))
