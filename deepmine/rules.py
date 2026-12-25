"""Shared contest rules. All random choices are materialised before training."""

import hashlib
import json
import random
import secrets
from collections import defaultdict, deque
from itertools import combinations
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .kits import KITS

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=55)]
ID = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,80}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Item(Strict):
    id: ID
    count: int = Field(1, ge=1, le=99)
    enchantments: dict[ID, Annotated[int, Field(ge=1, le=255)]] = {}
    potion: ID | None = None


class Scenario(Strict):
    name: Name
    terrain: Literal[
        "plains",
        "forest",
        "islands",
        "towers",
        "canyon",
        "water",
        "ruins",
        "caves",
        "bridges",
        "nether",
        "end",
        "hills",
    ] = "plains"
    size: int = Field(48, ge=24, le=96)
    distance: int = Field(14, ge=4, le=86)
    elevation: int = Field(5, ge=0, le=20)
    cover: int = Field(10, ge=0, le=80)
    dimension: Literal["overworld", "the_nether", "the_end"] = "overworld"
    time: int = Field(6000, ge=0, lt=24000)
    weather: Literal["clear", "rain", "thunder"] = "clear"
    difficulty: Literal["easy", "normal", "hard"] = "normal"
    ticks: int = Field(3600, ge=20, le=36000)
    health: int = Field(20, ge=1, le=20)
    hunger: int = Field(20, ge=0, le=20)
    effects: dict[ID, Annotated[int, Field(ge=0, le=10)]] = {}
    regen: bool = True
    place: bool = True
    mine: bool = True
    inventory: dict[str, Item]

    @model_validator(mode="after")
    def check(self):
        if self.distance > self.size - 6 or self.size % 2:
            raise ValueError("Use an even size with 6 blocks of spawn clearance")
        if not self.inventory or set(self.inventory) - set(SLOTS):
            raise ValueError("Invalid inventory slots")
        return self


SLOTS = [str(i) for i in range(36)] + ["head", "chest", "legs", "feet", "offhand"]
_PRESETS = tuple(Scenario.model_validate(kit) for kit in KITS)


def presets():
    # Live connections poll every second. Validate once, then give each caller fresh data.
    return [scenario.model_dump() for scenario in _PRESETS]


class Cup(Strict):
    name: Name
    scenarios: list[Scenario] = Field(min_length=1, max_length=50)
    seconds: int = Field(86400, ge=1, le=2592000)
    seeds: int = Field(5, ge=1, le=100)
    deadline: int = Field(50, ge=1, le=5000)
    misses: int = Field(20, ge=1, le=10000)

    @model_validator(mode="after")
    def unique(self):
        if len({s.name for s in self.scenarios}) != len(self.scenarios):
            raise ValueError("Use distinct scenario names")
        return self


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def lock(c, profile):
    if c["phase"] != "Open" or len(c["entries"]) < 2:
        raise ValueError("Need two or more entrants in an open competition")
    seeds = [[secrets.randbits(52) for _ in range(c["seeds"])] for _ in c["scenarios"]]
    fixtures = []
    for a, b in combinations(sorted(c["entries"]), 2):
        for style, row in enumerate(seeds):
            for i in range(len(row)):
                for sides in ([a, b], [b, a]):
                    fixtures.append(dict(sides=sides, style=style, seedIndex=i))
    random.SystemRandom().shuffle(fixtures)
    c.update(
        phase="Training", profile=profile, secret=seeds, commitment=digest(seeds), fixtures=fixtures
    )


def outcome(alive, damage, forfeit=()):
    if forfeit:
        return (None if len(forfeit) == 2 else 1 - forfeit[0]), "Forfeit"
    if not all(alive):
        return (None if not any(alive) else alive.index(True)), "Elimination"
    return (None if damage[0] == damage[1] else int(damage[1] > damage[0])), "Damage"


ELO_START = 1500
ELO_K = 32


def standings(c):
    """Replay completed duels in the locked fixture order, including mirrored games."""
    stats = {
        a: dict(
            name=a,
            elo=ELO_START,
            eloHistory=deque([ELO_START], maxlen=13),  # Last 12 changes and their starting point.
            wins=0,
            losses=0,
            draws=0,
            damage=0,
            styles=defaultdict(list),
            against=defaultdict(list),
        )
        for a in c["entries"]
    }
    for f in c.get("fixtures", []):
        if "winner" not in f:
            continue
        # Both agents lose a double forfeit. There is no rating transfer.
        if len(f.get("forfeit", [])) == 2:
            points = (0, 0)
        else:
            result = 0.5 if f["winner"] is None else 1 - f["winner"]
            points = (result, 1 - result)
            left, right = (stats[name] for name in f["sides"])
            expected = 1 / (1 + 10 ** ((right["elo"] - left["elo"]) / 400))
            delta = ELO_K * (result - expected)
            left["elo"] += delta
            right["elo"] -= delta
            for player in (left, right):
                player["eloHistory"].append(round(player["elo"]))
        for i, a in enumerate(f["sides"]):
            s = stats[a]
            p = points[i]
            s[{0: "losses", 0.5: "draws", 1: "wins"}[p]] += 1
            s["damage"] += f["damage"][i]
            s["styles"][c["scenarios"][f["style"]]["name"]].append(p)
            s["against"][f["sides"][1 - i]].append(p)
    for s in stats.values():
        for key in ["styles", "against"]:
            s[key] = {k: 100 * sum(v) / len(v) for k, v in s[key].items()}
        s["score"] = sum(s["styles"].values()) / max(1, len(s["styles"]))
        s["eloHistory"] = list(s["eloHistory"])
        s["elo"] = s["eloHistory"][-1]
    # Only displayed ratings determine ties. Unplayed agents sit below the ladder.
    rows = sorted(stats.values(), key=lambda s: (len(s["eloHistory"]) == 1, -s["elo"], s["name"]))
    for i, row in enumerate(rows):
        if len(row["eloHistory"]) == 1:
            row["rank"] = None
        elif i and row["elo"] == rows[i - 1]["elo"]:
            row["rank"] = rows[i - 1]["rank"]
        else:
            row["rank"] = i + 1
    return rows
