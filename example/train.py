"""Tiny, deliberately limited example. Estimate a tracking gain on synthetic targets."""

import json
import random
import time

from sdk import freeze, metric

rng = random.Random(7)
gain = 0.05
for epoch in range(30):
    losses = []
    for _ in range(100):
        error = rng.uniform(-1, 1)
        gradient = (gain * error - error) * error
        gain -= 0.004 * gradient
        losses.append(gradient**2)
    metric(loss=sum(losses) / len(losses), gain=gain)
    freeze(json.dumps(dict(gain=gain)).encode())
    time.sleep(0.05)
