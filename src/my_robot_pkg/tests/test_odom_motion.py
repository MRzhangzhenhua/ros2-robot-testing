import time
import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from std_srvs.srv import Empty
import pytest


@pytest.mark.gazebo
@pytest.mark.slow
def test_odom_moves():
    try:
        rclpy.init()
        node = rclpy.create_node('q8_motion_test')
        client = node.create_client(Empty, "/reset_world")
        flag = client.wait_for_service(timeout_sec=5.0)
        assert flag is True
        reset_future = client.call_async(Empty.Request())
        rclpy.spin_until_future_complete(node, reset_future, timeout_sec=5.0)
        time.sleep(3)
        positions = []

        def on_odom(msg):
            positions.append(msg.pose.pose.position.x)
        odom_sub = node.create_subscription(  # noqa: F841 - 必须存变量防 GC 回收
            Odometry, "odom", on_odom, 10
        )
        for i in range(5):
            rclpy.spin_once(node, timeout_sec=0.1)
        start = positions[-1]
        cdm_pub = node.create_publisher(Twist, "cmd_vel", 10)
        twist = Twist()
        twist.linear.x = 0.2
        t0 = time.monotonic()
        while time.monotonic() - t0 < 5.0:
            cdm_pub.publish(twist)
            time.sleep(0.1)
            rclpy.spin_once(node, timeout_sec=0.1)
            time.sleep(0.1)
        delta = positions[-1] - start
        print(f"start={start},end={positions[-1]},delta={delta},{time.monotonic() - t0}")
        # 阈值基于 10 次实测分布（0.786~0.881，均值 0.848），中心约 0.83 m/s
        assert 0.75 <= delta <= 0.9
    finally:
        node.destroy_node()
        rclpy.shutdown()


@pytest.mark.gazebo
@pytest.mark.slow
def test_odom_no_motion():
    try:
        rclpy.init()
        node = rclpy.create_node('q8_motion_test')
        client = node.create_client(Empty, "/reset_world")
        flag = client.wait_for_service(timeout_sec=5.0)
        assert flag is True
        reset_future = client.call_async(Empty.Request())
        rclpy.spin_until_future_complete(node, reset_future, timeout_sec=5.0)
        time.sleep(3)
        positions = []

        def on_odom(msg):
            positions.append(msg.pose.pose.position.x)
        odom_sub = node.create_subscription(  # noqa: F841 - 必须存变量防 GC 回收
            Odometry, "odom", on_odom, 10
        )
        for i in range(5):
            rclpy.spin_once(node, timeout_sec=0.1)
        start = positions[-1]
        cdm_pub = node.create_publisher(Twist, "cmd_vel", 10)
        twist = Twist()
        twist.linear.x = 0.0
        t0 = time.monotonic()
        while time.monotonic() - t0 < 5.0:
            cdm_pub.publish(twist)
            time.sleep(0.1)
            rclpy.spin_once(node, timeout_sec=0.1)
            time.sleep(0.1)
        delta = positions[-1] - start
        print(f"start={start},end={positions[-1]},delta={delta},{time.monotonic() - t0}")
        # 速度 0 时车应静止：5 次实测 delta 均为 1e-5 量级，容差 0.01 远大于噪声
        assert abs(delta) < 0.01
    finally:
        node.destroy_node()
        rclpy.shutdown()
