"""pygame-ce frontend for the Numba-backed Pytari core.

The core advances one *scanline-producing* CPU step at a time and raises a flag
when a TV frame is complete.  This module bridges that low-level API to a
window, keyboard/joystick input and optional sound.  It deliberately keeps all
pygame imports here so that ``import pytari`` does not require a display.
"""
from __future__ import annotations

import sys
from os import PathLike
from pathlib import Path

import numpy as np
import pygame

from .core import I_HALT, Machine
from .rom import load_rom

# TIA framebuffer (the core renders 160 visible pixels on 192 visible lines).
SCREEN_WIDTH = 160
SCREEN_HEIGHT = 192
FRAME_RATE = 60

# The TIA produces one audio sample every 114 colour clocks: 262 * 228 / 114
# samples per frame, which is ~31400 samples/second at 60 Hz.
AUDIO_FREQUENCY = 31400
AUDIO_BUFFER = 1024

# A frame takes 262 * 228 / 3 = 19912 CPU cycles.  These limits only guard
# against a ROM that never leaves vertical sync (or a stalled CPU).
MAX_FRAME_STEPS = 30_000
MAX_FRAME_CYCLES = 25_000

# Analogue joystick axes are noisy near the centre.
AXIS_DEAD_ZONE = 0.4

# (left, right, up, down, trigger) for each player.
Direction = tuple[bool, bool, bool, bool, bool]


def _emulate_one_frame(machine: Machine) -> bool:
    """Run the core until it signals a completed frame.

    Returns ``True`` when a fresh frame was produced.  ``False`` means the
    safety limits were hit or the CPU halted; the last framebuffer is still
    shown so the user can press R to reset.
    """
    return machine.advance_frame(MAX_FRAME_STEPS, MAX_FRAME_CYCLES)


def _open_joysticks() -> list[pygame.joystick.JoystickType]:
    """Open every available joystick; the first two control P0 and P1."""
    sticks: list[pygame.joystick.JoystickType] = []
    try:
        pygame.joystick.init()
        for index in range(pygame.joystick.get_count()):
            try:
                stick = pygame.joystick.Joystick(index)
                stick.init()
                sticks.append(stick)
            except pygame.error:
                # A device may disappear between counting and opening it.
                continue
    except pygame.error:
        pass
    return sticks


def _close_joysticks(sticks: list[pygame.joystick.JoystickType]) -> None:
    """Release joystick devices (also used when devices are hot-plugged)."""
    for stick in sticks:
        try:
            stick.quit()
        except pygame.error:
            pass
    try:
        pygame.joystick.quit()
    except pygame.error:
        pass


def _joystick_input(stick: pygame.joystick.JoystickType) -> Direction:
    """Read hat 0, axes 0/1 and buttons 0/1 from one joystick.

    SDL hat Y is positive *up*, while analogue axis Y is negative up, hence
    the apparently inconsistent comparisons below.
    """
    left = right = up = down = trigger = False
    try:
        if stick.get_numhats():
            hat_x, hat_y = stick.get_hat(0)
            left |= hat_x < 0
            right |= hat_x > 0
            up |= hat_y > 0
            down |= hat_y < 0

        axes = stick.get_numaxes()
        if axes >= 1:
            x = stick.get_axis(0)
            left |= x < -AXIS_DEAD_ZONE
            right |= x > AXIS_DEAD_ZONE
        if axes >= 2:
            y = stick.get_axis(1)
            up |= y < -AXIS_DEAD_ZONE
            down |= y > AXIS_DEAD_ZONE

        buttons = stick.get_numbuttons()
        trigger = any(button < buttons and stick.get_button(button) for button in (0, 1))
    except pygame.error:
        # Device unplugged mid-poll: just ignore it for this frame.
        pass
    return left, right, up, down, trigger


def _merge(a: Direction, b: Direction) -> Direction:
    """Combine keyboard and joystick input for a player."""
    return tuple(x or y for x, y in zip(a, b))  # type: ignore[return-value]


