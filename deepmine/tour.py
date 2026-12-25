"""Explicitly synthetic read-only product tour. No records go into the contest DB."""

import math

from .game import terrain
from .rules import presets, standings


def bow(scenarios):
    return next(s for s in scenarios if s["name"] == "Bow")


def state():
    scenarios = presets()
    entries = {
        name: dict(
            name=agent,
            status="Frozen",
            version="1.0",
            elapsed=3600,
            metrics=[
                dict(
                    seconds=i * 60,
                    reward=round(2 + math.log(i + 1) * 4 + math.sin(i * 0.5), 2),
                    episodes=i * 86,
                )
                for i in range(61)
            ],
        )
        for name, agent in [("Juniper", "Kestrel"), ("Cobalt", "Orion")]
    }
    fixtures = [
        dict(
            sides=list(entries)[:: 1 if i % 2 == 0 else -1],
            style=0,
            seedIndex=i // 2,
            winner=w,
            damage=[20, 12] if not w else [12, 20],
            reason="Elimination",
            ticks=200,
            misses=[0, 0],
        )
        for i, w in enumerate([0, 1, 1, 0, 0, 1])
    ]
    cup = dict(
        name="Ridgeline Open",
        id="tour",
        phase="Finished",
        entries=entries,
        fixtures=fixtures,
        scenarios=[bow(scenarios)],
        deadline=50,
        seeds=3,
        seconds=3600,
    )
    cup["standings"] = standings(cup)
    return dict(
        admin=False, user="Juniper", tour=True, worker={}, scenarios=scenarios, cups=dict(tour=cup)
    )


def replay(index):
    scenario = bow(presets())
    frames = []
    for t in range(201):
        players = []
        for i, sign in enumerate([-1, 1]):
            players.append(
                dict(
                    pos=[sign * (8 - 4 * math.sin(t / 45)), 101, sign * math.sin(t / 28) * 5],
                    yaw=-90 * sign,
                    health=20 - (12 if i == state_winner(index) else 20) * (t // 40) / 5,
                    main=scenario["inventory"]["0"],
                )
            )
        frame = dict(
            tick=t, players=players, damage=[20 - p["health"] for p in players[::-1]], entities=[]
        )
        if not t:
            frame["blocks"] = terrain(scenario, index // 2)
        frames.append(frame)
    return dict(frames=frames, offset=201)


def state_winner(i):
    return [0, 1, 1, 0, 0, 1][i]
