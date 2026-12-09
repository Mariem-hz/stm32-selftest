"""Codec tests (no hardware). Boundary-value analysis on LEN and DATA size."""
import random

import pytest

from host import frame
from host.protocol import MAX_DATA, MAX_PAYLOAD, SOF, Cmd


def test_crc_standard_check_value():
    # Published check value of CRC-16/CCITT-FALSE for "123456789".
    assert frame.crc16_ccitt_false(b"123456789") == 0x29B1


def test_encode_known_frame_layout():
    raw = frame.encode(seq=7, cmd=Cmd.GET_VERSION)
    assert raw[:4] == bytes([SOF, 0x01, 0x07, 0x01])
    assert raw[4:] == frame.crc16_ccitt_false(raw[1:4]).to_bytes(2, "big")
    assert len(raw) == 6


@pytest.mark.parametrize("size", [0, 1, 2, MAX_DATA - 1, MAX_DATA])
def test_roundtrip_valid_data_sizes(size):
    data = bytes(random.Random(size).randrange(256) for _ in range(size))
    decoded = frame.decode(frame.encode(3, Cmd.PWM_SET, data))
    assert decoded == frame.Frame(seq=3, cmd=Cmd.PWM_SET, data=data)


def test_encode_rejects_data_above_maximum():
    with pytest.raises(ValueError):
        frame.encode(0, Cmd.PWM_SET, bytes(MAX_DATA + 1))


@pytest.mark.parametrize("seq,cmd", [(-1, 1), (256, 1), (0, -1), (0, 256)])
def test_encode_rejects_out_of_range_fields(seq, cmd):
    with pytest.raises(ValueError):
        frame.encode(seq, cmd)


def test_decode_bad_sof():
    raw = bytearray(frame.encode(0, Cmd.GET_VERSION))
    raw[0] = 0x00
    with pytest.raises(frame.BadSof):
        frame.decode(bytes(raw))


@pytest.mark.parametrize("length", [0, MAX_PAYLOAD + 1, 255])
def test_decode_len_outside_range(length):
    raw = bytes([SOF, length, 0, 1, 0, 0])
    with pytest.raises(frame.BadLen):
        frame.decode(raw)


@pytest.mark.req("REQ-PROTO-01")
def test_every_single_bit_flip_is_detected():
    """CRC-16 detects all single-bit errors in LEN..CRC."""
    raw = frame.encode(5, Cmd.PWM_SET, bytes([0x03, 0xE8, 0x01, 0xF4]))
    for byte_index in range(1, len(raw)):
        for bit in range(8):
            corrupted = bytearray(raw)
            corrupted[byte_index] ^= 1 << bit
            with pytest.raises(frame.FrameError):
                frame.decode(bytes(corrupted))


@pytest.mark.req("REQ-ROB-01")
@pytest.mark.parametrize("cut", [0, 1, 2, 3, 5])
def test_truncated_frame_is_reported(cut):
    raw = frame.encode(1, Cmd.GPIO_WRITE, b"\x01")
    with pytest.raises(frame.Truncated):
        frame.decode(raw[:cut])


def test_trailing_bytes_are_rejected():
    with pytest.raises(frame.FrameError):
        frame.decode(frame.encode(1, Cmd.GET_VERSION) + b"\x00")
