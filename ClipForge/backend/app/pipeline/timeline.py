"""Removed intervals are relative to the input clip. All cuts are half-open."""

from dataclasses import dataclass
from math import isfinite


@dataclass
class Timeline:
    duration: float
    cuts: list

    def __post_init__(self):
        last = 0
        if not isfinite(self.duration) or self.duration <= 0:
            raise ValueError("Invalid duration")
        for a, b in self.cuts:
            if not last <= a < b <= self.duration:
                raise ValueError("Overlapping or invalid cut")
            last = b

    def output(self, t):
        if not 0 <= t <= self.duration:
            raise ValueError("Timestamp outside the clip")
        return round(t - sum(max(0, min(t, b) - a) for a, b in self.cuts), 7)

    def words(self, words):
        result = []
        for w in words:
            if any(a < w["e"] and b > w["s"] for a, b in self.cuts):
                raise ValueError("Cannot remove spoken words")
            result.append(dict(w, s=self.output(w["s"]), e=self.output(w["e"])))
        return result

    def expression(self):
        return "not(" + "+".join(f"gte(t,{a:.7f})*lt(t,{b:.7f})" for a, b in self.cuts) + ")"

    def cut_filters(self, fps):
        """Select integer video frames and preserve the matching 48 kHz audio samples."""
        if not self.cuts or not isfinite(fps) or fps <= 0:
            raise ValueError("Expected frame-aligned cuts and a positive frame rate")
        drop = "+".join(f"gte(n,{round(a * fps)})*lt(n,{round(b * fps)})" for a, b in self.cuts)
        video = f"fps={fps},select='not({drop})',setpts=N/FRAME_RATE/TB"
        # 5 ms audio blocks used to round every cut independently, accumulating drift.
        # Use cumulative output sample positions so even fractional frame rates stay aligned.
        spans = self.segments()
        if not spans:
            raise ValueError("No media left after cuts")
        count = len(spans)
        split = f"aresample=48000,asplit={count}" + "".join(f"[s{i}]" for i in range(count))
        parts = []
        for i, span in enumerate(spans):
            start = round(span["source"][0] * 48000)
            lo, hi = (round(t * 48000) for t in span["output"])
            parts.append(f"[s{i}]atrim=start_sample={start}:end_sample={start + hi - lo},asetpts=N/SR/TB[a{i}]")
        join = "".join(f"[a{i}]" for i in range(count)) + f"concat=n={count}:v=0:a=1,asetpts=N/SR/TB"
        return video, ";".join([split, *parts, join])

    def segments(self):
        return [
            {"source": [a, b], "output": [self.output(a), self.output(b)]}
            for a, b in zip([0] + [b for _, b in self.cuts], [a for a, _ in self.cuts] + [self.duration])
            if b > a
        ]
