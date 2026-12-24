"""Operator-run checks against the pinned server after EULA acceptance."""

import os
from contextlib import closing

import pytest

from deepmine.game import Action, Game
from deepmine.rules import presets

pytestmark = pytest.mark.skipif(
    os.getenv("DM_TEST_GAME") != "1", reason="Requires Java 25, game installation and accepted EULA"
)


@pytest.mark.parametrize("kit", presets(), ids=lambda s: s["name"])
def test_spawn_and_actions(kit):
    with closing(Game(kit, 314)) as game:
        for side in game.frame["players"]:
            assert side["main"]["id"] == kit["inventory"]["0"]["id"]
            for i, item in kit["inventory"].items():
                if i.isdigit():
                    assert side["inventory"][int(i)]["id"] == item["id"]
                    assert side["inventory"][int(i)]["count"] == item["count"]
        start = game.frame["players"][0]["pos"][0]
        for _ in range(5):
            game.step([Action(forward=1).checked(kit), Action().checked(kit)])
        assert game.frame["players"][0]["pos"][0] > start


def test_sword_damage():
    s = dict(presets()[0], distance=4)
    with closing(Game(s, 14)) as game:
        for _ in range(50):
            game.step([Action(forward=1, attack=True).checked(s), Action().checked(s)])
            if game.frame["damage"][0] > 0:
                break
        assert game.frame["damage"][0] > 0
        assert game.frame["damage"][1] == 0
