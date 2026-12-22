import math
import queue
import threading
import wave
import numpy as np
from scipy import signal, ndimage

RATE = 44100
FX_NAMES = ("Выключен", "Эхо", "Флэнжер", "Реверберация", "Фильтр", "Ритмический гейт")


class DeckFX:
    def __init__(self):
        self.kind = 0
        self.wet = .35
        self.param = .5
        self.buffer = np.zeros((RATE*3, 2), dtype=np.float32)
        self.write = 0
        self.phase = 0.0
        self.zi = np.zeros((1, 2))

    def reset(self):
        self.buffer.fill(0)
        self.write = 0
        self.phase = 0
        self.zi.fill(0)

    def process(self, x, bpm):
        if not self.kind or self.wet <= 0:
            return x
        n = len(x)
        beat = 60/max(40, min(240, bpm or 120))
        if self.kind in (1, 2, 3):
            size = len(self.buffer)
            indices = (self.write + np.arange(n)) % size
            if self.kind == 2:
                # Write first so short modulated delays can read within this block.
                self.buffer[indices] = x
                phase = self.phase + np.arange(n)*2*math.pi*(.2+2*self.param)/RATE
                delay = RATE*(.003 + .0025*np.sin(phase))
                read = (indices-delay) % size
                lo = read.astype(np.int64)
                frac = (read-lo)[:, None]
                wet = self.buffer[lo]*(1-frac) + self.buffer[(lo+1) % size]*frac
                self.phase = (phase[-1]+2*math.pi*(.2+2*self.param)/RATE) % (2*math.pi)
            else:
                delay = max(n, int(RATE*beat*(.5 if self.kind == 3 else .25+1.75*self.param)))
                wet = self.buffer[(indices-delay) % size].copy()
                if self.kind == 3:
                    wet = (wet + self.buffer[(indices-int(RATE*.037)) % size]*.55
                           + self.buffer[(indices-int(RATE*.071)) % size]*.35
                           + self.buffer[(indices-int(RATE*.113)) % size]*.25) / 2.15
                feedback = .25 + .45*self.param if self.kind == 3 else .38
                self.buffer[indices] = x + wet*feedback
            self.write = (self.write+n) % size
        elif self.kind == 4:
            # Centre is dry. Left is low-pass, right is high-pass.
            if abs(self.param-.5) < .02:
                return x
            distance = abs(self.param-.5)*2
            cutoff = 18000*(1-distance)**2 + 80 if self.param < .5 else 80+distance**2*12000
            a = 1-math.exp(-2*math.pi*cutoff/RATE)
            low, self.zi = signal.lfilter([a], [1, -(1-a)], x, axis=0, zi=self.zi)
            wet = low if self.param < .5 else x-low
        else:
            period = RATE*beat*(.25 if self.param < .5 else .5)
            phase = (self.phase + np.arange(n)/period) % 1
            gate = np.minimum(np.clip(phase*30, 0, 1), np.clip((.65-phase)*30, 0, 1))
            wet = x*gate[:, None]
            self.phase = (self.phase+n/period) % 1
        return (x*(1-self.wet) + wet*self.wet).astype(np.float32)


def separate_stems(data):
    """Approximate percussion, centre and side components. Their sum reconstructs the input."""
    stems = [np.empty_like(data) for _ in range(3)]
    block, context = RATE*6, 4096
    for start in range(0, len(data), block):
        end = min(len(data), start+block)
        left, right = max(0, start-context), min(len(data), end+context)
        chunk = data[left:right]
        _, _, z = signal.stft(chunk.T, fs=RATE, nperseg=1024, noverlap=768,
                              axis=-1, boundary="zeros")
        mag = np.sqrt(np.sum(np.abs(z)**2, axis=0))
        harmonic = ndimage.median_filter(mag, size=(1, 9), mode="reflect")
        percussion = ndimage.median_filter(mag, size=(9, 1), mode="reflect")
        mask = percussion**2 / (percussion**2 + harmonic**2 + 1e-12)
        _, per = signal.istft(z*mask[None, :, :], fs=RATE, nperseg=1024, noverlap=768,
                              time_axis=-1, freq_axis=-2, boundary=True)
        per = per.T[start-left:end-left].astype(np.float32)
        harm = data[start:end] - per
        center = harm.mean(axis=1, keepdims=True)
        stems[0][start:end] = per
        stems[1][start:end] = center
        stems[2][start:end] = harm-center
    return stems


class MixRecorder:
    def __init__(self):
        self.q = None
        self.thread = None
        self.stop_event = None
        self.dropped = 0
        self.error = ""

    @property
    def active(self):
        return self.thread is not None

    def start(self, path):
        if self.active:
            return
        # Open synchronously so a bad destination is reported before recording starts.
        file = wave.open(str(path), "wb")
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        self.q = queue.Queue(maxsize=256)
        self.stop_event = threading.Event()
        self.dropped = 0
        self.error = ""
        def writer():
            try:
                with file:
                    while not self.stop_event.is_set() or not self.q.empty():
                        try:
                            block = self.q.get(timeout=.1)
                        except queue.Empty:
                            continue
                        file.writeframesraw((np.clip(block, -1, 1)*32767).astype("<i2").tobytes())
            except Exception as e:
                self.error = str(e)
        self.thread = threading.Thread(target=writer, daemon=True)
        self.thread.start()

    def push(self, block):
        if self.thread is not None:
            try:
                self.q.put_nowait(block.copy())
            except queue.Full:
                self.dropped += 1

    def stop(self):
        if self.thread is not None:
            self.stop_event.set()
            self.thread.join()
            self.thread = None
