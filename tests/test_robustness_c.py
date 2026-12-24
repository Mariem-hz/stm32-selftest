"""Same robustness scenarios as test_robustness.py, but on the C code compiled
with gcc on the PC (parser + interpreter, no hardware). They validate the
logic only; the UART timing and the RX timeout are measured on the board."""
import ctypes
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from host import frame
from host.protocol import MAX_PAYLOAD, Cmd, Status

FIRMWARE = Path(__file__).resolve().parent.parent / "firmware"


@pytest.fixture(scope="module")
def lib(tmp_path_factory):
    if shutil.which("gcc") is None:
        pytest.skip("gcc not available")
    out = tmp_path_factory.mktemp("cbuild_rob") / "librob.so"
    subprocess.run(
        ["gcc", "-shared", "-fPIC", "-std=c99", "-Wall", "-Wextra", "-Werror",
         "-DPROTO_HOST_TEST", "-o", str(out),
         str(FIRMWARE / "protocol.c"), str(FIRMWARE / "interpreter.c"),
         str(FIRMWARE / "interp_test_glue.c")],
        check=True,
    )
    c = ctypes.CDLL(str(out))
    c.glue_new.restype = ctypes.c_void_p
    c.glue_free.argtypes = [ctypes.c_void_p]
    c.glue_feed.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_char_p]
    c.glue_feed.restype = ctypes.c_int
    c.glue_parser_reset.argtypes = [ctypes.c_void_p]
    return c


@pytest.fixture
def board(lib):
    g = lib.glue_new()
    yield g
    lib.glue_free(g)


def send(lib, board, raw):
    """Feed bytes one at a time; return the answers decoded by the Python codec
    (a malformed answer would raise a FrameError here)."""
    answers = []
    for byte in raw:
        buf = ctypes.create_string_buffer(80)
        n = lib.glue_feed(board, byte, buf)
        if n:
            answers.append(frame.decode(buf.raw[:n]))
    return answers


def good(seq=1):
    return frame.encode(seq, Cmd.GET_VERSION)


@pytest.mark.req("REQ-ROB-01")
@pytest.mark.parametrize("cut", [1, 2, 3, 5, 8])
def test_truncated_frame_then_reset_then_valid_frame(lib, board, cut):
    raw = frame.encode(1, Cmd.PWM_SET, bytes([0x03, 0xE8, 0x01, 0xF4]))
    assert send(lib, board, raw[:cut]) == []
    lib.glue_parser_reset(board)          # what the 100 ms RX timeout does
    (resp,) = send(lib, board, good(9))
    assert resp.seq == 9 and resp.data[0] == Status.OK


@pytest.mark.req("REQ-PROTO-01")
@pytest.mark.parametrize("index", [-1, -2, -3, -4])
def test_corrupted_byte_is_answered_bad_crc(lib, board, index):
    raw = bytearray(good())
    raw[index] ^= 0x5A
    (resp,) = send(lib, board, bytes(raw))
    assert resp.data[0] == Status.BAD_CRC
    (resp,) = send(lib, board, good(2))
    assert resp.data[0] == Status.OK


@pytest.mark.req("REQ-PROTO-03")
@pytest.mark.parametrize("length", [0, MAX_PAYLOAD + 1, 255])
def test_invalid_len_then_valid_frame(lib, board, length):
    (resp,) = send(lib, board, bytes([0xA5, length]))
    assert resp.data[0] == Status.BAD_LEN
    (resp,) = send(lib, board, good(2))
    assert resp.data[0] == Status.OK


@pytest.mark.req("REQ-ROB-01")
@pytest.mark.parametrize("junk", [b"\x00", b"\xFF\x00\x12", bytes(range(1, 40))])
def test_stray_bytes_before_sof_are_ignored(lib, board, junk):
    (resp,) = send(lib, board, junk + good(7))
    assert resp.seq == 7 and resp.data[0] == Status.OK


@pytest.mark.req("REQ-PROTO-02")
@pytest.mark.parametrize("cmd", [0x00, 0x05, 0x12, 0x40, 0x7F])
def test_unknown_commands_are_rejected(lib, board, cmd):
    (resp,) = send(lib, board, frame.encode(1, cmd))
    assert resp.data[0] == Status.UNKNOWN_CMD


@pytest.mark.req("REQ-ROB-02")
def test_burst_of_1000_valid_frames_all_answered(lib, board):
    for i in range(1000):
        (resp,) = send(lib, board, good(i & 0xFF))
        assert resp.seq == i & 0xFF and resp.data[0] == Status.OK


@pytest.mark.req("REQ-ROB-02")
def test_pipelined_frames_all_answered(lib, board):
    raw = b"".join(frame.encode(i, Cmd.GET_VERSION) for i in range(20))
    answers = send(lib, board, raw)
    assert [a.seq for a in answers] == list(range(20))


@pytest.mark.req("REQ-ROB-02")
def test_random_bytes_never_break_the_parser(lib, board):
    """20000 random bytes: every answer the firmware emits must be a valid frame
    (send() raises otherwise), and after a parser reset a valid frame works."""
    rng = random.Random(2026)
    send(lib, board, bytes(rng.randrange(256) for _ in range(20000)))
    lib.glue_parser_reset(board)
    (resp,) = send(lib, board, good(3))
    assert resp.data[0] == Status.OK
