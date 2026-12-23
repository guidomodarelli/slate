/** The office where the story happens: door, window, clock, desk and eight chairs. An open model, like a dollhouse. */
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { Box, DESK_TOP, PALETTE, clamp01, mix, useDrawing, useMovie } from "ekia-motion";
import { Voxels, insideRounded } from "./voxels";

export const ROOM = { left: -2.9, right: 2.9, back: -3.85, front: 3.1, height: 3.3 };
export const DOOR = { x: -2.1, width: 1.05, height: 2.15 };
export const DESK = { z: -2.12, width: 2.6, depth: 0.95 };
/** Where the robot stands, behind the desk. */
export const POST = -2.98;
const ROWS = [-0.62, 0.36, 1.34, 2.32], COLUMN = 1.5;
/** The eight chairs: 0 to 3 on the left and 4 to 7 on the right, from the back towards the camera. */
export const SEATS = [-1, 1].flatMap((side) => ROWS.map((z) => ({ x: side * COLUMN, z, yaw: -side * 0.86, side })));

function useBoards() {
  return useDrawing(1024, 1024, (context) => {
    context.fillStyle = "#7A4E33"; context.fillRect(0, 0, 1024, 1024);
    for (let row = 0; row < 12; row++) for (let piece = 0; piece < 4; piece++) {
      const tone = 24 + ((row * 7 + piece * 5) % 5) * 1.9, y = row * 85.4, x = piece * 300 - (row % 3) * 110;
      context.fillStyle = `hsl(${21 + (row + piece) % 3 * 2} 42% ${tone + 5}%)`; context.fillRect(x, y, 298, 83);
      for (let line = 0; line < 8; line++) { context.fillStyle = `rgba(30,14,6,${0.06 + (line % 3) * 0.04})`; context.fillRect(x, y + 6 + ((line * 37 + row * 13) % 74), 298, 2); }
    }
  }).texture;
}
/** Sky in the window: 0 noon, 0.5 sunset, 1 night. */
const SKY = [["#6FB4C9", "#CFE6E2"], ["#4C4F7C", "#E8A070"], ["#071B22", "#1C4E55"]].map((pair) => pair.map((color) => new THREE.Color(color)));
function Window({ night }: { night: (time: number) => number }) {
  const last = useRef(-1), tint = useMemo(() => new THREE.Color(), []);
  const draw = (context: CanvasRenderingContext2D, amount: number) => {
    const from = Math.min(1, Math.floor(amount * 2)), share = amount * 2 - from, sky = context.createLinearGradient(0, 0, 0, 300);
    [0, 1].forEach((stop) => sky.addColorStop(stop, `#${tint.copy(SKY[from][stop]).lerp(SKY[from + 1][stop], share).getHexString()}`));
    context.fillStyle = sky; context.fillRect(0, 0, 256, 320);
    const sun = amount * 1.7; context.fillStyle = amount < 0.6 ? "#FFE9A8" : "#E9EDE6"; context.beginPath();
    context.arc(amount < 0.6 ? 50 + sun * 130 : 190 - amount * 40, amount < 0.6 ? 60 + sun * sun * 220 : 140 - amount * 80, 20, 0, 7); context.fill();
    for (let tower = 0; tower < 7; tower++) {
      const x = tower * 40 - 8, top = 170 + ((tower * 53) % 80);
      context.fillStyle = `rgb(${mix(74, 9, amount)},${mix(112, 30, amount)},${mix(118, 36, amount)})`; context.fillRect(x, top, 44, 200);
      for (let light = 0; light < 12; light++) if ((light * 7 + tower * 3) % 5 < amount * 4 - 1) { context.fillStyle = "#F2D08A"; context.fillRect(x + 8 + (light % 3) * 11, top + 12 + Math.floor(light / 3) * 22, 6, 9); }
    }
  };
  const { texture, context } = useDrawing(256, 320, (first) => draw(first, 1), true);
  useMovie((time) => { const now = Math.round(clamp01(night(time)) * 60) / 60; if (now === last.current) return; last.current = now; draw(context, now); texture.needsUpdate = true; });
  return <group position={[1.85, 1.95, ROOM.back + 0.06]}>
    <mesh position-z={0.02}><planeGeometry args={[1.2, 1.4]} /><meshBasicMaterial map={texture} fog={false} /></mesh>
    {[-1, 0, 1].map((side) => <Box key={side} size={[side ? 0.1 : 0.05, 1.6, 0.12]} color="#D8C7AE" position={[side * 0.65, 0, 0.05]} />)}
    {[-1, 0, 1].map((side) => <Box key={side} size={[1.4, side ? 0.1 : 0.05, side < 0 ? 0.26 : 0.12]} color="#D8C7AE" position={[0, side * 0.75, side < 0 ? 0.12 : 0.05]} />)}
  </group>;
}
export function WallClock({ hours }: { hours: (time: number) => number }) {
  const long = useRef<THREE.Group>(null!), short = useRef<THREE.Group>(null!);
  useMovie((time) => { const now = hours(time); long.current.rotation.z = -now * Math.PI * 2; short.current.rotation.z = -now * Math.PI / 6; });
  return <group position={[0.35, 2.72, ROOM.back + 0.06]}>
    <Voxels cells={[21, 21, 3]} unit={0.038} position-z={0.06} paint={(x, y, z) => { const far = Math.hypot(x - 10, y - 10); if (far > 10.5) return null; if (far > 8.6) return "#B98A4A"; if (z === 2) return null;
      return (Math.abs(x - 10) < 1 && Math.abs(y - 10) > 6.5) || (Math.abs(y - 10) < 1 && Math.abs(x - 10) > 6.5) ? DARK : "#F0E6D6"; }} />
    <group ref={short} position-z={0.13}><Box size={[0.045, 0.2, 0.02]} color={DARK} position-y={0.08} /></group>
    <group ref={long} position-z={0.15}><Box size={[0.032, 0.31, 0.02]} color="#B3263A" position-y={0.12} /></group></group>;
}
const DARK = "#2A2320";
function Door({ open }: { open: (time: number) => number }) {
  const leaf = useRef<THREE.Group>(null!);
  useMovie((time) => { leaf.current.rotation.y = -open(time) * 1.65; });
  const { x, width, height } = DOOR;
  return <group position={[x, 0, ROOM.back]}>
    <mesh position={[0, height / 2, -0.75]}><planeGeometry args={[2.4, height + 0.6]} /><meshBasicMaterial color="#8C6A45" fog={false} /></mesh>
    <mesh position={[0, 0.005, -0.4]} rotation-x={-Math.PI / 2}><planeGeometry args={[2, 0.9]} /><meshStandardMaterial color="#6B4A33" /></mesh>
    {[-1, 1].map((side) => <Box key={side} size={[0.09, height + 0.08, 0.2]} color="#D8C7AE" position={[side * (width / 2 + 0.03), height / 2, 0.03]} />)}
    <Box size={[width + 0.24, 0.1, 0.2]} color="#D8C7AE" position={[0, height + 0.05, 0.03]} />
    <group ref={leaf} position={[-width / 2, 0, 0.06]}><group position-x={width / 2}>
      <Box size={[width, height, 0.07]} color="#8A5636" position-y={height / 2} /><Box size={[0.62, 0.8, 0.085]} color="#6E4028" position-y={0.58} />
      <mesh position={[0, 1.52, 0]}><boxGeometry args={[0.62, 0.8, 0.09]} /><meshStandardMaterial color="#D9C58F" emissive="#C99A55" emissiveIntensity={0.35} roughness={0.3} /></mesh>
      {[-1, 1].map((side) => <Box key={side} size={[0.08, 0.08, 0.08]} color="#D8B25A" position={[0.42, 1.02, side * 0.08]} />)}</group></group></group>;
}
function Plant({ x, z, size = 1 }: { x: number; z: number; size?: number }) {
  return <group position={[x, 0, z]} scale={size}><Voxels cells={[8, 7, 8]} unit={0.06} position-y={0.21} paint={(cx, y, cz) => insideRounded([cx, y, cz], [8, 7, 8], 2) ? (y > 5 ? "#3B2417" : "#C9B79B") : null} />
    <Voxels cells={[16, 17, 16]} unit={0.06} position-y={0.9} paint={(cx, y, cz) => { const far = Math.hypot(cx - 7.5, cz - 7.5), turn = Math.sin(Math.atan2(cz - 7.5, cx - 7.5) * 5 + y * 0.7);
      return far < 1 && y < 12 ? "#5A3A26" : y > 3 && far < 7.6 - Math.abs(y - 9) * 0.55 && turn > 0.15 ? ((cx + y + cz) % 3 ? "#4F8A5B" : "#6BAA6E") : null; }} /></group>;
}
const BINDERS = ["#3F7F83", "#C9B79B", "#7D3F46", "#4E9A98", "#D9A94E", "#5B6E8C", "#8E9A74"];
function Shelf() {
  return <group position={[ROOM.left + 0.24, 0, -1.2]} rotation-y={Math.PI / 2}>
    {[0.1, 0.72, 1.34, 1.96].map((y) => <Box key={y} size={[1.9, 0.06, 0.4]} color="#6B4129" position={[0, y, 0]} />)}
    {[-0.95, 0.95].map((x) => <Box key={x} size={[0.06, 2.0, 0.4]} color="#5A3521" position={[x, 1, 0]} />)}
    {[0, 1, 2].flatMap((row) => Array.from({ length: 13 }, (_, index) => (index * 5 + row * 3) % 7 !== 6 && <Box key={`${row}${index}`} size={[0.1, 0.4 + ((index * 3 + row) % 4) * 0.03, 0.3]} color={BINDERS[(index * 3 + row * 2) % 7]} position={[-0.83 + index * 0.138, 0.35 + row * 0.62, 0.02]} />))}
  </group>;
}
/** A chair of the room. `free` lights it up in orange: the place for the next one. */
export function Seat({ x, z, yaw, free }: { x: number; z: number; yaw: number; free?: (time: number) => number }) {
  const holder = useRef<THREE.Group>(null!), base = useMemo(() => new THREE.Color("#2F7F84"), []), accent = useMemo(() => new THREE.Color(PALETTE.accent), []);
  useMovie((time) => { if (!free) return; const on = free(time);
    holder.current.children.forEach((part) => { const paint = (part as THREE.Mesh).material as THREE.MeshStandardMaterial; paint.color.copy(base).lerp(accent, on); paint.emissive.copy(accent); paint.emissiveIntensity = on * 0.45; }); });
  return <group position={[x, 0, z]} rotation-y={yaw}><group ref={holder}>
    <Box size={[0.76, 0.13, 0.68]} color="#2F7F84" bevel={0.04} position={[0, 0.44, 0]} /><Box size={[0.76, 0.66, 0.12]} color="#2F7F84" bevel={0.04} position={[0, 0.86, -0.36]} /></group>
    {[-1, 1].flatMap((side) => [-1, 1].map((end) => <Box key={`${side}${end}`} size={[0.06, 0.4, 0.06]} color="#3A271B" position={[side * 0.31, 0.2, end * 0.27]} />))}</group>;
}
export function OfficeDesk() {
  return <group position={[0, 0, DESK.z]}><Box size={[DESK.width, 0.1, DESK.depth]} color="#8A5534" roughness={0.45} position-y={DESK_TOP - 0.05} />
    <Box size={[DESK.width - 0.16, DESK_TOP - 0.1, DESK.depth - 0.16]} color="#5B3621" position-y={(DESK_TOP - 0.1) / 2} />
    {[-0.82, 0, 0.82].map((x) => <Box key={x} size={[0.72, 0.52, 0.03]} color="#6E4329" position={[x, 0.38, DESK.depth / 2 - 0.07]} />)}</group>;
}
export function DeskLamp({ x = -1.0, z = DESK.z - 0.2, power = 1.6 }) {
  return <group position={[x, DESK_TOP, z]}><Box size={[0.24, 0.04, 0.24]} color="#B98A4A" position-y={0.02} /><Box size={[0.04, 0.42, 0.04]} color="#B98A4A" position-y={0.22} />
    <Voxels cells={[8, 5, 8]} unit={0.045} position-y={0.5} paint={(cx, y, cz) => Math.hypot(cx - 3.5, cz - 3.5) < 4.6 - y * 0.45 ? "#F0D9A8" : null} /><pointLight color="#FFC680" intensity={power} distance={5} decay={1.6} position={[0, 0.36, 0.28]} /></group>;
}

