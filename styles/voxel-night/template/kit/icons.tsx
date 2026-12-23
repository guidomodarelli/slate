/** Voxel drawings for the text screens. Sizes are in reel pixels; each one tells something with its movement. */
import { useRef } from "react";
import * as THREE from "three";
import { clamp01, easeIn, easeInOut, letteringPosition, mix, pulse, ramp, useMovie, worldPerPixel } from "ekia-motion";
import { Voxels, insideRounded, type Cells } from "./voxels";

const UNIT = worldPerPixel(10), INK = "#1B1614", BONE = "#F4EEE6";
const FRONT = 0.35, OVERSHOOT = 1.9;
/** Arrives, overshoots a little and comes back. */
export const spring = (progress: number) => 1 + (OVERSHOOT + 1) * (progress - 1) ** 3 + OVERSHOOT * (progress - 1) ** 2;
const appear = (time: number, at: number) => Math.max(0.001, ramp(time, at - 0.08, at + 0.32, spring));

interface Place { x: number; y: number; size: number }

// ── Face ──────────────────────────────────────────────────────────────
const FACE_CELLS: Cells = [19, 19, 7];
const EYES = [[6, 11], [6, 12], [6, 10], [12, 11], [12, 12], [12, 10], [7, 11], [7, 12], [7, 10], [11, 11], [11, 12], [11, 10]];
const SMILE = [[4, 7], [5, 6], [6, 5], [7, 4], [8, 4], [9, 4], [10, 4], [11, 4], [12, 5], [13, 6], [14, 7], [5, 7], [13, 7], [6, 6], [12, 6], [7, 5], [8, 5], [9, 5], [10, 5], [11, 5]];
const FROWN = [[5, 3], [6, 4], [7, 5], [8, 5], [9, 5], [10, 5], [11, 5], [12, 4], [13, 3], [6, 3], [12, 3], [7, 4], [11, 4]];
const TEAR = [[13, 8], [13, 7], [13, 6], [14, 7], [14, 6]];
const has = (cells: number[][], x: number, y: number) => cells.some(([column, row]) => column === x && row === y);
const paintFace = (sad: boolean) => (x: number, y: number, z: number) => {
  const far = Math.hypot(x - 9, y - 9), rim = z === 0 || z === 6 ? 8.4 : 9.5;
  if (far > rim) return null;
  if (z === 6 && (has(EYES, x, y) || has(sad ? FROWN : SMILE, x, y))) return INK;
  if (z === 6 && sad && has(TEAR, x, y)) return "#D8F4FF";
  if (sad) return y < 4 ? "#3E7F92" : "#5FA6B8";
  return y < 4 ? "#E89A12" : "#FFC61A";
};

/** Someone waiting: spins, turns sad at `saddens` and flies away at `leaves`. */
export function WaitingFace({ x, y, size, at, saddens, leaves, push }: Place & { at: number; saddens: number; leaves: number; push: readonly [number, number] }) {
  const holder = useRef<THREE.Group>(null!), happy = useRef<THREE.Group>(null!), sad = useRef<THREE.Group>(null!);
  const [homeX, homeY] = letteringPosition(x, y), unit = size * UNIT / FACE_CELLS[0];
  useMovie((time) => {
    const turn = ramp(time, saddens - 0.16, saddens + 0.24, easeInOut), gone = Math.max(0, time - leaves), changed = turn >= 0.5;
    const droop = ramp(time, saddens, saddens + 0.4), idle = Math.sin(time * 5 + x) * 0.018 * (1 - droop);
    holder.current.position.set(homeX + push[0] * gone, homeY + idle - droop * 0.05 + pulse(time, saddens - 0.16, saddens + 0.24) * 0.12 + push[1] * gone - 9 * gone * gone, FRONT + gone * 1.6);
    holder.current.rotation.set(droop * 0.16 - gone * 5, turn * Math.PI * 2 + Math.sin(time * 1.9 + x) * 0.16, -push[0] * gone * 1.6);
    holder.current.scale.setScalar(appear(time, at));
    happy.current.visible = !changed; sad.current.visible = changed;
  });
  return <group ref={holder}><group ref={happy}><Voxels cells={FACE_CELLS} unit={unit} paint={paintFace(false)} /></group>
    <group ref={sad}><Voxels cells={FACE_CELLS} unit={unit} paint={paintFace(true)} /></group></group>;
}

