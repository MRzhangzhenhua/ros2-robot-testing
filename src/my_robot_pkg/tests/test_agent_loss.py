import subprocess
import time

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy


def test_agent_loss_evidence(ros_context):
    out = subprocess.run(
        ["sudo", "-n", "docker", "ps", "--filter",
         "ancestor=microros/micro-ros-agent:humble", "-q"],
        check=True, capture_output=True, text=True,
    )
    cid = out.stdout.strip()
    assert cid, "Agent 容器没起，先 docker run"
    node = None
    node = Node("q18_agent_loss")
    cmd = Twist()
    cmd.linear.x = 0.0
    cmd_pub = None

    try:
        qos = QoSProfile(
            depth=10, reliability=ReliabilityPolicy.BEST_EFFORT
        )
        messageList = []

        def cbk(msg):
            messageList.append(msg.twist.twist.linear.x)

        # 保留订阅对象引用，防止被 GC 后回调不再触发（Q8 的 F841 同类）
        odom_sub = node.create_subscription(  # noqa: F841
            Odometry, "/odom", cbk, qos
        )
        cmd_pub = node.create_publisher(Twist, "/cmd_vel", 10)
        t0 = time.monotonic()
        cmd.linear.x = 0.2
        while time.monotonic() - t0 < 2:
            cmd_pub.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.01)
        assert messageList, "没收到 odom，检查 QoS 和 Agent"
        last_vx = messageList[-1]
        before = len(messageList)
        assert abs(last_vx) > 0.1, f"车没动起来，vx={last_vx}"

        # 注入断联：强杀 Agent 容器，切断上位机与底盘的桥
        subprocess.run(
            ["sudo", "-n", "docker", "kill", cid],
            check=True, capture_output=True,
        )
        time.sleep(1)
        t0 = time.monotonic()
        while time.monotonic() - t0 < 3:
            cmd_pub.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.01)
        delta = len(messageList) - before
        assert delta < 5, f"Agent 已 kill 但 odom 仍收到 {delta} 帧，断联未成立"
        print(">>> 人工记录：轮子停没停？")
    finally:
        cmd.linear.x = 0.0
        cmd.angular.z = 0.0
        if cmd_pub is not None:
            for i in range(10):
                cmd_pub.publish(cmd)
                rclpy.spin_once(node, timeout_sec=0.1)
        if node is not None:
            node.destroy_node()
