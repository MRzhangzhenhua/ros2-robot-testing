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
                record_bag.send_signal(signal.SIGINT)
                record_bag.wait()
                assert bag_dir.exists()
                result = subprocess.run(
                    ["ros2", "bag", "info", str(bag_dir)],
                    capture_output=True, text=True,
                )
                result_text = result.stdout
                m = re.search(r"Messages:\s*(\d+)", result_text)
                assert m is not None and int(m.group(1)) > 0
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
                    topic, serialized_msg, timestamp = reader.read_next()
                    msg = deserialize_message(serialized_msg, String())
                    messages.append(msg.data)
                assert len(messages) == int(m.group(1))
                nums = [int(msg.split()[1]) for msg in messages]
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
