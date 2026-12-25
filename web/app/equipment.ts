import { Euler, Matrix4, Vector3 } from "three";

type Part = { from: XYZ; to: XYZ; sides: (number[] | null)[] };
type Pose = [XYZ, XYZ, XYZ];
type HeldArtwork = {
  hands: Record<string, { pose: string; tile?: number; parts?: Part[] }>;
  tiles: string[];
  poses: Record<string, Pose[]>;
  glint: string;
  shield: string;
  trident: string;
};

export type Stack = {
  id: string;
  count?: number;
  potion?: string | null;
  enchantments?: Record<string, number>;
  components?: string;
};
export type Stacks = Record<string, Stack>;
type Icon = { name: string; image: string; effects?: string[] };
export type Artwork = {
  icons: Record<string, Icon>;
  armor: Record<string, string>;
  held: HeldArtwork;
  empty: Record<string, string>;
  background: string;
  book: string;
  font: string;
};

let artwork: Promise<Artwork> | undefined;
export function loadArtwork() {
  return (artwork ??= fetch("/inventory.json", { cache: "no-cache" })
    .then((response) => {
      if (!response.ok) throw Error("Inventory artwork unavailable");
      return response.json();
    })
    .catch((error) => {
      artwork = undefined;
      throw error;
    }));
}

export function potionId(item: Stack) {
  // Replays carry the Java component patch, including the potion registry key.
  return (
    item.potion ??
    item.components?.match(/minecraft:potion \/ minecraft:([a-z0-9_]+)\]/)?.[1]
  );
}

export function iconFor(art: Artwork | undefined, item?: Stack) {
  if (!art || !item?.id || !Object.hasOwn(art.icons, item.id)) return;
  return art.icons[item.id + "/" + potionId(item)] ?? art.icons[item.id];
}

export type XYZ = [number, number, number];
// Texture and pixel bounds, in the same order as the block atlas faces.
export type Face = [ImageData, number, number, number, number];

type Renderer = {
  box(matrix: Matrix4, origin: XYZ, size: XYZ, faces: (Face | null)[]): void;
};

export function forEachFace(
  emit: (o: Vector3, a: Vector3, b: Vector3, face: Face | null) => void,
  matrix: Matrix4,
  origin: XYZ,
  [w, h, d]: XYZ,
  faces: (Face | null)[],
) {
  const o = new Vector3(...origin).applyMatrix4(matrix);
  const x = new Vector3().setFromMatrixColumn(matrix, 0).multiplyScalar(w);
  const y = new Vector3().setFromMatrixColumn(matrix, 1).multiplyScalar(h);
  const z = new Vector3().setFromMatrixColumn(matrix, 2).multiplyScalar(d);
  const back = o.clone().add(z);
  emit(o, x, y, faces[0]);
  emit(back, z.clone().negate(), y, faces[1]);
  emit(o.clone().add(x), z, y, faces[2]);
  emit(back.clone().add(x), x.clone().negate(), y, faces[3]);
  emit(back, x, z.clone().negate(), faces[4]);
  emit(o.add(y), x, z, faces[5]);
}

const images = new Map<string, Promise<ImageData>>();
export function hasGlint(stack?: Stack) {
  return (
    !!Object.keys(stack?.enchantments ?? {}).length ||
    // Recorded ItemStacks carry a component patch, unlike editable kits.
    (typeof stack?.components === "string" &&
      stack.components.includes("minecraft:enchantments")) ||
    stack?.id === "enchanted_golden_apple" ||
    stack?.id === "enchanted_book"
  );
}

async function texture(src: string, glow?: string) {
  const image = new Image();
  image.src = src;
  await image.decode();
  const canvas = document.createElement("canvas");
  canvas.width = image.width;
  canvas.height = image.height;
  const ctx = canvas.getContext("2d")!;
  ctx.drawImage(image, 0, 0);
  if (glow) {
    const glint = new Image();
    glint.src = glow;
    await glint.decode();
    ctx.globalCompositeOperation = "screen";
    ctx.globalAlpha = 0.65;
    ctx.drawImage(glint, 0, 0, image.width * 2, image.height * 2);
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "destination-in";
    ctx.drawImage(image, 0, 0);
  }
  return ctx.getImageData(0, 0, image.width, image.height);
}

export function pixels(src: string, glow?: string) {
  const key = glow ? "enchanted:" + src : src;
  if (!images.has(key)) images.set(key, texture(src, glow));
  return images.get(key)!;
}

const rad = Math.PI / 180;
export function pose([x, y, z]: XYZ, [rx, ry, rz]: XYZ = [0, 0, 0]) {
  return new Matrix4()
    .makeRotationFromEuler(new Euler(rx * rad, ry * rad, rz * rad))
    .setPosition(x, y, z);
}

