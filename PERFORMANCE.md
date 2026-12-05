# Pytari performance update

The optimizations and River Raid Game Reset fix are already applied.
No separate patch is needed. Use the setup instructions in [README.md](README.md).
The first run can take longer while Numba compiles and caches the emulator.
The 60 fps playback cap remains.

## What changed

* The frontend crosses into the compiled core once per frame, rather than
  stepping each 6507 instruction through Python.
* When the beam is outside the visible image, the core advances the clock and
  audio without attempting to draw a pixel. Visible writes retain their
  original timing. Copies of sprites no longer allocate temporary arrays.
* No frame skipping, dropped input, reduced resolution, or altered game speed.

## Tests and local measurement

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tools/benchmark.py RR.a26 --frames 240
```

The benchmark excludes window drawing, the playback cap, and one-time Numba
compilation. Its throughput is not a guarantee of on-screen fps.
Add `--trace` to get a checksum of the video, audio, and machine state under
the scripted input sequence. Run the same script against both source versions
if you want a before/after comparison on your system.