def _apply_inputs(
    machine: Machine,
    sticks: list[pygame.joystick.JoystickType],
    reset_pulse: int = 0,
) -> None:
    """Write the current keyboard/joystick state into the RIOT input array.

    All joystick bits are active-low: a pressed direction clears its bit in
    SWCHA and a pressed trigger clears INPT4/INPT5 (0x00 = pressed).  ``reset_pulse``
    holds SWCHB reset low for a few frames after a keydown so that a quick tap
    is still seen by games that sample the console switch once per frame.
    """
    keys = pygame.key.get_pressed()

    # P0 uses the arrow keys; P1 uses WASD.  Joystick 0/1 are merged with them.
    p0: Direction = (
        bool(keys[pygame.K_LEFT]),
        bool(keys[pygame.K_RIGHT]),
        bool(keys[pygame.K_UP]),
        bool(keys[pygame.K_DOWN]),
        bool(keys[pygame.K_SPACE] or keys[pygame.K_RETURN]),
    )
    p1: Direction = (
        bool(keys[pygame.K_a]),
        bool(keys[pygame.K_d]),
        bool(keys[pygame.K_w]),
        bool(keys[pygame.K_s]),
        bool(keys[pygame.K_RSHIFT] or keys[pygame.K_LSHIFT]),
    )
    if sticks:
        p0 = _merge(p0, _joystick_input(sticks[0]))
    if len(sticks) > 1:
        p1 = _merge(p1, _joystick_input(sticks[1]))

    swcha = 0xFF
    p0_left, p0_right, p0_up, p0_down, _ = p0
    if p0_right:
        swcha &= ~(1 << 7)
    if p0_left:
        swcha &= ~(1 << 6)
    if p0_down:
        swcha &= ~(1 << 5)
    if p0_up:
        swcha &= ~(1 << 4)

    p1_left, p1_right, p1_up, p1_down, _ = p1
    if p1_right:
        swcha &= ~(1 << 3)
    if p1_left:
        swcha &= ~(1 << 2)
    if p1_down:
        swcha &= ~(1 << 1)
    if p1_up:
        swcha &= ~(1 << 0)

    # SWCHB console switches (active-low):
    #   bit 0 = reset, bit 1 = select, bit 3 = colour/B&W.
    swchb = 0xFF
    if keys[pygame.K_r] or keys[pygame.K_F2] or reset_pulse:
        swchb &= ~(1 << 0)
    if keys[pygame.K_F1]:
        swchb &= ~(1 << 1)

    machine.inputs[0] = swcha & 0xFF
    machine.inputs[2] = swchb & 0xFF
    machine.inputs[8] = 0x00 if p0[4] else 0x80  # INPT4
    machine.inputs[9] = 0x00 if p1[4] else 0x80  # INPT5


def _make_screen(fullscreen: bool, scale: int) -> tuple[pygame.Surface, tuple[int, int]]:
    """Create the display and return ``(screen, frame_target_size)``.

    In fullscreen mode the image is scaled to fit and letterboxed; ``scale`` is
    then ignored.  In windowed mode ``scale`` gives the exact integer zoom.
    """
    if fullscreen:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        width, height = screen.get_size()
        fit = min(width / SCREEN_WIDTH, height / SCREEN_HEIGHT)
        target = (max(1, int(SCREEN_WIDTH * fit)), max(1, int(SCREEN_HEIGHT * fit)))
    else:
        target = (SCREEN_WIDTH * scale, SCREEN_HEIGHT * scale)
        screen = pygame.display.set_mode(target)
    return screen, target


def _render_frame(
    screen: pygame.Surface, machine: Machine, target: tuple[int, int]
) -> None:
    """Copy the core's RGBA framebuffer into a pygame surface and draw it."""
    # The core returns a view of a 4-byte-per-pixel RGBA array; copy the RGB
    # channels so frombuffer() gets a contiguous buffer of exactly 160*192*3.
    rgb = machine.frame()[:, :, :3].copy()
    surface = pygame.image.frombuffer(rgb, (SCREEN_WIDTH, SCREEN_HEIGHT), "RGB")
    if surface.get_size() != target:
        surface = pygame.transform.scale(surface, target)

    screen_size = screen.get_size()
    if target == screen_size:
        screen.blit(surface, (0, 0))
    else:
        screen.fill((0, 0, 0))
        x = (screen_size[0] - target[0]) // 2
        y = (screen_size[1] - target[1]) // 2
        screen.blit(surface, (x, y))
    pygame.display.flip()


