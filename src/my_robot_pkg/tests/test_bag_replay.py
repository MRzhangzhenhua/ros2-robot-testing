"""
Q5 · rosbag 回放测试（精确增量断言）.

范式：CLI 观察法 —— 回放录制好的 bag，数 listener 日志增量.
核心设计：回放前精确杀掉 talker、保留 listener，这样新增的 recv 只可能来自 bag.
强断言：after - before == bag info 的消息数（精确相等，不是 "after > before"）.
"""

import subprocess
import time
import os
import signal
import re
import pytest


@pytest.mark.regression
def test_bag_replay_case1(tmp_path):
    log = tmp_path / "launch.log"
    with open(log, "w") as f:
        p = subprocess.Popen(
            ["ros2", "launch", "my_robot_pkg", "talker_listener.launch.py"],
            stdout=f, stderr=subprocess.STDOUT, start_new_session=True,
        )
        pgid = p.pid
        try:
            time.sleep(3.0)
            record_log = tmp_path / "my_bag.log"
            bag_dir = tmp_path / "tmp"
            with open(record_log, "w") as r:
                record_bag = subprocess.Popen(
                    ["ros2", "bag", "record", "-o", str(bag_dir), "/chatter"],
                    stdout=r, stderr=subprocess.STDOUT,
                )
                time.sleep(5.0)
                record_bag.send_signal(signal.SIGINT)
                record_bag.wait()

                result = subprocess.run(
                    ["ros2", "bag", "info", str(bag_dir)],
                    capture_output=True, text=True,
                )
                result_text = result.stdout
                m = re.search(r"Messages:\s*(\d+)", result_text)
                assert m is not None

                # 按命令行指纹精确定位 talker PID（launch 主进程命令行是 .launch.py，不会误匹配）
                talker_pid_info = subprocess.run(
                    ["pgrep", "-f", "lib/my_robot_pkg/talker"],
                    capture_output=True, text=True,
                )
                pids = talker_pid_info.stdout.strip().splitlines()
                assert len(pids) == 1, f"找到多个 talker 进程，说明有残留: {pids}"
                talker_pid = int(pids[0])
                # 只杀 talker：listener 必须留场，否则回放的消息没人接收
                os.kill(talker_pid, signal.SIGTERM)
                talker_alive = True
                dead_line = time.time() + 5
                # 信号 0 轮询确认 talker 真的死了，断言放在循环外
                while time.time() < dead_line:
                    try:
                        os.kill(talker_pid, 0)
                        talker_alive = True
                    except ProcessLookupError:
                        talker_alive = False
                        break
                    time.sleep(0.02)
                assert talker_alive is False
                listener_info = subprocess.run(
                    ["pgrep", "-f", "lib/my_robot_pkg/listener"],
                    capture_output=True, text=True,
                )
                assert listener_info.stdout.strip() != ""

                # 日志基线：talker 已死，此刻起的 recv 增量只可能来自 bag 回放
                before = log.read_text().count("recv #")
                subprocess.run(
                    ["ros2", "bag", "play", "--delay", "3.0", str(bag_dir)],
                    capture_output=True, text=True,
                )
                time.sleep(0.5)  # 等日志缓冲落盘，防读到旧快照
                after = log.read_text().count("recv #")
                # 精确相等：不多不少正好是 bag 里的消息数
                assert after - before == int(m.group(1))
        finally:
            os.killpg(pgid, signal.SIGTERM)
            deadline_time = time.time() + 5
            while time.time() < deadline_time:
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.02)
