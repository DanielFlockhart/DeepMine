"""Learn a turning gain from a real Minecraft episode. Allow time for server startup."""

import json
import math

from sdk import Practice, freeze, metric

game = Practice()
gain = 0.5
freeze(json.dumps({"gain": gain}).encode())
frame = game.reset()
for step in range(100):
    obs = frame["observations"][0]
    me = obs["self"]
    enemy = next((e for e in obs["visible"] if e["type"] == "player"), None)
    yaw = 15
    if enemy:
        x, _, z = [a - b for a, b in zip(enemy["pos"], me["pos"])]
        error = (math.degrees(math.atan2(-x, z)) - me["yaw"] + 180) % 360 - 180
        yaw = max(-90, min(90, gain * error))
        gain += 0.05 * (1 - gain) * min(1, (error / 10) ** 2)
        metric(error=abs(error), gain=gain, step=step)
        freeze(json.dumps({"gain": gain}).encode())
    frame = game.step({"yaw": yaw, "forward": 0.5}, {"strafe": 0.5})
    if not all(frame["alive"]):
        break
