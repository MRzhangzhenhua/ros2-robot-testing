import rclpy
from rclpy.node import Node
import subprocess
from example_interfaces.srv import AddTwoInts
import os
import signal
import time
import pytest


def call_service(a, b, tmp_path):
    # 先把服务启动起来
    log = tmp_path / "server.log"
    with open(log, "w") as f:
        p = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "add_server"],
            stdout=f,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        pgid = p.pid
        try:
            rclpy.init()
            node = Node("test_node")
            client = node.create_client(AddTwoInts, "add_ints")
            assert client.wait_for_service(
                timeout_sec=5.0
            ), "service not ready"
            req = AddTwoInts.Request(a=a, b=b)
            future = client.call_async(req)
            rclpy.spin_until_future_complete(node, future, timeout_sec=5.0)
            result = future.result()
            return result.sum
        finally:
            os.killpg(pgid, signal.SIGTERM)
            dead_line = time.time() + 6
            while time.time() < dead_line:
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.02)
            rclpy.shutdown()


@pytest.mark.parametrize(
    "a,b,excepted",
    [
        (2, 3, 5),
        (-2, 3, 1),
        (0, 0, 0),
        (1000, 1000, 2000),
    ],
)
def test_add_postive(a, b, excepted, tmp_path):
    result = call_service(a, b, tmp_path)
    assert result == excepted


def test_out_of_range(tmp_path):
    total = call_service(1001, 5, tmp_path)
    assert total == 0
    log_text = (tmp_path / "server.log").read_text()
    assert "REJECTED" in log_text


def test_service_unavailable():
    try:
        rclpy.init()
        node = Node("test_no_service")
        client = node.create_client(AddTwoInts, "add_ints")
        assert client.wait_for_service(timeout_sec=2.0) is False
    finally:
        rclpy.shutdown()
