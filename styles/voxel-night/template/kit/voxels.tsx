/** Piezas de cubitos: la base del robotito y de los dibujos. */
import { useMemo } from "react";
import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

export type Cells = [number, number, number];

/** Sólido de cubitos: `paint` da el color de cada celda, o null donde no hay nada. */
export function Voxels({ cells: [width, height, depth], unit, paint, roughness = 0.6, ...rest }:
  { cells: Cells; unit: number; paint: (x: number, y: number, z: number) => string | null; roughness?: number; [prop: string]: unknown }) {
  const geometry = useMemo(() => {
    const parts: THREE.BufferGeometry[] = [], tint = new THREE.Color();
    for (let y = 0; y < height; y++) for (let z = 0; z < depth; z++) for (let x = 0; x < width;) {
      const color = paint(x, y, z); let end = x + 1;
      while (end < width && paint(end, y, z) === color) end++;
      if (color) {
        const run = new THREE.BoxGeometry((end - x) * unit, unit, unit), colors = new Float32Array(24 * 3);
        run.translate(((x + end) / 2 - width / 2) * unit, (y + 0.5 - height / 2) * unit, (z + 0.5 - depth / 2) * unit);
        tint.set(color); for (let i = 0; i < 24; i++) tint.toArray(colors, i * 3);
        run.setAttribute("color", new THREE.BufferAttribute(colors, 3)); parts.push(run);
      }
      x = end;
    }
    return mergeGeometries(parts);
  }, []);
  return <mesh geometry={geometry} castShadow receiveShadow {...rest}><meshStandardMaterial vertexColors roughness={roughness} /></mesh>;
}
/** ¿El centro de la celda cae adentro de una caja redondeada que llena la grilla? */
export function insideRounded([x, y, z]: Cells, [width, height, depth]: Cells, radius: number) {
  const out = [[x, width], [y, height], [z, depth]].map(([at, size]) => Math.max(0, Math.abs(at + 0.5 - size / 2) - (size / 2 - radius)));
  return Math.hypot(...out) <= radius;
}
