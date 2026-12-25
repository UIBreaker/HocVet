"""Âm thanh phím cơ & tiếng vẹt tổng hợp trong bộ nhớ (không cần file WAV ngoài)."""
from functools import lru_cache
import math
import struct
import winsound

SAMPLE_RATE = 22050
_enabled = True


def is_enabled() -> bool:
    return _enabled


def set_enabled(value: bool):
    global _enabled
    _enabled = bool(value)


def _pack_wav(samples) -> bytes:
    pcm = bytearray()
    for s in samples:
        clamped = max(-1.0, min(1.0, s))
        pcm.extend(struct.pack('<h', int(clamped * 32767)))
    data_size = len(pcm)
    header = struct.pack(
        '<4sI4s4sIHHIIHH4sI',
        b'RIFF', 36 + data_size, b'WAVE',
        b'fmt ', 16, 1, 1, SAMPLE_RATE, SAMPLE_RATE * 2, 2, 16,
        b'data', data_size,
    )
    return header + bytes(pcm)


def _mix_tone(buf, start_ms, duration_ms, f0, f1=None, amp=0.35, decay=10.0, click=0.0):
    f1 = f0 if f1 is None else f1
    start = int(SAMPLE_RATE * start_ms / 1000.0)
    count = max(1, int(SAMPLE_RATE * duration_ms / 1000.0))
    need = start + count
    if len(buf) < need:
        buf.extend([0.0] * (need - len(buf)))
    phase = 0.0
    for i in range(count):
        t = i / count
        freq = f0 + (f1 - f0) * t
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        # Soft attack (2ms) để tránh tiếng lẹt xẹt, cộng tắt dần tự nhiên.
        attack = min(1.0, i / max(1, int(SAMPLE_RATE * 0.002)))
        env = attack * math.exp(-decay * t)
        val = math.sin(phase) * env * amp
        if click > 0.0 and i < int(SAMPLE_RATE * 0.0035):
            # Xung cơ học ngắn mô phỏng tiếng tiếp điểm switch phím cơ.
            val += math.sin(i * 0.95) * math.exp(-i / 18.0) * click
        buf[start + i] += val


def _mix_thock(buf, start_ms, amp=0.45, pitch=1.0):
    _mix_tone(buf, start_ms, 20, 260 * pitch, 145 * pitch, amp=amp, decay=11.0, click=amp * 0.55)
    _mix_tone(buf, start_ms, 9, 1950 * pitch, 1200 * pitch, amp=amp * 0.18, decay=16.0)


@lru_cache(maxsize=16)
def build_sound(sound_type: str) -> bytes:
    buf = []
    if sound_type == 'key_down':
        _mix_thock(buf, 0, amp=0.42, pitch=1.0)
    elif sound_type == 'key_up':
        _mix_tone(buf, 0, 11, 1450, 980, amp=0.14, decay=16.0, click=0.10)
    elif sound_type == 'tick':
        _mix_tone(buf, 0, 9, 1280, 920, amp=0.13, decay=18.0, click=0.08)
    elif sound_type == 'start_record':
        # Hai nhịp gõ nhẹ + tiếng "chíp" vẹt lên giọng báo bắt đầu học
        _mix_thock(buf, 0, amp=0.30, pitch=1.05)
        _mix_tone(buf, 38, 72, 880, 1260, amp=0.28, decay=6.0)
        _mix_tone(buf, 95, 55, 1180, 1480, amp=0.24, decay=7.0)
    elif sound_type == 'stop_record':
        # Hai nốt gỗ ấm (G5 -> C6): đã nhớ bài & lưu xong
        _mix_tone(buf, 0, 85, 784, 784, amp=0.28, decay=6.5)
        _mix_tone(buf, 75, 110, 1046.5, 1046.5, amp=0.30, decay=5.5)
    elif sound_type == 'start_play':
        # Ba tiếng phím cơ nhanh liên tiếp (chú vẹt bắt đầu gõ!)
        _mix_thock(buf, 0, amp=0.34, pitch=0.95)
        _mix_thock(buf, 48, amp=0.38, pitch=1.08)
        _mix_thock(buf, 96, amp=0.42, pitch=1.22)
    elif sound_type == 'stop_play':
        # Hợp âm rải 3 nốt tươi sáng (C5 -> E5 -> G5)
        _mix_tone(buf, 0, 95, 523.25, 523.25, amp=0.24, decay=5.5)
        _mix_tone(buf, 65, 105, 659.25, 659.25, amp=0.26, decay=5.2)
        _mix_tone(buf, 130, 140, 783.99, 783.99, amp=0.28, decay=4.5)
    elif sound_type == 'emergency_stop':
        # Hai nhịp trầm dứt khoát (không chói tai)
        _mix_tone(buf, 0, 75, 250, 185, amp=0.42, decay=7.0, click=0.18)
        _mix_tone(buf, 80, 95, 195, 140, amp=0.42, decay=6.5, click=0.14)
    else:
        return b''
    return _pack_wav(buf)


def play(sound_type: str):
    if not _enabled:
        return
    try:
        data = build_sound(sound_type)
        if data:
            winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:
        pass
