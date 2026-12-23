/**
 * Light for the text screens: living backdrop, trail with a deep glow, and sparks.
 * Everything is in reel pixels and depends only on the time, with no state between frames.
 */
import { useMemo, useRef, type ReactNode } from "react";
import * as THREE from "three";
import { clamp01, letteringPosition, useMovie } from "ekia-motion";
import { BOARD_HEIGHT, BOARD_WIDTH, type Backdrop } from "./backdrops";

type Point = readonly [x: number, y: number];
/** Burst of light: where, when and how strong. */
export interface Impact { x: number; y: number; at: number; power: number }
export interface Burst extends Impact { count: number; /** Width they come out of, in pixels. */ width?: number; height?: number }

const EMBER = "#FF6B1A", HOT = "#FFD9A8", TEAL = "#4E9A98";
const [ORIGIN_X, ORIGIN_Y] = letteringPosition(0, 0), UNIT = letteringPosition(1, 0)[0] - ORIGIN_X;
const BACKGROUND_ORDER = -30, TRAIL_ORDER = -20, SPARK_ORDER = -10, FRONT_SPARK_ORDER = 20, FRONT_SHARE = 0.14;
const glowing = { transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending } as const;

/** Repeatable randomness: two renders give the same frame. */
function seeded(seed: number) {
  let state = seed;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

/** Maps its children to reel pixels: x to the right, y down. */
export const Pixels = ({ children }: { children: ReactNode }) =>
  <group position={[ORIGIN_X, ORIGIN_Y, 0]} scale={[UNIT, -UNIT, UNIT]}>{children}</group>;

// ── Backdrop ───────────────────────────────────────────────────────────────
const BOARD_DEPTH = -260, MAX_IMPACTS = 8, BACKDROP_BLUR = 2.4;

function drawBoard(backdrop: Backdrop, seed: number) {
  const canvas = document.createElement("canvas");
  canvas.width = BOARD_WIDTH; canvas.height = BOARD_HEIGHT;
  const context = canvas.getContext("2d")!;
  context.fillStyle = "#000"; context.fillRect(0, 0, BOARD_WIDTH, BOARD_HEIGHT);
  context.lineCap = "round";
  backdrop(context, seeded(seed));
  // Out of focus: the eye stays on what is in front.
  const soft = document.createElement("canvas"); soft.width = BOARD_WIDTH; soft.height = BOARD_HEIGHT;
  const lens = soft.getContext("2d")!; lens.filter = `blur(${BACKDROP_BLUR}px)`; lens.drawImage(canvas, 0, 0);
  const texture = new THREE.CanvasTexture(soft);
  texture.colorSpace = THREE.NoColorSpace; texture.flipY = false; texture.anisotropy = 4;
  return texture;
}

const BOARD_VERTEX = /* glsl */ `varying vec2 vUv; varying vec2 vPixel;
  void main() { vUv = uv; vPixel = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const BOARD_FRAGMENT = /* glsl */ `
  uniform sampler2D board; uniform float time; uniform vec4 impacts[${MAX_IMPACTS}]; uniform vec3 ember, teal; uniform vec3 light;
  varying vec2 vUv; varying vec2 vPixel;
  void main() {
    vec3 ink = texture2D(board, vUv).rgb;
    float phase = ink.g / max(ink.r, 0.02);
    float run = fract(phase * 2.0 - time * 0.42);
    float packet = pow(run, 14.0) * ink.r;
    float wave = 0.0, near = 0.0;
    for (int i = 0; i < ${MAX_IMPACTS}; i++) {
      float age = time - impacts[i].z;
      if (age < 0.0 || impacts[i].w <= 0.0) continue;
      float away = distance(vPixel, impacts[i].xy), front = 1500.0 * (1.0 - exp(-age * 2.4));
      float ring = exp(-pow((away - front) / (60.0 + front * 0.12), 2.0));
      wave += ring * exp(-age * 2.2) * impacts[i].w;
      near += exp(-away / 330.0) * exp(-age * 4.5) * impacts[i].w;
    }
    float lit = exp(-distance(vPixel, light.xy) / 300.0) * light.z;
    float edge = smoothstep(1250.0, 250.0, distance(vPixel, vec2(540.0, 850.0)));
    // It is a backdrop: always below what is read, and even dimmer behind the letters.
    float quiet = mix(0.42, 1.0, smoothstep(0.55, 1.15, length((vPixel - vec2(500.0, 860.0)) / vec2(560.0, 640.0))));
    float drawing = min(0.030 * edge + 0.16 * wave + 0.10 * lit, 0.13) * quiet;
    vec3 color = vec3(0.0060, 0.0052, 0.0044) * 0.75;
    color += teal * (0.014 * edge * (0.75 + 0.25 * sin(vPixel.x * 0.002 + vPixel.y * 0.003 + time * 0.8)));
    color += teal * (ink.r + ink.b * 0.9) * drawing;
    color += mix(teal, ember, step(0.62, fract(phase * 7.0))) * packet * 0.20 * edge * quiet;
    color += ember * (ink.r * drawing * 0.8 + 0.035 * near + 0.035 * lit);
    gl_FragColor = vec4(color, 1.0);
  }`;

const linearColor = (hex: string) => new THREE.Color(hex);

/**
 * Very dark backdrop with a drawing of the topic. It stays still, so the only thing that moves is what explains the idea.
 * With `moving`, it drifts, the light travels along it and each burst lights it up in a wave.
 */
export function LivingBackdrop({ draw, moving = false, impacts = [], light, seed = 5 }: { draw: Backdrop; moving?: boolean; impacts?: readonly Impact[]; light?: (time: number) => readonly [number, number, number]; seed?: number }) {
  if (impacts.length > MAX_IMPACTS) throw new Error(`energy:LivingBackdrop: hay ${impacts.length} golpes y entran ${MAX_IMPACTS}.`);
  const mesh = useRef<THREE.Mesh>(null!);
  const { geometry, material } = useMemo(() => {
    const plane = new THREE.PlaneGeometry(BOARD_WIDTH, BOARD_HEIGHT); plane.translate(540, 960, 0);
    const values = Array.from({ length: MAX_IMPACTS }, (_, index) => {
      const impact = impacts[index];
      return impact ? new THREE.Vector4(impact.x, impact.y, impact.at, impact.power) : new THREE.Vector4(0, 0, 0, 0); // by default its power would be 1
    });
    return { geometry: plane, material: new THREE.ShaderMaterial({ vertexShader: BOARD_VERTEX, fragmentShader: BOARD_FRAGMENT, side: THREE.DoubleSide, depthWrite: false, depthTest: false,
      uniforms: { board: { value: drawBoard(draw, seed) }, time: { value: 0 }, impacts: { value: values }, ember: { value: linearColor(EMBER) }, teal: { value: linearColor(TEAL) }, light: { value: new THREE.Vector3() } } }) };
  }, []);
  useMovie((time) => {
    mesh.current.position.z = BOARD_DEPTH;
    if (!moving) return;
    material.uniforms.time.value = time;
    if (light) material.uniforms.light.value.fromArray(light(time) as number[]);
    mesh.current.position.set(Math.sin(time * 0.55) * 26, Math.cos(time * 0.42) * 20, BOARD_DEPTH);
  });
  return <mesh ref={mesh} geometry={geometry} material={material} renderOrder={BACKGROUND_ORDER} frustumCulled={false} />;
}

// ── Trail ──────────────────────────────────────────────────────────────
const RIBBON_STEPS = 420, RIBBON_HALF = 46, HALO_SPOTS = 40, HALO_SIZE = 460, MEMORY_SECONDS = 0.5, SHORTEST_TAIL = 70;
export interface Trail {
  length: number;
  /** Position of the tip, in pixels, at a given time. */
  travelled: (time: number) => number;
  at: (distance: number) => { position: THREE.Vector3; tangent: THREE.Vector3 };
  points: readonly { position: THREE.Vector3; tangent: THREE.Vector3 }[];
}

/** Smooth curve through the points; `progress` says how far the tip has gone, from 0 to 1. */
export function trailThrough(points: readonly Point[], progress: (time: number) => number): Trail {
  const curve = new THREE.CatmullRomCurve3(points.map(([x, y]) => new THREE.Vector3(x, y, 0)), false, "centripetal");
  curve.arcLengthDivisions = 900;
  const length = curve.getLength();
  const at = (distance: number) => { const share = clamp01(distance / length); return { position: curve.getPointAt(share), tangent: curve.getTangentAt(share) }; };
  return { length, at, travelled: (time) => clamp01(progress(time)) * length,
    points: Array.from({ length: RIBBON_STEPS + 1 }, (_, step) => at(length * step / RIBBON_STEPS)) };
}
/** Position and strength of the tip, so it lights the backdrop. */
export const trailLight = (trail: Trail, time: number): [number, number, number] => {
  const travelled = trail.travelled(time), { position } = trail.at(travelled), speed = travelled - trail.travelled(time - 0.1);
  return [position.x, position.y, travelled <= 0 || travelled >= trail.length ? 0 : clamp01(speed / 60)];
};

const RIBBON_VERTEX = /* glsl */ `attribute vec2 along; varying vec2 vAlong;
  void main() { vAlong = along; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
/** Near-white core and filaments. The ribbon is narrow so it does not fold on curves: the halo is separate. */
const RIBBON_FRAGMENT = /* glsl */ `
  uniform float head, tail, time, power; uniform vec3 ember, hot, teal; varying vec2 vAlong;
  float line(float away, float width) { return exp(-away * away / (width * width)); }
  void main() {
    float behind = head - vAlong.x, side = vAlong.y;
    float age = clamp(behind / tail, 0.0, 1.0), body = pow(1.0 - age, 1.7);
    // Ahead of the tip the halo closes round.
    float ahead = max(-behind, 0.0), away = length(vec2(ahead, side));
    float edge = smoothstep(${RIBBON_HALF}.0, ${RIBBON_HALF - 16}.0, away);
    float open = smoothstep(0.0, 0.25, age);
    float core = line(away, 2.0 + 5.5 * body) * body;
    float strands = 0.0;
    for (int i = 0; i < 5; i++) {
      float n = float(i), spread = (5.0 + n * 7.0) * open;
      float path = spread * sin(vAlong.x * (0.0065 + n * 0.0019) - time * (3.0 + n) + n * 2.1);
      strands += line(side - path, 1.5) * (0.55 - n * 0.07);
    }
    strands *= pow(1.0 - age, 1.15) * step(0.0, behind) * open;
    float halo = 0.30 * line(away, 16.0);
    float tip = exp(-length(vec2(behind, side)) / 11.0) * 3.2;
    vec3 color = hot * core * 3.4 + mix(ember, teal, smoothstep(0.35, 1.0, age)) * (strands * 1.5 + halo * body * 2.6) + mix(ember, hot, 0.35) * tip;
    gl_FragColor = vec4(color * edge * power, 1.0);
  }`;

const HALO_VERTEX = /* glsl */ `attribute vec4 spot; varying vec2 vCorner; varying float vFade;
  void main() { vCorner = position.xy * 2.0; vFade = spot.w; gl_Position = projectionMatrix * modelViewMatrix * vec4(position.xy * spot.z + spot.xy, 0.0, 1.0); }`;
const HALO_FRAGMENT = /* glsl */ `uniform vec3 ember, teal; varying vec2 vCorner; varying float vFade;
  void main() {
    float away = length(vCorner); if (away > 1.0) discard;
    float soft = (exp(-away * away * 26.0) * 0.085 + exp(-away * 5.2) * 0.034) * smoothstep(1.0, 0.55, away);
    gl_FragColor = vec4(mix(teal, ember, smoothstep(0.02, 0.35, vFade)) * soft * vFade, 1.0);
  }`;

/** Deep glow: soft spots along the tail that add up without folding on tight curves. */
function TrailHalo({ trail, power }: { trail: Trail; power: (time: number) => number }) {
  const { geometry, material, spots } = useMemo(() => {
    const quads = new THREE.InstancedBufferGeometry(), plane = new THREE.PlaneGeometry(1, 1);
    quads.index = plane.index; quads.setAttribute("position", plane.getAttribute("position")); quads.instanceCount = HALO_SPOTS;
    const attribute = new THREE.InstancedBufferAttribute(new Float32Array(HALO_SPOTS * 4), 4); attribute.setUsage(THREE.DynamicDrawUsage); quads.setAttribute("spot", attribute);
    return { geometry: quads, spots: attribute, material: new THREE.ShaderMaterial({ ...glowing, vertexShader: HALO_VERTEX, fragmentShader: HALO_FRAGMENT,
      uniforms: { ember: { value: linearColor(EMBER) }, teal: { value: linearColor(TEAL) } } }) };
  }, []);
  useMovie((time) => {
    const head = trail.travelled(time), tail = Math.max(SHORTEST_TAIL, head - trail.travelled(time - MEMORY_SECONDS)), strength = power(time);
    const spacing = tail / HALO_SPOTS;
    for (let index = 0; index < HALO_SPOTS; index++) {
      const age = index / HALO_SPOTS, { position } = trail.at(head - age * tail), near = index ? 0 : 5;
      spots.setXYZW(index, position.x, position.y, HALO_SIZE * (1 - age * 0.45), strength * ((1 - age) ** 1.7 * Math.min(1, spacing / 24) * 1.5 + near * 0.55));
    }
    spots.needsUpdate = true;
  });
  return <mesh geometry={geometry} material={material} renderOrder={TRAIL_ORDER - 1} frustumCulled={false} />;
}

/** Light trail behind the text. Its length comes from the tip's speed: it draws in when it slows down. */
export function LightTrail({ trail, power = () => 1 }: { trail: Trail; power?: (time: number) => number }) {
  const { geometry, material } = useMemo(() => {
    const positions: number[] = [], along: number[] = [], faces: number[] = [];
    trail.points.forEach(({ position, tangent }, step) => {
      for (const side of [-1, 1]) {
        positions.push(position.x - tangent.y * side * RIBBON_HALF, position.y + tangent.x * side * RIBBON_HALF, 0);
        along.push(trail.length * step / RIBBON_STEPS, side * RIBBON_HALF);
      }
      if (step) { const first = step * 2 - 2; faces.push(first, first + 1, first + 2, first + 1, first + 3, first + 2); }
    });
    const ribbon = new THREE.BufferGeometry();
    ribbon.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    ribbon.setAttribute("along", new THREE.Float32BufferAttribute(along, 2)); ribbon.setIndex(faces);
    return { geometry: ribbon, material: new THREE.ShaderMaterial({ ...glowing, vertexShader: RIBBON_VERTEX, fragmentShader: RIBBON_FRAGMENT,
      uniforms: { head: { value: 0 }, tail: { value: 1 }, time: { value: 0 }, power: { value: 1 }, ember: { value: linearColor(EMBER) }, hot: { value: linearColor(HOT) }, teal: { value: linearColor(TEAL) } } }) };
  }, []);
  useMovie((time) => {
    const head = trail.travelled(time), { uniforms } = material;
    uniforms.head.value = head; uniforms.tail.value = Math.max(SHORTEST_TAIL, head - trail.travelled(time - MEMORY_SECONDS));
    uniforms.time.value = time; uniforms.power.value = power(time);
  });
  return <><TrailHalo trail={trail} power={power} /><mesh geometry={geometry} material={material} renderOrder={TRAIL_ORDER} frustumCulled={false} /></>;
}

// ── Sparks ─────────────────────────────────────────────────────────────
interface Spark { x: number; y: number; z: number; speedX: number; speedY: number; birth: number; life: number; size: number; drag: number; gravity: number; heat: number }
const SPARK_VERTEX = /* glsl */ `
  attribute vec3 origin; attribute vec2 speed; attribute vec4 span; attribute vec2 nature; uniform float time;
  varying vec2 vCorner; varying float vAge, vHeat, vStretch;
  void main() {
    float age = time - span.x, share = age / span.y;
    vAge = share; vHeat = nature.y; vCorner = position.xy;
    if (share <= 0.0 || share >= 1.0) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
    float slowed = exp(-span.w * age);
    vec2 now = speed * slowed + vec2(0.0, nature.x * age);
    vec2 place = origin.xy + speed * (1.0 - slowed) / span.w + vec2(0.0, 0.5 * nature.x * age * age);
    float pace = length(now), width = span.z * (1.0 - 0.6 * share);
    vec2 forward = pace > 1.0 ? now / pace : vec2(1.0, 0.0), across = vec2(-forward.y, forward.x);
    float reach = width + min(pace * 0.030, 95.0);
    vStretch = reach / width;
    place += forward * position.x * reach * 2.0 + across * position.y * width * 4.0;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(place, origin.z, 1.0);
  }`;
const SPARK_FRAGMENT = /* glsl */ `
  uniform vec3 ember, hot, teal; varying vec2 vCorner; varying float vAge, vHeat, vStretch;
  void main() {
    vec2 spot = vec2(vCorner.x * 2.0, vCorner.y * 4.0);
    float tailed = vStretch > 2.0 ? smoothstep(-1.0, 0.75, spot.x) * smoothstep(1.0, 0.8, spot.x) : exp(-spot.x * spot.x * 3.0);
    float core = exp(-spot.y * spot.y * 9.0), halo = exp(-spot.y * spot.y * 1.6) * 0.20;
    float fade = pow(1.0 - vAge, 1.4) * smoothstep(0.0, 0.06, vAge);
    vec3 tint = vHeat < 0.0 ? teal : mix(ember, hot, clamp(vHeat * (1.0 - vAge * 1.5), 0.0, 1.0));
    gl_FragColor = vec4(tint * (core * 2.6 + halo) * tailed * fade, 1.0);
  }`;

function sparkQuads(sparks: readonly Spark[]) {
  const quads = new THREE.InstancedBufferGeometry(), plane = new THREE.PlaneGeometry(1, 1);
  quads.index = plane.index; quads.setAttribute("position", plane.getAttribute("position")); quads.instanceCount = sparks.length;
  const attribute = (name: string, size: number, read: (spark: Spark) => number[]) => quads.setAttribute(name, new THREE.InstancedBufferAttribute(new Float32Array(sparks.flatMap(read)), size));
  attribute("origin", 3, (spark) => [spark.x, spark.y, spark.z]); attribute("speed", 2, (spark) => [spark.speedX, spark.speedY]);
  attribute("span", 4, (spark) => [spark.birth, spark.life, spark.size, spark.drag]); attribute("nature", 2, (spark) => [spark.gravity, spark.heat]);
  return quads;
}

/** Sparks with their own weight and drag: they fly out of each burst, fall from the trail and leave embers floating. */
export function Sparks({ bursts, trail, trailSpan, embers, seed = 11 }:
  { bursts: readonly Burst[]; trail?: Trail; /** Span in which the trail sheds sparks, and how many per second. */ trailSpan?: readonly [number, number, number]; /** Span and number of embers. */ embers: readonly [number, number, number]; seed?: number }) {
  const { layers, material } = useMemo(() => {
    const random = seeded(seed), sparks: Spark[] = [];
    const spread = (from: number, to: number) => from + (to - from) * random();
    for (const { x, y, at, power, count, width = 0, height = 90 } of bursts) for (let index = 0; index < count; index++) {
      const angle = random() * Math.PI * 2, pace = spread(0.15, 1) ** 1.6 * 2700 * power;
      sparks.push({ x: x + spread(-0.5, 0.5) * width, y: y + spread(-0.5, 0.5) * height, z: spread(-40, 90), speedX: Math.cos(angle) * pace, speedY: Math.sin(angle) * pace * 0.8 - 180 * power,
        birth: at + random() * 0.03, life: spread(0.28, 0.95), size: spread(1.3, 3.6), drag: spread(3.2, 6), gravity: spread(500, 1300), heat: spread(0.5, 1.6) });
    }
    if (trail && trailSpan) {
      const [start, end, rate] = trailSpan;
      for (let index = 0; index < (end - start) * rate; index++) {
        const birth = start + random() * (end - start), head = trail.travelled(birth), pace = (head - trail.travelled(birth - 1 / 60)) * 60;
        if (pace < 150 || head >= trail.length) continue;
        const { position, tangent } = trail.at(head), kick = spread(-1, 1) * 420, carried = Math.min(pace, 2600) * spread(0.05, 0.5);
        sparks.push({ x: position.x, y: position.y, z: spread(-60, 40), speedX: tangent.x * carried - tangent.y * kick, speedY: tangent.y * carried + tangent.x * kick,
          birth, life: spread(0.25, 0.9), size: spread(1.1, 2.8), drag: spread(2.5, 5), gravity: spread(200, 900), heat: spread(0.2, 1.4) });
      }
    }
    const [start, end, count] = embers;
    for (let index = 0; index < count; index++) sparks.push({ x: spread(0, 1080), y: spread(100, 1950), z: spread(-200, 260), speedX: spread(-60, 60), speedY: spread(-170, -40),
      birth: spread(start - 2.5, end), life: spread(2, 4), size: spread(1.2, 4.2), drag: 0.2, gravity: 0, heat: random() < 0.35 ? -1 : spread(0, 0.5) });
    // Almost all go behind the text, so it stays readable; a few in front add depth.
    const front: Spark[] = [], back: Spark[] = [];
    for (const spark of sparks) (random() < FRONT_SHARE ? front : back).push(spark);
    return { layers: [sparkQuads(back), sparkQuads(front)], material: new THREE.ShaderMaterial({ ...glowing, vertexShader: SPARK_VERTEX, fragmentShader: SPARK_FRAGMENT,
      uniforms: { time: { value: 0 }, ember: { value: linearColor(EMBER) }, hot: { value: linearColor(HOT) }, teal: { value: linearColor(TEAL) } } }) };
  }, []);
  useMovie((time) => { material.uniforms.time.value = time; });
  return <>{layers.map((geometry, index) => <mesh key={index} geometry={geometry} material={material} renderOrder={index ? FRONT_SPARK_ORDER : SPARK_ORDER} frustumCulled={false} />)}</>;
}

