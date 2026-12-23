/** Little voxel people, each with a face, clothes and gestures. They walk, carry things, sit down and wait. */
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { Box, mix, useMovie } from "ekia-motion";
import { Voxels, insideRounded, type Cells } from "./voxels";

export type Mood = "happy" | "calm" | "sad" | "bored";
type Style = "short" | "long" | "bun" | "bald" | "cap" | "curly" | "bob" | "grey";
export interface Dress { skin: string; hair: string; style: Style; top: string; detail: string; bottom: string; glasses?: boolean; beard?: boolean; bag?: string; skirt?: boolean }
/** Eight different clients. Nobody wears orange: that color is only for what is valuable. */
export const CLIENTS: readonly Dress[] = [
  { skin: "#E2AE8A", hair: "#5B3420", style: "long", top: "#C94B5B", detail: "#F3E9DC", bottom: "#33405E", bag: "#6E4A33" },
  { skin: "#9A6242", hair: "#1F1714", style: "short", top: "#3E7CB1", detail: "#F2F2EE", bottom: "#4A4238", glasses: true },
  { skin: "#F0C6A4", hair: "#D9D4CB", style: "grey", top: "#6D8F4E", detail: "#E9E1CE", bottom: "#5A4A3C", glasses: true, beard: true },
  { skin: "#C98A62", hair: "#2A1B16", style: "bun", top: "#E3B93C", detail: "#FFF3CF", bottom: "#6B3F6E", skirt: true },
  { skin: "#EFC09A", hair: "#B5562B", style: "curly", top: "#5FA79A", detail: "#E8F4EE", bottom: "#3B4A6B" },
  { skin: "#7B4A32", hair: "#17110F", style: "bald", top: "#8A5BA8", detail: "#E9DDF1", bottom: "#2E3442", beard: true },
  { skin: "#E7B48F", hair: "#E0B65A", style: "bob", top: "#D7DCE2", detail: "#5B79A8", bottom: "#9A3F4C", bag: "#33405E", skirt: true },
  { skin: "#D59A72", hair: "#3B2618", style: "cap", top: "#3F6A58", detail: "#D9E4D6", bottom: "#4B5568" },
];

export interface Act {
  at: readonly [number, number, number]; yaw: number; visible?: boolean;
  /** 0 = standing, 1 = sitting. */
  sit?: number;
  /** Step phase in radians and how far the legs open. */
  phase?: number; stride?: number;
  mood?: Mood; headYaw?: number; headPitch?: number; headRoll?: number; lean?: number;
  /** Arms from the shoulder: 0 hangs, 1.5 forward, 3 up. `bend` folds the elbow. */
  right?: number; left?: number; bendRight?: number; bendLeft?: number;
}

const U = 0.055;
const HEAD: Cells = [12, 12, 12], TORSO: Cells = [10, 10, 6], HIP = 0.77, SEAT_HIP = 0.6, LIMB = 0.385;
function paintHead({ skin, hair, style, top }: Dress) {
  return (x: number, y: number, z: number) => {
    if (!insideRounded([x, y, z], HEAD, 3)) return null;
    const side = x === 0 || x === 11, crown = style === "cap" ? top : hair;
    if (style === "bald") return skin;
    if (y >= 10 || (y === 9 && (z < 11 || x < 4 || style === "bob" || style === "cap"))) return crown;
    if (style === "curly" && y >= 7 && (z < 10 || (x + y) % 3 === 0) && (z < 10 || y > 8)) return hair;
    const falls = style === "long" ? 0 : style === "bob" ? 2 : style === "curly" ? 3 : 5;
    if (z <= 3 && y >= falls) return hair;
    if (side && z <= (style === "long" || style === "bob" ? 8 : 5) && y >= falls) return hair;
    return skin;
  };
}
const paintTorso = ({ top, detail }: Dress) => (x: number, y: number, z: number) => {
  if (!insideRounded([x, y, z], TORSO, 2)) return null;
  if (z === 5 && y >= 7 && Math.abs(x - 4.5) < y - 6) return detail;
  return z === 5 && (x === 4 || x === 5) && y < 7 && y % 3 === 1 ? detail : top;
};
const solid = (color: string) => () => color;
const DARK = "#241A17";

