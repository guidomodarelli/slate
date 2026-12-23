/** Película de ejemplo del estilo «Vóxel nocturno»: cambiá los textos, los dibujos y los tiempos por los de tu pieza. */
import { useRef } from "react";
import type { Group } from "three";
import {
  Box, Character, DESK_TOP, Desk, PALETTE, Shot, Word, easeIn, easeInOut, easeOut, keyed, letteringView, mix, ramp, useMovie,
  type Movie, type Pose, type View,
} from "ekia-motion";
import { growthOverTime } from "./kit/backdrops";
import { LightTrail, LivingBackdrop, Pixels, Sparks, trailLight, trailThrough, type Burst } from "./kit/energy";
import { CoinStack, LoopingClock } from "./kit/icons";
import { robot } from "./kit/robot";
import { CUES, SHOTS, SUBTITLES } from "./script";

// Un golpe de luz por palabra fuerte, en el lugar y el instante en que aparece.
const BURSTS: readonly Burst[] = [
  { x: 340, y: 500, at: 0.1, power: 0.4, count: 60, width: 460 },
  { x: 480, y: 710, at: CUES.coins[0], power: 0.9, count: 220, width: 700, height: 150 },
];
const trail = trailThrough([[-420, 420], [-40, 560], [430, 540], [900, 480], [1040, 640], [860, 800], [420, 790], [60, 950], [60, 1250], [300, 1490], [700, 1480], [960, 1200], [1500, 900]],
  (time) => keyed(time, [[-0.3, 0], [CUES.coins[0], 0.42, easeInOut], [2.9, 0.86, easeInOut], [SHOTS.hook[1], 1, easeIn]]));

function Hook() {
  return <Shot span={SHOTS.hook} camera={(time) => letteringView(time)}>
    <Pixels>
      <LivingBackdrop draw={growthOverTime} impacts={BURSTS} light={(time) => trailLight(trail, time)} />
      <LightTrail trail={trail} />
      <Sparks bursts={BURSTS} trail={trail} trailSpan={[-0.3, SHOTS.hook[1], 150]} embers={[...SHOTS.hook, 70]} />
    </Pixels>
    <Word text="Tu idea" x={132} y={500} size={190} at={-0.02} />
    <Word text="acá" x={132} y={710} size={250} at={CUES.coins[0]} color={PALETTE.accent} />
    <CoinStack x={800} y={790} size={170} landings={CUES.coins} spinner={2} />
    <LoopingClock x={262} y={1200} size={250} at={2.1} turns={[2.2, 3.3]} />
  </Shot>;
}

function Block() {
  const block = useRef<Group>(null!);
  useMovie((time) => { block.current.position.y = mix(DESK_TOP + 2.2, DESK_TOP + 0.16, ramp(time, CUES.blockLands - 0.45, CUES.blockLands, (progress) => progress ** 2)); });
  return <group ref={block} position={[0.55, 0, 0.7]}><Box size={[0.6, 0.32, 0.4]} color={PALETTE.accent} /></group>;
}

function DeskShot() {
  const landing = CUES.blockLands;
  const pose = (time: number): Pose => ({
    position: [-0.25, 0, -0.45], right: [-0.75, DESK_TOP + 0.07, 0.05], left: [0.2, DESK_TOP + 0.07, 0.05],
    headPitch: keyed(time, [[landing - 0.4, 0], [landing, 0.22, easeOut], [landing + 1, 0.05]]),
    gaze: [time > landing - 0.4 && time < landing + 0.8 ? 1 : 0, 0], brow: time > landing ? 1 : 0, mouth: time > landing + 0.2 ? "grin" : "smile",
  });
  const camera = (time: number): View => ({ position: [0.1, 2.4, 9.4 - (time - SHOTS.desk[0]) * 0.1], look: [0, 1.3, 0], focus: [0, 1.35, 0], aperture: 0.06, fog: [11, 18] });
  return <Shot span={SHOTS.desk} camera={camera}><Desk /><Block /><Character pose={pose} look={robot} /></Shot>;
}

const movie: Movie = { scenes: <><Hook /><DeskShot /></>, subtitles: SUBTITLES, bareSpans: [SHOTS.hook] };
export default movie;
