import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd
from scipy import signal
from audio_fx import DeckFX, MixRecorder


RATE = 44100
MAX_SECONDS = 900
BG = "#0b101b"
PANEL = "#151e2d"
TEXT = "#e5edf7"
MUTED = "#91a4be"
CYAN = "#24e0da"
PINK = "#fb5da8"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def executable(name):
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for p in (root / "bin" / (name + ".exe"), root / (name + ".exe")):
        if p.is_file():
            return str(p)
    if name == "ffmpeg":
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    return shutil.which(name)


def decode(path):
    cmd = [executable("ffmpeg"), "-v", "error", "-nostdin", "-i", str(path),
           "-t", str(MAX_SECONDS + 1), "-vn", "-f", "f32le", "-acodec",
           "pcm_f32le", "-ac", "2", "-ar", str(RATE), "pipe:1"]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            creationflags=CREATE_NO_WINDOW, check=True)
    data = np.frombuffer(result.stdout, dtype="<f4").reshape(-1, 2).copy()
    if not len(data) or len(data) > RATE * MAX_SECONDS:
        raise ValueError("Пустой трек или длительность более 15 минут.")
    np.nan_to_num(data, copy=False)
    np.clip(data, -1, 1, out=data)
    return data


def analyze(data):
    mono = data.mean(axis=1)
    edges = np.linspace(0, len(mono), 401, dtype=int)
    peaks = np.array([np.max(np.abs(mono[a:b])) if b > a else 0
                      for a, b in zip(edges[:-1], edges[1:])])
    hop = 512
    n = len(mono) // hop
    bpm = 0.0
    if n > 100:
        energy = np.sqrt(np.mean(mono[:n * hop].reshape(n, hop) ** 2, axis=1))
        onset = np.maximum(0, np.diff(energy))
        corr = signal.correlate(onset, onset, method="fft", mode="full")[len(onset)-1:]
        lo, hi = int(60 * RATE / hop / 180), int(60 * RATE / hop / 75)
        if len(corr) > hi and np.max(corr[lo:hi]) > 1e-8:
            lag = lo + int(np.argmax(corr[lo:hi]))
            bpm = round(60 * RATE / hop / lag, 1)
    return peaks, bpm


