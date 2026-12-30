"""Frame-accurate cut & join that keeps audio and video in sync.

Usage: python3 cut.py SOURCE KEEP.json OUTPUT.mp4
KEEP.json: [[start_sec, end_sec], ...] on the source timeline, in output order.

Why it stays in sync:
- every piece is snapped (input is sought to a whole frame up to 1 s before it,
  then trimmed by exact frame count, so seeking adds no error) to whole video frames, and its audio is trimmed/padded
  to exactly that many frames' duration;
- pieces carry uncompressed PCM audio, so joining them adds no codec padding;
- audio is encoded to AAC only once, after joining.
"""
import json, os, subprocess, sys, tempfile

FPS = 30


def main(src, keep_path, out):
    keep = json.load(open(keep_path))
    work = tempfile.mkdtemp(prefix="cut_")
    listing = os.path.join(work, "list.txt")
    with open(listing, "w") as lst:
        for i, (a, b) in enumerate(keep):
            first, n = round(a * FPS), round((b - a) * FPS)
            dur = n / FPS
            piece = os.path.join(work, f"p{i:03d}.mkv")
            # seek to a whole frame up to 1 s before the piece (fast), then trim exactly by frame count
            lead = min(first, FPS)
            seek = (first - lead) / FPS
            graph = (
                f"[0:v]fps={FPS},trim=start_frame={lead}:end_frame={lead + n},setpts=PTS-STARTPTS[v];"
                f"[0:a]aresample=48000,atrim=start={lead / FPS}:end={(lead + n) / FPS},asetpts=PTS-STARTPTS,"
                f"apad,atrim=end={dur},afade=t=in:d=0.02,afade=t=out:st={dur - 0.03:.4f}:d=0.03[a]"
            )
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{seek:.6f}", "-i", src, "-filter_complex", graph,
                            "-map", "[v]", "-map", "[a]", "-frames:v", str(n),
                            "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
                            "-c:a", "pcm_s16le", piece], check=True)
            lst.write(f"file '{piece}'\n")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", listing,
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
