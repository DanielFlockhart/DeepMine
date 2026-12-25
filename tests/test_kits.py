"""Regression checks for the stock competition scenarios, independent of a game install."""

from collections import Counter

import pytest

from deepmine.game import commands, terrain
from deepmine.rules import SLOTS, Cup, Scenario, lock, presets, standings

SCENES = {s["name"]: s for s in presets()}
TOTEM = "totem_of_undying"
# Material stack limits in the pinned server's default item components.
STACKABLE = set(
    "arrow golden_apple cobblestone cobweb cooked_beef oak_planks golden_carrot "
    "experience_bottle obsidian end_crystal respawn_anchor glowstone tipped_arrow "
    "wind_charge firework_rocket chorus_fruit ice stone ladder white_wool rail".split()
)


def equipment(name):
    return SCENES[name]["inventory"]


def quantities(name):
    totals = Counter()
    for it in equipment(name).values():
        totals[it["potion"] or it["id"]] += it["count"]
    return totals


def test_catalog_order_and_independent_copies():
    assert list(SCENES) == [
        "Sword",
        "Axe & shield",
        "UHC",
        "Netherite pot",
        "Diamond pot",
        "Crystal",
        "Anchor",
        "Mace",
        "SMP",
        "Bow",
        "Crossbow",
        "Trident",
        "Pearl",
        "Buckets",
        "Build",
        "Elytra",
        "Spear",
        "TNT Cart",
        "Double Tap Crystal",
        "Diamond SMP",
        "Spear & Mace",
        "Trident & Mace",
        "Cave PvP",
    ]
    scenarios = presets()
    saved = Cup(name="Finals", scenarios=scenarios)
    crystal = scenarios[5]["inventory"]
    crystal["0"]["enchantments"]["sharpness"] = 1
    crystal["8"]["count"] = 2
    assert crystal["offhand"]["count"] == 1
    assert saved.scenarios[5].model_dump() == SCENES["Crystal"]
    assert presets() == list(SCENES.values())


def test_full_catalog_cup():
    cup = Cup(name="All styles", scenarios=presets()).model_dump()
    cup.update(phase="Open", entries={"Red": {}, "Blue": {}})
    lock(cup, {})
    draws = Counter()
    for fixture in cup["fixtures"]:
        draws[fixture["style"], fixture["seedIndex"], tuple(fixture["sides"])] += 1
        fixture.update(winner=None, damage=[5, 5])
    assert draws == Counter(
        (style, seed, sides)
        for style in range(23)
        for seed in range(5)
        for sides in (("Red", "Blue"), ("Blue", "Red"))
    )
    for row in standings(cup):
        assert set(row["styles"]) == set(SCENES)
        assert row["elo"] == 1500 and row["draws"] == 230


@pytest.mark.parametrize("name", SCENES)
def test_inventory_and_match_rules(name):
    s = SCENES[name]
    assert Scenario.model_validate(s).model_dump() == s
    inv = equipment(name)
    assert set(inv) <= set(SLOTS)
    assert all(key in inv for key in ("head", "chest", "legs", "feet", "0"))
    assert s["distance"] % 2 == 0
    assert s["regen"] == (name != "UHC")
    assert (
        s["mine"]
        == s["place"]
        == (
            name
            not in {
                "Sword",
                "Axe & shield",
                "Netherite pot",
                "Diamond pot",
                "Bow",
                "Crossbow",
                "Pearl",
                "Spear",
            }
        )
    )
    if name in {"Crystal", "Anchor"}:
        assert s["ticks"] == 9600
        assert s["dimension"] == "overworld"
    elif name in {"UHC", "Netherite pot", "Diamond pot", "SMP", "Diamond SMP"}:
        assert s["ticks"] == 6000
    else:
        assert s["ticks"] == 3600
    for it in inv.values():
        key = it["id"]
        limit = 64 if key in STACKABLE else 16 if key in {"bucket", "ender_pearl"} else 1
        assert 1 <= it["count"] <= limit
        assert bool(it["potion"]) == (key in {"splash_potion", "potion", "tipped_arrow"})
        ench = it["enchantments"]
        assert not {"blast_protection", "protection"} <= ench.keys()
        assert not {"density", "breach"} <= ench.keys()
        assert not {"piercing", "multishot"} <= ench.keys()
        assert not ("riptide" in ench and {"channeling", "loyalty"} & ench.keys())
    for player in ("Red", "Blue"):
        replacements = [
            line for line in commands(s) if line.startswith(f"item replace entity {player} ")
        ]
        assert len(replacements) == len(inv)
        assert len({line.split()[4] for line in replacements}) == len(inv)


