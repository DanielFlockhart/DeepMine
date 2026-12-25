import { Box3, Matrix4, Vector3 } from "three";

import { type Face, type XYZ, forEachFace } from "./equipment";

// The inventory is a small orthographic view. Project textured cuboids into
// one depth buffer so the hands, equipment and player occlude each other even
// on devices without WebGL. One frame is drawn only when the pose changes.
export class PreviewRaster {
  private frame: ImageData;
  private depth: Float32Array;
  private bounds = new Box3();
  private boxes: {
    matrix: Matrix4;
    origin: XYZ;
    size: XYZ;
    faces: (Face | null)[];
  }[] = [];

  constructor(private context: CanvasRenderingContext2D) {
    const { width, height } = context.canvas;
    this.frame = context.createImageData(width, height);
    this.depth = new Float32Array(width * height);
  }

  draw(scene: () => void) {
    this.frame.data.fill(0);
    this.depth.fill(Infinity);
    this.bounds.makeEmpty();
    this.boxes.length = 0;
    scene();

    // Keep the normal Java scale and centre unless a wide item would be cut
    // off by the 49 × 70 viewport. Only zoom out if panning won't fit it.
    const { width, height } = this.frame;
    const { min, max } = this.bounds;
    const zoom = Math.min(
      1,
      (width - 6) / (max.x - min.x),
      (height - 6) / (max.y - min.y),
    );
    const offset = (length: number, low: number, high: number) =>
      Math.min(
        length - 3 - high * zoom,
        Math.max(3 - low * zoom, (length * (1 - zoom)) / 2),
      );
    const view = new Matrix4()
      .makeScale(zoom, zoom, zoom)
      .setPosition(
        offset(width, min.x, max.x),
        offset(height, min.y, max.y),
        0,
      );
    for (const b of this.boxes) {
      forEachFace(
        this.face,
        view.clone().multiply(b.matrix),
        b.origin,
        b.size,
        b.faces,
      );
    }
    this.context.putImageData(this.frame, 0, 0);
  }

  box(matrix: Matrix4, origin: XYZ, size: XYZ, faces: (Face | null)[]) {
    const min = new Vector3(...origin);
    const max = min.clone().add(new Vector3(...size));
    this.bounds.union(new Box3(min, max).applyMatrix4(matrix));
    this.boxes.push({ matrix, origin, size, faces });
  }

  // Invert each projected face's two screen-space axes to sample its UVs
  // at pixel centres. Positive depth points away from the viewer.
  private face = (o: Vector3, a: Vector3, b: Vector3, face: Face | null) => {
    const det = a.x * b.y - a.y * b.x;
    if (!face || det < 0.00001) return;
    const [image, u0, v0, u1, v1] = face;
    const { width, height, data } = this.frame;
    const left = Math.max(
      0,
      Math.floor(o.x + Math.min(0, a.x) + Math.min(0, b.x)),
    );
    const right = Math.min(
      width,
      Math.ceil(o.x + Math.max(0, a.x) + Math.max(0, b.x)),
    );
    const top = Math.max(
      0,
      Math.floor(o.y + Math.min(0, a.y) + Math.min(0, b.y)),
    );
    const bottom = Math.min(
      height,
      Math.ceil(o.y + Math.max(0, a.y) + Math.max(0, b.y)),
    );
    const normal = new Vector3().crossVectors(a, b).normalize();
    const light = Math.min(
      1,
      0.72 + 0.23 * normal.z + 0.27 * normal.y + 0.08 * normal.x,
    );
    for (let y = top; y < bottom; y++) {
      for (let x = left; x < right; x++) {
        const dx = x + 0.5 - o.x,
          dy = y + 0.5 - o.y;
        const u = (dx * b.y - dy * b.x) / det;
        const v = (dy * a.x - dx * a.y) / det;
        if (u < 0 || v < 0 || u >= 1 || v >= 1) continue;
        const z = o.z + u * a.z + v * b.z;
        const pixel = y * width + x;
        // Coincident armor seams keep the first face, avoiding depth noise.
        if (z >= this.depth[pixel] - 0.0001) continue;
        const tx = Math.floor(u0 + u * (u1 - u0));
        const ty = Math.floor(v0 + v * (v1 - v0));
        const i = 4 * (ty * image.width + tx);
        if (image.data[i + 3] < 32) continue;
        this.depth[pixel] = z;
        data[4 * pixel] = image.data[i] * light;
        data[4 * pixel + 1] = image.data[i + 1] * light;
        data[4 * pixel + 2] = image.data[i + 2] * light;
        data[4 * pixel + 3] = 255;
      }
    }
  };
}
