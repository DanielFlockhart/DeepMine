// Keep the versioned Java artwork local and out of the initial dashboard bundle.
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { PNG } from "pngjs";
import items from "minecraft-textures/manifest/26.4.json" with { type: "json" };
import potions from "minecraft-textures/manifest/potions/26.4.json" with { type: "json" };

const require = createRequire(import.meta.url);
const png = (path) =>
  "data:image/png;base64," + readFileSync(require.resolve(path), "base64");
const sprite = (path) =>
  png("mc-assets/dist/other-textures/latest/" + path + ".png");

// Resolve the idle third-person branch once at build time. The atlas and
// version history stay out of the browser, including unused animation frames.
const models = require("mc-assets/dist/blockStatesModels.json").models.latest;
const definitions = require("mc-assets/dist/itemDefinitions.json").latest;
const tiles = [];
const tileIds = new Map();
function atlas(kind) {
  const { textures, tileSize } = require(
    "mc-assets/dist/" + kind + "Atlases.json",
  ).latest;
  const source = PNG.sync.read(
    readFileSync(require.resolve("mc-assets/dist/" + kind + "AtlasLatest.png")),
  );
  return (key) => {
    const coords = textures[key];
    if (!coords) return;
    const id = kind + ":" + key;
    if (!tileIds.has(id)) {
      const tile = new PNG({ width: tileSize, height: tileSize });
      PNG.bitblt(
        source,
        tile,
        coords.u * source.width,
        coords.v * source.height,
        tileSize,
        tileSize,
        0,
        0,
      );
      tileIds.set(id, tiles.length);
      tiles.push(
        "data:image/png;base64," + PNG.sync.write(tile).toString("base64"),
      );
    }
    return tileIds.get(id);
  };
}
const itemTile = atlas("items");
const blockTile = atlas("blocks");
// mc-assets flattens these two base models for the GUI. Keep their Java
// third-person poses here in rotation, translation, scale order.
const poses = {
  generated: [
    [
      [0, 0, 0],
      [0, 3, 1],
      [0.55, 0.55, 0.55],
    ],
  ],
  shield: [
    [
      [0, 90, 0],
      [10, 6, -4],
      [1, 1, 1],
    ],
    [
      [0, 90, 0],
      [10, 6, 12],
      [1, 1, 1],
    ],
  ],
};
const hands = {};
const directions = ["north", "west", "east", "south", "up", "down"];
function handModel(id) {
  if (id === "shield") return { pose: "shield" };
  let def = definitions[id]?.model;
  while (def?.on_false || def?.fallback) def = def.on_false ?? def.fallback;
  let key = (
    def?.base ?? (typeof def?.model === "string" ? def.model : "item/" + id)
  ).replace("minecraft:", "");
  let pose, elements;
  let textures = {};
  for (let model = models[key]; model; model = models[key]) {
    textures = { ...model.textures, ...textures };
    elements ??= model.elements;
    const display = model.display;
    if (!pose && display?.thirdperson_righthand) {
      pose = key;
      poses[pose] ??= [
        display.thirdperson_righthand,
        display.thirdperson_lefthand,
      ]
        .filter(Boolean)
        .map(({ rotation, translation, scale }) => [
          rotation ?? [0, 0, 0],
          translation ?? [0, 0, 0],
          scale ?? [1, 1, 1],
        ]);
    }
    key = model.parent;
  }
  if (!pose) return;
  if (id === "trident") return { pose };
  if (!elements) {
    const tile = itemTile(textures.layer0?.replace("item/", ""));
    if (tile !== undefined) return { pose, tile };
    return;
  }
  // Preserve block faces and UVs so swapping a block into hand shows a solid
  // block. Unsupported special models use the regular generated-item pose.
  if (elements.some((part) => part.rotation)) return;
  const parts = [];
  for (const { from, to, faces } of elements) {
    const sides = [];
    for (const name of directions) {
      const face = faces[name];
      if (!face) {
        sides.push(null);
        continue;
      }
      let t = face.texture;
      const seen = new Set();
      while (t?.includes("#")) {
        if (seen.has(t)) return;
        seen.add(t);
        t = textures[t.split("#")[1]];
      }
      const tile = t?.startsWith("item/")
        ? itemTile(t.slice(5))
        : blockTile(t?.replace("block/", ""));
      if (tile === undefined) return;
      sides.push([tile, ...(face.uv ?? [])]);
    }
    parts.push({ from, to, sides });
  }
  return { pose, parts };
}

const icons = {};
for (const item of [...items.items, ...potions.items.filter((p) => p.potion)]) {
  const id = item.id.slice("minecraft:".length);
  const key = item.potion
    ? id + "/" + item.potion.slice("minecraft:".length)
    : id;
  icons[key] = {
    name: item.readable,
    image: png("minecraft-textures/assets/" + item.texture),
    effects: item.tooltip,
  };
  if (!item.potion) hands[id] = handModel(id);
}

const armor = {};
armor.skin =
  "data:image/svg+xml;base64," + readFileSync("app/player.svg", "base64");
for (const material of [
  "chainmail",
  "copper",
  "diamond",
  "gold",
  "iron",
  "leather",
  "netherite",
]) {
  armor[material] = sprite("entity/equipment/humanoid/" + material);
  armor[material + "_legs"] = sprite(
    "entity/equipment/humanoid_leggings/" + material,
  );
}
armor.turtle = sprite("entity/equipment/humanoid/turtle_scute");
armor.elytra = sprite("entity/equipment/wings/elytra");

const output = process.argv[2];
mkdirSync(output, { recursive: true });
if (output === "public-build")
  copyFileSync("index.html", output + "/index.html");
writeFileSync(
  output + "/inventory.json",
  JSON.stringify({
    icons,
    armor,
    held: {
      hands,
      tiles,
      poses,
      glint: sprite("misc/enchanted_glint_item"),
      shield: sprite("entity/shield_base_nopattern"),
      trident: sprite("entity/trident"),
    },
    background: sprite("gui/container/inventory"),
    book: sprite("gui/sprites/recipe_book/button"),
    font: sprite("font/ascii"),
    empty: {
      head: sprite("gui/sprites/container/slot/helmet"),
      chest: sprite("gui/sprites/container/slot/chestplate"),
      legs: sprite("gui/sprites/container/slot/leggings"),
      feet: sprite("gui/sprites/container/slot/boots"),
      offhand: sprite("gui/sprites/container/slot/shield"),
    },
  }),
);
