import sys
from pathlib import Path
from unittest.mock import patch
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from my_robot_pkg.voice_assistant import VoiceAssistant  # noqa: E402


@pytest.mark.parametrize(
    "recognized,expected_error,expected_state,expected_tail",
    [
        ("", "EMPTY", "LISTENING", ["RECOGNIZING", "FAILED", "LISTENING"]),
        (
            "随便说点什么", "UNKNOWN", "LISTENING",
            ["RECOGNIZING", "FAILED", "LISTENING"],
        ),
        ("前进 后退", "CONFLICT", "IDLE", ["RECOGNIZING", "CONFLICT", "IDLE"]),
    ],
)
def test_failure_branches(
    recognized, expected_error, expected_state, expected_tail
):
    assistant = VoiceAssistant()
    assert assistant.wake("小橘 你好") is True
    assert assistant.state == "LISTENING"
    with patch(
        "my_robot_pkg.voice_assistant.recognize", return_value=recognized
    ):
        ok = assistant.process()
        assert ok is False
        assert assistant.last_error == expected_error
        assert assistant.state == expected_state
        assert assistant.history[-3:] == expected_tail
        assert assistant.executed == []


def test_mistake_callup():
    assistant = VoiceAssistant()
    with patch("my_robot_pkg.voice_assistant.recognize") as mock_rec:
        woke = assistant.wake("今天天气不错")
        assert woke is False
        assert assistant.state == "IDLE"
        assert assistant.history == ["IDLE"]
        mock_rec.assert_not_called()


@pytest.mark.xfail(reason="BUG-Q17-01: 超时无状态回退，末态卡 RECOGNIZING，待产品修复")
def test_timeout_should_recover():
    assistant = VoiceAssistant()
    assert assistant.wake("小橘 你好") is True
    with patch(
        "my_robot_pkg.voice_assistant.recognize", side_effect=TimeoutError()
    ):
        ok = assistant.process()
        assert ok is False
        assert assistant.last_error == "TIMEOUT"
        assert assistant.state in ("LISTENING", "IDLE"), (
            f"超时后卡在 {assistant.state}，未回退"
        )


def test_normal_forward():
    assistant = VoiceAssistant()
    assert assistant.wake("小橘 你好") is True
    assert assistant.state == "LISTENING"
    with patch(
        "my_robot_pkg.voice_assistant.recognize", return_value="前进"
    ) as mock_rec:
        ok = assistant.process()
        assert ok is True
        assert assistant.history == [
            'IDLE', 'LISTENING', 'RECOGNIZING',
            'EXECUTING', 'FEEDBACK', 'IDLE',
        ]
        assert assistant.last_intent == "MOVE_FORWARD"
        assert assistant.executed == ["MOVE_FORWARD"]
        mock_rec.assert_called_once()
