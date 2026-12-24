"""Agent and referee information must remain separate at both trust boundaries."""

import pytest

from deepmine.protocol import Action, player_view

from .screens import play_view


@pytest.mark.parametrize(
    "old",
    [
        {"yaw": 0},
        {"pitch": -1},
        {"move": [30, 1]},
        {"glide": True},
        {"tick": 1},
        {"command": "test"},
        {"slot": 0},
        {"slot": 10},
        {"slot": True},
        {"attack": 1},
        {"mouseX": -601},
        {"mouseY": 601},
        {"mouseX": 1.25},
        {"forward": 0.5},
        {"strafe": "1"},
        {"strafe": 2},
        {"attack": True, "use": True},
        {"sprint": True, "sneak": True},
        {"drop": True, "swap": True},
        {"inventory": True, "slot": 3},
        {"inventory": True, "mouseX": 5},
    ],
)
def test_only_player_keys(old):
    with pytest.raises(ValueError):
        Action.model_validate(old).checked()


def test_integer_controls_on_both_transports():
    # A Struct is number-valued even when a policy sends an integer.
    action = Action.model_validate({"forward": 1.0, "slot": 9.0, "mouseX": -52.0}).checked()
    assert all(type(action[key]) is int for key in ("forward", "slot", "mouseX"))


def test_inventory_focus():
    assert Action(inventory=True).checked()["inventory"]
    assert Action(inventory=True).checked("inventory")["inventory"]
    assert Action(mouseX=600, mouseY=-600, slot=9).checked("inventory")["slot"] == 9
    for key in ["sprint", "sneak", "jump", "attack", "use", "swap", "drop", "forward", "strafe"]:
        value = 1 if key in ("forward", "strafe") else True
        with pytest.raises(ValueError, match="inventory"):
            Action(**{key: value}).checked("inventory")


def test_no_extra_data_on_screen():
    frame = {"observations": [play_view(), play_view(7)], "damage": [9, 2], "players": [{}, {}]}
    own = player_view(frame, 0)
    assert own == play_view() and player_view(frame, 1) == play_view(7)
    own["hud"]["health"] = 5
    assert player_view(frame, 0)["hud"]["health"] == 20
    for mutate in [
        lambda o: o.update(visible=[]),
        lambda o: o.update(tick=1),
        lambda o: o["hud"].update(cooldown=0.5),
        lambda o: o["hud"]["hotbar"][0].update(components="private"),
        lambda o: o["view"].__setitem__(0, "x" * 33),
        lambda o: o.update(view=[]),
        lambda o: o.update(sounds=[{"cue": "step", "side": "left", "range": 1}]),
        lambda o: o.update(sounds=[{"cue": "entity.player.hurt", "side": "left"}]),
        lambda o: o.update(screen="inventory"),
    ]:
        obs = play_view()
        mutate(obs)
        with pytest.raises(ValueError):
            player_view({"observations": [obs]}, 0)
