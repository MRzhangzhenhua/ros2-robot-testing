import statistics
import time

import pytest
import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

SPEED = 0.2
THRESHOLD = 0.1
TRIALS = 5
WAIT_IDLE = 1.0
TIMEOUT = 3.0


class LatencyProbe(Node):
    """订阅 /odom，把最新一帧的反馈线速度存到 self.vx。"""

    def __init__(self):
        super().__init__("app_latency_probe")
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.vx = 0.0
        self.create_subscription(Odometry, "/odom", self._odom_cbk, qos)

    def _odom_cbk(self, msg):
        self.vx = msg.twist.twist.linear.x


def wait_idle(node, pub, zero):
    """发零速刹车并等到反馈速度降到阈值以下，返回是否成功。"""
    deadline = time.monotonic() + TIMEOUT
    while time.monotonic() < deadline:
        pub.publish(zero)
        rclpy.spin_once(node, timeout_sec=0.01)
        rclpy.spin_once(node, timeout_sec=0.01)
        if abs(node.vx) < THRESHOLD / 2:
            return True
    return False


def measure_once(node, pub, cmd, zero):
    """测一次端到端延迟：返回秒数；超时返回 None。"""
    if not wait_idle(node, pub, zero):
        return None

    cmd.linear.x = SPEED
    t0 = time.monotonic()
    pub.publish(cmd)

    deadline = t0 + TIMEOUT
    while time.monotonic() < deadline:
        pub.publish(cmd)
        rclpy.spin_once(node, timeout_sec=0.01)
        rclpy.spin_once(node, timeout_sec=0.01)
        if node.vx > THRESHOLD:
            return time.monotonic() - t0
    return None


@pytest.fixture(scope="module")
def baseline_ms(ros_context):
    node = LatencyProbe()
    pub = node.create_publisher(Twist, "/cmd_vel", 10)
    cmd = Twist()
    zero = Twist()
    latencies = []
    try:
        for i in range(TRIALS):
            d = measure_once(node, pub, cmd, zero)
            if d is not None:
                latencies.append(d)

        assert len(latencies) > 1
        return statistics.median(latencies) * 1000
    finally:
        stopped = wait_idle(node, pub, zero)
        for j in range(10):
            pub.publish(zero)
            rclpy.spin_once(node, timeout_sec=0.01)
        node.destroy_node()
        assert stopped, "teardown 失败：3s 内没停稳"


def test_baseline_latency(baseline_ms):
    assert 100 <= baseline_ms <= 180


def test_netem_smoke(ros_context, netem, baseline_ms):
    node = LatencyProbe()
    pub = node.create_publisher(Twist, "/cmd_vel", 10)
    cmd = Twist()
    zero = Twist()
    latencies = []
    try:
        for i in range(TRIALS):
            d = measure_once(node, pub, cmd, zero)
            if d is not None:
                latencies.append(d)

        assert len(latencies) > 1
        median_ms = statistics.median(latencies) * 1000
        assert 190 <= median_ms <= 260
        assert median_ms > baseline_ms
    finally:
        stopped = wait_idle(node, pub, zero)
        for j in range(10):
            pub.publish(zero)
            rclpy.spin_once(node, timeout_sec=0.01)
        node.destroy_node()
        assert stopped, "teardown 失败：3s 内没停稳"
