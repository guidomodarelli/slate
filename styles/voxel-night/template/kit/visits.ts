/** What a client does in the office of place.tsx: comes in, sits down, waits and leaves. Each function returns the act of an instant. */
import { clamp01, easeIn, mix, pulse, ramp } from "ekia-motion";
import { turn, walk, type Act, type Spot } from "./people";
import { SEATS } from "./place";

const DOORSTEP: Spot = [-2.1, -4.45], INSIDE: Spot = [-2.05, -3.1], CORNER: Spot = [-1.8, -1.3];
const SETTLE_SECONDS = 0.3;
const inFrontOf = (seat: number): Spot => { const { x, z, side } = SEATS[seat]; return [x - side * 0.62, z + 0.12]; };
const wayIn = (seat: number): Spot[] => { const { z, side } = SEATS[seat]; return [DOORSTEP, INSIDE, CORNER, [side * -0.1, -1.1], [side * 0.35, z - 0.25], inFrontOf(seat)]; };

export const seated = (seat: number): Act => {
  const { x, z, yaw } = SEATS[seat];
  return { at: [x + Math.sin(yaw) * 0.04, 0, z + 0.02], yaw, sit: 1, mood: "calm" };
};
/** Comes in through the door and drops onto the chair at `lands`, the time of its sound. Shorter than 1.6 s is hard to follow. */
export function comeAndSit(time: number, seat: number, lands: number, duration = 1.6): Act {
  const { spot, yaw, phase } = walk(time, wayIn(seat), lands - duration, lands - SETTLE_SECONDS), end = seated(seat), sit = ramp(time, lands - SETTLE_SECONDS, lands, easeIn);
  return { visible: time > lands - duration, at: [mix(spot[0], end.at[0], sit), Math.sin(sit * Math.PI) * 0.22, mix(spot[1], end.at[2], sit)],
    yaw: turn(yaw, end.yaw, ramp(time, lands - SETTLE_SECONDS, lands - 0.08)), phase, stride: 1 - sit, sit, mood: "happy", lean: pulse(time, lands - 0.02, lands + 0.25) * 0.25 };
}
/** Stands up from the chair at `stands` and is out of the door at `gone`. */
export function standAndLeave(time: number, seat: number, stands: number, gone: number): Act {
  const front = inFrontOf(seat), start = seated(seat), up = ramp(time, stands - SETTLE_SECONDS, stands);
  if (time < stands) return { ...start, at: [mix(start.at[0], front[0], up), 0, mix(start.at[2], front[1], up)], sit: 1 - up, mood: "bored" };
  const { spot, yaw, phase } = walk(time, [front, [0, SEATS[seat].z - 0.3], [0, -1.1], CORNER, INSIDE, DOORSTEP], stands, gone);
  return { visible: time < gone, at: [spot[0], 0, spot[1]], yaw, phase, stride: clamp01((time - stands) * 5), mood: "sad", headPitch: 0.25, lean: 0.06 };
}
