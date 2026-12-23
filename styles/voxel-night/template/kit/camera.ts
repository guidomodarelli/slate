/** Camera of the scenes with people: a list of takes. With a single key the take is fixed, which is the default choice when somebody moves in it. */
import { easeInOut, keyed, type View } from "ekia-motion";

type Vec = readonly [number, number, number];
/** A take lasts until the next one. Each key is [time, camera position, point it looks at]. */
export interface Take { from: number; keys: readonly (readonly [number, Vec, Vec])[]; fov?: number; centerY?: number; aperture?: number; light?: Vec }

const FRAMES_PER_SECOND = 30;
/** Moves a cut to just before a frame. If it fell while the shutter is open, that frame would mix the two scenes. */
export const cutTime = (at: number) => Math.round(at * FRAMES_PER_SECOND) / FRAMES_PER_SECOND - 0.002;

export function takesCamera(takes: readonly Take[]) {
  return (time: number): View => {
    let index = 0; while (index < takes.length - 1 && time >= cutTime(takes[index + 1].from)) index++;
    const { keys, fov = 44, centerY = 760, aperture = 0.035, light = [3.6, 7.6, 6.2] } = takes[index];
    const position = keyed(time, keys.map(([at, spot]) => [at, spot, easeInOut] as const)) as Vec;
    const look = keyed(time, keys.map(([at, , spot]) => [at, spot, easeInOut] as const)) as Vec;
    return { position, look, fov, aperture, centerY, key: light, keyPower: 2.7, roomBlur: 5, place: [0, 0], fog: [40, 90] };
  };
}
