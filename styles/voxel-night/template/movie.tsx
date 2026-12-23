/** Sample movie of the voxel-night style: replace the texts, the drawings and the times with those of your piece. */
import { useRef } from "react";
import type { Group } from "three";
import {
  Box, Character, DESK_TOP, Desk, PALETTE, Shot, Word, easeOut, keyed, letteringView, mix, ramp, useMovie,
  type Movie, type Pose, type View,
} from "ekia-motion";
import { growthOverTime } from "./kit/backdrops";
import { takesCamera, type Take } from "./kit/camera";
import { LivingBackdrop, Pixels } from "./kit/energy";
import { CoinStack, CrossOut, WorkCase } from "./kit/icons";
import { CLIENTS, Client } from "./kit/people";
import { Place, POST } from "./kit/place";
import { robot } from "./kit/robot";
import { comeAndSit } from "./kit/visits";
import { CUES, SHOTS, SUBTITLES } from "./script";

function Hook() {
  return <Shot span={SHOTS.hook} camera={() => letteringView()}>
    <Pixels><LivingBackdrop draw={growthOverTime} /></Pixels>
    <Word text="Tu idea" x={132} y={500} size={190} at={-0.02} />
    <Word text="acá" x={132} y={710} size={250} at={CUES.coins[0]} color={PALETTE.accent} />
    <CoinStack x={800} y={790} size={170} landings={CUES.coins} />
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
  const camera = (): View => ({ position: [0.1, 2.4, 9.2], look: [0, 1.3, 0], focus: [0, 1.35, 0], aperture: 0.06, fog: [11, 18] });
  return <Shot span={SHOTS.desk} camera={camera}><Desk /><Block /><Character pose={pose} look={robot} /></Shot>;
}

/** What the voice denies is crossed out on the word that denies it. */
function Denied() {
  const [start] = SHOTS.denied;
  return <Shot span={SHOTS.denied} camera={() => letteringView()}>
    <Pixels><LivingBackdrop draw={growthOverTime} /></Pixels>
    <Word text="No más" x={132} y={500} size={190} at={start - 0.4} />
    <Word text="trabajo" x={132} y={690} size={190} at={start - 0.4} color={PALETTE.accent} />
    <WorkCase x={440} y={1080} size={330} at={start - 0.8} grows={start - 0.7} settles={start - 0.4} /><CrossOut x={440} y={1080} size={330} strikes={CUES.strikes} />
  </Shot>;
}

// The camera stays still while people come in, so each one is seen entering and sitting down.
const TAKES: readonly Take[] = [
  { from: SHOTS.office[0], keys: [[SHOTS.office[0], [0.3, 7.9, 6.6], [0, 0.4, -0.2]]] },
  { from: 13.4, keys: [[13.4, [1.6, 2.4, 4.1], [-1.35, 0.8, 0.9]]] },
];
const officeCamera = takesCamera(TAKES);
/** Chair of each client, in the order they come in. */
const CHAIRS = [0, 4, 2, 6];

function Office() {
  const reach = POST + 0.62, table = DESK_TOP + 0.08;
  const pose = (time: number): Pose => ({ position: [0, 0, POST], right: [-0.42, table, reach], left: [0.42, table, reach], headYaw: Math.sin(time * 2.2) * 0.35, headPitch: 0.15, brow: 1, mouth: "grin" });
  return <Shot span={SHOTS.office} camera={officeCamera}>
    <Place night={() => 0.05} hours={(time) => 9 + (time - SHOTS.office[0]) * 0.05} open={(time) => ramp(time, 9.1, 9.4) * (1 - ramp(time, 12.4, 12.8))} />
    {CHAIRS.map((chair, index) => <Client key={chair} dress={CLIENTS[index]} act={(time) => comeAndSit(time, chair, CUES.sits[index])} />)}
    <Character pose={pose} look={robot} />
  </Shot>;
}

const movie: Movie = { scenes: <><Hook /><DeskShot /><Denied /><Office /></>, subtitles: SUBTITLES, bareSpans: [SHOTS.hook, SHOTS.denied], band: "soft", captionSize: 86 };
export default movie;
