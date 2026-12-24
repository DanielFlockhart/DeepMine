"""The only information and controls shared with a v2 competition agent."""

import math
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, TypeAdapter, field_validator

from .rules import ID, Strict

PROTOCOL = "v2"
MIGRATION = (
    "Player controls require protocol v2. Update and resubmit every v1 agent before starting."
)


class Wire(Strict):
    model_config = ConfigDict(strict=True)


class Icon(Wire):
    icon: ID
    count: int = Field(ge=0, le=99)


class Hud(Wire):
    health: int = Field(ge=0)
    absorption: int = Field(ge=0)
    food: int = Field(ge=0, le=20)
    armor: int = Field(ge=0, le=20)
    charged: bool
    selected: int = Field(ge=1, le=9)
    hotbar: list[Icon] = Field(min_length=9, max_length=9)
    offhand: Icon


class Sound(Wire):
    cue: Literal["step", "swing", "hurt", "shot", "splash", "blast"]
    side: Literal["left", "center", "right"]


class Screen(Wire):
    sounds: list[Sound] = Field(max_length=8)


class Play(Screen):
    screen: Literal["play"]
    hud: Hud
    view: list[Annotated[str, Field(pattern=r"^[.#P]{33}$")]] = Field(min_length=19, max_length=19)


class Inventory(Screen):
    screen: Literal["inventory"]
    cursor: list[Annotated[int, Field(ge=0, le=161)]] = Field(min_length=2, max_length=2)
    items: list[Icon] = Field(min_length=36, max_length=36)
    armor: list[Icon] = Field(min_length=4, max_length=4)
    offhand: Icon


_SCREEN = TypeAdapter(Annotated[Play | Inventory, Field(discriminator="screen")])


def player_view(frame, side):
    """Fail closed on extra fields, including nested referee data or an old bridge."""
    view = _SCREEN.validate_python(frame["observations"][side])
    if isinstance(view, Inventory) and view.cursor[1] > 71:
        raise ValueError("Inventory cursor outside the menu")
    return view.model_dump()


class Action(Wire):
    forward: int = Field(0, ge=-1, le=1)
    strafe: int = Field(0, ge=-1, le=1)
    mouseX: int = Field(0, ge=-600, le=600)
    mouseY: int = Field(0, ge=-600, le=600)
    slot: int | None = Field(None, ge=1, le=9)
    jump: bool = False
    sneak: bool = False
    sprint: bool = False
    attack: bool = False
    use: bool = False
    swap: bool = False
    drop: bool = False
    inventory: bool = False

    @field_validator("forward", "strafe", "mouseX", "mouseY", "slot", mode="before")
    @classmethod
    def whole_numbers(cls, value):
        # A protobuf Struct encodes every number as a double. Accept the same
        # integer values in JSON and practice without coercing booleans or text.
        if type(value) is float and value.is_integer():
            return int(value)
        return value

    def checked(self, screen="play"):
        if screen not in ("play", "inventory"):
            raise ValueError("Unknown screen")
        if self.attack and self.use:
            raise ValueError("Choose attack or use")
        if self.sprint and self.sneak:
            raise ValueError("Choose sprint or sneak")
        if self.swap and self.drop:
            raise ValueError("Choose swap or drop")
        keys = self.model_dump()
        pressed = {name for name, value in keys.items() if value}
        if self.inventory and pressed != {"inventory"}:
            raise ValueError("Toggle inventory on its own")
        if screen == "inventory" and pressed - {"mouseX", "mouseY", "slot", "inventory"}:
            raise ValueError("Close the inventory before playing")
        return keys


def spar(obs):
    """A practice opponent that has only its own screen and the same buttons."""
    if obs["screen"] != "play":
        return Action(inventory=True).checked(obs["screen"])
    cells = [(x, y) for y, row in enumerate(obs["view"]) for x, ch in enumerate(row) if ch == "P"]
    if not cells:
        return Action(mouseX=80).checked()
    x = sum(col for col, _ in cells) / len(cells)
    top, bottom = cells[0][1], cells[-1][1]
    height = bottom - top + 1
    y = top + min(3, (bottom - top) / 3)

    def aim(offset):
        return round(math.degrees(math.atan(offset / 17)) / 0.15)

    return Action(
        forward=int(height < 11),
        mouseX=aim(x - 16),
        mouseY=aim(y - 9),
        attack=height >= 8 and obs["hud"]["charged"],
    ).checked()
