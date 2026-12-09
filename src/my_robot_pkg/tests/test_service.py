"""
Q3 · Service 服务调用测试（Future 签收法）.

范式：Service —— call_async 发请求 → spin_until_future_complete 驱动 → result() 签收.
被测：add_server 提供 add_ints 服务（标准 AddTwoInts 接口）.
契约：|a| 或 |b| > 1000 时返回 sum=0 并在日志打 REJECTED.
场景：4 组正常数值 + 越界强断言 + 服务不可用（正常/边界/非法/异常状态）.
"""

import rclpy
from rclpy.node import Node
import subprocess
from example_interfaces.srv import AddTwoInts
import os
import signal
import time
import pytest


def call_service(a, b, tmp_path):
    """起服务、发请求、签收结果；返回 sum。finally 保证进程与 rclpy 都收尾."""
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
            # 客户端必须先等服务上线，否则请求发出去没人接
            assert client.wait_for_service(
                timeout_sec=5.0
            ), "service not ready"
            req = AddTwoInts.Request(a=a, b=b)
            # Future 三板斧：发请求 → spin 驱动 → result 签收
            future = client.call_async(req)
            rclpy.spin_until_future_complete(node, future, timeout_sec=5.0)
            result = future.result()
            return result.sum
        finally:
            os.killpg(pgid, signal.SIGTERM)
            dead_line = time.time() + 6
            # 信号 0 轮询确认进程组真的退出，防残留
            while time.time() < dead_line:
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.02)
            rclpy.shutdown()


@pytest.mark.smoke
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
    """正常 + 边界数值：正数、负数、零、上限，验返回值精确等于期望."""
    result = call_service(a, b, tmp_path)
    assert result == excepted


@pytest.mark.regression
def test_out_of_range(tmp_path):
    """越界场景：sum=0 还不够，必须再验日志里的 REJECTED（双重证据）."""
    total = call_service(1001, 5, tmp_path)
    assert total == 0
    log_text = (tmp_path / "server.log").read_text()
    assert "REJECTED" in log_text


@pytest.mark.regression
def test_service_unavailable():
    """异常状态：服务根本没起时 wait_for_service 应在超时后返回 False."""
    try:
        rclpy.init()
        node = Node("test_no_service")
        client = node.create_client(AddTwoInts, "add_ints")
        assert client.wait_for_service(timeout_sec=2.0) is False
    finally:
        rclpy.shutdown()
