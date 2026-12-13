import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tools.flaky_demo import event_sync_check  # noqa: E402
from tools.flaky_demo import sleep_based_check  # noqa: E402


def test_sleep_based_false_negative():
    result = sleep_based_check(ready_at=1.2, now=0.0,
                               advance=lambda s: 1.0)
    assert result is False


def test_event_sync_recovers_late_message():
    assert event_sync_check(ready_at=1.2, timeout=5.0, poll=0.1,
                            advance=lambda s: 0.1) is True


def test_event_sync_timeout_is_explicit():
    assert event_sync_check(ready_at=10.0, timeout=1.0, poll=0.1,
                            advance=lambda s: 0.1) is False


@pytest.mark.parametrize("ready_at", [round(i * 0.1, 1) for i in range(21)])
def test_event_sync_stable_across_arrival_times(ready_at):
    assert event_sync_check(ready_at, timeout=5.0, poll=0.1,
                            advance=lambda s: 0.1) is True