class Deck:
    def __init__(self):
        self.data = np.empty((0, 2), dtype=np.float32)
        self.pos = 0.0
        self.playing = False
        self.rate = 1.0
        self.volume = 0.8
        self.trim_db = 0.0
        self.eq = [0.0, 0.0, 0.0]
        self.gain = 0.0
        self.held = False
        self.scrub = 0.0
        self.scrub_until = 0.0
        self.loop = False
        self.loop_start = self.loop_end = 0.0
        self.cues = [None] * 4
        self.low_zi = np.zeros((1, 2))
        self.high_zi = np.zeros((1, 2))
        self.bpm = 0.0
        self.peaks = np.zeros(400)
        self.title = "Нет трека"
        self.grid_origin = 0.0
        self.effect = None
        self.samples = [None] * 4
        self.sample_pos = [None] * 4
        self.fx = DeckFX()
        self.stems = None
        self.stem_gains = [1.0, 1.0, 1.0]
        self.roll = None
        self.slice_state = None

    def read(self, indices, frac):
        if self.stems is None or self.stem_gains == [1.0, 1.0, 1.0]:
            sources = [(self.data, 1.0)]
        else:
            sources = zip(self.stems, self.stem_gains)
        out = np.zeros((len(indices), 2), dtype=np.float32)
        nxt = np.minimum(indices+1, len(self.data)-1)
        for data, gain in sources:
            if gain:
                out += (data[indices]*(1-frac) + data[nxt]*frac)*gain
        return out

    def reset_filter(self):
        self.low_zi.fill(0)
        self.high_zi.fill(0)

    def render(self, frames, target):
        out = np.zeros((frames, 2), dtype=np.float32)
        rate = (self.scrub if time.monotonic() < self.scrub_until else 0) if self.held else (self.rate if self.playing else 0)
        if self.roll and len(self.data):
            roll = self.roll
            offsets = (roll["elapsed"] + np.arange(frames)*self.rate) % roll["length"]
            positions = np.minimum(roll["start"]+offsets, len(self.data)-1)
            ix = positions.astype(np.int64)
            out[:] = self.read(ix, (positions-ix)[:, None])
            roll["elapsed"] += frames*self.rate
            self.pos = min(len(self.data)-1, roll["origin"]+roll["elapsed"])
        elif self.effect and len(self.data):
            effect = self.effect
            t = (effect["elapsed"] + np.arange(frames)) / RATE
            origin = effect["origin"]
            kind = effect["kind"]
            if kind == "spin":
                positions = origin - RATE*(2*np.minimum(t, 1.4) - np.minimum(t, 1.4)**2/1.4)
            else:
                frequency, depth = {"baby": (2.5, .09), "flare": (3.0, .13),
                                    "jet": (1.3, .22)}[kind]
                positions = origin + RATE*depth*np.sin(2*np.pi*frequency*t)
                if kind == "jet":
                    positions += RATE*.025*np.sin(2*np.pi*5*t)
            valid = (positions >= 0) & (positions < len(self.data)-1)
            pos = np.clip(positions, 0, len(self.data)-1)
            ix = pos.astype(np.int64)
            frac = (pos-ix)[:, None]
            out[:] = self.read(ix, frac)
            out[~valid] = 0
            if kind == "flare":
                phase = (t*3) % 1
                gate = np.clip((phase-.22)*30, 0, 1)
                out *= gate[:, None]
            self.pos = float(pos[-1])
            effect["elapsed"] += frames
            if kind == "spin" and effect["elapsed"] >= int(1.4*RATE):
                self.effect = None
        elif rate and len(self.data):
            positions = self.pos + np.arange(frames) * rate
            if self.loop and not self.held and self.loop_end > self.loop_start:
                positions = self.loop_start + (positions - self.loop_start) % (self.loop_end - self.loop_start)
            valid = (positions >= 0) & (positions < len(self.data) - 1)
            p = np.clip(positions, 0, len(self.data) - 1)
            i = p.astype(np.int64)
            frac = (p - i)[:, None]
            out[:] = self.read(i, frac)
            out[~valid] = 0
            if not self.held:
                self.pos += frames * rate
            if self.loop and not self.held and self.loop_end > self.loop_start:
                self.pos = self.loop_start + (self.pos-self.loop_start) % (self.loop_end-self.loop_start)
            elif self.pos >= len(self.data)-1 or self.pos < 0:
                self.pos = min(max(self.pos, 0), len(self.data)-1)
                self.playing = False
        for slot, sample in enumerate(self.samples):
            pos = self.sample_pos[slot]
            if sample is None or pos is None:
                continue
            count = min(frames, len(sample)-pos)
            if count > 0:
                out[:count] += sample[pos:pos+count]
            self.sample_pos[slot] = pos+count if pos+count < len(sample) else None
        # Two one-pole crossovers split the signal into three complementary bands.
        low, self.low_zi = signal.lfilter([LOW_A], [1, -(1-LOW_A)], out, axis=0, zi=self.low_zi)
        upper, self.high_zi = signal.lfilter([HIGH_A], [1, -(1-HIGH_A)], out, axis=0, zi=self.high_zi)
        gains = np.power(10.0, np.array(self.eq) / 20)
        out = low*gains[0] + (upper-low)*gains[1] + (out-upper)*gains[2]
        out = self.fx.process(out.astype(np.float32), self.bpm*self.rate)
        ramp = np.linspace(self.gain, target, frames, dtype=np.float32)
        self.gain = target
        return (out * ramp[:, None]).astype(np.float32)


LOW_A = 1 - math.exp(-2 * math.pi * 250 / RATE)
HIGH_A = 1 - math.exp(-2 * math.pi * 2500 / RATE)


def make_ui_chime(notes):
    duration = .46
    t = np.arange(int(RATE*duration), dtype=np.float64) / RATE
    stereo = np.zeros((len(t), 2), dtype=np.float64)
    for n, note in enumerate(notes):
        local = t - n*.055
        active = local >= 0
        u = np.maximum(0, local)
        freq = 440 * 2 ** ((note-69)/12)
        attack = np.minimum(1, u/.012)
        tail = np.minimum(1, np.maximum(0, duration-t)/.075)
        env = active * attack * tail * np.exp(-u*9)
        tone = (np.sin(2*np.pi*freq*u) + .22*np.sin(2*np.pi*freq*2*u)
                + .06*np.sin(2*np.pi*freq*3*u)) * env * .022
        pan = .25 + .25*n
        stereo[:, 0] += tone*math.sqrt(1-pan)
        stereo[:, 1] += tone*math.sqrt(pan)
    return stereo.astype(np.float32)