// ── Coins ─────────────────────────────────────────────────────────────
const COIN_CELLS: Cells = [17, 3, 17], DOLLAR = ["..#..", ".####", "#.#..", ".###.", "..#.#", "####.", "..#.."];
const GOLD = "#FFC61A", GOLD_DARK = "#E08A0C", GOLD_LIGHT = "#FFE07A";
const paintCoin = (x: number, y: number, z: number) => {
  const far = Math.hypot(x - 8, z - 8);
  if (far > (y === 1 ? 8.5 : 7.9)) return null;
  return y === 2 ? (far > 6.3 ? GOLD_LIGHT : GOLD) : y === 1 ? GOLD : GOLD_DARK;
};
const paintDollar = (x: number, y: number, z: number) => {
  const far = Math.hypot(x - 8, y - 8);
  if (far > (z === 1 ? 8.5 : 7.9)) return null;
  const row = DOLLAR[11 - y], inside = z !== 1 && row?.[(z === 2 ? x : 16 - x) - 6] === "#";
  return inside ? "#8A4A06" : far > 6.6 ? GOLD_LIGHT : GOLD;
};

/** A stack that grows coin by coin: `landings` are the times each one lands. `y` is the base. */
export function CoinStack({ x, y, size, landings, spinner }: Place & { landings: readonly number[]; /** When the upright spinning coin appears on top. */ spinner?: number }) {
  const coins = useRef<THREE.Group>(null!), standing = useRef<THREE.Group>(null!);
  const [homeX, homeY] = letteringPosition(x, y), unit = size * UNIT / COIN_CELLS[0], thick = unit * 3;
  useMovie((time) => {
    coins.current.children.forEach((coin, index) => {
      const fall = ramp(time, landings[index] - 0.24, landings[index], easeIn), settle = pulse(time, landings[index], landings[index] + 0.16);
      coin.visible = fall > 0;
      coin.position.set(Math.sin(index * 2.3) * unit * 0.8, (index + 0.5) * thick + (1 - fall) * 0.95 + settle * 0.02, 0);
      coin.rotation.set((1 - fall) * 0.7, index * 0.8 + (1 - fall) * 2, 0); coin.scale.y = 1 - settle * 0.25;
    });
    if (spinner !== undefined) {
      const scale = appear(time, spinner);
      standing.current.visible = time > spinner - 0.08; standing.current.scale.setScalar(scale);
      standing.current.rotation.y = -0.35 + Math.sin((time - spinner) * 1.5) * 0.55 + (1 - ramp(time, spinner - 0.08, spinner + 0.9)) * Math.PI * 4;
      standing.current.position.y = landings.length * thick + size * UNIT * 0.52 + Math.sin(time * 2.6) * 0.012;
    }
  });
  return <group position={[homeX, homeY, FRONT]} rotation-x={0.34}>
    <group ref={coins}>{landings.map((landing) => <group key={landing}><Voxels cells={COIN_CELLS} unit={unit} paint={paintCoin} roughness={0.38} /></group>)}</group>
    {spinner !== undefined && <group ref={standing}><Voxels cells={[17, 17, 3]} unit={unit * 0.92} paint={paintDollar} roughness={0.38} /></group>}
  </group>;
}

// ── Clock ───────────────────────────────────────────────────────────────
const CLOCK_CELLS: Cells = [25, 25, 5];
const paintClock = (x: number, y: number, z: number) => {
  const dx = x - 12, dy = y - 12, far = Math.hypot(dx, dy);
  if (far > (z === 0 ? 11.6 : 12.5)) return null;
  if (far > 9.8) return z === 4 && dy > 5 ? "#4E9A98" : "#1F7A7E";
  if (z === 4) return null;
  const mark = (Math.abs(dx) <= 0.5 && Math.abs(dy) >= 8) || (Math.abs(dy) <= 0.5 && Math.abs(dx) >= 8) || (Math.abs(dx) === Math.abs(dy) && far > 8.4);
  return z === 3 && mark ? INK : BONE;
};
/** A clock that goes all the way round during `turns` and ends at the same hour. */
export function LoopingClock({ x, y, size, at, turns }: Place & { at: number; turns: readonly [number, number] }) {
  const holder = useRef<THREE.Group>(null!), hour = useRef<THREE.Group>(null!), minute = useRef<THREE.Group>(null!);
  const [homeX, homeY] = letteringPosition(x, y), unit = size * UNIT / CLOCK_CELLS[0];
  useMovie((time) => {
    const loop = ramp(time, turns[0], turns[1], easeInOut) * Math.PI * 2;
    holder.current.visible = time > at - 0.08; holder.current.scale.setScalar(appear(time, at));
    holder.current.position.set(homeX, homeY + Math.sin(time * 2.2) * 0.012, FRONT);
    holder.current.rotation.set(-0.05, 0.3 + Math.sin(time * 1.3) * 0.14, pulse(time, turns[1] - 0.05, turns[1] + 0.35) * 0.09);
    minute.current.rotation.z = -loop * 3; hour.current.rotation.z = -Math.PI / 2 - loop;
  });
  const hand = (cells: Cells, color: string) => <Voxels cells={cells} unit={unit} position={[0, cells[1] * unit / 2 - unit, 0]} paint={() => color} />;
  return <group ref={holder}><Voxels cells={CLOCK_CELLS} unit={unit} paint={paintClock} />
    <group position-z={unit * 2.1}><group ref={hour}>{hand([2, 6, 1], INK)}</group></group>
    <group position-z={unit * 3}><group ref={minute}>{hand([1.0, 9, 1], "#FF6B1A")}</group></group></group>;
}

