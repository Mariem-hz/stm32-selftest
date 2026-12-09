"""Cross-check: the C protocol code (the one that will run on the STM32) must
agree byte for byte with the Python codec. Compiled on the PC with gcc."""
import ctypes
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from host import frame
from host.protocol import MAX_DATA, MAX_PAYLOAD, Cmd

FIRMWARE = Path(__file__).resolve().parent.parent / "firmware"

PROTO_NONE, PROTO_FRAME_OK, PROTO_BAD_CRC, PROTO_BAD_LEN = 0, 1, 2, 3


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    if shutil.which("gcc") is None:
        pytest.skip("gcc not available")
    out = tmp_path_factory.mktemp("cbuild") / "libproto.so"
    subprocess.run(
        ["gcc", "-shared", "-fPIC", "-std=c99", "-Wall", "-Wextra", "-Werror",
         "-DPROTO_HOST_TEST", "-o", str(out), str(FIRMWARE / "protocol.c")],
        check=True,
    )
    c = ctypes.CDLL(str(out))
    c.proto_crc16.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    c.proto_crc16.restype = ctypes.c_uint16
    c.proto_encode.argtypes = [ctypes.c_char_p, ctypes.c_uint8, ctypes.c_uint8,
                               ctypes.c_char_p, ctypes.c_uint8]
    c.proto_encode.restype = ctypes.c_size_t
    c.proto_test_new.restype = ctypes.c_void_p
    c.proto_test_free.argtypes = [ctypes.c_void_p]
    c.proto_reset.argtypes = [ctypes.c_void_p]
    c.proto_feed.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
    c.proto_feed.restype = ctypes.c_int
    c.proto_frame_seq.argtypes = [ctypes.c_void_p]
    c.proto_frame_seq.restype = ctypes.c_uint8
    c.proto_frame_cmd.argtypes = [ctypes.c_void_p]
    c.proto_frame_cmd.restype = ctypes.c_uint8
    c.proto_frame_dlen.argtypes = [ctypes.c_void_p]
    c.proto_frame_dlen.restype = ctypes.c_uint8
    c.proto_frame_data.argtypes = [ctypes.c_void_p]
    c.proto_frame_data.restype = ctypes.POINTER(ctypes.c_uint8)
    return c


@pytest.fixture
def parser(lib):
    p = lib.proto_test_new()
    yield p
    lib.proto_test_free(p)


def feed(lib, parser, raw):
    """Feed bytes one by one; return the last non-NONE event."""
    last = PROTO_NONE
    for byte in raw:
        event = lib.proto_feed(parser, byte)
        if event != PROTO_NONE:
            last = event
    return last


def test_c_crc_standard_check_value(lib):
    assert lib.proto_crc16(b"123456789", 9) == 0x29B1


def test_c_crc_matches_python_on_random_data(lib):
    rng = random.Random(1234)
    for _ in range(200):
        data = bytes(rng.randrange(256) for _ in range(rng.randrange(0, 70)))
        assert lib.proto_crc16(data, len(data)) == frame.crc16_ccitt_false(data)


@pytest.mark.parametrize("size", [0, 1, MAX_DATA - 1, MAX_DATA])
def test_c_encode_equals_python_encode(lib, size):
    rng = random.Random(size)
    data = bytes(rng.randrange(256) for _ in range(size))
    out = ctypes.create_string_buffer(MAX_PAYLOAD + 5)
    n = lib.proto_encode(out, 9, Cmd.DAC_SET, data, size)
    assert out.raw[:n] == frame.encode(9, Cmd.DAC_SET, data)


def test_c_encode_rejects_too_much_data(lib):
    out = ctypes.create_string_buffer(MAX_PAYLOAD + 5)
    assert lib.proto_encode(out, 0, 1, bytes(MAX_DATA + 1), MAX_DATA + 1) == 0


@pytest.mark.parametrize("size", [0, 1, 10, MAX_DATA])
def test_c_parser_accepts_python_frames(lib, parser, size):
    data = bytes(range(size))
    raw = frame.encode(42, Cmd.ADC_READ, data)
    assert feed(lib, parser, raw) == PROTO_FRAME_OK
    assert lib.proto_frame_seq(parser) == 42
    assert lib.proto_frame_cmd(parser) == Cmd.ADC_READ
    dlen = lib.proto_frame_dlen(parser)
    assert dlen == size
    assert bytes(lib.proto_frame_data(parser)[:dlen]) == data


@pytest.mark.req("REQ-PROTO-01")
def test_c_parser_flags_every_bit_flip(lib, parser):
    raw = frame.encode(5, Cmd.PWM_SET, bytes([0x03, 0xE8, 0x01, 0xF4]))
    for byte_index in range(2, len(raw)):  # skip SOF and LEN (LEN changes framing)
        for bit in range(8):
            corrupted = bytearray(raw)
            corrupted[byte_index] ^= 1 << bit
            lib.proto_reset(parser)
            assert feed(lib, parser, corrupted) == PROTO_BAD_CRC, (byte_index, bit)


@pytest.mark.parametrize("length", [0, MAX_PAYLOAD + 1, 255])
def test_c_parser_flags_bad_len(lib, parser, length):
    assert feed(lib, parser, bytes([0xA5, length])) == PROTO_BAD_LEN


@pytest.mark.req("REQ-ROB-01")
def test_c_parser_recovers_after_reset_on_truncated_frame(lib, parser):
    raw = frame.encode(1, Cmd.GPIO_WRITE, b"\x01")
    assert feed(lib, parser, raw[:-2]) == PROTO_NONE   # truncated, no event
    lib.proto_reset(parser)                            # what the RX timeout calls
    good = frame.encode(2, Cmd.GET_VERSION)
    assert feed(lib, parser, good) == PROTO_FRAME_OK
    assert lib.proto_frame_seq(parser) == 2


def test_c_parser_resyncs_after_garbage_before_sof(lib, parser):
    raw = bytes([0x00, 0xFF, 0x12]) + frame.encode(3, Cmd.GET_VERSION)
    assert feed(lib, parser, raw) == PROTO_FRAME_OK
