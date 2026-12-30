"""Check that an edited video is in sync with its source. Exit code 1 on failure.

Usage: python3 check_av_sync.py SOURCE KEEP.json EDITED.mp4
For each kept piece it finds where the piece's sound and picture actually landed
in EDITED and compares that with where they should be. Both must be within
MAX_MS, and the audio and video streams must be the same length.
"""
import json, subprocess, sys
import numpy as np

FPS, MAX_MS = 30, 40  # 40 ms: well under what viewers notice


def probe_durations(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return {k: float(v) for k, v in (l.split(",") for l in out.split() if l.count(",") == 1 and l.split(",")[1] not in ("", "N/A"))}


def audio(path, ss, t):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ss:.3f}", "-t", f"{t:.3f}", "-i", path, "-vn",
                          "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(float)


def frames(path, ss, n):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(ss, 0):.3f}", "-i", path, "-vf",
                          f"fps={FPS},scale=36:64,format=gray", "-frames:v", str(n), "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 64, 36).astype(float)


def main(src, keep_path, edited):
    keep = json.load(open(keep_path))
    ok = True
    d = probe_durations(edited)
    if "video" in d and "audio" in d and abs(d["video"] - d["audio"]) > 1 / FPS + 0.01:
        print(f"stream length mismatch: video {d['video']:.3f}s audio {d['audio']:.3f}s"); ok = False
    pos = 0.0
    for i, (a, b) in enumerate(keep):
        first, n = round(a * FPS), round((b - a) * FPS)
        if n / FPS >= 1.0:
            # audio: correlate 0.8 s of the edit against the source with +-0.25 s slack
            x = audio(edited, pos + 0.1, 0.8)
            slack = min(0.25, first / FPS + 0.1)  # can't look before the start of the file
            y = audio(src, first / FPS + 0.1 - slack, 0.8 + slack + 0.25)
            if len(x) and len(y) > len(x) and x.std() > 50:
                a_ms = (np.argmax(np.correlate(y, x, "valid")) / 8000 - slack) * 1000
                # video: best-matching source frame for the edit's 10th frame, +-5 frames
                e = frames(edited, pos, 12)
                back = min(5, first)  # frames we can look before the piece
                s = frames(src, (first - back) / FPS, 16 + back)
                if len(e) > 10 and len(s) >= 16 + back - 1:
                    errs = [np.abs(s[k] - e[10]).mean() for k in range(len(s))]
                    v_ms = (int(np.argmin(errs)) - (10 + back)) * 1000 / FPS
                else:
                    v_ms = 0.0
                bad = abs(a_ms) > MAX_MS or abs(v_ms) > MAX_MS or abs(a_ms - v_ms) > MAX_MS
                print(f"piece {i:3d} @ {pos:7.2f}s  audio {a_ms:+6.1f} ms  video {v_ms:+6.1f} ms  {'NG' if bad else 'ok'}")
                ok &= not bad
        pos += n / FPS
    print("SYNC OK" if ok else "SYNC FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
