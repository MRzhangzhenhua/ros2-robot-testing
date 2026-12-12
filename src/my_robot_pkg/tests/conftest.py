import subprocess

import pytest
import rclpy


@pytest.fixture(scope="session")
def ros_context():
    rclpy.init()
    yield
    if rclpy.ok():
        rclpy.shutdown()


IFACE = "wlp3s0"
TC_ADD = ["sudo", "-n", "tc", "qdisc", "add", "dev", IFACE, "root",
          "netem", "delay", "100ms", "loss", "10%"]
TC_DEL = ["sudo", "-n", "tc", "qdisc", "del", "dev", IFACE, "root"]


@pytest.fixture(scope="function")
def netem():
    # sudo -n：非交互，缺权限立即失败而不挂等密码；check=True：注入/清理失败即抛 CalledProcessError
    # yield 保证用例断言失败时 teardown 仍执行，弱网不会残留污染后续测试
    subprocess.run(TC_ADD, check=True, capture_output=True, text=True)
    yield
    subprocess.run(TC_DEL, check=True, capture_output=True, text=True)
