"""PWM loopback tests on the real board: PE9 (TIM1_CH1) wired to PE5 (TIM9_CH1).
Run with: pytest --port COM3 tests/test_pwm.py -v -s"""
import csv
from pathlib import Path

import pytest

from host.protocol import Cmd, Status, PWM_FREQ_MIN_HZ, PWM_FREQ_MAX_HZ, PWM_DUTY_MAX

pytestmark = pytest.mark.hardware

# REQ-PWM-01: tolerance fixed BEFORE the measurement campaign (docs/REQUIREMENTS.md).
TOLERANCE_PERMILLE = 10          # +/- 1 % of duty cycle
REPORTS = Path(__file__).resolve().parent.parent / "reports"


def set_pwm(link, freq, duty):
    data = bytes([freq >> 8, freq & 0xFF, duty >> 8, duty & 0xFF])
    return link.transact(Cmd.PWM_SET, data)


def measure(link):
    resp = link.transact(Cmd.PWM_MEASURE)
    assert resp.data[0] == Status.OK, f"PWM_MEASURE status {resp.data[0]}"
    return (resp.data[1] << 8) | resp.data[2]


def write_csv(name, header, rows):
    REPORTS.mkdir(exist_ok=True)
    with open(REPORTS / name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


@pytest.mark.req("REQ-PWM-01")
def test_duty_sweep_at_1khz(link, record_property):
    rows = []
    for duty in (10, 100, 250, 500, 750, 900, 990):    # 1 %, 10 %, ... 99 %
        assert set_pwm(link, 1000, duty).data[0] == Status.OK
        got = measure(link)
        rows.append((1000, duty, got, got - duty))
    write_csv("pwm_duty_sweep.csv", ["freq_hz", "requested_permille", "measured_permille", "error_permille"], rows)
    worst = max(abs(r[3]) for r in rows)
    record_property("worst_error_permille", worst)
    print(f"\nPWM duty sweep at 1 kHz, worst error: {worst} permille")
    for r in rows:
        assert abs(r[3]) <= TOLERANCE_PERMILLE, f"duty {r[1]}: measured {r[2]}"


@pytest.mark.req("REQ-PWM-01")
def test_frequency_sweep_at_50_percent(link, record_property):
    rows = []
    for freq in (PWM_FREQ_MIN_HZ, 100, 1000, 10000, PWM_FREQ_MAX_HZ):
        assert set_pwm(link, freq, 500).data[0] == Status.OK
        got = measure(link)
        rows.append((freq, 500, got, got - 500))
    write_csv("pwm_freq_sweep.csv", ["freq_hz", "requested_permille", "measured_permille", "error_permille"], rows)
    worst = max(abs(r[3]) for r in rows)
    record_property("worst_error_permille", worst)
    print(f"\nPWM frequency sweep at 50 %, worst error: {worst} permille")
    for r in rows:
        assert abs(r[3]) <= TOLERANCE_PERMILLE, f"{r[0]} Hz: measured {r[2]}"


@pytest.mark.req("REQ-PWM-02")
@pytest.mark.parametrize("duty", [0, PWM_DUTY_MAX])
def test_stuck_levels_are_detected(link, duty):
    assert set_pwm(link, 1000, duty).data[0] == Status.OK
    assert measure(link) == duty


@pytest.mark.req("REQ-PWM-03")
@pytest.mark.parametrize("freq,duty", [(PWM_FREQ_MIN_HZ - 1, 500), (PWM_FREQ_MAX_HZ + 1, 500), (1000, PWM_DUTY_MAX + 1)])
def test_out_of_range_is_rejected_and_output_unchanged(link, freq, duty):
    assert set_pwm(link, 1000, 250).data[0] == Status.OK
    assert set_pwm(link, freq, duty).data[0] == Status.BAD_PARAM
    assert abs(measure(link) - 250) <= TOLERANCE_PERMILLE


def test_set_with_wrong_size_is_bad_len(link):
    assert link.transact(Cmd.PWM_SET, b"\x03\xE8").data[0] == Status.BAD_LEN
