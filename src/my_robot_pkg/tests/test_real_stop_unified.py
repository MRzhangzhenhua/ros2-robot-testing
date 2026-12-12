"""Q15 虚实对比 · 实机侧急停响应（与仿真统一判据重测）。

判据与仿真侧 test_sim_ground_truth.py 的 odom 观察点严格一致：
  原地转 0.5 rad/s → 发零速刹车 → 角速度连续 3 帧 < 0.1 rad/s 判停
  → 响应时间 = t_stop - t_brake，上限 0.3s。

实机没有 /ground_truth（那是仿真里 p3d 插件临时挂出来的），
所以这里只测 odom 一路；真值那路的虚实对比仍靠卷尺静态误差 1.08%。
"""

import math
import time

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy


def yaw_from_quat(qx, qy, qz, qw):
    # 四元数取 yaw：与仿真侧同一公式，保证判据口径一致
    return math.atan2(2 * (qw * qz + qx * qy), 1 - 2 * (qy * qy + qz * qz))


def step_diff(prev, cur):
    # 相邻角差 + ±π 归一化，防跨 180° 时差分突变
    d = cur - prev
    while d > math.pi:
        d -= 2 * math.pi
    while d < -math.pi:
        d += 2 * math.pi
    return abs(d)


def test_real_stop_unified(ros_context):
    node = None
    pub = None
    cmd = Twist()
    cmd.linear.x = 0.0
    cmd.angular.z = 0.0
    try:
        node = Node('test_real_stop_unified')
        # 实机车端 BEST_EFFORT：最宽容策略，避免订阅了收 0 帧
        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        # 一路姿态四元数（主判据用），一路 twist.angular.z（仅诊断交叉验证）
        latest = {"pose": None, "twist_z": None}

        def cbk(msg):
            q = msg.pose.pose.orientation
            latest["pose"] = (q.x, q.y, q.z, q.w)
            latest["twist_z"] = msg.twist.twist.angular.z

        sub = node.create_subscription(  # noqa: F841
            Odometry, '/odom', cbk, qos
        )
        pub = node.create_publisher(Twist, '/cmd_vel', 10)
        time.sleep(1.0)  # 等 Agent/DDS 发现 + 攒第一帧 odom

        # ---------- 阶段一：确认在动（原地转 0.5 rad/s）----------
        cmd.angular.z = 0.5
        prev = {"yaw": None, "t": None}
        moving = []          # 姿态差分算出的角速度
        twist_speeds = []    # twist 字段角速度，只用于诊断
        t0 = time.monotonic()
        while time.monotonic() - t0 < 2.0:
            pub.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.01)
            rclpy.spin_once(node, timeout_sec=0.01)
            if latest["pose"] is None:
                continue
            cur = yaw_from_quat(*latest["pose"])
            t = time.monotonic()
            twist_speeds.append(abs(latest["twist_z"]))
            if prev["t"] is not None:
                dt = t - prev["t"]
                moving.append(step_diff(prev["yaw"], cur) / dt)
            prev = {"yaw": cur, "t": t}  # 每帧更新，与 if 平级

        max_pose_w = max(moving) if moving else 0.0
        max_twist_w = max(twist_speeds) if twist_speeds else 0.0
        # 诊断：实机 odom 的 pose.orientation 若旋转时不更新，
        # 姿态差分会恒为 0，而 twist.angular.z 仍有值——一眼可辨
        print("[诊断] 姿态差分峰值=%.4f rad/s, twist.angular.z 峰值=%.4f rad/s"
              % (max_pose_w, max_twist_w))

        assert moving, "odom 没采到数据，检查 micro-ROS Agent / 串口上电"
        assert max_pose_w > 0.1, (
            "姿态差分角速度没起来：实机 odom 的 pose.orientation 可能不随转向更新，"
            "判据口径需改为 twist.angular.z（看上面诊断行）"
        )

        # ---------- 阶段二：刹车 + 连续 3 帧判停 ----------
        cmd.angular.z = 0.0
        pub.publish(cmd)
        t_brake = time.monotonic()   # 循环外只打一次
        stop_count = 0
        t_stop = None
        t_wait = time.monotonic()
        while time.monotonic() - t_wait < 3.0:  # 有界，防挂死
            pub.publish(cmd)  # 持续发零速，防速度残留
            rclpy.spin_once(node, timeout_sec=0.01)
            rclpy.spin_once(node, timeout_sec=0.01)
            if latest["pose"] is None:
                continue
            cur = yaw_from_quat(*latest["pose"])
            t = time.monotonic()
            if prev["t"] is not None:
                dt = t - prev["t"]
                omega = step_diff(prev["yaw"], cur) / dt
                if omega < 0.1:
                    stop_count += 1
                else:
                    stop_count = 0
                if stop_count == 3 and t_stop is None:
                    t_stop = t  # 只记第一次判停，不被后续覆盖
            prev = {"yaw": cur, "t": t}  # prev 延续，不重置
            if t_stop is not None:
                break

        # 先断 t_stop 非 None，再算响应时间（否则 None 参与减法抛 TypeError）
        assert t_stop is not None, "3 秒内没判停（连续 3 帧角速度未降到 0.1 以下）"
        resp = t_stop - t_brake
        print("实机 odom 急停响应=%.4fs （同判据仿真 odom=0.2317s）" % resp)

        assert resp < 0.3, "实机响应过慢 %.4fs" % resp
    finally:
        cmd.linear.x = 0.0
        cmd.angular.z = 0.0
        if pub is not None:
            for i in range(10):
                pub.publish(cmd)
                rclpy.spin_once(node, timeout_sec=0.1)
        if node is not None:
            node.destroy_node()