class Engine:
    def __init__(self):
        self.decks = [Deck(), Deck()]
        self.lock = threading.RLock()
        self.cross = 0.5
        self.master = 0.75
        self.stream = None
        self.error = ""
        self.xruns = 0
        self.fade = None
        self.fade_done = False
        self.ui_chimes = [make_ui_chime(notes) for notes in
                          ((72, 76, 79), (69, 72, 76), (74, 77, 81))]
        self.ui_voice = None
        self.ui_pos = 0
        self.recorder = MixRecorder()
        self.device = None
        self.limiter = True
        self.limit_gain = 1.0
        self.peak = [0.0, 0.0, 0.0]

    def play_ui_chime(self, mode):
        with self.lock:
            self.ui_voice = self.ui_chimes[mode]
            self.ui_pos = 0

    def stop_ui_chime(self):
        with self.lock:
            self.ui_voice = None

    def callback(self, out, frames, timing, status):
        if status:
            self.xruns += 1
        with self.lock:
            if self.fade:
                start, end, total, elapsed, old = self.fade
                elapsed = min(total, elapsed + frames)
                f = elapsed / total
                f = f*f*(3-2*f)
                self.cross = start + (end-start)*f
                if elapsed >= total:
                    self.decks[old].playing = False
                    self.fade = None
                    self.fade_done = True
                else:
                    self.fade = (start, end, total, elapsed, old)
            a = self.decks[0].render(frames, self.decks[0].volume *
                10**(self.decks[0].trim_db/20) * math.cos(self.cross*math.pi/2))
            b = self.decks[1].render(frames, self.decks[1].volume *
                10**(self.decks[1].trim_db/20) * math.sin(self.cross*math.pi/2))
            mixed = a+b
            self.peak[0] = float(np.max(np.abs(a)))
            self.peak[1] = float(np.max(np.abs(b)))
            if self.ui_voice is not None:
                count = min(frames, len(self.ui_voice)-self.ui_pos)
                mixed[:count] += self.ui_voice[self.ui_pos:self.ui_pos+count]
                self.ui_pos += count
                if self.ui_pos >= len(self.ui_voice):
                    self.ui_voice = None
            mixed *= self.master
            peak = float(np.max(np.abs(mixed)))
            if self.limiter:
                target = min(1.0, .95/max(peak, 1e-9))
                if target < self.limit_gain:
                    self.limit_gain = target
                else:
                    self.limit_gain += (target-self.limit_gain)*(1-math.exp(-frames/(RATE*.25)))
                mixed *= self.limit_gain
            else:
                self.limit_gain = 1.0
            out[:] = np.clip(mixed, -1, 1)
            self.peak[2] = float(np.max(np.abs(out)))
            self.recorder.push(out)

    def install(self, i, data, peaks, bpm, title, playing=False):
        # Called with the engine lock held by the controller.
        d = self.decks[i]
        d.data, d.peaks, d.bpm, d.title = data, peaks, bpm, title
        d.pos, d.playing, d.held, d.loop = 0.0, playing, False, False
        d.cues = [None]*4
        d.grid_origin = 0
        d.effect = None
        d.stems = None
        d.stem_gains = [1.0, 1.0, 1.0]
        d.roll = d.slice_state = None
        d.fx.reset()
        d.reset_filter()

    def transition(self, target, seconds):
        with self.lock:
            if not len(self.decks[target].data):
                return False
            self.decks[target].playing = True
            self.fade_done = False
            self.fade = (self.cross, float(target), max(1, int(seconds*RATE)), 0, 1-target)
            return True

    def start(self):
        try:
            self.error = ""
            self.stream = sd.OutputStream(samplerate=RATE, channels=2, dtype="float32",
                                          blocksize=512, callback=self.callback, device=self.device)
            self.stream.start()
        except Exception as e:
            self.error = str(e)

    def close(self):
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        self.recorder.stop()

    def set_device(self, device):
        if device == self.device:
            return True
        if self.recorder.active:
            self.error = "Остановите запись перед сменой устройства."
            return False
        if device is not None:
            try:
                sd.check_output_settings(device=device, channels=2, dtype="float32", samplerate=RATE)
            except Exception as e:
                self.error = str(e)
                return False
        previous = self.device
        self.close()
        self.device = device
        self.start()
        if self.error:
            error = self.error
            self.close()
            self.device = previous
            self.start()
            self.error = error
            return False
        return True


