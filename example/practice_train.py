"""Tune the starter's aiming gain using only the player's changing screen."""

import json

from compete import policy, target
from sdk import Practice, freeze, metric

gain = 0.5
# Save a usable model before paying the time cost of starting a practice world.
freeze(json.dumps({"gain": gain}).encode())
game = Practice()
frame = game.reset()
for step in range(100):
    obs = frame["observation"]
    mark = target(obs["view"])
    if mark:
        x, y, _ = mark
        error = (x * x + y * y) ** 0.5
        gain += 0.05 * (1 - gain) * min(1, (error / 3) ** 2)
        metric(error=error, gain=gain, step=step)
        freeze(json.dumps({"gain": gain}).encode())
    frame = game.step(policy(obs, gain))
    if frame["done"]:
        metric(win=int(frame["result"] == "win"), step=step + 1)
        break
