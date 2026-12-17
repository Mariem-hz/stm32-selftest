"""GPIO loopback tests on the real board: PD0 (output) wired to PD1 (input, EXTI1).
Run with: pytest --port COM3 tests/test_gpio.py -v -s"""
import csv
import statistics
from pathlib import Path

import pytest

from host.protocol import Cmd, Status, cycles_to_us

pytestmark = pytest.mark.hardware

REPETITIONS = 100
REPORTS = Path(__file__).resolve().parent.parent / "reports"


def write_level(link, level):
    return link.transact(Cmd.GPIO_WRITE, bytes([level]))


def read_level(link):
    resp = link.transact(Cmd.GPIO_READ)
    assert resp.data[0] == Status.OK
    return resp.data[1]


@pytest.mark.req("REQ-GPIO-01")
@pytest.mark.parametrize("level", [0, 1])
def test_read_follows_write(link, level):
    assert write_level(link, level).data[0] == Status.OK
    assert read_level(link) == level


@pytest.mark.req("REQ-GPIO-01")
def test_alternating_levels(link):
    for i in range(20):
        level = i % 2
        assert write_level(link, level).data[0] == Status.OK
        assert read_level(link) == level, f"iteration {i}"


def test_level_above_one_is_rejected_and_output_unchanged(link):
    write_level(link, 1)
    assert write_level(link, 2).data[0] == Status.BAD_PARAM
    assert read_level(link) == 1


def test_write_without_data_is_bad_len(link):
    assert link.transact(Cmd.GPIO_WRITE).data[0] == Status.BAD_LEN


@pytest.mark.req("REQ-GPIO-02")
def test_latency_is_measured(link, record_property):
    cycles = []
    for _ in range(REPETITIONS):
        resp = link.transact(Cmd.GPIO_LATENCY)
        assert resp.data[0] == Status.OK, "no edge seen: check the PD0-PD1 wire and EXTI1"
        cycles.append((resp.data[1] << 8) | resp.data[2])

    assert all(c > 0 for c in cycles)
    us = [cycles_to_us(c) for c in cycles]
    stats = {
        "min_cycles": min(cycles),
        "mean_cycles": round(statistics.mean(cycles), 1),
        "max_cycles": max(cycles),
        "min_us": round(min(us), 3),
        "mean_us": round(statistics.mean(us), 3),
        "max_us": round(max(us), 3),
    }
    for key, value in stats.items():
        record_property(key, value)
    print(f"\nGPIO latency over {REPETITIONS} runs: {stats}")

    REPORTS.mkdir(exist_ok=True)
    with open(REPORTS / "gpio_latency.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["run", "cycles", "microseconds"])
        for i, (c, u) in enumerate(zip(cycles, us), start=1):
            w.writerow([i, c, f"{u:.3f}"])
