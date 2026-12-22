"""Independent, smoothed vinyl motion and one-shot scratch voices."""
import math
import time
import numpy as np

RATE = 44100


class VinylMotion:
    def __init__(self):
        self.active = False
        self.held = False
        self.target = 0.0
        self.speed = 0.0
        self.level = 0.0

    def grab(self, position, playing, rate):
        self.active = self.held = True
        self.target = position
        self.speed = rate if playing else 0.0
        self.level = 1.0 if playing else 0.0

    def move(self, delta, length):
        if self.held:
            self.target = max(0, min(length-1, self.target + delta * RATE * 1.8 / (2*math.pi)))

    def release(self):
        self.held = False

    def render(self, deck, frames):
        # A damped velocity follows the pointer. Integrating per sample avoids
        # discontinuities when mouse events arrive between audio callbacks.
        n = np.arange(1, frames+1, dtype=np.float64)
        desired = (np.clip((self.target-deck.pos)/(RATE*.018), -8, 8)
                   if self.held else (deck.rate if deck.playing else 0.0))
        speeds = desired + (self.speed-desired)*np.exp(-n/(RATE*.008))
        positions = deck.pos + np.cumsum(speeds)
        self.speed = float(speeds[-1])
        target_level = min(1.0, abs(desired)*8) if self.held else (1.0 if deck.playing else 0.0)
        levels = target_level + (self.level-target_level)*np.exp(-n/(RATE*.005))
        self.level = float(levels[-1])
        valid = (positions >= 0) & (positions < len(deck.data)-1)
        p = np.clip(positions, 0, len(deck.data)-1)
        ix = p.astype(np.int64)
        audio = deck.read(ix, (p-ix)[:, None]) * (levels*valid)[:, None]
        deck.pos = float(p[-1])
        if not self.held and abs(self.speed-desired) < .001 and abs(self.level-target_level) < .001:
            self.active = False
        if not self.held and deck.playing and deck.pos >= len(deck.data)-1:
            deck.playing = False
            self.active = False
        return audio


def scratch_voice(deck, frames):
    """Render a pad on its own cursor, leaving the transport untouched."""
    voice = deck.effect
    if not voice or not len(deck.data):
        return np.zeros((frames, 2), dtype=np.float32)
    elapsed = voice["elapsed"]
    t = (elapsed + np.arange(frames)) / RATE
    origin, kind = voice["origin"], voice["kind"]
    if kind == "spin":
        u = np.minimum(t, 1.4)
        positions = origin - RATE*(2*u-u*u/1.4)
        envelope = np.minimum(1, np.maximum(0, (1.4-t)/.12))
    else:
        frequency, depth = {"baby": (2.5, .09), "flare": (3, .13),
                            "jet": (1.3, .22)}[kind]
        positions = origin + RATE*depth*np.sin(2*np.pi*frequency*t)
        if kind == "jet":
            positions += RATE*.025*np.sin(2*np.pi*5*t)
        envelope = np.ones(frames)
        if kind == "flare":
            phase = (t*3 + .25) % 1
            envelope *= np.minimum(np.clip((phase-.22)*30, 0, 1), np.clip((1-phase)*30, 0, 1))
    envelope *= np.minimum(1, t/.006)
    if voice.get("release") is not None:
        release = (elapsed-voice["release"]+np.arange(frames))/RATE
        envelope *= np.clip(1-release/.012, 0, 1)
    valid = (positions >= 0) & (positions < len(deck.data)-1)
    p = np.clip(positions, 0, len(deck.data)-1)
    ix = p.astype(np.int64)
    out = deck.read(ix, (p-ix)[:, None]) * (envelope*valid*.65)[:, None]
    voice["elapsed"] += frames
    if (kind == "spin" and voice["elapsed"] >= int(1.4*RATE)) or (
            voice.get("release") is not None and voice["elapsed"]-voice["release"] >= int(.012*RATE)):
        deck.effect = None
    return out.astype(np.float32)
