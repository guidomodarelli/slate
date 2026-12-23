/**
 * Dibujos de fondo de las pantallas de texto. Cada uno habla de lo que se está diciendo.
 * Rojo: trazo. Verde: avance, para que la luz lo recorra en ese orden. Azul: detalle quieto.
 */
import { clamp01 } from "ekia-motion";

export const MARGIN = 220, BOARD_WIDTH = 1080 + MARGIN * 2, BOARD_HEIGHT = 1920 + MARGIN * 2;
export type Backdrop = (context: CanvasRenderingContext2D, random: () => number) => void;
const stroke = (context: CanvasRenderingContext2D, phase: number, width = 2.6) => { context.strokeStyle = `rgb(255,${Math.round(clamp01(phase) * 255)},0)`; context.lineWidth = width; };
const DETAIL = "#0000c0", FAINT = "#000070";

/** Almanaque sin un solo día libre: la luz pasa día por día. */
export const fullCalendar: Backdrop = (context, random) => {
  const cell = 118, gap = 16, columns = Math.ceil(BOARD_WIDTH / (cell + gap)), rows = Math.ceil(BOARD_HEIGHT / (cell + gap));
  context.font = "800 24px Bricolage"; context.textBaseline = "top";
  for (let row = 0; row < rows; row++) for (let column = 0; column < columns; column++) {
    const x = column * (cell + gap) + gap / 2, y = row * (cell + gap) + gap / 2, start = ((row * 0.31) % 0.55) + column / columns * 0.4;
    stroke(context, start); context.beginPath(); context.roundRect(x, y, cell, cell, 14); context.stroke();
    context.fillStyle = DETAIL; context.fillText(String((row * columns + column) % 31 + 1), x + 13, y + 12);
    if (random() < 0.45) { // tachado
      stroke(context, start + 0.02, 3); context.beginPath(); context.moveTo(x + 40, y + 50); context.lineTo(x + cell - 22, y + cell - 18); context.moveTo(x + cell - 22, y + 50); context.lineTo(x + 40, y + cell - 18); context.stroke();
    } else { // turnos anotados
      context.fillStyle = FAINT; context.beginPath(); context.roundRect(x + 13, y + 50, cell - 26, 20, 7); context.roundRect(x + 13, y + 80, (cell - 26) * (0.45 + random() * 0.5), 20, 7); context.fill();
    }
  }
};

