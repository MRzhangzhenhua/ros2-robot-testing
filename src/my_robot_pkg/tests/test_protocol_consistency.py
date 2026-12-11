import time

import pytest
import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy


@pytest.mark.parametrize(
    "topic, msg_type, min_hz",
    [
        ("/odom", Odometry, 30)
    ],
)
def test_forward_speed_matches_command(ros_context, topic, msg_type, min_hz):
    node = None
    pub_node = None
    cmd = Twist()
    cmd.linear.x = 0.0
    try:
        node = Node('Test_node_Q14')
        best_effort_qos = QoSProfile(
            depth=10, reliability=ReliabilityPolicy.BEST_EFFORT
        )
        messageList = []

        def cbk(msg):
            messageList.append(msg)

        # 保留订阅对象引用，防止被 GC 后回调失效
        sub_node = node.create_subscription(  # noqa: F841
            msg_type, topic, cbk, best_effort_qos
        )
        pub_node = node.create_publisher(Twist, '/cmd_vel', 10)
        time.sleep(1)
        t0 = time.monotonic()
        # 建立静止基线：spin 2 秒把 odom 收进来，攒够帧再取起点
        while time.monotonic() - t0 < 2:
            rclpy.spin_once(node, timeout_sec=1.0)
        # 前进
        cmd.linear.x = 0.2
        t1 = time.monotonic()
        while time.monotonic() - t1 < 5:
            pub_node.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.1)
        # 前进速度容差 ±0.01：实测稳态 0.1995~0.2001（偏差 <0.0005），
        # 20 倍余量；取末尾 5 帧避开静止零速帧与加速瞬态
        for msg in messageList[-5:]:
            x = msg.twist.twist.linear.x
            assert 0.19 <= x <= 0.21
        messageList.clear()
        cmd.linear.x = 0.0
        for i in range(10):
            pub_node.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.1)

        # 后退
        cmd.linear.x = -0.2
        t1 = time.monotonic()
        while time.monotonic() - t1 < 5:
            pub_node.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.1)
        # 后退速度容差 ±0.01：与前进对称，实测稳态约 -0.2
        for msg in messageList[-5:]:
            x = msg.twist.twist.linear.x
            assert -0.21 <= x <= -0.19
        cmd.linear.x = 0.0
        for i in range(10):
            pub_node.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.1)

        # 原地转：快照记录阶段边界，只取本段新帧（刹车帧/后退帧不污染）
        listlen = len(messageList)
        # 原地转
        cmd.linear.x = 0.0
        cmd.angular.z = 0.5
        t1 = time.monotonic()
        while time.monotonic() - t1 < 5:
            pub_node.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.1)
        samples = [m.twist.twist.angular.z for m in messageList[listlen:]]
        linear_x = [m.twist.twist.linear.x for m in messageList[listlen:]]
        avg = sum(samples) / len(samples)
        avg_linear_x = sum(linear_x) / len(linear_x)
        # 角速度用均值判据而非逐帧：实测 58 帧均值 0.4935（偏差 -1.3%），
        # 但标准差 0.0993（两轮差速角速度由左右轮速差算出，编码器量化被放大），
        # ±0.05 容差基于均值分布；line.x≈0 验「原地」不边转边跑
        assert 0.45 <= avg <= 0.55
        assert abs(avg_linear_x) < 0.01
        # 段间静止
        cmd.linear.x = 0.0
        for i in range(10):
            pub_node.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.1)

        cmd.linear.x = 0.2
        t1 = time.monotonic()
        while time.monotonic() - t1 < 3:
            pub_node.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.1)
        listlen = len(messageList)

        # 急停计时：t_brake 只打一次（循环外），有界 while 5 秒防挂死，
        # brake_start 确保只认新帧（spin 超时时 [-1] 可能是旧帧）
        cmd.linear.x = 0.0
        t_brake = time.monotonic()
        brake_start = len(messageList)
        while time.monotonic() - t_brake < 5.0:
            pub_node.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.1)
            latest = messageList[-1]
            if len(messageList) > brake_start:
                if latest.twist.twist.linear.x < 0.01:
                    break
        elapsed = time.monotonic() - t_brake
        # 急停响应阈值 0.4s：5 次实测 0.1189~0.1636、均值 0.1407、
        # 标准差 0.0159；0.4 ≈ 最大值的 2.4 倍，留足余量抗抖动。
        # 这是黑盒端到端口径（上位机→DDS→WiFi→车端→odom 回传），
        # 与原稿下位机硬件级 200ms 不是同一指标，不可混为一谈。
        assert elapsed < 0.4

    finally:
        cmd.linear.x = 0.0
        cmd.angular.z = 0.0
        if pub_node is not None:
            for i in range(10):
                pub_node.publish(cmd)
                rclpy.spin_once(node, timeout_sec=0.1)
        if node is not None:
            node.destroy_node()
