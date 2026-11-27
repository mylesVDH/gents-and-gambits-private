"""Voice chat: microphone capture, voice activity / push-to-talk, encoding and per-speaker playback.

Packets: [u8 speaker pid][u8 sample-rate/100][u16 seq][mu-law bytes]   (20 ms frames)
The host overwrites the speaker byte with the real sender id before relaying (no spoofing).
"""
import collections
import struct
import time

import pygame

try:
    import audioop
except ImportError:  # pragma: no cover - Python 3.13+ without audioop-lts
    audioop = None

CAPTURE_RATE = 16000
FRAME_SAMPLES = 320  # 20 ms
FRAME_BYTES = FRAME_SAMPLES * 2
QUALITY_RATES = {"low": 8000, "normal": 12000, "high": 16000}
OUT_RATE = 44100
JITTER = 0.06       # seconds of audio buffered before playback starts
MAX_BUFFER = 0.5    # drop old audio beyond this (keeps latency low)


def capture_devices():
    try:
        from pygame._sdl2 import audio as sdl_audio
        return list(sdl_audio.get_audio_device_names(True))
    except Exception:
        return []


class Speaker:
    def __init__(self, pid):
        self.pid = pid
        self.buf = bytearray()
        self.state = None
        self.rate = None
        self.last = 0.0
        self.started = False
        self.level = 0.0


