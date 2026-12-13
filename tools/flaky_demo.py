"""Q22 flaky 治理演示：固定 sleep 假设 vs 事件同步轮询。"""

from __future__ import annotations


def sleep_based_check(ready_at: float, now: float = 0.0,
                      advance=lambda seconds: seconds) -> bool:
    """固定等 1 秒后检查消息是否到达。

    advance 是注入的时钟推进函数，便于测试模拟负载与到达时刻。
    返回 bool：True 表示等完后消息已经到达。
    """
    waited = advance(1.0)
    return now + waited >= ready_at


def event_sync_check(ready_at: float, timeout: float = 5.0, poll: float = 0.1,
                     advance=lambda seconds: seconds) -> bool:
    """按轮询事件同步等待消息到达，超时才判失败。

    ready_at 是消息相对起点的到达时刻；timeout 是总超时；
    poll 是单次轮询间隔；advance 用于注入时钟。
    返回 bool： True 表示在超时前观察到消息，False 表示超时。
    """
    elapsed = 0.0
    while elapsed < timeout:
        if elapsed >= ready_at:
            return True
        elapsed += advance(poll)
    return elapsed >= ready_at


if __name__ == "__main__":
    late = 1.2
    print("fixed sleep 1s result:", sleep_based_check(late))
    print("event sync result:", event_sync_check(late))
    print("event sync timeout:", event_sync_check(10.0, timeout=1.0))
