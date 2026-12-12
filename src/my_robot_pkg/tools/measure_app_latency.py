"""Q16 应用层延迟测量工具（非测试代码：无 assert、不判通过失败）。

测「发出 cmd_vel 前进指令」到「/odom 反馈速度越过阈值」的应用层延迟。
tc/netem 弱网由使用者在外部手动注入/清理，本工具只测量、不注入。

用法：
    /usr/bin/python3 src/my_robot_pkg/tools/measure_app_latency.py

跑两组对比：正常 WiFi 一次；注入 delay 100ms loss 10% 再一次。
"""

import statistics
import time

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


def pump(node, pub, cmd, seconds):
    """在指定时长内持续发 cmd 并驱动回调，返回经过的墙钟秒数。"""
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds:
        pub.publish(cmd)
        rclpy.spin_once(node, timeout_sec=0.01)
        rclpy.spin_once(node, timeout_sec=0.01)
    return time.monotonic() - t0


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


def main():
    rclpy.init()
    node = LatencyProbe()
    pub = node.create_publisher(Twist, "/cmd_vel", 10)
    cmd = Twist()
    zero = Twist()
    latencies = []
    try:
        pump(node, pub, zero, WAIT_IDLE)
        print(f"阈值 vx>{THRESHOLD} (Q14 稳态 {SPEED} 的一半), 目标 {TRIALS} 次")
        for i in range(TRIALS):
            d = measure_once(node, pub, cmd, zero)
            if d is None:
                print(f"[{i + 1}] 超时未检测到响应")
            else:
                latencies.append(d)
                print(f"[{i + 1}] app 延迟 = {d * 1000:.1f} ms")
    finally:
        for _ in range(10):
            pub.publish(zero)
            rclpy.spin_once(node, timeout_sec=0.01)
        node.destroy_node()
        rclpy.shutdown()

    if latencies:
        print(f"有效 {len(latencies)} 次: "
              f"min={min(latencies) * 1000:.1f} "
              f"avg={statistics.mean(latencies) * 1000:.1f} "
              f"max={max(latencies) * 1000:.1f} "
              f"median={statistics.median(latencies) * 1000:.1f} ms")


if __name__ == "__main__":
    main()