export function Client({ dress, act }: { dress: Dress; act: (time: number) => Act }) {
  const group = () => useRef<THREE.Group>(null!);
  const root = group(), torso = group(), head = group(), eyes = group(), smile = group(), frown = group(), line = group();
  const thighs = [group(), group()], shins = [group(), group()], arms = [group(), group()], fores = [group(), group()];
  const seed = useMemo(() => CLIENTS.indexOf(dress) * 1.7 + 0.4, []);
  useMovie((time) => {
    const now = act(time); root.current.visible = now.visible !== false;
    if (!root.current.visible) return;
    const sit = now.sit ?? 0, phase = now.phase ?? 0, stride = now.stride ?? 0, breath = Math.sin(time * 2.2 + seed);
    root.current.position.set(now.at[0], now.at[1], now.at[2]); root.current.rotation.y = now.yaw;
    torso.current.position.set(0, mix(HIP, SEAT_HIP, sit) + Math.abs(Math.sin(phase)) * 0.07 * stride, 0);
    torso.current.rotation.set((now.lean ?? 0) + stride * 0.1, Math.sin(phase) * 0.1 * stride, 0); torso.current.scale.y = 1 + breath * 0.012;
    head.current.rotation.set((now.headPitch ?? 0) + breath * 0.015, (now.headYaw ?? 0) + Math.sin(time * 0.7 + seed) * 0.05, (now.headRoll ?? 0) + Math.sin(phase) * 0.05 * stride, "YXZ");
    [0, 1].forEach((index) => {
      const swing = Math.sin(phase + index * Math.PI) * stride;
      thighs[index].current.position.y = torso.current.position.y;
      thighs[index].current.rotation.x = mix(-swing * 0.75, -1.5, sit); shins[index].current.rotation.x = mix(Math.max(0, -Math.cos(phase + index * Math.PI)) * stride * 1.0, 1.5, sit);
      const reach = (index ? now.left : now.right) ?? sit * 0.75, bend = (index ? now.bendLeft : now.bendRight) ?? 0.25 + sit * 0.4;
      arms[index].current.rotation.x = -reach + swing * 0.8; fores[index].current.rotation.x = -bend;
    });
    const mood = now.mood ?? "calm", blink = (time * 0.37 + seed) % 1 < 0.035;
    eyes.current.scale.y = blink ? 0.15 : mood === "bored" ? 0.5 : 1;
    smile.current.visible = mood === "happy"; frown.current.visible = mood === "sad"; line.current.visible = mood === "calm" || mood === "bored";
  });
  const cell = (x: number, y: number, wide = 1, tall = 1, color = DARK) => <Box key={`${x},${y}`} size={[U * wide, U * tall, U * 0.5]} bevel={0.002} color={color} position={[x * U, y * U, 0]} />;
  const { skin, hair, style, top, bottom, detail, glasses, beard, bag, skirt } = dress;
  return <group ref={root}>
    {[0, 1].map((index) => <group key={index} ref={thighs[index]} position={[(index ? 1 : -1) * 0.135, HIP, 0]}>
      <Voxels cells={[4, 8, 4]} unit={U} position-y={-LIMB / 2} paint={solid(bottom)} />
      <group ref={shins[index]} position-y={-LIMB}><Voxels cells={[4, 6, 4]} unit={U * 0.96} position-y={-0.15} paint={solid(skirt ? skin : bottom)} />
        <Voxels cells={[4, 2, 6]} unit={U} position={[0, -LIMB + 0.055, 0.05]} paint={solid("#2B2320")} /></group></group>)}
    <group ref={torso}>
      <Voxels cells={TORSO} unit={U} position-y={0.27} paint={paintTorso(dress)} />
      {skirt && <Voxels cells={[11, 4, 7]} unit={U} position-y={-0.03} paint={solid(bottom)} />}
      {bag && <><Voxels cells={[3, 6, 6]} unit={U} position={[0.36, 0.0, 0]} paint={(x, y) => y === 5 ? "#D8B25A" : bag} /><Box size={[0.03, 0.72, 0.03]} color={bag} position={[0.02, 0.28, 0.18]} rotation-z={0.8} /></>}
      {[0, 1].map((index) => <group key={index} ref={arms[index]} position={[(index ? 1 : -1) * 0.345, 0.48, 0]}>
        <Voxels cells={[3, 5, 3]} unit={U} position-y={-0.12} paint={solid(top)} />
        <group ref={fores[index]} position-y={-0.25}><Voxels cells={[3, 5, 3]} unit={U * 0.98} position-y={-0.12} paint={(_, y) => y > 1 ? top : skin} /></group></group>)}
      <group position-y={0.55}><group ref={head}><group position-y={0.33}>
        <Voxels cells={HEAD} unit={U} paint={paintHead(dress)} />
        {style === "bun" && <Voxels cells={[5, 5, 5]} unit={U} position={[0, 0.4, -0.16]} paint={(x, y, z) => insideRounded([x, y, z], [5, 5, 5], 2) ? hair : null} />}
        {style === "long" && <Voxels cells={[10, 6, 3]} unit={U} position={[0, -0.4, -0.22]} paint={solid(hair)} />}
        {style === "cap" && <Voxels cells={[8, 1, 4]} unit={U} position={[0, 0.2, 0.42]} paint={solid(detail)} />}
        <group position={[0, -0.02, 6 * U + 0.006]}>
          <group ref={eyes}>{cell(-2.4, 0, 1.3, 2)}{cell(2.4, 0, 1.3, 2)}</group>
          {glasses && [-1, 1].map((side) => <group key={side}>{cell(side * 2.4, 1.6, 3.4, 0.5)}{cell(side * 2.4, -1.6, 3.4, 0.5)}{cell(side * 0.9, 0, 0.5, 3.2)}{cell(side * 4.0, 0, 0.5, 3.2)}</group>)}
          {beard && <group position-z={-0.012}>{cell(0, -4.2, 8, 2, hair)}{cell(-4.3, -2.6, 1.5, 3, hair)}{cell(4.3, -2.6, 1.5, 3, hair)}</group>}
          <group ref={smile}>{cell(0, -3.3, 3, 1)}{cell(-2, -2.5)}{cell(2, -2.5)}</group><group ref={frown}>{cell(0, -2.5, 3, 1)}{cell(-2, -3.3)}{cell(2, -3.3)}</group><group ref={line}>{cell(0, -2.9, 3, 0.8)}</group>
        </group></group></group></group>
    </group></group>;
}

