"""Watch a private live duel in a signed-in Java client and record server-side evidence."""

import argparse
import json
import math
import os
from contextlib import closing
from datetime import datetime, timezone

from .game import Action, Game
from .rules import presets
from .store import ROOT


def decide(obs, scenario):
    me = obs["self"]
    target = next((e for e in obs["visible"] if e["type"] == "player"), None)
    if not target:
        return Action(yaw=12).checked(scenario)
    x, _, z = [a - b for a, b in zip(target["pos"], me["pos"])]
    distance = math.hypot(x, z)
    yaw = (math.degrees(math.atan2(-x, z)) - me["yaw"] + 180) % 360 - 180
    return Action(
        forward=float(distance > 1.9),
        yaw=max(-90, min(90, yaw)),
        attack=distance < 2.9 and me["cooldown"] > 0.93,
    ).checked(scenario)


def check(game, scenario):
    streak = longest = hits = 0
    for tick in range(1, scenario["ticks"] + 1):
        # Count only a continuous view of both players that includes a real hit.
        previous = game.frame["watching"]
        frame = game.step([decide(obs, scenario) for obs in game.frame["observations"]])
        if previous and frame["watching"]:
            streak += 1
            hits += sum(bool(hit["credited"] and hit["amount"] > 0) for hit in frame["hits"])
            longest = max(streak, longest)
        else:
            streak = hits = 0
        if streak >= 60 and hits and (tick >= 120 or not all(frame["alive"])):
            return dict(
                verified=True,
                ticks=tick,
                consecutiveTicks=streak,
                visibleHits=hits,
                damage=frame["damage"],
            )
        if not all(frame["alive"]):
            break
    return dict(verified=False, ticks=tick, longestView=longest, damage=frame["damage"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("viewer", help="One Minecraft Java profile name")
    parser.add_argument("--timeout", type=int, default=600, help="Join window in seconds (1-1800)")
    args = parser.parse_args()
    if not args.viewer or "," in args.viewer:
        parser.error("Supply one Minecraft Java player name")
    os.environ["DM_SPECTATORS"] = args.viewer
    spectator = Game.spectators()
    report = ROOT / "spectator-check.json"
    scenario = dict(presets()[0], distance=8, cover=0, ticks=1200)
    result = dict(verified=False, started=datetime.now(timezone.utc).isoformat())
    report.write_text(json.dumps(result))
    print("Starting Java Edition 26.4.1 at", spectator["address"], flush=True)
    try:
        with closing(Game(scenario, 14, spectator, check_seconds=args.timeout)) as game:
            print("Authenticated spectator loaded. Duel in progress.", flush=True)
            result.update(check(game, scenario))
            # Let the spectator see the result before shutting the world down.
            for _ in range(60):
                if not all(game.frame["alive"]):
                    break
                game.step([Action().checked(scenario)] * 2)
    except RuntimeError as exc:
        result.update(verified=False, error=str(exc))
    finally:
        result.update(finished=datetime.now(timezone.utc).isoformat())
        report.write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)
    if not result["verified"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
