/** El robotito de Guido en cubos: saco azul, corbata roja, auriculares con micrófono, ojos de luz y propulsor. */
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { Box, useMovie, type Expression, type Look } from "ekia-motion";
import { Voxels, insideRounded, type Cells } from "./voxels";

const INK = {
  shell: "#F3F5F9", shellShade: "#C3CBDA", visor: "#090B12", eye: "#FFD000", red: "#D92B3A", redDark: "#8E1826",
  navy: "#2B4180", navyLight: "#3D59A6", navyDark: "#1A2850", shirt: "#F4F5F8", gold: "#FFC61A", joint: "#4A5164",
};
/** Mismo largo de brazo que la persona de EKIA: las manos llegan a los mismos objetos. */
const UPPER = 0.36, FORE = 0.42;

/** Fueguito que lo mantiene en el aire. */
function Flame({ radius = 0.11, height = 0.3 }) {
  const flame = useRef<THREE.Group>(null!);
  useMovie((time) => { flame.current.scale.set(1 + Math.sin(time * 31) * 0.06, 1 + Math.sin(time * 23) * 0.12 + Math.sin(time * 41) * 0.06, 1); });
  const layers = useMemo(() => [[1, 1, "#F26A14", 1.1], [0.72, 0.78, "#FFB400", 1.5], [0.42, 0.5, "#FFF0A8", 2]].map(([wide, tall, color, power]) => {
    const profile = Array.from({ length: 14 }, (_, i) => { const at = i / 13; return new THREE.Vector2(Math.sin(Math.PI * Math.min(1, 0.32 + at * 0.68)) * radius * (wide as number), -at * height * (tall as number)); });
    return { geometry: new THREE.LatheGeometry(profile, 24), color: new THREE.Color(color as string).multiplyScalar(power as number) };
  }), []);
  return <group ref={flame}>{layers.map(({ geometry, color }, index) => <mesh key={index} geometry={geometry} position-z={index * 0.03}>
    <meshBasicMaterial color={color} side={THREE.DoubleSide} transparent opacity={0.92} /></mesh>)}</group>;
}

const FACE = { width: 46, height: 32, eyeWidth: 9, eyeHeight: 13, left: 9, right: 28, top: 11, brow: 6 };
/** Ojos y cejas de luz: arcos cuando se alegra, ceja interior arriba cuando se preocupa y abajo cuando hace fuerza. */
function drawEyes(context: CanvasRenderingContext2D, { brow, mouth, gaze, openness }: Expression) {
  const { eyeWidth, eyeHeight } = FACE, happy = mouth === "grin", effort = brow === -2 || mouth === "effort", sad = !effort && (brow < 0 || mouth === "sad");
  const dot = (x: number, y: number) => context.fillRect(x + gaze[0] * 3, y + (happy ? 0 : gaze[1] * 2), 1, 1);
  context.fillStyle = INK.eye;
  const tall = Math.max(2, Math.round(eyeHeight * Math.min(openness, effort ? 0.5 : sad ? 0.8 : 1))), from = FACE.top + Math.floor((eyeHeight - tall) / 2);
  [FACE.left, FACE.right].forEach((left, index) => {
    for (let x = 0; x < eyeWidth; x++) {
      const inner = index === 0 ? x : eyeWidth - 1 - x, side = Math.abs(x + 0.5 - eyeWidth / 2);
      if (happy) for (let y = 0; y < 9; y++) { const far = Math.hypot(side, Math.min(0, y + 0.5 - eyeWidth / 2)); if (far <= eyeWidth / 2 && far >= eyeWidth / 2 - 2.6) dot(left + x, FACE.top + 2 + y); }
      else for (let y = 0; y < tall; y++) {
        const radius = Math.min(eyeWidth, tall) / 2, dx = Math.max(0, side - (eyeWidth / 2 - radius)), dy = Math.max(0, Math.abs(y + 0.5 - tall / 2) - (tall / 2 - radius));
        if (Math.hypot(dx, dy) <= radius) dot(left + x, from + y);
      }
      const tilt = sad ? 1 - Math.round((inner / (eyeWidth - 1)) * 4) : effort ? 2 - Math.round(inner / (eyeWidth - 1)) : brow > 0 ? -1 : 0;
      dot(left + x, FACE.brow + tilt); dot(left + x, FACE.brow + 1 + tilt);
    }
  });
}

