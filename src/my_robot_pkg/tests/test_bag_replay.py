import subprocess
import time
import os
import signal
import re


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

                talker_pid_info = subprocess.run(
                    ["pgrep", "-f", "lib/my_robot_pkg/talker"],
                    capture_output=True, text=True,
                )
                talker_pid = int(talker_pid_info.stdout.strip())
                os.kill(talker_pid, signal.SIGTERM)
                talker_alive = True
                dead_line = time.time() + 5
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

                before = log.read_text().count("recv #")
                subprocess.run(
                    ["ros2", "bag", "play", str(bag_dir)],
                    capture_output=True, text=True,
                )
                time.sleep(0.5)
                after = log.read_text().count("recv #")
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