export interface PlaceProps { night?: (time: number) => number; hours?: (time: number) => number; open?: (time: number) => number; seats?: boolean; desk?: boolean; free?: number; freeAt?: (time: number) => number; position?: [number, number, number] }
const still = (value: number) => () => value;
export function Place({ night = still(1), hours = still(7.2), open = still(0), seats = true, desk = true, free, freeAt, position }: PlaceProps) {
  const boards = useBoards(), { left, right, back, front, height } = ROOM, depth = front - back, middle = (front + back) / 2;
  const wall = "#2E6266", rim = "#E0D2BC", doorLeft = DOOR.x - DOOR.width / 2, doorRight = DOOR.x + DOOR.width / 2;
  const { texture: rug } = useDrawing(256, 512, (context) => {
    context.fillStyle = "#7C2F3C"; context.fillRect(0, 0, 256, 512); context.strokeStyle = "#E3C48D"; context.lineWidth = 8; context.strokeRect(18, 18, 220, 476);
    context.fillStyle = "#A54A50"; for (let row = 0; row < 7; row++) for (let column = 0; column < 3; column++) { context.save(); context.translate(64 + column * 64, 64 + row * 64); context.rotate(Math.PI / 4); context.fillRect(-15, -15, 30, 30); context.restore(); }
  }, true);
  return <group position={position}>
    <mesh position={[0, 0, middle]} rotation-x={-Math.PI / 2} receiveShadow><planeGeometry args={[right - left, depth]} /><meshStandardMaterial map={boards} roughness={0.6} /></mesh>
    <Box size={[right - left + 0.24, 0.3, depth + 0.2]} color="#3A2418" position={[0, -0.16, middle]} />
    <mesh position={[0, 0.012, 0.9]} rotation-x={-Math.PI / 2} receiveShadow><planeGeometry args={[1.35, 3.7]} /><meshStandardMaterial map={rug} roughness={1} /></mesh>
    <Box size={[doorLeft - left, height, 0.12]} color={wall} roughness={0.95} position={[(doorLeft + left) / 2, height / 2, back - 0.06]} />
    <Box size={[right - doorRight, height, 0.12]} color={wall} roughness={0.95} position={[(doorRight + right) / 2, height / 2, back - 0.06]} />
    <Box size={[DOOR.width, height - DOOR.height, 0.12]} color={wall} roughness={0.95} position={[DOOR.x, (height + DOOR.height) / 2, back - 0.06]} />
    <Box size={[0.12, height, depth]} color="#28575B" roughness={0.95} position={[left - 0.06, height / 2, middle]} />
    <Box size={[right - doorRight, 0.16, 0.06]} color={rim} position={[(doorRight + right) / 2, 0.08, back + 0.03]} /><Box size={[0.06, 0.16, depth]} color={rim} position={[left + 0.03, 0.08, middle]} />
    <Box size={[right - left + 0.2, 0.08, 0.2]} color={rim} position={[0, height + 0.04, back - 0.04]} /><Box size={[0.2, 0.08, depth]} color={rim} position={[left - 0.04, height + 0.04, middle]} />
    <Window night={night} /><WallClock hours={hours} /><Door open={open} /><Shelf />
    {[[-0.62, 2.35, "#D9A94E"], [-1.12, 1.85, "#7D3F46"]].map(([x, y, tint], index) => <group key={index} position={[x as number, y as number, back + 0.04]}><Box size={[0.42, 0.5, 0.05]} color="#B98A4A" /><Box size={[0.33, 0.41, 0.06]} color="#EFE3CF" /><Box size={[0.2, 0.2, 0.065]} color={tint as string} rotation-z={0.6} /></group>)}
    <Plant x={2.45} z={-3.2} size={1.05} /><Plant x={-2.45} z={0.35} size={0.9} />
    {desk && <><OfficeDesk /><DeskLamp /></>}
    {seats && SEATS.map((seat, index) => <Seat key={index} {...seat} free={index === free ? freeAt : undefined} />)}
    <pointLight color="#FFC98A" intensity={5} distance={9} decay={1.5} position={[0, 3.6, 0.4]} />
  </group>;
}

// ── Folders and papers: the repetitive work ───────────────────────────────────
const FOLDERS = ["#8C8883", "#A8A39B", "#6E6A66", "#C2BCB2", "#7F7A75"];
/** A folder with papers sticking out. */
export function Folder({ index = 0, width = 0.52, thick = 0.09, depth = 0.4 }) {
  return <><Box size={[width, thick, depth]} bevel={0.012} color={FOLDERS[index % 5]} /><Box size={[width - 0.03, thick * 0.55, depth]} bevel={0.004} color="#EFE8DC" position={[0.022, 0, 0.012]} />
    <Box size={[0.12, thick * 0.5, 0.02]} bevel={0.004} color="#4F7C80" position={[-0.12 + (index % 3) * 0.12, 0, depth / 2 + 0.012]} /></>;
}
