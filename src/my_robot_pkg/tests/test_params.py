"""
Q2 · 参数注入测试（参数化 + 观察法）.

范式：观察法 —— 用 --ros-args -p 注入参数，读 talker 打印的 params 日志断言.
三组参数覆盖不同 topic_name / publish_rate / message，验证参数确实生效.
强断言：三个注入值都出现在日志里（缺一个就说明参数没被节点接收）.
"""

import subprocess
import time
import pytest
import os
import signal


@pytest.mark.regression
@pytest.mark.parametrize(
    "topic,rate,msg",
    [
        ('name1', '1.0', 'message1'),
        ('name2', '2.0', 'message2'),
        ('name3', '3.0', 'message4'),
    ],
    ids=["first", "second", "third"])
def test_talker(topic, rate, msg, tmp_path):
    log = tmp_path / "talker.log"
    with open(log, 'w') as logfile:
        # 运行 talker，并将日志收集到 logfile
        # --ros-args -p 名:=值 是 ROS2 命令行注入参数的标准写法
        p = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "talker", "--ros-args",
             "-p", f"topic_name:={topic}",
             "-p", f"publish_rate:={rate}",
             "-p", f"message:={msg}"],
            stdout=logfile,
            stderr=subprocess.STDOUT,
            start_new_session=True)
        pgid = p.pid  # start_new_session 下进程组号等于进程号，便于整组清理
        content = ''
        try:
            time.sleep(3)
            deadline = time.time() + 6
            # 轮询直到日志出现 params 标记，再读取快照断言
            while time.time() < deadline:
                content = log.read_text()
                if 'params' in content:
                    break
                time.sleep(0.02)
        finally:
            os.killpg(pgid, signal.SIGTERM)
            deadline = time.time() + 3
            # 信号 0 探活：不杀进程，只确认进程组是否真的消失
            while time.time() < deadline:
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    break  # 组没了 = 真退干净了
                time.sleep(0.05)

    assert topic in content
    assert rate in content
    assert msg in content
