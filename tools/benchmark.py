"""Run deterministic core trace or warm-throughput benchmark."""
from pathlib import Path
from statistics import median
from time import perf_counter
import argparse,hashlib,json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
from pytari.app import _emulate_one_frame
from pytari.core import Machine
p=argparse.ArgumentParser(); p.add_argument('rom',type=Path);p.add_argument('--frames',type=int,default=140);p.add_argument('--trace',action='store_true');a=p.parse_args()
if a.frames < 1: p.error("--frames must be positive")
rom=a.rom.read_bytes()
m=Machine(rom);m.reset()
for _ in range(5): assert _emulate_one_frame(m);m.take_audio()
m=Machine(rom);m.reset();times=[]; h=hashlib.sha256();ready_count=0
for i in range(a.frames):
    m.inputs[2]=0xFE if i in (5,6) else 0xFF
    m.inputs[0]=0xBF if 104<=i<110 else 0x7F if 115<=i<120 else 0xFF
    m.inputs[8]=0 if 92<=i<140 else 0x80
    t=perf_counter();ready=_emulate_one_frame(m);times.append(perf_counter()-t); ready_count+=ready
    audio=m.take_audio()
    if a.trace:
        h.update(bytes([ready]))
        for x in (*m.S[:2],*m.S[3:],audio):h.update(x.tobytes())
ordered=sorted(times)
print(json.dumps({'frames':a.frames,'ready':ready_count,'core_fps':round(a.frames/sum(times),2),'p50_ms':round(median(times)*1000,2),'p95_ms':round(ordered[int(.95*(len(times)-1))]*1000,2),'trace':h.hexdigest() if a.trace else None}))
