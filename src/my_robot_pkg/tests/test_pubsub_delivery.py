import subprocess
import time


def test_pubsub_delivery(tmp_path):
    log = tmp_path / "listener.log"
    with open(log, 'w') as f:
        p = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "listener"], stdout=f, stderr=subprocess.STDOUT)
        pub = None
        try:
            time.sleep(2)
            pub = subprocess.Popen(
                ["ros2", "run", "my_robot_pkg", "talker"])
            deadline = time.time() + 6
            received = 0
            while time.time() < deadline:
                received = log.read_text().count("recv #")
                if received >= 2:
                    break
                time.sleep(0.2)
        finally:
            if pub:
                pub.terminate()
            p.terminate()
    assert received >= 2, f"expected >= 2 messages, got {received}"
