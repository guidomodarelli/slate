/** Script of the piece: cuts, contacts and subtitles, measured on the voice (seconds). */
import type { Span, Subtitle } from "ekia-motion";
import { cutTime } from "./kit/camera";

const DENIED = cutTime(7), OFFICE = cutTime(9);
export const SHOTS = { hook: [0, 3.5], desk: [3.5, DENIED], denied: [DENIED, OFFICE], office: [OFFICE, 15] } as const satisfies Record<string, Span>;
/** Contact times: used by both the picture and the sounds in movie.json. */
export const CUES = { coins: [1.3, 1.5, 1.7], blockLands: 5, strikes: [7.6, 7.84], sits: [10.7, 11.4, 12.1, 12.8] } as const;
/** Short lines: at this size about 14 letters fit in each one. */
export const SUBTITLES: readonly Subtitle[] = [
  [3.7, 5.2, "El robotito\ncuenta"], [5.2, 6.8, "lo que dice\n*tu voz*."],
  [9.2, 11.4, "Los clientes\nentran"], [11.4, 13.4, "y se _sientan_."], [13.4, 14.9, "La cámara\nespera."],
];
