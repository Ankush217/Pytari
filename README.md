# Pytari

Pytari is an Atari 2600 emulator written in Python. It combines a fast,
Numba-compiled 6507/TIA/RIOT core with a small pygame-ce frontend, while the
original class-based CPU, opcode and TIA modules are kept as readable
educational references.

## Features

- 6507 CPU with the official NMOS instruction set plus a few common illegal
  opcodes, generated as a flat `if/elif` dispatch chain for Numba
- TIA video/audio model and RIOT (RAM, timers, console/port registers)
- Automatic bankswitch detection: 2K mirror, 4K, F8, F4/F6, F0 and 3F-style
- pygame-ce GUI with scalable 160x192 display
- Headless runners and unittest-based CPU tests (no pytest required)
- Klaus 6502 functional test validation tool

## Quick start on Linux

Bring your own Atari 2600 ROM. ROMs are not included in this repository.

From the extracted folder, with Python 3 installed (tested on Python 3.12):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py RR.a26
```

Press **F2** (or **R**) once. When the yellow jet appears, press **Space**,
then use the arrow keys. Press **Esc** to quit. To run Pac-Man, use
`.venv/bin/python main.py PM.a26`. The first launch may take longer while
Numba compiles the emulator. For subsequent launches, run just the last command.

See [PERFORMANCE.md](PERFORMANCE.md) for changes, tests, and the benchmark.

## GUI usage

```bash
python main.py ROM.a26 --scale 4
```

`--scale` is the integer pixel zoom (1x = 160x192, default 4x = 640x768).
`--fullscreen` fits the picture to the display and `--no-audio` disables sound.
The GUI uses the frontend in `main.py` / `pytari/app.py`; the same machine state
can be driven headlessly with the scripts below.

### Controls

| Action | Input |
| --- | --- |
| Player 0 joystick | Arrow keys or joystick 0 |
| Player 0 fire | Space or Enter |
| Player 1 joystick | WASD or joystick 1 |
| Player 1 fire | Left/Right Shift |
| Game Reset | R or F2 (also resets a halted CPU) |
| Game Select | F1 |
| Quit | Escape or close the window |

In Pac-Man, press **R/F2** (or **Space**) to start a game, then use the arrow
keys to steer; the fire button is only used to start play, not during play.

Console switches, joystick directions and paddle/trigger inputs live in
`Machine.inputs` (SWCHA at index 0, SWCHB at index 2, INPT4/INPT5 at indices
8 and 9), so other frontends can drive the core directly.

## Headless usage

Full sync (CPU + TIA colour clocks + RIOT timers):

```bash
python experiment.py PM.a26 --steps 100000 --interval 10000
```

Raw CPU only (`cpu_step`, faster, ignores TIA/RIOT timing):

```bash
python experiment_no_print.py PM.a26 --steps 1000000 --interval 100000
```

Both runners accept a ROM path, `--steps` (maximum instructions, stops early on
a halt/illegal opcode) and `--interval` (print PC/A/X/Y/P/SP/cycles every N
instructions). ROM length is used to pick a bankswitch scheme automatically;
raw images from 2 KiB to 256 KiB are accepted.

## Bankswitch schemes

| ROM size | Scheme | Behaviour |
| --- | --- | --- |
| <= 2K | 2K mirror | ROM repeats every 2K |
| <= 4K | 4K flat | One 4K cartridge window |
| <= 8K | F8 | Writes to `$1FF8-$1FFF` select one of 8 banks |
| <= 16K | F4/F6 | Two 4K windows, bank registers at `$1FF8-$1FFB` |
| <= 32K | F0 | Two 4K windows selected by `$1FE0-$1FFF` |
| > 32K | 3F-style | Bank register at `$1F00-$1FFF` |

## Testing

Unit tests (including both CPU implementations and a short Pac-Man frame regression):

```bash
python -m unittest discover -s tests -v
```

Long-running Klaus 6502 functional test (~84M cycles, a few minutes; not part
of the default suite). Start PC is forced to `$0400` because the binary's reset
vector points at a reset trap; success is the trap at `$3469`:

```bash
python tools/klaus.py /tmp/opencode/pytari-test/6502_functional_test.bin
```

The optional `--max-steps`, `--start` and `--success-trap` flags are available
for custom binaries.

## Project layout

```
main.py                    GUI entry point
pytari/core.py             Numba-friendly flat-state 6507 + TIA + RIOT machine
pytari/app.py              pygame-ce frontend
experiment.py              headless runner with full sync
experiment_no_print.py     headless runner with direct cpu_step()
tests/test_core.py         core and Pac-Man frame unittest suite
tests/test_app.py          frontend input mapping tests
instruction_set.py         shared opcode bytes, addressing modes, and timing
tools/gen_cpu.py           regenerates the CPU dispatch in pytari/core.py
tools/klaus.py             Klaus functional test runner
cpu.py, opcodes.py         readable CPU decoder and instruction handlers
tia.py, bus.py             educational TIA and bus implementations
```

Both CPU implementations use the opcode and timing table in `instruction_set.py`.
The readable CPU decodes operands in `cpu.py` and runs one handler per
mnemonic in `opcodes.py`. The Numba generator keeps a specialized dispatch for
the fast core. After changing the table or generator, run
`python tools/gen_cpu.py`; use `python tools/gen_cpu.py --check` to verify
the generated blocks are current without writing to them.

## Limitations

Pytari is a learning-friendly emulator, not a cycle-perfect one. It is **not
Stella-level accurate**: TIA timing, collision/playfield edge cases, audio
waveforms and controller behaviour are approximate, and some ROMs will show
glitches or fail to boot. PAL/SECAM, save states and debugger/cheat features are
not implemented. Contributions that improve accuracy while keeping the code
readable are welcome.

## License

Released under the NeoVision License (NVL-1.0), copyright © 2025 Ankush Kar.
See [LICENSE.md](LICENSE.md) for the full terms.