def test_crystal_inventory():
    inv = equipment("Crystal")
    assert set(inv) == set(SLOTS)
    assert [(inv[str(i)]["id"], inv[str(i)]["count"]) for i in range(9)] == [
        ("netherite_sword", 1),
        ("obsidian", 64),
        ("end_crystal", 64),
        ("ender_pearl", 16),
        ("golden_apple", 64),
        ("respawn_anchor", 64),
        ("glowstone", 64),
        ("experience_bottle", 64),
        (TOTEM, 1),
    ]
    assert inv["offhand"]["id"] == TOTEM
    assert sum(inv[str(i)]["id"] == TOTEM for i in range(9, 36)) == 15
    assert inv["0"]["enchantments"] == dict(
        sharpness=5, fire_aspect=2, sweeping_edge=3, knockback=1, unbreaking=3, mending=1
    )
    durability = dict(unbreaking=3, mending=1)
    for key, expected in {
        "head": dict(protection=4, respiration=3, aqua_affinity=1),
        "chest": dict(protection=4),
        "legs": dict(blast_protection=4, swift_sneak=3),
        "feet": dict(protection=4, feather_falling=4, depth_strider=3),
        "netherite_pickaxe": dict(efficiency=5),
        "crossbow": dict(quick_charge=3, piercing=4),
    }.items():
        stack = inv[key] if key in inv else next(it for it in inv.values() if it["id"] == key)
        assert stack["enchantments"] == expected | durability
    assert quantities("Crystal") >= Counter(
        obsidian=128,
        end_crystal=128,
        ender_pearl=32,
        experience_bottle=128,
        slow_falling=16,
        strong_swiftness=2,
        strong_strength=2,
        long_fire_resistance=1,
    )
    s = SCENES["Crystal"]
    assert (s["distance"], s["cover"], s["terrain"], s["elevation"]) == (16, 0, "hills", 1)


def test_potions_and_totems():
    assert {s: q for s in SCENES if (q := quantities(s)[TOTEM])} == {
        "Netherite pot": 3,
        "Crystal": 17,
        "Anchor": 17,
        "Mace": 3,
        "SMP": 8,
        "Elytra": 3,
        "Double Tap Crystal": 14,
        "Spear & Mace": 8,
        "Trident & Mace": 10,
        "Cave PvP": 9,
    }
    assert quantities("Diamond pot") == Counter(
        diamond_helmet=1,
        diamond_chestplate=1,
        diamond_leggings=1,
        diamond_boots=1,
        diamond_sword=1,
        ender_pearl=16,
        golden_carrot=64,
        strong_healing=24,
        strong_strength=3,
        strong_swiftness=3,
        long_regeneration=3,
    )
    assert quantities("Netherite pot")["strong_healing"] == 17
    assert quantities("Netherite pot") >= Counter(
        long_fire_resistance=1,
        strong_strength=1,
        strong_swiftness=1,
        golden_apple=16,
        experience_bottle=64,
    )


def test_mace_towers_have_solid_bases():
    s = SCENES["Mace"]
    blocks = terrain(s, 314)
    top = s["elevation"]
    assert top > 3 and [0, top, 0, top, "grass_block"] in blocks
    stone = {(x, z): (lo, hi) for x, lo, z, hi, block in blocks if block == "stone"}
    for x, y, z, _, block in blocks:
        if block == "grass_block" and y == top:
            assert stone[x, z] == (-3, top - 1)


def test_specialist_equipment():
    assert equipment("Sword")["0"]["enchantments"] == dict(sweeping_edge=3)
    assert len(equipment("Sword")) == 5
    assert equipment("Axe & shield")["offhand"]["id"] == "shield"
    assert equipment("UHC")["chest"]["enchantments"] == dict(protection=2)
    assert quantities("UHC") >= Counter(water_bucket=4, lava_bucket=2, cobweb=10, golden_apple=8)
    assert quantities("Anchor") >= Counter(respawn_anchor=128, glowstone=128)
    assert quantities("Mace") >= Counter(mace=2, wind_charge=192, elytra=1)
    assert equipment("Mace")["0"]["enchantments"]["density"] == 5
    assert equipment("Mace")["2"]["enchantments"]["breach"] == 4
    assert equipment("Elytra")["chest"]["id"] == "elytra"
    assert quantities("Elytra") >= Counter(firework_rocket=192, netherite_chestplate=1)
    assert equipment("Trident")["0"]["enchantments"]["loyalty"] == 3
    assert equipment("Trident")["1"]["enchantments"]["riptide"] == 3
    assert quantities("TNT Cart") >= Counter(rail=1, tnt_minecart=2, arrow=1, crossbow=1)
    assert equipment("TNT Cart")["3"]["enchantments"]["flame"] == 1
    assert quantities("Double Tap Crystal") >= Counter(end_crystal=128, obsidian=128, cobweb=1)
    assert quantities("Diamond SMP") >= Counter(golden_apple=128, chorus_fruit=1, cobweb=1)
    assert equipment("Spear & Mace")["0"]["enchantments"]["lunge"] == 3
    assert equipment("Trident & Mace")["0"]["enchantments"]["riptide"] == 3
    assert quantities("Trident & Mace") >= Counter(ice=1, water_bucket=2, mace=1)
    assert quantities("Cave PvP")["end_crystal"] == 5
    assert quantities("Cave PvP")["strong_turtle_master"] == 1
    assert any(y > 2 and block == "stone" for _, y, _, _, block in terrain(SCENES["Cave PvP"], 314))
