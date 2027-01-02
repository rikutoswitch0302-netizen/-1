"""Tighten a keep list: remove pauses and breaths inside and around each kept range.

Non-speech = audio more than REL_DB below the talk's speech level (breaths sit
~23-26 dB below speech, silence ~40 dB below). Every non-speech run longer than
MIN_RUN is cut down to a short gap: PAD_END kept after speech, PAD_START before.
Usage: tighten.py SOURCE16k.wav KEEP.json OUT.json [TRANSCRIPT.json]"""
import json, sys, wave, numpy as np
REL_DB = 18.0                 # "clearly speech": within 18 dB of the talk's speech level
END_DB, END_MAX = 33.0, 0.50  # phrase endings trail off softly (よ/ね/か): follow them down to -33 dB
ONSET_DB, ONSET_MAX = 26.0, 0.20  # phrase starts: strict, so the inhale before a phrase is cut
DIP = 6                       # tolerate dips up to 60 ms inside a soft tail
MIN_RUN, PAD_END, PAD_START = 0.25, 0.08, 0.05  # MIN_RUN > geminate stops (っ) inside words
wav, keep_path, out = sys.argv[1:4]
# word centres from the source transcript: never remove a gap that holds one
CENTRES = [(w['s'] + w['e']) / 2 for seg in json.load(open(sys.argv[4])) for w in seg['words'] if w['e'] - w['s'] < 0.8] if len(sys.argv) > 4 else []
w = wave.open(wav); sr = w.getframerate()
x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
hop = sr // 100                                   # 10 ms frames
rms = np.sqrt(np.convolve(x ** 2, np.ones(hop * 3) / (hop * 3), 'same')[::hop] + 1e-12)
db = 20 * np.log10(rms)
keep = json.load(open(keep_path))
frames = np.concatenate([np.arange(int(a * 100), int(b * 100)) for a, b in keep])
level = np.percentile(db[frames], 90)
core = db > level - REL_DB
def grow(start, step, thr, maxlen):
    """walk from start in direction step while above thr (allowing short dips); return last good frame"""
    last, k, dip = start, start + step, 0
    while 0 <= k < len(db) and abs(k - start) <= maxlen * 100:
        if db[k] > level - thr:
            last, dip = k, 0
        else:
            dip += 1
            if dip > DIP: break
        k += step
    return last
speech = core.copy()
edges = np.flatnonzero(np.diff(core.astype(np.int8)))
for e in edges:
    if core[e] and not core[e + 1]:
        speech[e:grow(e, 1, END_DB, END_MAX) + 1] = True
    else:
        speech[grow(e + 1, -1, ONSET_DB, ONSET_MAX):e + 1] = True
new, removed = [], 0.0
for a, b in keep:
    i0, i1 = int(round(a * 100)), int(round(b * 100))
    sp = speech[i0:i1]
    idx = np.flatnonzero(sp)
    if len(idx) == 0:
        continue
    # speech islands inside the range
    islands, s = [], idx[0]
    for p, q in zip(idx, idx[1:]):
        g0, g1 = (i0 + p + 1) / 100, (i0 + q) / 100
        if q - p > MIN_RUN * 100 and not any(g0 < c < g1 for c in CENTRES):
            islands.append((s, p)); s = q
    islands.append((s, idx[-1]))
    for s, e in islands:
        na = max(a, (i0 + s) / 100 - PAD_START)
        nb = min(b, (i0 + e + 1) / 100 + PAD_END)
        if nb - na > 0.12:
            new.append([round(na, 3), round(nb, 3)])
# merge pieces that now touch
merged = []
for a, b in new:
    if merged and a - merged[-1][1] < 0.02:
        merged[-1][1] = b
    else:
        merged.append([a, b])
before = sum(b - a for a, b in keep); after = sum(b - a for a, b in merged)
json.dump(merged, open(out, 'w'))
print(f'level {level:.1f} dB; pieces {len(keep)} -> {len(merged)}; {before:.1f}s -> {after:.1f}s')