// Java entity skins wrap the sides in a strip, with top and bottom above.
export function box(
  r: Renderer,
  m: Matrix4,
  skin: ImageData | undefined,
  [x, y, z]: XYZ,
  [w, h, d]: XYZ,
  u: number,
  v: number,
  grow = 0,
) {
  if (!skin) return;
  const face = (a: number, b: number, width: number, height: number): Face => [
    skin,
    a,
    b,
    a + width,
    b + height,
  ];
  r.box(
    m,
    [x - grow, y - grow, z - grow],
    [w + 2 * grow, h + 2 * grow, d + 2 * grow],
    [
      face(u + d, v + d, w, h),
      face(u, v + d, d, h),
      face(u + d + w, v + d, d, h),
      face(u + d * 2 + w, v + d, w, h),
      face(u + d, v, w, d),
      face(u + d + w, v, w, d),
    ],
  );
}

// Generated items are one model pixel thick. Extruding opaque texels keeps
// the edge and handle visible even when the blade points at the camera.
function sprite(image: ImageData) {
  const voxels: { origin: XYZ; faces: (Face | null)[] }[] = [];
  const step = image.width / 16;
  const solid = (x: number, y: number) =>
    x >= 0 &&
    x < 16 &&
    y >= 0 &&
    y < 16 &&
    image.data[4 * step * (y * image.width + x) + 3] >= 32;
  for (let y = 0; y < 16; y++) {
    for (let x = 0; x < 16; x++) {
      if (!solid(x, y)) continue;
      const u = x * step,
        v = y * step;
      const face: Face = [image, u, v, u + step, v + step];
      voxels.push({
        origin: [x - 8, y - 8, -0.5],
        faces: [
          face,
          solid(x - 1, y) ? null : face,
          solid(x + 1, y) ? null : face,
          face,
          solid(x, y - 1) ? null : face,
          solid(x, y + 1) ? null : face,
        ],
      });
    }
  }
  return (r: Renderer, m: Matrix4) => {
    for (const { origin, faces } of voxels) r.box(m, origin, [1, 1, 1], faces);
  };
}

export async function hand(
  artwork: Artwork,
  stack: Stack | undefined,
  left: boolean,
) {
  const icon = iconFor(artwork, stack)?.image;
  if (!icon || !stack || stack.id === "air" || stack.count === 0) return;
  const art = artwork.held;
  const { id } = stack;
  const glow = hasGlint(stack) ? art.glint : undefined;
  const model = art.hands[id];
  const views = art.poses[model?.pose ?? "generated"];
  const [[rx, ry, rz], [x, y, z], scale] = (left && views[1]) || views[0];
  const sign = left ? -1 : 1;
  // Shoulder -> grip -> third-person display transform. Item coordinates
  // point up and towards the camera, opposite the entity's Y and Z axes.
  const grip = pose([0, 0, 0], [-90, 180, 0])
    .multiply(pose([sign, 2, -10]))
    .multiply(pose([sign * x, y, z], [rx, sign * ry, sign * rz]))
    .scale(new Vector3(...scale));
  if (id === "shield" || id === "trident") grip.multiply(pose([-8, -8, -8]));
  grip.scale(new Vector3(1, -1, -1));
  const parts = await Promise.all(
    (model?.parts ?? []).map(async ({ from, to, sides }) => {
      const [x, y, z] = from,
        [x1, y1, z1] = to;
      const faces = await Promise.all(
        [3, 1, 2, 0, 4, 5].map(async (index): Promise<Face | null> => {
          const side = sides[index];
          if (!side) return null;
          const [tile, u = 0, v = 0, u1 = 16, v1 = 16] = side;
          return [await pixels(art.tiles[tile], glow), u, v, u1, v1];
        }),
      );
      return {
        origin: [x - 8, 8 - y1, 8 - z1] as XYZ,
        size: [x1 - x, y1 - y, z1 - z] as XYZ,
        faces,
      };
    }),
  );
  const special =
    id === "shield" || id === "trident"
      ? await pixels(art[id], glow)
      : undefined;
  const item =
    !special && !parts.length
      ? sprite(
          await pixels(
            model?.tile != null ? art.tiles[model.tile] : icon,
            glow,
          ),
        )
      : undefined;
  return (r: Renderer, arm: Matrix4) => {
    const m = arm.clone().multiply(grip);
    if (id === "shield") {
      box(r, m, special, [-6, -11, -2], [12, 22, 1], 0, 0);
      box(r, m, special, [-1, -3, -1], [2, 6, 6], 26, 0);
    } else if (id === "trident") {
      box(r, m, special, [-0.5, 2, -0.5], [1, 25, 1], 0, 6);
      box(r, m, special, [-1.5, 0, -0.5], [3, 2, 1], 4, 0);
      box(r, m, special, [-0.5, -4, -0.5], [1, 4, 1], 0, 0);
      for (const x of [-2.5, 1.5])
        box(r, m, special, [x, -3, -0.5], [1, 4, 1], 4, 3);
    }
    for (const p of parts) r.box(m, p.origin, p.size, p.faces);
    item?.(r, m);
  };
}
