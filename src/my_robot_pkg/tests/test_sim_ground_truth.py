import math
import time

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.qos import QoSProfile, ReliabilityPolicy


def test_sim_ground_case1(ros_context):
    node = None
    node = Node('test_sim_node')
    pub = None
    cmd = Twist()
    cmd.linear.x = 0.0
    cmd.angular.z = 0.0
    qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
    latest = {"odom": None, "gt": None}

    def yaw_from_quat(qx, qy, qz, qw):
        return math.atan2(2 * (qw * qz + qx * qy), 1 - 2 * (qy * qy + qz * qz))

    def step_diff(prev, cur):
        d = cur - prev
        while d > math.pi:
            d -= 2 * math.pi
        while d < -math.pi:
            d += 2 * math.pi
        return abs(d)

    samples = []
    try:
        def cbk_odom(msg):
            q = msg.pose.pose.orientation
            latest["odom"] = (q.x, q.y, q.z, q.w)

        # 保留订阅对象引用，防止被 GC 后回调失效
        odom_sub = node.create_subscription(  # noqa: F841
            Odometry, "/odom", cbk_odom, qos
        )

        def cbk_gt(msg):
            q = msg.pose.pose.orientation
            latest["gt"] = (q.x, q.y, q.z, q.w)

        ground_truth_sub = node.create_subscription(  # noqa: F841
            Odometry, "/ground_truth", cbk_gt, qos
        )

        pub = node.create_publisher(Twist, '/cmd_vel', 10)

        time.sleep(1)
        cmd.angular.z = 0.5
        t0 = time.monotonic()
        prev = {"odom": None, "gt": None, "t": None}
        while time.monotonic() - t0 < 2.0:
            pub.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.01)
            rclpy.spin_once(node, timeout_sec=0.01)
            if latest["odom"] is None or latest["gt"] is None:
                continue
            cur_o = yaw_from_quat(*latest["odom"])
            cur_g = yaw_from_quat(*latest["gt"])
            t = time.monotonic()
            if prev["t"] is not None:
                dt = t - prev["t"]
                omega_o = step_diff(prev["odom"], cur_o) / dt
                omega_g = step_diff(prev["gt"], cur_g) / dt
                samples.append((omega_o, omega_g))

            prev = {"odom": cur_o, "gt": cur_g, "t": t}
        assert samples, "两路都没采到数据"
        assert max(s[0] for s in samples) > 0.1, "odom 侧没检测到运动"
        assert max(s[1] for s in samples) > 0.1, "真值侧没检测到运动"

        cmd.angular.z = 0.0
        pub.publish(cmd)
        t_brake = time.monotonic()

        stop_count = {"odom": 0, "gt": 0}
        t_stop = {"odom": None, "gt": None}
        t_wait = time.monotonic()
        while time.monotonic() - t_wait < 3.0:
            pub.publish(cmd)  # 持续发零速
            rclpy.spin_once(node, timeout_sec=0.01)
            rclpy.spin_once(node, timeout_sec=0.01)
            if latest["odom"] is None or latest["gt"] is None:
                continue
            cur_o = yaw_from_quat(*latest["odom"])
            cur_g = yaw_from_quat(*latest["gt"])
            t = time.monotonic()
            if prev["t"] is not None:
                dt = t - prev["t"]
                omega_o = step_diff(prev["odom"], cur_o) / dt
                omega_g = step_diff(prev["gt"], cur_g) / dt
                # 两路各自计数：低于 0.1 加一，否则清零
                # 计数到 3 且 t_stop 还是 None → 记下当前时刻
                if omega_o < 0.1:
                    stop_count["odom"] += 1
                else:
                    stop_count["odom"] = 0
                if omega_g < 0.1:
                    stop_count["gt"] += 1
                else:
                    stop_count["gt"] = 0
                if stop_count["odom"] == 3 and t_stop["odom"] is None:
                    t_stop["odom"] = t
                if stop_count["gt"] == 3 and t_stop["gt"] is None:
                    t_stop["gt"] = t

            prev = {"odom": cur_o, "gt": cur_g, "t": t}  # prev 延续，不重置
            if t_stop["odom"] is not None and t_stop["gt"] is not None:
                break

        assert t_stop["odom"] is not None, "odom 侧没判停"
        assert t_stop["gt"] is not None, "真值侧没判停"

        resp_o = t_stop["odom"] - t_brake
        resp_g = t_stop["gt"] - t_brake
        print(
            f"响应 odom={resp_o:.4f}s gt={resp_g:.4f}s "
            f"Δt={abs(resp_o - resp_g):.4f}s"
        )

        assert resp_o < 0.3, f"odom 响应过慢 {resp_o:.4f}s"
        assert resp_g < 0.3, f"真值响应过慢 {resp_g:.4f}s"

    finally:
        cmd.linear.x = 0.0
        cmd.angular.z = 0.0
        if pub is not None:
            for i in range(10):
                pub.publish(cmd)
                rclpy.spin_once(node, timeout_sec=0.1)
        if node is not None:
            node.destroy_node()