// ── Walking ─────────────────────────────────────────────────────────────
export type Spot = readonly [number, number];
/** Goes through the spots at an even pace and reaches the last one at `arrive`. */
export function walk(time: number, path: readonly Spot[], leave: number, arrive: number) {
  const lengths = path.slice(1).map(([x, z], index) => Math.hypot(x - path[index][0], z - path[index][1])), total = lengths.reduce((sum, part) => sum + part, 0);
  const at = Math.min(1, Math.max(0, (time - leave) / (arrive - leave))) * total, look = (distance: number): Spot => {
    let rest = Math.min(total, Math.max(0, distance)), leg = 0;
    while (leg < lengths.length - 1 && rest > lengths[leg]) rest -= lengths[leg++];
    const share = lengths[leg] ? rest / lengths[leg] : 0;
    return [mix(path[leg][0], path[leg + 1][0], share), mix(path[leg][1], path[leg + 1][1], share)];
  };
  // Looks a little ahead and a little behind: it turns in a curve and not at once.
  const spot = look(at), ahead = look(at + 0.35), behind = look(at - 0.35);
  return { spot, yaw: Math.atan2(ahead[0] - behind[0], ahead[1] - behind[1]), phase: at * 4.6, moving: time > leave && time < arrive };
}
/** Turns the short way round. */
export const turn = (from: number, to: number, amount: number) => from + Math.atan2(Math.sin(to - from), Math.cos(to - from)) * amount;
