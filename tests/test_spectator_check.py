"""Exercise the evidence threshold independently of a real player's credentials."""

import pytest

from deepmine.spectator_check import check

from .screens import play_view


class Frames:
    def __init__(self, visible, impact):
        self.tick = 0
        self.visible = visible
        self.impact = impact
        self.frame = self.observe()

    def observe(self):
        return dict(
            watching=self.visible(self.tick),
            observations=[play_view(), play_view()],
            damage=[1, 0],
            alive=[True, True],
            hits=[dict(credited=True, amount=1)] if self.tick == self.impact else [],
        )

    def step(self, actions):
        self.tick += 1
        self.frame = self.observe()
        return self.frame


@pytest.mark.parametrize(
    "visible,impact,expected",
    [
        (lambda _: True, 100, True),
        (lambda _: False, 100, False),
        (lambda _: True, None, False),
        (lambda t: t >= 141, 150, False),
        (lambda t: t != 100, 100, False),
        (lambda t: t != 110, 100, False),
    ],
)
def test_continuous_view_of_combat(visible, impact, expected):
    result = check(Frames(visible, impact), dict(ticks=200))
    assert result["verified"] is expected
