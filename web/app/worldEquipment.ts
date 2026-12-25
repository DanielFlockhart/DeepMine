import * as T from "three";
import {
  type Stack,
  type Face,
  forEachFace,
  hand,
  hasGlint,
  loadArtwork,
  pose,
  potionId,
} from "./equipment";

// The inventory and the world use the same cuboids, UVs and grip transforms.
// Batch all faces with the same texture into a single draw call per hand.
function meshes(
  draw: NonNullable<Awaited<ReturnType<typeof hand>>>,
  sign: number,
) {
  const surfaces = new Map<
    ImageData,
    { positions: number[]; uv: number[]; indices: number[] }
  >();
  function emit(o: T.Vector3, a: T.Vector3, b: T.Vector3, face: Face | null) {
    if (!face) return;
    const [image, u, v, u1, v1] = face;
    if (!surfaces.has(image))
      surfaces.set(image, { positions: [], uv: [], indices: [] });
    const { positions, uv, indices } = surfaces.get(image)!;
    const i = positions.length / 3;
    const point = (p: T.Vector3, x: number, y: number) => {
      positions.push(p.x / 16, -p.y / 16, -p.z / 16);
      uv.push(x / image.width, y / image.height);
    };
    point(o, u, v);
    point(o.clone().add(b), u, v1);
    point(o.clone().add(b).add(a), u1, v1);
    point(o.clone().add(a), u1, v);
    indices.push(i, i + 1, i + 2, i, i + 2, i + 3);
  }
  draw({ box: (...args) => forEachFace(emit, ...args) }, pose([sign, 0, 0]));
  return Array.from(surfaces, ([image, { positions, uv, indices }]) => {
    const geometry = new T.BufferGeometry();
    geometry.setAttribute(
      "position",
      new T.Float32BufferAttribute(positions, 3),
    );
    geometry.setAttribute("uv", new T.Float32BufferAttribute(uv, 2));
    geometry.setIndex(indices);
    geometry.computeVertexNormals();
    const map = new T.DataTexture(
      new Uint8Array(image.data.buffer),
      image.width,
      image.height,
    );
    map.colorSpace = T.SRGBColorSpace;
    map.needsUpdate = true;
    return new T.Mesh(
      geometry,
      new T.MeshLambertMaterial({ map, alphaTest: 0.12 }),
    );
  });
}

export function equipArm(
  player: T.Group,
  box: T.BoxGeometry,
  color: number,
  left: boolean,
) {
  const sign = left ? -1 : 1;
  const arm = new T.Group();
  arm.position.set(-0.45 * sign, 1.18, 0);
  const sleeve = new T.Mesh(box, new T.MeshStandardMaterial({ color }));
  sleeve.scale.set(0.24, 0.76, 0.34);
  sleeve.position.y = -0.25;
  arm.add(sleeve);
  player.add(arm);
  let active = "";
  let previous: Stack | undefined;
  let equipment: ReturnType<typeof meshes> = [];
  let revision = 0;
  return (stack?: Stack) => {
    if (stack === previous) return;
    previous = stack;
    const key =
      stack?.id && stack.id !== "air" && stack.count !== 0
        ? [stack.id, potionId(stack), hasGlint(stack)].join("/")
        : "";
    if (key === active) return;
    active = key;
    const request = ++revision;
    for (const mesh of equipment) {
      arm.remove(mesh);
      mesh.geometry.dispose();
      mesh.material.map?.dispose();
      mesh.material.dispose();
    }
    equipment = [];
    arm.rotation.set(0, 0, 0);
    if (!key) return;
    loadArtwork()
      .then((art) => hand(art, stack, left))
      .then((draw) => {
        // The replay may have advanced or been closed while textures loaded.
        if (!draw || revision !== request) return;
        equipment = meshes(draw, sign);
        for (const mesh of equipment) arm.add(mesh);
        arm.rotation.set(-Math.PI / 10, 0, (sign * Math.PI) / 60);
      })
      .catch(() => {
        /* Keep the map usable if local textures are unavailable. */
      });
  };
}
