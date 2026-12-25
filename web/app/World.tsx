"use client";
import React, { useEffect, useMemo, useRef, useState } from "react";
import * as T from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { equipArm } from "./worldEquipment";
const colors: Record<string, number> = {
  grass_block: 0x76bc60,
  oak_log: 0x845739,
  oak_leaves: 0x379253,
  stone: 0x738493,
  sand: 0xf3db95,
  end_stone: 0xe6d899,
  netherrack: 0xb94b3f,
  terracotta: 0xcd8052,
  water: 0x3387ce,
  obsidian: 0x45315b,
  lava: 0xff7722,
};
export function World({
  blocks: terrain,
  players = [],
  entities = [],
  follow = -1,
  hero = false,
  cave = false,
  arenaSize,
}: {
  blocks: any[];
  players?: any[];
  entities?: any[];
  follow?: number;
  hero?: boolean;
  cave?: boolean;
  arenaSize?: number;
}) {
  const [showRoof, setShowRoof] = useState(false);
  // The cave generator emits a stone roof from y=7 to 9. Replays can split
  // each column into single blocks. Only cut it away in the viewer.
  const blocks = useMemo(
    () =>
      cave && !showRoof
        ? terrain.filter(
            ([, y, , top, id]) => id !== "stone" || y < 7 || top > 9,
          )
        : terrain,
    [terrain, cave, showRoof],
  );
  const ref = useRef<HTMLDivElement>(null),
    current = useRef({ players, entities, follow, blocks });
  current.current = { players, entities, follow, blocks };
  useEffect(() => {
    const el = ref.current!;
    if (!blocks?.length) return;
    let r: T.WebGLRenderer;
    try {
      r = new T.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      return;
    }
    el.append(r.domElement);
    const scene = new T.Scene(),
      camera = new T.PerspectiveCamera(37, 1, 0.1, 500),
      controls = new OrbitControls(camera, r.domElement);
    controls.enableDamping = true;
    controls.maxPolarAngle = 1.55;
    controls.enabled = !hero;
    const sun = new T.DirectionalLight(0xfff5de, 2.1);
    sun.position.set(-25, 40, 14);
    scene.add(sun, new T.HemisphereLight(0xeeffff, 0x675077, 1.7));
    const box = new T.BoxGeometry();
    const size = arenaSize
      ? Math.max(12, arenaSize / 2)
      : blocks.reduce(
          (r, b) => Math.max(r, Math.abs(b[0]), Math.abs(b[2])),
          12,
        );
    function createTerrain(blocks: any[]) {
      let terrain = new T.InstancedMesh(
        box,
        new T.MeshStandardMaterial({ roughness: 1, flatShading: true }),
        blocks.length,
      );

      const dummy = new T.Object3D();
      blocks.forEach(([x, y, z, h, id], i) => {
        dummy.scale.set(1, h - y + 1, 1);
        dummy.position.set(x + 0.5, (y + h + 1) / 2, z + 0.5);
        dummy.updateMatrix();
        terrain.setMatrixAt(i, dummy.matrix);
        terrain.setColorAt(
          i,
          new T.Color(colors[id] || 0x948774).multiplyScalar(
            0.92 + 0.12 * Math.sin(x * 432 + z * 308),
          ),
        );
      });
      scene.add(terrain);
      return terrain;
    }
    let displayed = blocks;
    let terrain = createTerrain(blocks);
    const fighters = [0x8eff87, 0xff826d].map((color) => {
      const g = new T.Group();
      for (const [x, y, z, w, h, d, c] of [
        [0, 1.52, 0, 0.65, 0.65, 0.65, color],
        [0, 0.85, 0, 0.6, 0.68, 0.36, color],
        [-0.17, 0.28, 0, 0.28, 0.56, 0.3, 0x1f2850],
        [0.17, 0.28, 0, 0.28, 0.56, 0.3, 0x1f2850],
        [0, 1.56, 0.33, 0.53, 0.14, 0.03, 0x142534],
      ]) {
        const m = new T.Mesh(box, new T.MeshStandardMaterial({ color: c }));
        m.scale.set(w, h, d);
        m.position.set(x, y, z);
        g.add(m);
      }
      scene.add(g);
      return {
        g,
        right: equipArm(g, box, color, false),
        left: equipArm(g, box, color, true),
      };
    });
    const points = new T.InstancedMesh(
      box,
      new T.MeshBasicMaterial({ color: 0xffb056 }),
      256,
    );
    points.frustumCulled = false;
    scene.add(points);
    const resize = new ResizeObserver(() => {
      if (!el.clientWidth || !el.clientHeight) return;
      r.setSize(el.clientWidth, el.clientHeight);
      camera.aspect = el.clientWidth / el.clientHeight;
      if (!hero) camera.zoom = Math.min(1, camera.aspect / 1.1);
      camera.updateProjectionMatrix();
    });
    resize.observe(el);
    r.setPixelRatio(Math.min(devicePixelRatio, 2));
    camera.position.set(
      size * 0.94,
      size * (hero ? 0.78 : 1.36),
      size * (hero ? 1.12 : 1.55),
    );
    let id = 0;
    function draw() {
      const { players, entities, follow, blocks } = current.current;
      if (displayed !== blocks) {
        scene.remove(terrain);
        terrain.material.dispose();
        terrain.dispose();
        terrain = createTerrain(blocks);
        displayed = blocks;
      }
      fighters.forEach(({ g, right, left }, i) => {
        const p = players[i];
        g.visible = !!p;
        right(p?.main);
        left(p?.offhand);
        if (p) {
          const [x, y, z] = p.pos;
          g.position.set(x, y - 100, z);
          g.rotation.y = (-p.yaw * Math.PI) / 180;
          if (follow === i) {
            camera.position.copy(g.position).add(new T.Vector3(0, 8, 11));
            controls.target.copy(g.position);
          }
        }
      });
      points.count = Math.min(entities.length, 256);
      entities
        .slice(0, 256)
        .forEach(({ pos: [x, y, z] }, i) =>
          points.setMatrixAt(
            i,
            new T.Matrix4().makeScale(0.3, 0.3, 0.3).setPosition(x, y - 100, z),
          ),
        );
      points.instanceMatrix.needsUpdate = true;
      controls.update();
      r.render(scene, camera);
      id = requestAnimationFrame(draw);
    }
    draw();
    return () => {
      cancelAnimationFrame(id);
      resize.disconnect();
      controls.dispose();
      fighters.forEach(({ right, left }) => {
        right();
        left();
      });
      scene.traverse((o: any) => {
        o.geometry?.dispose();
        o.material?.dispose();
        if (o.isInstancedMesh) o.dispose();
      });
      r.dispose();
      r.domElement.remove();
    };
  }, [!!blocks.length, hero, arenaSize]);
  return (
    <>
      <div className="world" ref={ref} />
      {cave && (
        <button
          type="button"
          className="cave-roof"
          onClick={() => setShowRoof(!showRoof)}
        >
          {showRoof ? "Hide cave roof" : "Show cave roof"}
        </button>
      )}
    </>
  );
}
export function skyline() {
  let a: any[] = [];
  for (let x = -20; x <= 20; x++)
    for (let z = -20; z <= 20; z++) {
      let d = Math.hypot(x, z),
        h = Math.round(
          4 * Math.sin(x / 5) * Math.cos(z / 4) + 2 * Math.cos(z / 3) + 1,
        );
      if (d > 18 + Math.sin(x) * 2) continue;
      a.push(
        [x, -9, z, h - 1, "stone"],
        [x, h, z, h, h > 4 ? "stone" : h < 0 ? "water" : "grass_block"],
      );
      if (h > 0 && Math.cos(x * 87 + z * 64) > 0.964) {
        a.push([x, h + 1, z, h + 3, "oak_log"]);
        for (let i = -1; i <= 1; i++)
          for (let j = -1; j <= 1; j++)
            a.push([x + i, h + 4, z + j, h + 5, "oak_leaves"]);
        a.push([x, h + 6, z, h + 6, "oak_leaves"]);
      }
    }
  return a;
}
