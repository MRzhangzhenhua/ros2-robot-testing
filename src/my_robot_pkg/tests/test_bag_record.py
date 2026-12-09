"""
Q5 · rosbag 录制测试（观察法 + 内容强断言）.

范式：CLI 观察法 —— ros2 bag record 录包，再用 rosbag2_py 读包验内容.
被测：launch 一次起 talker + listener，录制 /chatter 话题.
四层断言：目录存在 → bag info 有消息 → 反序列化条数一致 → 消息编号连续递增.
签字停录：用 SIGINT 让 recorder 优雅落盘，不能用 SIGKILL（会损坏 bag）.
"""

import subprocess
import time
import os
import signal
import re
from rosbag2_py import StorageOptions
from rosbag2_py import ConverterOptions
from rosbag2_py import SequentialReader
from rclpy.serialization import deserialize_message
from std_msgs.msg import String
import pytest


@pytest.mark.regression
def test_bag_record_case1(tmp_path):
    log = tmp_path / "record.log"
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
                # SIGINT 优雅停录：让 recorder 把缓存 flush 到磁盘
                record_bag.send_signal(signal.SIGINT)
                record_bag.wait()
                # 第一层：目录存在（只证明录过，不足以证明录到东西）
                assert bag_dir.exists()
                result = subprocess.run(
                    ["ros2", "bag", "info", str(bag_dir)],
                    capture_output=True, text=True,
                )
                result_text = result.stdout
                m = re.search(r"Messages:\s*(\d+)", result_text)
                # 第二层：消息数 > 0，揭穿空 bag 假绿
                assert m is not None and int(m.group(1)) > 0
                # 第三层：用 rosbag2_py 反序列化，逐条读出实际内容
                storage_options = StorageOptions(
                    uri=str(bag_dir), storage_id="sqlite3",
                )
                converter_options = ConverterOptions(
                    input_serialization_format="cdr",
                    output_serialization_format="cdr",
                )
                reader = SequentialReader()
                reader.open(storage_options, converter_options)
                messages = []
                while reader.has_next():
                    # read_next 返回三元组 (topic, 序列化消息, 时间戳)
                    topic, serialized_msg, timestamp = reader.read_next()
                    msg = deserialize_message(serialized_msg, String())
                    messages.append(msg.data)
                # 反序列化条数必须与 bag info 报告一致
                assert len(messages) == int(m.group(1))
                nums = [int(msg.split()[1]) for msg in messages]
                # 第四层：编号连续递增，证明录到的是真实数据流而非重复/乱序
                assert nums == list(range(nums[0], nums[0] + len(nums)))
        finally:
            os.killpg(pgid, signal.SIGTERM)
            deadline_time = time.time() + 5
            while time.time() < deadline_time:
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.02)