// ── Work case ─────────────────────────────────────────────────────────────
const CASE_CELLS: Cells = [25, 20, 8];
const paintCase = (x: number, y: number, z: number) => {
  if (y >= 15) return z >= 3 && z <= 4 && x >= 8 && x <= 16 && (y >= 18 || x <= 9 || x >= 15) ? "#3A2219" : null;
  if (!insideRounded([x, y, z], [25, 15, 8], 2)) return null;
  if (z === 7 && x >= 11 && x <= 13 && y >= 6 && y <= 9) return GOLD;
  if (y === 8 || y === 7) return "#4A2A1A";
  return x < 2 || x > 22 ? "#A5633C" : "#8A4E2E";
};
/** The work: tries to grow at `grows` and goes back to its size at `settles`. */
export function WorkCase({ x, y, size, at, grows, settles }: Place & { at: number; grows: number; settles: number }) {
  const holder = useRef<THREE.Group>(null!);
  const [homeX, homeY] = letteringPosition(x, y), unit = size * UNIT / CASE_CELLS[0];
  useMovie((time) => {
    const swell = ramp(time, grows, settles - 0.06) * (1 - clamp01(ramp(time, settles - 0.06, settles + 0.12, easeIn)));
    const squash = pulse(time, settles + 0.08, settles + 0.34), scale = appear(time, at) * (1 + swell * 0.28);
    holder.current.visible = time > at - 0.08; holder.current.scale.set(scale * (1 + squash * 0.1), scale * (1 - squash * 0.16), scale);
    holder.current.position.set(homeX + Math.sin(time * 60) * swell * 0.008, homeY + Math.sin(time * 2.4 + 1) * 0.01, FRONT);
    holder.current.rotation.set(0.1, mix(-0.5, -0.28, clamp01((time - at) * 1.5)) + Math.sin(time * 1.4) * 0.07, 0);
  });
  return <group ref={holder}><Voxels cells={CASE_CELLS} unit={unit} paint={paintCase} /></group>;
}

// ── Cross-out ───────────────────────────────────────────────────────────
const CROSS = "#E5383B", STROKE_SECONDS = 0.16, STROKE_CELLS: Cells = [30, 3, 2];
/** Crosses out the drawing at the same place and size: what the voice denies. Each stroke falls at its time in `strikes`. */
export function CrossOut({ x, y, size, strikes }: Place & { strikes: readonly [number, number] }) {
  const holder = useRef<THREE.Group>(null!), strokes = useRef<(THREE.Group | null)[]>([]);
  const [homeX, homeY] = letteringPosition(x, y), reach = size * UNIT * 1.3, unit = reach / STROKE_CELLS[0];
  useMovie((time) => {
    const hit = strikes.reduce((sum, strike) => sum + pulse(time, strike + STROKE_SECONDS * 0.6, strike + STROKE_SECONDS + 0.2), 0);
    holder.current.position.set(homeX + Math.sin(time * 70) * hit * 0.02, homeY, FRONT);
    strokes.current.forEach((stroke, index) => { const drawn = ramp(time, strikes[index], strikes[index] + STROKE_SECONDS); if (stroke) { stroke.visible = drawn > 0; stroke.scale.x = Math.max(0.001, drawn); } });
  });
  return <group ref={holder}>{[-1, 1].map((side, index) => <group key={side} position={[-reach * 0.38, side * reach * 0.325, size * UNIT * 0.3 + unit * index]} rotation-z={-side * 0.707}>
    <group ref={(group) => { strokes.current[index] = group; }}><Voxels cells={STROKE_CELLS} unit={unit} position={[reach / 2, 0, 0]} paint={() => CROSS} /></group></group>)}</group>;
}
