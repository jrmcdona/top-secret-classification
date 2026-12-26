"""Makes recordings for the evals: a tone, and never a voice."""
import functools
import io
import math
from array import array

import av

CODECS = {"webm": ("libopus", 48000), "mp4": ("aac", 48000), "ogg": ("libopus", 48000), "wav": ("pcm_s16le", 8000), "mp3": ("libmp3lame", 16000)}


@functools.lru_cache
def tone(kind: str = "webm", seconds: float = 2) -> bytes:
    codec, rate = CODECS[kind]
    out = io.BytesIO()
    with av.open(out, "w", format=kind) as f:
        s = f.add_stream(codec, rate=rate, layout="mono")
        left, at, n = int(seconds * rate), 0, 960
        wave = array("h", (int(6000 * math.sin(2 * math.pi * 400 * i / rate)) for i in range(n)))
        resample = av.AudioResampler(format=s.codec_context.format, layout="mono", rate=rate, frame_size=s.codec_context.frame_size or 0)
        while left > 0:
            frame = av.AudioFrame(format="s16", layout="mono", samples=min(n, left))
            frame.planes[0].update(wave[:frame.samples].tobytes().ljust(frame.planes[0].buffer_size, b"\0"))
            frame.sample_rate, frame.pts = rate, at
            for r in resample.resample(frame):
                f.mux(s.encode(r))
            at, left = at + frame.samples, left - frame.samples
        for r in resample.resample(None):
            f.mux(s.encode(r))
        f.mux(s.encode(None))
    return out.getvalue()
