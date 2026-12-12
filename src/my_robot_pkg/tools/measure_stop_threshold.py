"""Q15 阈值标定工具：采集原地转向「静止 / 运动 / 停稳」三段的相邻采样差。

这不是测试用例：不含任何 assert，不判定通过失败。
它只做一件事——在刹车前后自动连续采样 /odom 与 /ground_truth，
把「相邻两帧的差」打印出来，让人据此决定「多大算不再变化」的阈值，
避免拍脑袋。

v2（50Hz 订阅版）：真值从 gz model -p 子进程轮询改为订阅 /ground_truth。
两个话题都在同一个 rclpy 节点里订阅、同一个循环里采样，时间基准一致。

用法（先启动带 p3d 的仿真，再另开终端）：
    source /opt/ros/humble/setup.bash
    /usr/bin/python3 tools/measure_stop_threshold.py
"""

import math
import time

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy

GROUND_TRUTH_TOPIC = "/ground_truth"


def yaw_from_quat(qx, qy, qz, qw):
    """把四元数换算成 yaw（弧度），让 odom 与真值同单位。"""
    return math.atan2(2 * (qw * qz + qx * qy), 1 - 2 * (qy * qy + qz * qz))


def step_diff(prev, cur):
    """求相邻两帧的角差，做 ±pi 归一化，防止跨 ±180° 时差值突变。"""
    d = cur - prev
    while d > math.pi:
        d -= 2 * math.pi
    while d < -math.pi:
        d += 2 * math.pi
    return abs(d)


def summarize(label, yaws, stamps):
    """打印一段采样里相邻帧差值的统计：帧数、最小、最大、均值、采样率。"""
    diffs = [step_diff(yaws[i - 1], yaws[i]) for i in range(1, len(yaws))]
    if not diffs:
        print(f"{label}: 无相邻样本")
        return
    print(
        f"{label}: 帧数={len(yaws)} 相邻差 "
        f"min={min(diffs):.6f} max={max(diffs):.6f} "
        f"mean={sum(diffs) / len(diffs):.6f}"
    )
    if len(stamps) > 1:
        gaps = [stamps[i] - stamps[i - 1] for i in range(1, len(stamps))]
        mean_gap = sum(gaps) / len(gaps)
        print(
            f"  采样间隔 min={min(gaps):.4f}s max={max(gaps):.4f}s "
            f"mean={mean_gap:.4f}s → 约 {1 / mean_gap:.1f} Hz"
        )


class DualProbe(Node):
    """同一个节点订阅 /odom 和 /ground_truth，各自只留最新一帧四元数。"""

    def __init__(self):
        super().__init__("q15_threshold_probe")
        self.odom_latest = None
        self.truth_latest = None
        # BEST_EFFORT 订阅者最宽容：既能收 BEST_EFFORT 也能收 RELIABLE
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(Odometry, "/odom", self._odom_cbk, qos)
        self.create_subscription(
            Odometry, GROUND_TRUTH_TOPIC, self._truth_cbk, qos
        )

    @staticmethod
    def _quat_of(msg):
        q = msg.pose.pose.orientation
        return (q.x, q.y, q.z, q.w)

    def _odom_cbk(self, msg):
        self.odom_latest = self._quat_of(msg)

    def _truth_cbk(self, msg):
        self.truth_latest = self._quat_of(msg)


def sample_window(node, seconds, publisher=None, cmd=None):
    """在 seconds 内，同一循环采 odom 与真值最新帧，并打同一墙钟时间戳。

    返回 (odom_yaws, truth_yaws, stamps)，三者长度一致：
    每一对 yaw 都对应 stamps 里的同一个时刻，这就是「同一把尺子」。
    """
    odom_yaws = []
    truth_yaws = []
    stamps = []
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds:
        if publisher is not None and cmd is not None:
            publisher.publish(cmd)
        # spin_once 一次只派发一个回调，连转两次让两个订阅都有机会刷新
        rclpy.spin_once(node, timeout_sec=0.01)
        rclpy.spin_once(node, timeout_sec=0.01)
        if node.odom_latest is not None and node.truth_latest is not None:
            odom_yaws.append(yaw_from_quat(*node.odom_latest))
            truth_yaws.append(yaw_from_quat(*node.truth_latest))
            stamps.append(time.monotonic())
    return odom_yaws, truth_yaws, stamps


def main():
    rclpy.init()
    node = DualProbe()
    pub = node.create_publisher(Twist, "/cmd_vel", 10)
    cmd = Twist()
    try:
        time.sleep(1.0)  # 等 DDS 发现 + 攒第一帧数据

        # 阶段 A：静止基线（不发车）
        cmd.angular.z = 0.0
        o, t, s = sample_window(node, 2.0, pub, cmd)
        summarize("静止段 odom", o, s)
        summarize("静止段 真值", t, s)

        # 阶段 B：原地转起来
        cmd.angular.z = 0.5
        o, t, s = sample_window(node, 3.0, pub, cmd)
        summarize("运动段 odom", o, s)
        summarize("运动段 真值", t, s)

        # 阶段 C：刹车后停稳
        cmd.angular.z = 0.0
        o, t, s = sample_window(node, 3.0, pub, cmd)
        summarize("停稳段 odom", o, s)
        summarize("停稳段 真值", t, s)
    finally:
        # 异常退出也要把车停住，避免残留速度
        cmd.angular.z = 0.0
        cmd.linear.x = 0.0
        pub.publish(cmd)
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
