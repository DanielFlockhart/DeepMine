"""Built-in duels. Each entry in a hotbar or reserve list takes exactly one slot."""


def item(name, count=1, *, potion=None, **enchants):
    return dict(id=name, count=count, enchantments=enchants, potion=potion)


def gear(name, **enchants):
    return item(name, **enchants, unbreaking=3, mending=1)


def sword(material="netherite", **enchants):
    return gear(f"{material}_sword", sharpness=5, sweeping_edge=3, fire_aspect=2, **enchants)


def axe(material="netherite"):
    return gear(f"{material}_axe", sharpness=5, efficiency=5)


def diamond(protection=0, *, chest=None, boots=None):
    """The shorter duels use lighter, mode-specific sets."""
    base = dict(protection=protection) if protection else {}
    return dict(
        head=item("diamond_helmet", **base),
        chest=item("diamond_chestplate", **(base if chest is None else chest)),
        legs=item("diamond_leggings", **base),
        feet=item("diamond_boots", **base, **(boots or {})),
    )


def armor(material="netherite", *, blast=False, elytra=False):
    legs = dict(blast_protection=4) if blast else dict(protection=4)
    return dict(
        head=gear(f"{material}_helmet", protection=4, respiration=3, aqua_affinity=1),
        chest=gear("elytra") if elytra else gear(f"{material}_chestplate", protection=4),
        legs=gear(f"{material}_leggings", **legs, swift_sneak=3),
        feet=gear(f"{material}_boots", protection=4, feather_falling=4, depth_strider=3),
    )


def duel(
    name,
    equipment,
    hotbar,
    reserve=(),
    *,
    offhand=None,
    terrain="plains",
    distance=14,
    cover=0,
    building=False,
    **rules,
):
    if not 1 <= len(hotbar) <= 9 or len(reserve) > 27:
        raise ValueError(f"Invalid hotbar or storage size for {name}")
    inventory = {
        **equipment,
        **{str(i): stack for i, stack in enumerate(hotbar)},
        **{str(i): stack for i, stack in enumerate(reserve, 9)},
    }
    if offhand:
        inventory["offhand"] = offhand
    return dict(
        name=name,
        inventory=inventory,
        terrain=terrain,
        distance=distance,
        cover=cover,
        mine=building,
        place=building,
        **rules,
    )


# Separate slots for unstackable supplies. Scenario validation materialises each copy.
TOTEM = item("totem_of_undying")
SHIELD = gear("shield")
WATER = item("water_bucket")
LAVA = item("lava_bucket")
PEARLS = item("ender_pearl", 16)
APPLES = item("golden_apple", 64)
XP = item("experience_bottle", 64)
OBSIDIAN = item("obsidian", 64)
CRYSTALS = item("end_crystal", 64)
ANCHORS = item("respawn_anchor", 64)
GLOWSTONE = item("glowstone", 64)
WIND = item("wind_charge", 64)
ROCKETS = item("firework_rocket", 64)
PICK = gear("netherite_pickaxe", efficiency=5)
CROSSBOW = gear("crossbow", quick_charge=3, piercing=4)
DENSITY = gear("mace", density=5, wind_burst=3, fire_aspect=2)
BREACH = gear("mace", breach=4, wind_burst=3, fire_aspect=2)
RIPTIDE = gear("trident", riptide=3, impaling=5)
SPEAR = gear("netherite_spear", lunge=3, sharpness=5, fire_aspect=2)
HEAL = item("splash_potion", potion="strong_healing")
STRENGTH = item("splash_potion", potion="strong_strength")
SPEED = item("splash_potion", potion="strong_swiftness")
FIRE_RESISTANCE = item("splash_potion", potion="long_fire_resistance")
REGEN = item("splash_potion", potion="long_regeneration")


