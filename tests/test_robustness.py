"""Robustness tests on the real board (REQ-PROTO-03, REQ-ROB-01, REQ-ROB-02).
Skipped unless --port is given. The same scenarios run first at C level on the
PC in test_robustness_c.py, so a failure here points at the board, not at the logic.

Thresholds fixed BEFORE the first run on the board (day 4, 13/12 plan):
  - burst of 1000 valid frames: 0 missing or wrong answers (UART error rate 0 / 1000)
  - burst of 200 invalid frames: 200 BAD_CRC answers, then 1 valid answer
  - after any truncated frame (and the 100 ms RX timeout), the next valid frame is answered
"""
import csv
import time
from pathlib import Path

import pytest

from host import frame
from host.protocol import MAX_PAYLOAD, Cmd, Status

pytestmark = pytest.mark.hardware

RX_TIMEOUT_S = 0.1            # firmware drops a half frame after about 100 ms
WAIT_AFTER_TRUNCATED_S = 0.3  # 3 x the timeout: margin, not a measurement
BURST = 1000
REPORTS = Path(__file__).resolve().parent.parent / "reports"


def _good_frame_answered(link):
    """A valid GET_VERSION must be answered OK (proves the parser is in sync)."""
    resp = link.transact(Cmd.GET_VERSION)
    assert resp.data[0] == Status.OK


# ---------------------------------------------------------------- REQ-ROB-01
# Truncated frame, then a valid frame. Cut points: after SOF, after LEN,
# after SEQ, in the middle of the data, one byte before the end.
@pytest.mark.req("REQ-ROB-01")
@pytest.mark.parametrize("cut", [1, 2, 3, 5, 8], ids=lambda c: f"cut_after_{c}_bytes")
def test_truncated_frame_then_valid_frame(link, cut):
    raw = frame.encode(1, Cmd.PWM_SET, bytes([0x03, 0xE8, 0x01, 0xF4]))  # 11 bytes
    assert cut < len(raw)
    link.flush_input()
    link.send_raw(raw[:cut])
    time.sleep(WAIT_AFTER_TRUNCATED_S)   # the RX timeout must drop the half frame
    _good_frame_answered(link)


@pytest.mark.req("REQ-ROB-01")
def test_truncated_frame_does_not_produce_an_answer(link):
    raw = frame.encode(2, Cmd.GET_VERSION)
    link.flush_input()
    link.send_raw(raw[:-1])
    time.sleep(WAIT_AFTER_TRUNCATED_S)
    with pytest.raises(frame.Truncated):  # read_frame times out: nothing was sent
        link.read_frame()
    _good_frame_answered(link)


# --------------------------------------------------------------- REQ-PROTO-01
@pytest.mark.req("REQ-PROTO-01")
@pytest.mark.parametrize("index", [-1, -2, -3, -4], ids=["crc_lo", "crc_hi", "cmd", "seq"])
def test_corrupted_byte_is_answered_bad_crc(link, index):
    raw = bytearray(frame.encode(3, Cmd.GET_VERSION))
    raw[index] ^= 0x5A
    link.flush_input()
    link.send_raw(bytes(raw))
    assert link.read_frame().data[0] == Status.BAD_CRC
    _good_frame_answered(link)


# --------------------------------------------------------------- REQ-PROTO-03
@pytest.mark.req("REQ-PROTO-03")
@pytest.mark.parametrize("length", [0, MAX_PAYLOAD + 1, 255])
def test_invalid_len_is_answered_bad_len(link, length):
    link.flush_input()
    link.send_raw(bytes([0xA5, length]))
    assert link.read_frame().data[0] == Status.BAD_LEN
    _good_frame_answered(link)


# ------------------------------------------------------------------- stray bytes
@pytest.mark.req("REQ-ROB-01")
@pytest.mark.parametrize("junk", [b"\x00", b"\xFF\x00\x12", bytes(range(1, 40))],
                         ids=["1_byte", "3_bytes", "39_bytes"])
def test_stray_bytes_before_sof_are_ignored(link, junk):
    assert 0xA5 not in junk
    link.flush_input()
    link.send_raw(junk + frame.encode(7, Cmd.GET_VERSION))
    resp = link.read_frame()
    assert resp.seq == 7 and resp.data[0] == Status.OK


# --------------------------------------------------------------- REQ-PROTO-02
@pytest.mark.req("REQ-PROTO-02")
@pytest.mark.parametrize("cmd", [0x00, 0x05, 0x12, 0x40, 0x7F])
def test_unknown_commands_are_rejected(link, cmd):
    resp = link.transact(cmd)
    assert resp.data[0] == Status.UNKNOWN_CMD


# --------------------------------------------------------------- REQ-ROB-02
@pytest.mark.req("REQ-ROB-02")
def test_burst_of_invalid_frames_then_valid_frame(link):
    bad = bytearray(frame.encode(1, Cmd.GET_VERSION))
    bad[-1] ^= 0x55
    for i in range(200):
        link.flush_input()
        link.send_raw(bytes(bad))
        assert link.read_frame().data[0] == Status.BAD_CRC, f"frame {i}"
    _good_frame_answered(link)


@pytest.mark.req("REQ-ROB-02")
def test_burst_of_1000_valid_frames_error_rate(link):
    """Sends 1000 GET_VERSION one after the other and counts the failures.
    Writes reports/robustness_burst.csv (the real measured numbers)."""
    errors = {"timeout": 0, "wrong_answer": 0}
    start = time.perf_counter()
    for _ in range(BURST):
        try:
            resp = link.transact(Cmd.GET_VERSION)
        except frame.Truncated:
            errors["timeout"] += 1
            continue
        except frame.FrameError:
            errors["wrong_answer"] += 1
            continue
        if resp.data[0] != Status.OK:
            errors["wrong_answer"] += 1
    elapsed = time.perf_counter() - start
    failed = sum(errors.values())
    rate = failed / BURST
    print(f"\nBurst {BURST} frames: {failed} errors {errors}, "
          f"rate {rate:.4f}, {elapsed:.2f} s, {BURST / elapsed:.0f} frames/s")
    REPORTS.mkdir(exist_ok=True)
    with open(REPORTS / "robustness_burst.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["frames", "timeouts", "wrong_answers", "error_rate", "seconds"])
        w.writerow([BURST, errors["timeout"], errors["wrong_answer"], f"{rate:.6f}", f"{elapsed:.3f}"])
    assert failed == 0, f"UART error rate {rate:.4f}: {errors}"


@pytest.mark.req("REQ-ROB-02")
def test_pipelined_frames_all_answered(link):
    """20 frames written back to back (no waiting for the answers). This tests
    whether the firmware loses bytes while it is still transmitting an answer.
    If it fails, it is a real finding for the bug journal, not a test mistake."""
    count = 20
    link.flush_input()
    link.send_raw(b"".join(frame.encode(i, Cmd.GET_VERSION) for i in range(count)))
    seqs = []
    for _ in range(count):
        resp = link.read_frame()
        assert resp.data[0] == Status.OK
        seqs.append(resp.seq)
    assert seqs == list(range(count))
