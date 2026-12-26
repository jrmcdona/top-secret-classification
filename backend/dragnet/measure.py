"""How many seconds of sound are in a file. Reads the file on stdin: python -I measure.py matroska

audio.py runs this as a process of its own, without any of the API's settings. The files come from strangers, and
a broken one may crash or hang whatever opens it. The sound is really decoded, because a file can lie about its length.
"""
import io
import sys

LONGEST = 120.5  # two minutes, and a little for the silence that encoders add


def seconds(data: bytes, kind: str) -> float:
    import av
    total, first, end = 0.0, None, 0.0
    with av.open(io.BytesIO(data), format=kind) as f:
        if len(f.streams) != 1 or len(f.streams.audio) != 1:
            raise ValueError("one sound track and nothing else")
        for frame in f.decode(audio=0):
            long = frame.samples / frame.sample_rate
            total += long
            if frame.time is not None:
                first = frame.time if first is None else first
                end = frame.time + long - first
            if max(total, end) > LONGEST:
                break
    return max(total, end)


if __name__ == "__main__":
    print(seconds(sys.stdin.buffer.read(), sys.argv[1]))
