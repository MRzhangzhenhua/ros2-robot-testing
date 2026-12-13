"""Q17 被测产品代码：语音助手状态机（纯 Python，不依赖 ROS 2）。

语音是服务机器人主要交互入口。本模块把「唤醒 → 识别 → 意图解析 → 执行 → 反馈」
做成可观察的状态机，识别接口 recognize() 是唯一的外部依赖——测试时 patch 它，
即可在不接真实麦克风/ASR 引擎的情况下驱动所有分支（这是 Q17 的 mock 注入点）。

状态与合法转换：
    IDLE --wake(含唤醒词)--> LISTENING --process--> RECOGNIZING
    RECOGNIZING --正常--> EXECUTING --> FEEDBACK --> IDLE
    RECOGNIZING --空/未知--> FAILED --> LISTENING（回监听重试）
    RECOGNIZING --多意图--> CONFLICT --> IDLE
    RECOGNIZING --超时--> （见代码，待测试揭穿）

所有状态转换都记录到 history，供测试断言完整状态序列。
"""

IDLE = "IDLE"
LISTENING = "LISTENING"
RECOGNIZING = "RECOGNIZING"
EXECUTING = "EXECUTING"
FEEDBACK = "FEEDBACK"
CONFLICT = "CONFLICT"
FAILED = "FAILED"

HOTWORD = "小橘"

INTENT_MAP = {
    "前进": "MOVE_FORWARD",
    "后退": "MOVE_BACKWARD",
    "停下": "STOP",
    "左转": "TURN_LEFT",
    "右转": "TURN_RIGHT",
    "开灯": "LIGHT_ON",
}


def recognize(audio):
    """识别接口（外部依赖占位）。

    真实实现会调用 ASR 引擎。测试时 patch 本函数注入识别结果，
    使状态机逻辑与语音引擎解耦——这正是「mock 在识别接口层」的要求。
    """
    raise NotImplementedError("真实 ASR 未接入；测试请 patch recognize")


class VoiceAssistant:
    """语音助手状态机。对外只暴露 wake / process 与只读状态属性。

    测试按黑盒方式调用 wake() / process()，观察 state、history、
    last_intent、last_error、executed，不需要碰内部私有方法。
    """

    def __init__(self):
        self.state = IDLE
        self.history = [IDLE]
        self.last_intent = None
        self.last_error = None
        self.executed = []

    def _transition(self, new_state):
        """内部：记录一次状态转换，同步 state 与 history。"""
        self.state = new_state
        self.history.append(new_state)

    def wake(self, audio_text):
        """喂入唤醒阶段的音频文本，命中唤醒词才进入 LISTENING。

        返回 bool：True 表示成功唤醒，False 表示非唤醒词（误触发）。
        """
        if self.state != IDLE:
            return False
        if HOTWORD in audio_text:
            self._transition(LISTENING)
            return True
        return False

    def process(self, audio=None):
        """从识别接口取结果，驱动一次完整的识别→解析→执行→反馈。

        返回 bool：True 表示完整走通到 IDLE，False 表示走了异常分支。
        """
        if self.state != LISTENING:
            return False

        self._transition(RECOGNIZING)
        try:
            text = recognize(audio)
        except TimeoutError:
            self.last_error = "TIMEOUT"
            # 注：超时分支的状态回退暂缺，留给测试揭穿（真实缺陷）
            return False

        if not text or not text.strip():
            self.last_error = "EMPTY"
            self._transition(FAILED)
            self._transition(LISTENING)
            return False

        # 一句话里命中多个意图词 → 意图冲突
        intents = [
            intent for word, intent in INTENT_MAP.items() if word in text
        ]
        if len(intents) > 1:
            self.last_error = "CONFLICT"
            self._transition(CONFLICT)
            self._transition(IDLE)
            return False
        if not intents:
            self.last_error = "UNKNOWN"
            self._transition(FAILED)
            self._transition(LISTENING)
            return False

        self.last_intent = intents[0]
        self._transition(EXECUTING)
        self.executed.append(self.last_intent)
        self._transition(FEEDBACK)
        self._transition(IDLE)
        return True
