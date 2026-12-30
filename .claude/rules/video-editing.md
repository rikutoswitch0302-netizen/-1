# Video editing: audio/video sync is mandatory

Lip sync must never drift. A past edit cut a talk video into 48 pieces with
`-ss/-t` + AAC per piece and joined them with `-c copy`; each piece's video was
rounded up to a whole frame and its audio carried AAC padding, so the error
piled up to ~0.4 s by the end.

When cutting or joining clips:

- Use `tools/video/cut.py` (or the same method): snap every piece to whole
  frames, trim/pad its audio to exactly that length, keep PCM audio in the
  pieces, and encode audio to AAC once after joining.
- Never join AAC/MP3 pieces with the concat demuxer and `-c copy`.
- Never cut with `-ss` before `-i` combined with `-t` per piece.
- When re-rendering an edit (captions, zoom, inserts), take frames 1:1 from the
  cut and copy its audio unchanged; do not change fps or drop/duplicate frames.

Before delivering any edited video:

1. Run `python3 tools/video/check_av_sync.py SOURCE KEEP.json EDITED.mp4` on
   the cut; it must print `SYNC OK` (every piece within 40 ms).
2. For a re-render built on that cut, check that its video and audio streams
   are the same length as the cut's (within one frame).
3. If a check fails, fix it before sending the file; never send it "as is".
