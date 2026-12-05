"""ROM loading and cartridge-scheme detection.

A raw Atari 2600 ROM image has no header: the only clue about the bankswitch
hardware in the cartridge is the size of the image.  The core uses small integer
ids for its mapping modes (see ``pytari.core._detect_scheme``); this module
provides readable names plus validation so that bad images fail early with a
useful message instead of producing a blank screen or an index error.
"""
from __future__ import annotations

from dataclasses import dataclass
from os import PathLike
from pathlib import Path

# Supported raw image sizes: 2 KiB through 256 KiB, powers of two only.
# 256 KiB is the largest image the core's 3F-style mapper (6 bank bits) can
# address: 64 banks * 4 KiB = 256 KiB.
MIN_ROM_SIZE = 2 * 1024
MAX_ROM_SIZE = 256 * 1024
VALID_ROM_SIZES = frozenset(1 << shift for shift in range(11, 19))

# Numeric scheme ids used by pytari.core (keep these in sync with _detect_scheme).
SCHEME_FLAT = 0
SCHEME_MIRROR = 1
SCHEME_F8 = 2
SCHEME_F4_F6 = 3
SCHEME_F0 = 4
SCHEME_3F = 5

# Canonical, human-readable names returned by detect_scheme().
SCHEME_NAMES = {
    SCHEME_FLAT: "flat",
    SCHEME_MIRROR: "mirror",
    SCHEME_F8: "F8",
    SCHEME_F4_F6: "F4/F6",
    SCHEME_F0: "F0",
    SCHEME_3F: "3F",
}

_SCHEME_BY_SIZE = {
    2 * 1024: "mirror",
    4 * 1024: "flat",
    8 * 1024: "F8",
    16 * 1024: "F4/F6",
    32 * 1024: "F0",
}

# Accepted spellings for scheme_id().  Keys are normalised (lower case, no
# spaces, underscores turned into hyphens) before lookup.
_SCHEME_ALIASES = {
    "flat": SCHEME_FLAT,
    "4k": SCHEME_FLAT,
    "4kflat": SCHEME_FLAT,
    "mirror": SCHEME_MIRROR,
    "mirrored": SCHEME_MIRROR,
    "2k": SCHEME_MIRROR,
    "2kmirror": SCHEME_MIRROR,
    "f8": SCHEME_F8,
    "f4": SCHEME_F4_F6,
    "f6": SCHEME_F4_F6,
    "f4/f6": SCHEME_F4_F6,
    "f4f6": SCHEME_F4_F6,
    "f4-f6": SCHEME_F4_F6,
    "f0": SCHEME_F0,
    "3f": SCHEME_3F,
    "3f-style": SCHEME_3F,
    "3fstyle": SCHEME_3F,
    "3fbanking": SCHEME_3F,
    # Numeric spellings are handy for CLI/debugging use.
    "0": SCHEME_FLAT,
    "1": SCHEME_MIRROR,
    "2": SCHEME_F8,
    "3": SCHEME_F4_F6,
    "4": SCHEME_F0,
    "5": SCHEME_3F,
}


@dataclass(frozen=True)
class RomInfo:
    """A validated ROM image and the cartridge scheme inferred from its size."""

    data: bytes
    size: int
    scheme: str


def _check_size(size: int, source: str = "ROM image") -> None:
    """Raise ``ValueError`` unless *size* is a supported raw ROM size."""
    if size <= 0:
        raise ValueError(f"{source} is empty")
    if size in VALID_ROM_SIZES:
        return

    supported = ", ".join(f"{value // 1024} KiB" for value in sorted(VALID_ROM_SIZES))
    hint = ""
    if size % 1024 == 0 and size % 128 == 0:
        hint = " (if this file has an emulator header, strip it before loading)"
    raise ValueError(
        f"unsupported {source} size: {size} bytes ({size / 1024:g} KiB); "
        f"expected a power of two from {MIN_ROM_SIZE // 1024} KiB to "
        f"{MAX_ROM_SIZE // 1024} KiB: {supported}{hint}"
    )


def _scheme_for_size(size: int) -> str:
    """Map an already-validated size to its canonical scheme name."""
    # Anything larger than 32 KiB uses the core's 3F-style mapper.
    return _SCHEME_BY_SIZE.get(size, "3F")


def detect_scheme(data: bytes | bytearray | memoryview) -> str:
    """Return the cartridge scheme name implied by the length of *data*.

    >>> detect_scheme(bytes(4096))
    'flat'
    >>> detect_scheme(bytes(8192))
    'F8'
    """
    size = len(data)
    _check_size(size)
    return _scheme_for_size(size)


def scheme_id(name: str | int) -> int:
    """Translate a scheme name (or numeric id) into the core's integer id.

    Common aliases are accepted, e.g. ``"4K"``/``"flat"``, ``"2K"``/``"mirror"``,
    ``"F4"``/``"F6"``/``"F4/F6"`` and ``"3F-style"``/``"3F"``.
    """
    if isinstance(name, int) and not isinstance(name, bool):
        if 0 <= name < len(SCHEME_NAMES):
            return name
        raise ValueError(f"unknown scheme id {name}; expected 0..{len(SCHEME_NAMES) - 1}")

    key = str(name).strip().lower().replace("_", "-").replace(" ", "")
    try:
        return _SCHEME_ALIASES[key]
    except KeyError:
        choices = ", ".join(SCHEME_NAMES.values())
        raise ValueError(f"unknown bankswitch scheme {name!r}; expected one of: {choices}") from None


def load_rom(path: str | PathLike[str]) -> RomInfo:
    """Read and validate a raw ROM image from *path*.

    Only headerless images are supported.  Errors are reported with the path
    included so that CLI users get an actionable message.
    """
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise OSError(f"could not read ROM image {path}: {exc}") from exc

    _check_size(len(data), f"ROM {path.name}")
    return RomInfo(data=data, size=len(data), scheme=_scheme_for_size(len(data)))
