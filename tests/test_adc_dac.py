"""DAC -> ADC loopback on the real board (PA4 wired to PA1). Skipped unless --port.

Thresholds fixed on 24/12/2026, BEFORE any DAC -> ADC measurement:
  REQ-ADC-01: for DAC codes 300..3800 (the range where the DAC output buffer is
              linear: it cannot drive the last ~0.2 V near 0 V and near VDDA),
              |ADC - DAC| <= 40 LSB (about 1 % of full scale: gain error + offset
              + non-linearity of the DAC and the ADC, in the order of magnitude of
              their datasheet figures).
  Codes outside 300..3800 are measured and reported, not pass/fail: the buffer
  limit near the rails is a finding, not a defect of the firmware.
  REQ-ADC-02: offset, gain error and non-linearity are computed from a
  least-squares line over 300..3800 and written to reports/adc_dac_fit.csv. The only
  assertion is a wiring sanity check (gain between 0.9 and 1.1), not a specification.
"""
import csv
import statistics
import time
from pathlib import Path

import pytest

from host.protocol import DAC_MAX, Cmd, Status

pytestmark = pytest.mark.hardware

LINEAR_LO = 300
LINEAR_HI = 3800
TOLERANCE_LSB = 40
SETTLE_S = 0.005
REPORTS = Path(__file__).resolve().parent.parent / "reports"


def dac_set(link, value):
    resp = link.transact(Cmd.DAC_SET, bytes([value >> 8, value & 0xFF]))
    assert resp.data[0] == Status.OK, f"DAC_SET {value} -> status {resp.data[0]}"


def adc_read(link):
    resp = link.transact(Cmd.ADC_READ)
    assert resp.data[0] == Status.OK, f"ADC_READ -> status {resp.data[0]}"
    assert len(resp.data) == 3
    return int.from_bytes(resp.data[1:3], "big")


def measure(link, value):
    dac_set(link, value)
    time.sleep(SETTLE_S)
    return adc_read(link)


def write_csv(name, header, rows):
    REPORTS.mkdir(exist_ok=True)
    with open(REPORTS / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


@pytest.mark.req("REQ-ADC-01")
def test_limit_values(link):
    """0, 1, 2048, 4094, 4095: reported; only the code inside the linear range is checked."""
    rows = []
    for code in (0, 1, 2048, 4094, DAC_MAX):
        adc = measure(link, code)
        rows.append([code, adc, adc - code])
        assert 0 <= adc <= DAC_MAX
        if LINEAR_LO <= code <= LINEAR_HI:
            assert abs(adc - code) <= TOLERANCE_LSB, f"DAC {code} -> ADC {adc}"
    write_csv("adc_dac_limits.csv", ["dac", "adc", "error_lsb"], rows)
    print("\nlimit values (dac, adc, error):", rows)


@pytest.mark.req("REQ-ADC-01")
def test_sweep_of_31_points(link):
    codes = [round(i * DAC_MAX / 30) for i in range(31)]
    rows = []
    worst = 0
    for code in codes:
        adc = measure(link, code)
        err = adc - code
        rows.append([code, adc, err])
        if LINEAR_LO <= code <= LINEAR_HI:
            worst = max(worst, abs(err))
    write_csv("adc_dac_sweep.csv", ["dac", "adc", "error_lsb"], rows)
    print(f"\nworst |error| in {LINEAR_LO}..{LINEAR_HI}: {worst} LSB (limit {TOLERANCE_LSB})")
    failures = [r for r in rows if LINEAR_LO <= r[0] <= LINEAR_HI and abs(r[2]) > TOLERANCE_LSB]
    assert not failures, f"outside +/-{TOLERANCE_LSB} LSB: {failures}"


@pytest.mark.req("REQ-ADC-02")
def test_offset_gain_and_nonlinearity(link):
    codes = list(range(LINEAR_LO, LINEAR_HI + 1, 100))   # 36 points
    adcs = [measure(link, c) for c in codes]
    n = len(codes)
    mx, my = statistics.fmean(codes), statistics.fmean(adcs)
    gain = sum((x - mx) * (y - my) for x, y in zip(codes, adcs)) / sum((x - mx) ** 2 for x in codes)
    offset = my - gain * mx                      # ADC code read for a DAC code of 0 (extrapolated)
    inl = max(abs(y - (gain * x + offset)) for x, y in zip(codes, adcs))
    gain_error_pct = (gain - 1.0) * 100
    # noise: 20 reads at mid-scale
    dac_set(link, 2048)
    time.sleep(SETTLE_S)
    reads = [adc_read(link) for _ in range(20)]
    noise_pp = max(reads) - min(reads)
    print(f"\nfit over {n} points: gain {gain:.5f} ({gain_error_pct:+.3f} %), "
          f"offset {offset:+.2f} LSB, max non-linearity {inl:.2f} LSB, "
          f"noise at 2048: {noise_pp} LSB peak-to-peak over 20 reads")
    write_csv("adc_dac_fit.csv",
              ["points", "gain", "gain_error_pct", "offset_lsb", "max_nonlinearity_lsb",
               "noise_pp_lsb_at_2048"],
              [[n, f"{gain:.6f}", f"{gain_error_pct:.4f}", f"{offset:.3f}", f"{inl:.3f}", noise_pp]])
    assert 0.9 < gain < 1.1, "gain far from 1: check the PA4 -> PA1 wire"


@pytest.mark.req("REQ-ADC-03")
@pytest.mark.parametrize("value", [DAC_MAX + 1, 5000, 0xFFFF])
def test_out_of_range_rejected_and_output_unchanged(link, value):
    before = measure(link, 1500)
    resp = link.transact(Cmd.DAC_SET, bytes([value >> 8, value & 0xFF]))
    assert resp.data[0] == Status.BAD_PARAM
    time.sleep(SETTLE_S)
    after = adc_read(link)
    assert abs(after - before) <= 10, f"output moved: {before} -> {after}"


@pytest.mark.req("REQ-ADC-03")
@pytest.mark.parametrize("data", [b"", b"\x01", b"\x00\x01\x02"])
def test_dac_set_wrong_size_is_bad_len(link, data):
    assert link.transact(Cmd.DAC_SET, data).data[0] == Status.BAD_LEN


@pytest.mark.req("REQ-ADC-03")
def test_adc_read_with_data_is_bad_len(link):
    assert link.transact(Cmd.ADC_READ, b"\x00").data[0] == Status.BAD_LEN
