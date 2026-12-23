/** Guion de la pieza: cortes, contactos y subtítulos, medidos sobre la voz (segundos). */
import type { Span, Subtitle } from "ekia-motion";

export const SHOTS = { hook: [0, 3.5], desk: [3.5, 7] } as const satisfies Record<string, Span>;
/** Instantes de contacto: los usan la imagen y los sonidos de movie.json. */
export const CUES = { coins: [1.3, 1.5, 1.7], blockLands: 5 } as const;
export const SUBTITLES: readonly Subtitle[] = [[3.7, 6.8, "El robotito cuenta\nlo que dice *tu voz*."]];
