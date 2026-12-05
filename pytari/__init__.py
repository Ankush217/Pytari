"""Pytari - a small, educational Atari 2600 emulator.

The hot emulator code lives in :mod:`pytari.core` (Numba-backed NumPy arrays)
and ROM helpers in :mod:`pytari.rom`.  The pygame frontend is intentionally
*not* imported here, so importing the package never requires a display.
"""
from __future__ import annotations

from .core import (
    I_A,
    I_AUDIO_ACC,
    I_AUDIO_POS,
    I_BHI,
    I_BLO,
    I_BS,
    I_CLOCK,
    I_CYC,
    I_FLAT,
    I_FRAME,
    I_FRAME_READY,
    I_HALT,
    I_HMOVE_BLANK,
    I_OPENBUS,
    I_P,
    I_PC,
    I_RIOT_INTFLAG,
    I_RIOT_INTIM,
    I_RIOT_INTERVAL,
    I_RIOT_TICKS,
    I_ROMLEN,
    I_SCANLINE,
    I_SP,
    I_VBLANK,
    I_VSYNC,
    I_VSYNC_PREV,
    I_WSYNC,
    I_X,
    I_Y,
    NSTATE,
    Machine,
)
from .rom import RomInfo, detect_scheme, load_rom, scheme_id

__version__ = "0.2.0"

__all__ = [
    "Machine",
    "RomInfo",
    "detect_scheme",
    "scheme_id",
    "load_rom",
    "__version__",
    # Core state indices (useful to frontends and debugging tools).
    "I_A",
    "I_X",
    "I_Y",
    "I_SP",
    "I_P",
    "I_PC",
    "I_CYC",
    "I_HALT",
    "I_FLAT",
    "I_BS",
    "I_BLO",
    "I_BHI",
    "I_ROMLEN",
    "I_VSYNC",
    "I_VSYNC_PREV",
    "I_VBLANK",
    "I_WSYNC",
    "I_CLOCK",
    "I_SCANLINE",
    "I_FRAME",
    "I_FRAME_READY",
    "I_HMOVE_BLANK",
    "I_AUDIO_POS",
    "I_AUDIO_ACC",
    "I_OPENBUS",
    "I_RIOT_TICKS",
    "I_RIOT_INTERVAL",
    "I_RIOT_INTIM",
    "I_RIOT_INTFLAG",
    "NSTATE",
]