/** Barras y curva que suben arriba; abajo, relojes. La luz trepa por las barras y da la vuelta a cada esfera. */
export const growthOverTime: Backdrop = (context, random) => {
  const base = MARGIN + 850, bars = 15, width = BOARD_WIDTH / bars;
  const top = (index: number) => base - 90 - 830 * (index / (bars - 1)) ** 1.5 - (index % 2) * 26;
  context.fillStyle = FAINT;
  for (let line = 0; line < 9; line++) for (let x = 0; x < BOARD_WIDTH; x += 26) context.fillRect(x, base - line * 118, 9, 2);
  for (let index = 0; index < bars; index++) {
    const x = index * width + 14, height = base - top(index), steps = Math.ceil(height / 22), offset = index * 0.021;
    for (let step = 0; step < steps; step++) {
      const low = base - height * step / steps, high = base - height * (step + 1) / steps;
      stroke(context, offset + step * 22 / 1900); context.beginPath(); context.moveTo(x, low); context.lineTo(x, high); context.moveTo(x + width - 28, low); context.lineTo(x + width - 28, high); context.stroke();
    }
    stroke(context, offset + height / 1900, 4); context.beginPath(); context.moveTo(x, base - height); context.lineTo(x + width - 28, base - height); context.stroke();
  }
  for (let index = 1; index < bars; index++) {
    const from = [(index - 0.5) * width, top(index - 1) - 62], to = [(index + 0.5) * width, top(index) - 62];
    for (let part = 0; part < 6; part++) {
      stroke(context, (index - 1 + part / 6) / bars * 0.9, 4); context.beginPath();
      context.moveTo(from[0] + (to[0] - from[0]) * part / 6, from[1] + (to[1] - from[1]) * part / 6); context.lineTo(from[0] + (to[0] - from[0]) * (part + 1) / 6, from[1] + (to[1] - from[1]) * (part + 1) / 6); context.stroke();
    }
    stroke(context, index / bars * 0.9, 3); context.beginPath(); context.arc(to[0], to[1], 8, 0, 7); context.stroke();
  }
  const dial = 250;
  for (let row = 0; row < 5; row++) for (let column = -1; column < 7; column++) {
    const x = column * dial + (row % 2) * dial / 2 + dial / 2, y = base + 175 + row * dial * 0.92, radius = 100, hour = random() * Math.PI * 2, start = random() * 0.45;
    for (let part = 0; part < 60; part++) {
      const from = -Math.PI / 2 + part / 60 * Math.PI * 2;
      stroke(context, start + part / 60 * 0.5); context.beginPath(); context.arc(x, y, radius, from, from + Math.PI / 29); context.stroke();
    }
    context.strokeStyle = DETAIL; context.lineWidth = 3;
    for (let mark = 0; mark < 12; mark++) {
      const angle = mark * Math.PI / 6, inner = mark % 3 ? 86 : 78;
      context.beginPath(); context.moveTo(x + Math.cos(angle) * inner, y + Math.sin(angle) * inner); context.lineTo(x + Math.cos(angle) * 92, y + Math.sin(angle) * 92); context.stroke();
    }
    stroke(context, start + 0.25, 4); context.beginPath(); context.moveTo(x + Math.cos(hour) * 44, y + Math.sin(hour) * 44); context.lineTo(x, y); context.lineTo(x + Math.cos(hour * 12) * 68, y + Math.sin(hour * 12) * 68); context.stroke();
  }
};

/** Placa de circuito: para cuando se habla de tecnología. */
export const circuit: Backdrop = (context, random) => {
  const STEP = 60, TRACES = 74, PHASE_PIXELS = 1900;
  for (let trace = 0; trace < TRACES; trace++) {
    let x = Math.floor(random() * BOARD_WIDTH / STEP) * STEP, y = Math.floor(random() * BOARD_HEIGHT / STEP) * STEP;
    let turn = Math.floor(random() * 4) * 2, phase = random() * 0.45;
    const color = () => `rgb(255,${Math.round(clamp01(phase) * 255)},0)`;
    const node = (radius: number) => { context.strokeStyle = color(); context.lineWidth = 3; context.beginPath(); context.arc(x, y, radius, 0, 7); context.stroke(); };
    node(7);
    for (let piece = 0; piece < 3 + random() * 4; piece++) {
      const cells = turn % 2 ? 1 : 2 + Math.floor(random() * 4), angle = turn * Math.PI / 4;
      const dx = Math.round(Math.cos(angle)) * STEP, dy = Math.round(Math.sin(angle)) * STEP;
      for (let part = 0; part < cells * 6; part++) {
        context.strokeStyle = color(); context.lineWidth = 2.6; context.beginPath(); context.moveTo(x, y);
        x += dx / 6; y += dy / 6; phase += Math.hypot(dx, dy) / 6 / PHASE_PIXELS;
        context.lineTo(x, y); context.stroke();
      }
      turn = (turn + (random() < 0.5 ? 1 : 7)) % 8;
    }
    node(5);
  }
  context.globalCompositeOperation = "lighter";
  for (let x = 0; x <= BOARD_WIDTH; x += STEP) for (let y = 0; y <= BOARD_HEIGHT; y += STEP) {
    const major = (x / STEP) % 4 === 0 && (y / STEP) % 4 === 0;
    context.fillStyle = major ? "#0000ff" : "#000078";
    if (major) { context.fillRect(x - 9, y - 1, 18, 2); context.fillRect(x - 1, y - 9, 2, 18); } else context.fillRect(x - 1.5, y - 1.5, 3, 3);
  }
  context.globalCompositeOperation = "source-over";
};
