/** Script of the piece: cuts, contacts and subtitles, measured on the voice (seconds). */
import type { Span, Subtitle } from "ekia-motion";

export const SHOTS = { hook: [0, 3.5], desk: [3.5, 7] } as const satisfies Record<string, Span>;
/** Contact times: used by both the picture and the sounds in movie.json. */
export const CUES = { coins: [1.3, 1.5, 1.7], blockLands: 5 } as const;
export const SUBTITLES: readonly Subtitle[] = [[3.7, 6.8, "El robotito cuenta\nlo que dice *tu voz*."]];