class Voice:
    def __init__(self, settings, audio):
        self.settings = settings
        self.audio = audio
        self.available = audioop is not None
        self.device = None
        self.device_name = None
        self.error = ""
        self.queue = collections.deque(maxlen=400)
        self.pending = bytearray()
        self.level = 0.0          # current mic level 0..1 (for the meter)
        self.speaking = False
        self.hang = 0.0
        self.seq = 0
        self.rc_state = None
        self.speakers = {}
        self.muted = set()        # pids muted locally
        self.volumes = {}         # pid -> 0..2
        self.pid = 0
        self.loopback = False     # mic test: hear yourself
        self.ptt_down = False

    # ------------------------------------------------------------- capture
    def wants_capture(self):
        return self.available and self.settings.get("voice_mode", "ptt") != "off"

    def start(self):
        """(Re)open the microphone according to the settings."""
        self.stop()
        if not self.wants_capture():
            return
        name = self.settings.get("mic_device") or None
        try:
            from pygame._sdl2 import audio as sdl_audio
            self.device = sdl_audio.AudioDevice(
                devicename=name, iscapture=True, frequency=CAPTURE_RATE, audioformat=sdl_audio.AUDIO_S16,
                numchannels=1, chunksize=512, allowed_changes=0, callback=self._on_audio)
            self.device.pause(0)
            self.device_name = name or "System default"
            self.error = ""
        except Exception as e:  # no mic, device busy, unsupported driver...
            self.device = None
            self.error = f"Microphone unavailable: {e}"

    def stop(self):
        if self.device is not None:
            try:
                self.device.pause(1)
                self.device.close()
            except Exception:
                pass
        self.device = None
        self.queue.clear()
        self.pending = bytearray()

    def _on_audio(self, dev, mem):  # SDL audio thread
        self.queue.append(bytes(mem))

    def update(self, dt, ptt_held, allow_send=True):
        """Process captured audio. Returns a list of encoded packets to send."""
        self.ptt_down = ptt_held
        packets = []
        while self.queue:
            self.pending += self.queue.popleft()
        if not self.available:
            return packets
        s = self.settings
        mode = s.get("voice_mode", "ptt")
        gain = float(s.get("mic_gain", 1.0))
        thr = float(s.get("vad_threshold", 0.06))
        out_rate = QUALITY_RATES.get(s.get("voice_quality", "normal"), 12000)
        while len(self.pending) >= FRAME_BYTES:
            frame = bytes(self.pending[:FRAME_BYTES])
            del self.pending[:FRAME_BYTES]
            if gain != 1.0:
                frame = audioop.mul(frame, 2, gain)
            rms = audioop.rms(frame, 2)
            lvl = min(1.0, (rms / 32768) ** 0.5 * 1.6)
            self.level = max(lvl, self.level * 0.85)
            if mode == "open":
                if lvl >= thr:
                    self.hang = 0.35
                active = self.hang > 0
                self.hang -= 0.02
            elif mode == "ptt":
                active = ptt_held
                if active and s.get("noise_gate", True) and lvl < thr * 0.5:
                    frame = b"\x00\x00" * FRAME_SAMPLES  # gate background hiss while talking
            else:
                active = False
            self.speaking = active
            if not active:
                continue
            data, self.rc_state = audioop.ratecv(frame, 2, 1, CAPTURE_RATE, out_rate, self.rc_state)
            enc = audioop.lin2ulaw(data, 2)
            self.seq = (self.seq + 1) & 0xFFFF
            pkt = struct.pack(">BBH", self.pid & 255, out_rate // 100, self.seq) + enc
            if self.loopback:
                self.receive(pkt, local_echo=True)
            if allow_send and not s.get("mute_all_voice"):
                packets.append(pkt)
        if not self.queue and not self.pending:
            self.level *= 0.9
        if mode == "off":
            self.speaking = False
        return packets

    # ------------------------------------------------------------ playback
    def receive(self, pkt, local_echo=False):
        if not self.available or len(pkt) < 5:
            return
        pid, rate100, _seq = struct.unpack(">BBH", pkt[:4])
        if pid in self.muted and not local_echo:
            return
        rate = max(4000, min(48000, rate100 * 100))
        sp = self.speakers.get(pid)
        if sp is None:
            sp = self.speakers[pid] = Speaker(pid)
        if sp.rate != rate:
            sp.rate, sp.state = rate, None
        try:
            lin = audioop.ulaw2lin(pkt[4:], 2)
            sp.level = min(1.0, (audioop.rms(lin, 2) / 32768) ** 0.5 * 1.6)
            up, sp.state = audioop.ratecv(lin, 2, 1, rate, OUT_RATE, sp.state)
            sp.buf += audioop.tostereo(up, 2, 1, 1)
        except audioop.error:
            return
        sp.last = time.time()
        max_bytes = int(MAX_BUFFER * OUT_RATE) * 4
        if len(sp.buf) > max_bytes:
            del sp.buf[:len(sp.buf) - int(0.15 * OUT_RATE) * 4]

    def play(self):
        """Feed buffered voice into the reserved mixer channels."""
        if not self.audio.ok:
            return
        s = self.settings
        base = s.get("master", 1.0) * s.get("voice", 1.0)
        for pid, sp in self.speakers.items():
            ch = pygame.mixer.Channel(pid % self.audio.VOICE_CHANNELS)
            vol = 0.0 if (pid in self.muted or s.get("mute_all_voice")) else base * self.volumes.get(pid, 1.0)
            ch.set_volume(min(1.0, vol))
            need = int(JITTER * OUT_RATE) * 4
            if not sp.started and len(sp.buf) < need:
                continue
            sp.started = True
            if not sp.buf:
                sp.started = False
                continue
            if ch.get_queue() is None:
                take = min(len(sp.buf), int(0.08 * OUT_RATE) * 4)
                take -= take % 4
                if take <= 0:
                    continue
                snd = pygame.mixer.Sound(buffer=bytes(sp.buf[:take]))
                del sp.buf[:take]
                if ch.get_busy():
                    ch.queue(snd)
                else:
                    ch.play(snd)

    def is_speaking(self, pid):
        if pid == self.pid:
            return self.speaking
        sp = self.speakers.get(pid)
        return sp is not None and time.time() - sp.last < 0.25

    def speaking_set(self, pids):
        return {p for p in pids if self.is_speaking(p)}
