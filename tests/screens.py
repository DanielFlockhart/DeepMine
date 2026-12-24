def play_view(health=20):
    empty = {"icon": "air", "count": 0}
    return {
        "screen": "play",
        "hud": {
            "health": health,
            "absorption": 0,
            "food": 20,
            "armor": 0,
            "charged": True,
            "selected": 1,
            "hotbar": [empty.copy() for _ in range(9)],
            "offhand": empty.copy(),
        },
        "view": ["." * 33] * 19,
        "sounds": [],
    }
