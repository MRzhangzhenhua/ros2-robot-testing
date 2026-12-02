import subprocess
import time
import pytest
import os
import signal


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
        p = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "talker", "--ros-args",
             "-p", f"topic_name:={topic}",
             "-p", f"publish_rate:={rate}",
             "-p", f"message:={msg}"],
            stdout=logfile,
            stderr=subprocess.STDOUT,
            start_new_session=True)
        pgid = p.pid  # 新增：start_new_session 下进程组号就等于进程号
        content = ''
        try:
            time.sleep(3)
            deadline = time.time() + 6
            while time.time() < deadline:
                content = log.read_text()
                if 'params' in content:
                    break
                time.sleep(0.02)
        finally:
            os.killpg(pgid, signal.SIGTERM)
            deadline = time.time() + 3
            while time.time() < deadline:
                try:
                    os.killpg(pgid, 0)  # 信号 0：不杀，只探测"这个组还在吗"
                except ProcessLookupError:
                    break  # 组没了 = 真退干净了
                time.sleep(0.05)

    assert topic in content
    assert rate in content
    assert msg in content