def _start_audio(enabled: bool) -> bool:
    """Initialise the mixer, returning ``False`` if audio is unavailable."""
    if not enabled:
        return False
    try:
        pygame.mixer.init(
            frequency=AUDIO_FREQUENCY,
            size=-16,
            channels=1,
            buffer=AUDIO_BUFFER,
        )
        return True
    except Exception as exc:  # audio is optional; never fail the whole app
        try:
            pygame.mixer.quit()
        except pygame.error:
            pass
        print(f"warning: audio disabled ({exc})", file=sys.stderr)
        return False


def _play_audio(machine: Machine, enabled: bool) -> bool:
    """Drain and play this frame's samples; return whether audio still works."""
    samples = machine.take_audio()  # always drain, even when muted
    if not enabled or samples.size == 0:
        return enabled
    try:
        # pygame-ce wants a 1-D array for a mono mixer and [sample, channel]
        # for stereo.  Some SDL drivers ignore the requested channel count,
        # so check what was actually opened instead of assuming it is mono.
        init = pygame.mixer.get_init()
        channels = init[2] if init else 1
        if channels == 1:
            pcm = samples.reshape(-1)
        else:
            pcm = np.repeat(samples.reshape(-1, 1), channels, axis=1)
        pygame.sndarray.make_sound(np.ascontiguousarray(pcm)).play()
    except Exception as exc:  # a missing/broken audio device must not stop play
        print(f"warning: audio disabled after error ({exc})", file=sys.stderr)
        return False
    return True


def run(
    rom_path: str | PathLike[str],
    *,
    scale: int = 4,
    fullscreen: bool = False,
    audio: bool = True,
) -> int:
    """Run *rom_path* in a pygame window until the user quits.

    Args:
        rom_path: Path to a headerless Atari 2600 ROM image.
        scale: Integer pixel zoom in windowed mode (default 4 -> 640x768).
        fullscreen: Start fullscreen; the picture is fitted to the display.
        audio: Set to ``False`` (or use ``--no-audio``) to skip sound output.

    Returns:
        0 on a clean exit.

    Controls:
        P0 arrows / Space or Enter, P1 WASD / Right Shift, R or F2 reset,
        F1 select, Escape quit.  Joystick 0 controls P0 and joystick 1 P1
        (hat or axes for movement, button 0/1 for the trigger).
    """
    if scale < 1:
        raise ValueError(f"scale must be at least 1 (got {scale})")

    info = load_rom(rom_path)
    try:
        pygame.init()
    except pygame.error as exc:
        raise RuntimeError(f"could not initialise pygame: {exc}") from exc

    machine = Machine(info.data)
    machine.reset()

    try:
        screen, target = _make_screen(fullscreen, scale)
    except pygame.error as exc:
        pygame.quit()
        raise RuntimeError(f"could not open a display: {exc}") from exc

    pygame.display.set_caption(f"Pytari - {Path(rom_path).name} [{info.scheme}]")
    audio_enabled = _start_audio(audio)
    sticks = _open_joysticks()
    clock = pygame.time.Clock()

    print(f"ROM: {info.size} bytes, {info.scheme} scheme")
    print("Controls: P0 arrows + Space/Enter, P1 WASD + Right Shift, R/F2 reset, F1 select, Esc quit")

    running = True
    halted = False
    frame_warning = False
    reset_pulse = 0
    try:
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key in (pygame.K_r, pygame.K_F2):
                        # Game Reset is a RIOT switch, not the CPU reset pin.
                        # Reboot only as an escape hatch if the CPU is halted.
                        if machine.st[I_HALT]:
                            machine.reset()
                            halted = False
                        reset_pulse = 2  # hold the console switch low for a tap
                elif event.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                    _close_joysticks(sticks)
                    sticks = _open_joysticks()

            if not running:
                break

            _apply_inputs(machine, sticks, reset_pulse)
            if reset_pulse:
                reset_pulse -= 1
            ready = _emulate_one_frame(machine)
            if machine.st[I_HALT] and not halted:
                print("warning: CPU halted (illegal opcode); press R to reset", file=sys.stderr)
                halted = True
            elif not machine.st[I_HALT]:
                halted = False
            if not ready and not halted:
                if not frame_warning:
                    print("warning: frame did not complete within the cycle limit", file=sys.stderr)
                    frame_warning = True
            else:
                frame_warning = False

            _render_frame(screen, machine, target)
            audio_enabled = _play_audio(machine, audio_enabled)
            clock.tick(FRAME_RATE)
    finally:
        _close_joysticks(sticks)
        if pygame.mixer.get_init():
            pygame.mixer.quit()
        pygame.quit()

    return 0