const U = 0.0335;
const HEAD_CELLS: [number, number, number] = [30, 23, 20], BODY_CELLS: [number, number, number] = [24, 20, 13];
function paintHead(x: number, y: number, z: number) {
  if (!insideRounded([x, y, z], HEAD_CELLS, 7)) return null;
  const dx = Math.max(0, Math.abs(x + 0.5 - 15) - 7.5), dy = Math.max(0, Math.abs(y + 0.5 - 11) - 4);
  const visor = Math.hypot(dx, dy) <= 4;
  if (visor && z === 19) return null;
  if (visor && z >= 17) return INK.visor;
  return y < 3 ? INK.shellShade : INK.shell;
}
/** Front of the suit, from top to bottom: s shirt, r tie, d dark tie, l lapel, n navy, k seam, g gold, y handkerchief. */
const SUIT = [
  "nnnnnnllsssrrsssllnnnnnn", "nnnnnnlllssrrssllLnnnnnn", "nnnnnnlllsrrrrslllnnnnnn", "nnnnnnnlllsrrslllnnnnnnn", "nnnnnnnlllsrrslllnyynnnn", "nnnnnnnnllsrrsllnyyyynnn",
  "nnnnnnnnllrrrrllnkkkknnn", "nnnnnnnnnlrrrrlnnnnnnnnn", "nnnnnnnnnlrrrrlnnnnnnnnn", "nnnnnnnnnnlrrlnnnnnnnnnn", "nnnnnnnnnnnlknnnnnnnnnnn", "nnnnnnnnnnnnkggnnnnnnnnn", "nnnnnnnnnnnnkggnnnnnnnnn", "nnnnnnnnnnnnknnnnnnnnnnn",
  "nnkkkkknnnnnkggnnkkkkknn", "nnnnnnnnnnnnkggnnnnnnnnn", "nnnnnnnnnnnnknnnnnnnnnnn", "nnnnnnnnnnnkkknnnnnnnnnn", "nnnnnnnnnnnkkknnnnnnnnnn", "nnnnnnnnnnkkkkknnnnnnnnn",
];
const THREADS: Record<string, string> = { s: INK.shirt, r: INK.red, l: INK.navyLight, L: INK.navyLight, n: INK.navy, k: INK.navyDark, g: INK.gold, y: INK.gold };
function paintBody(x: number, y: number, z: number) {
  const row = 19 - y, waist = row < 2 ? 2 - row : row > 6 && row < 14 ? 1 : 0;
  if (x < waist || x >= 24 - waist || !insideRounded([x, y, z], BODY_CELLS, 3.5)) return null;
  const thread = SUIT[row][x];
  if (z === 12) return "srlLgy".includes(thread) ? THREADS[thread] : null;
  return z === 11 ? THREADS[thread] : INK.navy;
}
const pixelArm = (length: number, color: string, wide = 6) => <Voxels cells={[wide, Math.round(length / U), wide]} unit={U} position-y={-length / 2 + U}
  paint={(x, y, z) => (insideRounded([x, y, z], [wide, Math.round(length / U), wide], 2) ? color : null)} />;
export const robot: Look = {
  build: { hip: 0.62, neck: 0.7, head: 0.4, shoulder: [0.45, 0.56], rest: [0.55, -0.12], hover: 0.03, upper: UPPER, fore: FORE },
  Head: () => <>
    <Voxels cells={HEAD_CELLS} unit={U} paint={paintHead} />
    {[-1, 1].map((side) => <Voxels key={side} cells={[5, 11, 11]} unit={U} position={[side * 0.575, -0.01, 0]}
      paint={(x, y, z) => { const outer = side > 0 ? x : 4 - x, far = Math.hypot(y - 5, z - 5); return far > (outer === 4 ? 3.6 : 5.4) ? null : outer < 1 ? INK.redDark : outer === 4 && far < 1.6 ? INK.shell : INK.red; }} />)}
    <Voxels cells={[36, 15, 5]} unit={U} position={[0, 0.28, 0]}
      paint={(x, y) => { const far = Math.max(0, Math.abs(x + 0.5 - 18) - 9), up = Math.max(0, y + 0.5 - 6), round = Math.hypot(far, up); return round <= 9 && round > 7 && (far > 0 || up > 7) ? INK.red : null; }} />
    <Voxels cells={[2, 2, 10]} unit={U * 0.8} position={[0.53, -0.25, 0.16]} paint={() => INK.joint} rotation-y={-0.25} /><Voxels cells={[5, 2, 2]} unit={U * 0.9} position={[0.42, -0.26, 0.31]} paint={(x) => (x < 3 ? INK.gold : INK.joint)} />
  </>,
  Torso: () => <><Voxels cells={BODY_CELLS} unit={U} position={[0, 0.335, 0]} paint={paintBody} />
    <Voxels cells={[8, 3, 7]} unit={U} position={[0, 0.7, 0]} paint={() => INK.joint} /><Voxels cells={[10, 2, 7]} unit={U} position={[0, -0.03, 0]} paint={() => INK.joint} />
    <group position-y={-0.06}><Flame radius={0.12} height={0.3} /></group></>,
  UpperArm: () => pixelArm(UPPER + 0.1, INK.navy), Forearm: () => <>{pixelArm(FORE - 0.1, INK.navy)}<group position-y={-FORE + 0.16}>{pixelArm(0.08, INK.shirt)}</group></>,
  Hand: ({ side, finger }) => <><Voxels cells={[6, 6, 5]} unit={U} paint={(x, y, z) => (insideRounded([x, y, z], [6, 6, 5], 2) ? INK.shell : null)} />
    <Voxels cells={[2, 4, 3]} unit={U} position={[-side * 0.12, 0.02, 0.02]} paint={() => INK.shell} /><Box meshRef={finger} size={[0.075, 0.2, 0.075]} color={INK.shell} position={[-side * 0.03, -0.13, 0]} /></>,
  face: { pixels: [46, 32], size: [23 * U, 16 * U], position: [0, -0.02, 9 * U + 0.004], draw: drawEyes, glow: 1.1 },
};
