"""
Q1 · Topic 发布订阅投递测试（Topic 观察法）.

范式：Topic 观察法 —— 不主动取结果，靠数日志里的接收记录来断言.
被测：listener 节点每收到一条 /chatter 消息会打印 "recv #N".
观察点：listener.log 中 "recv #" 出现的次数.
强断言：收到条数 >= 2（不是只看进程活着，也不是只看日志非空）.
"""

import subprocess
import time
import os
import signal
import pytest


@pytest.mark.smoke
def test_pubsub_delivery(tmp_path):
    log = tmp_path / "listener.log"
    with open(log, 'w') as f:
        # 先起 listener：必须先订阅上线，否则 talker 发的头几条会丢
        p = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "listener"],
            stdout=f, stderr=subprocess.STDOUT, start_new_session=True,
        )
        listen_pgid = p.pid
        pub = None
        try:
            time.sleep(2)  # 等 DDS 发现完成、订阅建立
            pub = subprocess.Popen(
                ["ros2", "run", "my_robot_pkg", "talker"], start_new_session=True)
            pub_pid = pub.pid
            deadline = time.time() + 6
            received = 0
            # 轮询日志而非一次读取：消息是异步到达的，要给接收留时间
            while time.time() < deadline:
                received = log.read_text().count("recv #")
                if received >= 2:
                    break
                time.sleep(0.2)
        finally:
            # 无论断言成败都要收尾，避免残留节点干扰后续用例
            try:
                os.killpg(listen_pgid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(listen_pgid, signal.SIGKILL)
                p.wait()
            try:
                os.killpg(pub_pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                pub.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(pub_pid, signal.SIGKILL)
                pub.wait()
    assert received >= 2, f"expected >= 2 messages, got {received}"