KITS = [
    duel(
        "Sword",
        diamond(3),
        [item("diamond_sword", sweeping_edge=3)],
    ),
    duel(
        "Axe & shield",
        diamond(),
        [item("diamond_axe"), item("diamond_sword"), item("crossbow"), item("bow")],
        [item("arrow", 6)],
        offhand=item("shield"),
    ),
    duel(
        "UHC",
        diamond(3, chest=dict(protection=2)),
        [
            item("diamond_sword", sharpness=4),
            item("bow", power=1),
            item("golden_apple", 8),
            WATER,
            LAVA,
            item("cobblestone", 64),
            item("diamond_axe", sharpness=1, efficiency=3),
            item("crossbow", piercing=1),
            item("cobweb", 10),
        ],
        [
            item("diamond_pickaxe", efficiency=3),
            item("arrow", 32),
            item("cooked_beef", 32),
            WATER,
            LAVA,
            item("oak_planks", 64),
            WATER,
            WATER,
            item("cobblestone", 64),
        ],
        offhand=item("shield"),
        building=True,
        regen=False,
        distance=20,
        ticks=6000,
    ),
    duel(
        "Netherite pot",
        armor(),
        [
            sword(),
            PEARLS,
            item("golden_carrot", 32),
            item("golden_apple", 32),
            HEAL,
            HEAL,
            HEAL,
            XP,
            TOTEM,
        ],
        [*[HEAL] * 14, *[STRENGTH, SPEED] * 3, FIRE_RESISTANCE, FIRE_RESISTANCE, PEARLS, XP, TOTEM],
        offhand=TOTEM,
        distance=18,
        ticks=6000,
    ),
    duel(
        "Diamond pot",
        armor("diamond"),
        [
            sword("diamond"),
            PEARLS,
            item("golden_carrot", 64),
            HEAL,
            HEAL,
            HEAL,
            HEAL,
            STRENGTH,
            SPEED,
        ],
        [*[HEAL] * 20, *[STRENGTH, SPEED] * 2, *[REGEN] * 3],
        distance=18,
        ticks=6000,
    ),
    duel(
        "Crystal",
        armor(blast=True),
        [sword(knockback=1), OBSIDIAN, CRYSTALS, PEARLS, APPLES, ANCHORS, GLOWSTONE, XP, TOTEM],
        [
            PICK,
            OBSIDIAN,
            CRYSTALS,
            PEARLS,
            CROSSBOW,
            item("tipped_arrow", 16, potion="slow_falling"),
            FIRE_RESISTANCE,
            XP,
            *[STRENGTH, SPEED] * 2,
            *[TOTEM] * 15,
        ],
        offhand=TOTEM,
        building=True,
        terrain="hills",
        elevation=1,
        distance=16,
        ticks=9600,
    ),
    duel(
        "Anchor",
        armor(blast=True),
        [sword(knockback=1), ANCHORS, GLOWSTONE, PEARLS, APPLES, OBSIDIAN, PICK, XP, TOTEM],
        [
            *[ANCHORS, GLOWSTONE] * 2,
            PEARLS,
            XP,
            item("cobweb", 32),
            WATER,
            STRENGTH,
            SPEED,
            FIRE_RESISTANCE,
            XP,
            *[TOTEM] * 15,
        ],
        offhand=TOTEM,
        building=True,
        distance=16,
        ticks=9600,
    ),
    duel(
        "Mace",
        armor(),
        [DENSITY, WIND, BREACH, PEARLS, item("golden_apple", 32), sword(), WATER, XP, TOTEM],
        [
            WIND,
            WIND,
            gear("elytra"),
            ROCKETS,
            axe(),
            SHIELD,
            item("cobweb", 16),
            item("cooked_beef", 32),
            TOTEM,
            *[STRENGTH, SPEED] * 2,
            FIRE_RESISTANCE,
        ],
        offhand=TOTEM,
        building=True,
        terrain="towers",
        elevation=8,
        distance=20,
    ),
    duel(
        "SMP",
        armor(),
        [sword(), axe(), PEARLS, APPLES, WATER, item("cobweb", 64), PICK, XP, TOTEM],
        [
            CROSSBOW,
            item("tipped_arrow", 16, potion="slow_falling"),
            PEARLS,
            APPLES,
            WATER,
            LAVA,
            item("cobblestone", 64),
            XP,
            item("golden_carrot", 64),
            item("chorus_fruit", 16),
            *[STRENGTH, SPEED, FIRE_RESISTANCE] * 2,
            *[HEAL] * 4,
            *[TOTEM] * 7,
        ],
        offhand=SHIELD,
        building=True,
        terrain="forest",
        cover=4,
        distance=20,
        ticks=6000,
    ),
    duel(
        "Bow",
        diamond(2, chest=dict(projectile_protection=2)),
        [
            item("bow", power=4, punch=1, unbreaking=3),
            item("arrow", 64),
            item("golden_apple", 4),
            item("iron_sword", sharpness=2),
            item("cooked_beef", 16),
        ],
        [item("arrow", 32), HEAL, HEAL],
        terrain="ruins",
        cover=2,
        distance=30,
    ),
    duel(
        "Crossbow",
        diamond(2, chest=dict(projectile_protection=2)),
        [
            CROSSBOW,
            gear("crossbow", quick_charge=3, multishot=1),
            item("arrow", 64),
            item("iron_sword", sharpness=2),
            item("golden_apple", 4),
            item("cooked_beef", 16),
        ],
        [item("tipped_arrow", 16, potion="slowness"), HEAL, HEAL],
        terrain="canyon",
        cover=3,
        distance=26,
    ),
    duel(
        "Trident",
        armor("diamond"),
        [
            gear("trident", loyalty=3, impaling=5, channeling=1),
            RIPTIDE,
            sword("diamond"),
            WATER,
            item("golden_apple", 12),
            item("cooked_beef", 32),
        ],
        [WATER, item("ice", 32), XP, HEAL, HEAL, SPEED],
        building=True,
        terrain="water",
        weather="rain",
        distance=22,
    ),
    duel(
        "Pearl",
        diamond(3, boots=dict(feather_falling=4)),
        [
            item("diamond_sword", sharpness=4, sweeping_edge=3, unbreaking=3),
            PEARLS,
            item("golden_apple", 12),
            item("golden_carrot", 32),
            SPEED,
            HEAL,
            HEAL,
        ],
        [PEARLS, PEARLS, SPEED, *[HEAL] * 4],
        terrain="hills",
        elevation=3,
        distance=24,
    ),
    duel(
        "Buckets",
        diamond(2, boots=dict(feather_falling=3)),
        [
            item("diamond_sword", sharpness=3),
            LAVA,
            WATER,
            item("bucket", 4),
            item("cobblestone", 64),
            item("cobweb", 12),
            item("diamond_pickaxe", efficiency=4),
            item("golden_apple", 8),
            item("cooked_beef", 32),
        ],
        [*[LAVA, WATER] * 3, item("oak_planks", 64), item("shears", efficiency=3)],
        offhand=item("shield"),
        building=True,
        distance=16,
    ),
    duel(
        "Build",
        diamond(3, boots=dict(feather_falling=4)),
        [
            item("diamond_sword", sharpness=3),
            gear("diamond_pickaxe", efficiency=5),
            item("oak_planks", 64),
            item("stone", 64),
            WATER,
            item("ladder", 32),
            axe("diamond"),
            item("golden_apple", 8),
            item("golden_carrot", 32),
        ],
        [
            item("oak_planks", 64),
            item("cobblestone", 64),
            item("white_wool", 64),
            WATER,
            LAVA,
            item("shears", efficiency=5),
            item("cobweb", 8),
        ],
        offhand=SHIELD,
        building=True,
        terrain="bridges",
        distance=24,
    ),
    duel(
        "Elytra",
        armor(elytra=True),
        [
            DENSITY,
            ROCKETS,
            WIND,
            SPEAR,
            PEARLS,
            item("golden_apple", 32),
            gear("netherite_chestplate", protection=4),
            XP,
            TOTEM,
        ],
        [
            ROCKETS,
            ROCKETS,
            WIND,
            sword(),
            WATER,
            item("golden_carrot", 64),
            STRENGTH,
            SPEED,
            FIRE_RESISTANCE,
            TOTEM,
        ],
        offhand=TOTEM,
        building=True,
        terrain="islands",
        size=64,
        distance=30,
    ),
    duel(
        "Spear",
        diamond(3, boots=dict(feather_falling=4)),
        [
            gear("diamond_spear", lunge=3, sharpness=5),
            sword("diamond"),
            item("golden_apple", 8),
            item("golden_carrot", 64),
            WIND,
            SPEED,
        ],
        [item("ender_pearl", 8), axe("diamond"), SPEED, HEAL, HEAL],
        offhand=SHIELD,
        distance=24,
    ),
    duel(
        "TNT Cart",
        armor(blast=True),
        [
            sword(knockback=1),
            item("rail", 64),
            item("tnt_minecart"),
            gear("bow", flame=1, power=5, punch=1),
            CROSSBOW,
            item("cobweb", 32),
            PEARLS,
            item("golden_apple", 32),
            WATER,
        ],
        [
            *[item("tnt_minecart")] * 12,
            item("arrow", 64),
            item("rail", 64),
            item("flint_and_steel", unbreaking=3),
            item("stone", 64),
            PICK,
            XP,
            item("golden_carrot", 32),
            STRENGTH,
            SPEED,
            FIRE_RESISTANCE,
        ],
        offhand=SHIELD,
        building=True,
        distance=20,
    ),
    duel(
        "Double Tap Crystal",
        armor("diamond", blast=True),
        [
            sword("diamond", knockback=2),
            OBSIDIAN,
            CRYSTALS,
            PEARLS,
            APPLES,
            item("cobweb", 64),
            gear("diamond_pickaxe", efficiency=5),
            XP,
            TOTEM,
        ],
        [
            OBSIDIAN,
            CRYSTALS,
            PEARLS,
            WATER,
            XP,
            *[STRENGTH, SPEED] * 2,
            FIRE_RESISTANCE,
            *[TOTEM] * 12,
        ],
        offhand=TOTEM,
        building=True,
        distance=16,
    ),
    duel(
        "Diamond SMP",
        armor("diamond"),
        [
            sword("diamond"),
            axe("diamond"),
            PEARLS,
            APPLES,
            WATER,
            item("cobweb", 64),
            gear("diamond_pickaxe", efficiency=5),
            XP,
            item("chorus_fruit", 32),
        ],
        [
            gear("bow", power=5, flame=1),
            item("arrow", 64),
            PEARLS,
            APPLES,
            WATER,
            LAVA,
            item("cobblestone", 64),
            XP,
            item("golden_carrot", 64),
            *[STRENGTH, SPEED, FIRE_RESISTANCE] * 3,
            *[HEAL] * 8,
        ],
        offhand=SHIELD,
        building=True,
        terrain="hills",
        elevation=3,
        cover=2,
        distance=20,
        ticks=6000,
    ),
    duel(
        "Spear & Mace",
        armor(),
        [SPEAR, DENSITY, WIND, PEARLS, APPLES, item("cobweb", 32), WATER, XP, TOTEM],
        [
            sword(),
            axe(),
            WIND,
            WIND,
            item("golden_carrot", 64),
            XP,
            SHIELD,
            *[STRENGTH, SPEED, FIRE_RESISTANCE] * 2,
            *[TOTEM] * 6,
        ],
        offhand=TOTEM,
        building=True,
        terrain="hills",
        elevation=2,
        distance=24,
    ),
    duel(
        "Trident & Mace",
        armor(),
        [RIPTIDE, DENSITY, WIND, WATER, APPLES, item("ice", 64), PEARLS, XP, TOTEM],
        [
            sword(),
            WIND,
            WIND,
            *[WATER] * 3,
            PICK,
            item("golden_carrot", 32),
            XP,
            *[STRENGTH, SPEED] * 2,
            *[TOTEM] * 8,
        ],
        offhand=TOTEM,
        building=True,
        terrain="water",
        weather="rain",
        distance=22,
    ),
    duel(
        "Cave PvP",
        armor(blast=True),
        [
            sword(knockback=1),
            item("obsidian", 32),
            item("end_crystal", 5),
            PEARLS,
            APPLES,
            item("cobweb", 32),
            PICK,
            XP,
            TOTEM,
        ],
        [
            axe(),
            WATER,
            LAVA,
            item("stone", 64),
            item("potion", potion="strong_turtle_master"),
            item("golden_carrot", 32),
            XP,
            *[STRENGTH, FIRE_RESISTANCE] * 2,
            *[HEAL] * 4,
            *[TOTEM] * 7,
        ],
        offhand=TOTEM,
        building=True,
        terrain="caves",
        cover=8,
        distance=12,
    ),
]
