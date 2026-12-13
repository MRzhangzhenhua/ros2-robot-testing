"""Q17 手动探测工具（非测试代码：无 assert、不判通过失败）。

作用：在写 pytest 之前，亲手喂各种识别结果，打印状态机真实走出的状态序列，
摸清「正常/识别失败/超时/意图冲突/未知意图/误唤醒」各分支长什么样。

原理：直接替换 voice_assistant.recognize 这个外部依赖接口（手动版 mock），
不用写测试也能驱动所有分支。跑法（在 ros2_ws 下）：
    /usr/bin/python3 src/my_robot_pkg/tools/voice_probe.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from my_robot_pkg import voice_assistant as va  # noqa: E402


def probe(label, recognized=None, wake_text=None, asr_error=None):
    """跑一个场景并打印状态序列：recognized=识别文本，asr_error=让识别抛异常。"""
    def fake_recognize(audio=None):
        if asr_error is not None:
            raise asr_error
        return recognized

    va.recognize = fake_recognize
    assistant = va.VoiceAssistant()
    woke = assistant.wake(wake_text if wake_text is not None else "小橘 你好")
    if woke:
        assistant.process()

    print(f"[{label}] 唤醒={woke} 末态={assistant.state} "
          f"意图={assistant.last_intent} 错误={assistant.last_error}")
    print("  状态序列: " + " -> ".join(assistant.history))


def main():
    probe("① 正常前进", recognized="前进")
    probe("② 空结果(识别失败)", recognized="")
    probe("③ 未知意图", recognized="随便说点什么")
    probe("④ 意图冲突(前进+后退)", recognized="前进 后退")
    probe("⑤ 识别超时", asr_error=TimeoutError())
    probe("⑥ 误唤醒(非唤醒词)", recognized="前进", wake_text="今天天气不错")


if __name__ == "__main__":
    main()
