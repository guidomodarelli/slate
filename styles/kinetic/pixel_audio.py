"""Short original tonal gestures for the pixel identity, normalized by the native voice mixer."""
from dataclasses import dataclass
import numpy as np

from sound import ALIGN_PEAK, SAMPLE_RATE, SoundEvent, whoosh
from reel_contracts import SOUND_LEVEL_MEDIUM, SOUND_LEVEL_SUBTLE

# Keep the public sound family names in the mix report. The motif controls timbre and contour.
MOTIFS = {
    "entrance": ("pop", (392, 523)),
    "problem": ("impact", (294, 196)),
    "discovery": ("chime", (523, 659, 784)),
    "verification": ("click", (659, 988)),
    "closing": ("chime", (784, 659, 523)),
    "air": ("soft_whoosh", ()),
}
STEP_SECONDS = .066
TAIL_SECONDS = .055


@dataclass
class PixelSound(SoundEvent):
    motif: str = "entrance"

    def synthesize(self, seed):
        notes = MOTIFS[self.motif][1]
        if not notes:
            return whoosh(.19, seed)
        step = round(STEP_SECONDS * SAMPLE_RATE)
        tail = round(TAIL_SECONDS * SAMPLE_RATE)
        samples = np.zeros(step * len(notes) + tail, np.float32)
        seconds = np.arange(step + tail) / SAMPLE_RATE
        # Band-limited square wave with a soft attack and a short release. The first note carries the beat.
        envelope = (1 - np.exp(-seconds / .002)) * np.exp(-seconds / .034)
        envelope[-tail:] *= np.linspace(1, 0, tail)
        for index, frequency in enumerate(notes):
            phase = 2 * np.pi * frequency * seconds
            tone = np.sin(phase) + .22*np.sin(3*phase) + .08*np.sin(5*phase)
            start = index * step
            samples[start:start+len(seconds)] += tone * envelope * .79**index
        return np.column_stack((samples, samples))


def gesture(time, motif, *, accent=False):
    level = SOUND_LEVEL_MEDIUM if accent else SOUND_LEVEL_SUBTLE
    return PixelSound(time, MOTIFS[motif][0], level, ALIGN_PEAK, motif)
