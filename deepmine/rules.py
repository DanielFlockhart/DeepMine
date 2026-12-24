"""Shared contest rules. All random choices are materialised before training."""

import hashlib
import json
import random
import secrets
from collections import defaultdict
from itertools import combinations
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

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
KITS = {
    "Sword": "diamond_sword golden_apple:3",
    "Axe & shield": "diamond_axe diamond_sword crossbow arrow:16 /shield",
    "UHC": "diamond_sword bow golden_apple:6 water_bucket lava_bucket cobblestone:64 arrow:32 /shield",
    "Netherite pot": "netherite_sword ender_pearl:16 golden_carrot:32 potion@strong_strength splash_potion@strong_healing*18 /totem_of_undying",
    "Diamond pot": "diamond_sword ender_pearl:16 golden_carrot:32 potion@strong_swiftness splash_potion@strong_healing*18",
    "Crystal": "netherite_sword obsidian:64 end_crystal:64 ender_pearl:16 golden_apple:32 netherite_pickaxe totem_of_undying*8 /totem_of_undying",
    "Anchor": "netherite_sword respawn_anchor:32 glowstone:64 ender_pearl:16 golden_apple:16 totem_of_undying*6 /totem_of_undying",
    "Mace": "mace wind_charge:64 ender_pearl:16 diamond_sword water_bucket /shield",
    "SMP": "netherite_sword netherite_axe ender_pearl:16 golden_apple:16 water_bucket cobweb:16 bow arrow:32 /shield",
    "Bow": "bow arrow:64 golden_apple:4",
    "Crossbow": "crossbow crossbow arrow:64 iron_sword",
    "Trident": "trident trident trident diamond_sword",
    "Pearl": "diamond_sword ender_pearl:16 golden_apple:8",
    "Buckets": "iron_sword lava_bucket water_bucket bucket cobblestone:64",
    "Build": "diamond_sword diamond_pickaxe oak_planks:64 stone:64 water_bucket ladder:32",
    "Elytra": "mace firework_rocket:64 wind_charge:64 bow arrow:64",
    "Spear": "diamond_spear diamond_sword golden_apple:4 /shield",
}


def presets():
    result = []
    for i, (name, kit) in enumerate(KITS.items()):
        armor = "netherite" if name in ["Crystal", "Anchor", "Netherite pot", "SMP"] else "diamond"
        items = {
            s: dict(id=armor + "_" + p)
            for s, p in zip(SLOTS[36:], ["helmet", "chestplate", "leggings", "boots"])
        }
        if name == "Elytra":
            items["chest"] = dict(id="elytra")
        n = 0
        for token in kit.split():
            value, _, times = token.partition("*")
            value, _, count = value.partition(":")
            value, _, pot = value.partition("@")
            for _ in range(int(times or 1)):
                items["offhand" if value.startswith("/") else str(n)] = dict(
                    id=value.lstrip("/"), count=int(count or 1), potion=pot or None
                )
                n += 1
        terrain = {
            "Mace": "towers",
            "Bow": "ruins",
            "Trident": "water",
            "Build": "bridges",
            "Elytra": "islands",
            "SMP": "forest",
            "Crystal": "canyon",
        }.get(name, "plains")
        result.append(
            Scenario(
                name=name, inventory=items, terrain=terrain, cover=0 if terrain == "plains" else 10
            ).model_dump()
        )
    return result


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


def standings(c):
    stats = {
        a: dict(
            name=a,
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
        for i, a in enumerate(f["sides"]):
            s = stats[a]
            p = (
                0
                if i in f.get("forfeit", [])
                else 0.5
                if f["winner"] is None
                else int(i == f["winner"])
            )
            s[{0: "losses", 0.5: "draws", 1: "wins"}[p]] += 1
            s["damage"] += f["damage"][i]
            s["styles"][c["scenarios"][f["style"]]["name"]].append(p)
            s["against"][f["sides"][1 - i]].append(p)
    for s in stats.values():
        for key in ["styles", "against"]:
            s[key] = {k: 100 * sum(v) / len(v) for k, v in s[key].items()}
        s["score"] = sum(s["styles"].values()) / max(1, len(s["styles"]))
    return sorted(stats.values(), key=lambda s: -s["score"])
