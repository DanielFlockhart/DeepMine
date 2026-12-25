import { useEffect, useRef } from "react";
import { Vector3 } from "three";
import {
  type Artwork,
  type Stacks,
  type XYZ,
  pixels,
  hasGlint,
  pose,
  box,
  hand,
} from "./equipment";
import { PreviewRaster } from "./previewRaster";

type Props = { art: Artwork; stacks: Stacks };

async function player({ art, stacks }: Props) {
  const { armor, held } = art;
  const layer = (slot: string, part: string) => {
    const id = stacks[slot]?.id;
    if (!id?.endsWith("_" + part)) return;
    const material = id.split("_")[0].replace("golden", "gold");
    const src = armor[material + (slot === "legs" ? "_legs" : "")];
    return src
      ? pixels(src, hasGlint(stacks[slot]) ? held.glint : undefined)
      : undefined;
  };
  const [skin, helmet, chest, legs, boots, wings, right, left] =
    await Promise.all([
      pixels(armor.skin),
      layer("head", "helmet"),
      layer("chest", "chestplate"),
      layer("legs", "leggings"),
      layer("feet", "boots"),
      stacks.chest?.id === "elytra"
        ? pixels(armor.elytra, hasGlint(stacks.chest) ? held.glint : undefined)
        : undefined,
      hand(art, stacks[0], false),
      hand(art, stacks.offhand, true),
    ]);
  return (r: PreviewRaster, scale: number, yaw: number, pitch: number) => {
    const body = pose([24.5 * scale, 36 * scale, 0], [pitch, yaw, 0])
      .scale(new Vector3().setScalar(1.875 * scale))
      .multiply(pose([0, -16, 0]));
    const head = body.clone().multiply(pose([0, 8, 0], [pitch, yaw, 0]));
    box(r, head, skin, [-4, -8, -4], [8, 8, 8], 0, 0);
    box(r, head, helmet, [-4, -8, -4], [8, 8, 8], 0, 0, 1);
    box(r, body, skin, [-4, 8, -2], [8, 12, 4], 16, 16);
    box(r, body, legs, [-4, 8, -2], [8, 12, 4], 16, 16, 0.5);
    box(r, body, chest, [-4, 8, -2], [8, 12, 4], 16, 16, 1);
    for (const sign of [1, -1]) {
      const item = sign === 1 ? right : left;
      const arm = body
        .clone()
        .multiply(pose([-5 * sign, 10, 0], [item ? -18 : 0, 0, sign * 3]));
      const sleeve: XYZ = [-2 - sign, -2, -2];
      box(r, arm, skin, sleeve, [4, 12, 4], 40, 16);
      box(r, arm, chest, sleeve, [4, 12, 4], 40, 16, 1);
      item?.(r, arm);
      const leg: XYZ = [-2 - 2 * sign, 20, -2];
      box(r, body, skin, leg, [4, 12, 4], 0, 16);
      box(r, body, legs, leg, [4, 12, 4], 0, 16, 0.5);
      box(r, body, boots, leg, [4, 12, 4], 0, 16, 1);
      if (wings) {
        const wing = body.clone().multiply(pose([0, 8, 3], [15, 0, sign * 12]));
        box(r, wing, wings, [sign === 1 ? -10 : 0, 0, 0], [10, 20, 2], 32, 0);
      }
    }
  };
}

const resting = { yaw: -23, pitch: -5 };
export function PlayerPreview(props: Props) {
  const ref = useRef<HTMLCanvasElement>(null);
  const aim = useRef(resting);
  useEffect(() => {
    const canvas = ref.current!;
    const panel = canvas.parentElement!;
    const raster = new PreviewRaster(canvas.getContext("2d")!);
    let frame = 0,
      disposed = false;
    let render: Awaited<ReturnType<typeof player>>;
    function draw() {
      frame = 0;
      if (render)
        raster.draw(() =>
          render(raster, canvas.width / 49, aim.current.yaw, aim.current.pitch),
        );
    }
    function look(event: PointerEvent) {
      if (event.pointerType !== "mouse") return;
      const bounds = panel.getBoundingClientRect();
      const x = ((event.clientX - bounds.left) * 176) / bounds.width - 50.5;
      const y = ((event.clientY - bounds.top) * 166) / bounds.height - 43;
      aim.current =
        event.type === "pointerleave"
          ? resting
          : {
              yaw: -Math.atan(x / 40) * 20,
              pitch: Math.atan(y / 40) * 20,
            };
      if (!frame) frame = requestAnimationFrame(draw);
    }
    player(props).then((model) => {
      if (disposed) return;
      render = model;
      draw();
      canvas.dataset.mainhand = props.stacks[0]?.id ?? "";
      canvas.dataset.offhand = props.stacks.offhand?.id ?? "";
    });
    panel.addEventListener("pointermove", look);
    panel.addEventListener("pointerleave", look);
    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      panel.removeEventListener("pointermove", look);
      panel.removeEventListener("pointerleave", look);
    };
  }, [props.art, props.stacks]);
  return (
    <canvas
      ref={ref}
      width={147}
      height={210}
      className="mc-player"
      aria-hidden="true"
    />
  );
}
