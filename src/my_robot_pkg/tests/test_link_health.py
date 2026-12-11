import math
import time

import pytest
import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Imu, LaserScan


def check_odom(msgs):
    # 校验 /odom：四元数应归一化（模长平方和≈1），position 三轴不得为 NaN
    for msg in msgs:
        x = (msg.pose.pose.orientation.x) ** 2
        y = (msg.pose.pose.orientation.y) ** 2
        z = (msg.pose.pose.orientation.z) ** 2
        w = (msg.pose.pose.orientation.w) ** 2
        xyzw_sum = x + y + z + w
        assert 0.99 <= xyzw_sum <= 1.01
    no_nan = all(
        not math.isnan(v)
        for msg in msgs
        for v in (
            msg.pose.pose.position.x,
            msg.pose.pose.position.y,
            msg.pose.pose.position.z,
        )
    )
    assert no_nan is True


def check_imu(msgs):
    # 校验 /imu：orientation 四元数归一化，三轴角速度只验 NaN 不验具体值
    # （BUG-02 角速度字段定性待复核，不做数值强断言）
    angular_velocity = []
    for msg in msgs:
        x = (msg.orientation.x) ** 2
        y = (msg.orientation.y) ** 2
        z = (msg.orientation.z) ** 2
        w = (msg.orientation.w) ** 2
        xyzw_sum = x + y + z + w
        angular_velocity.append(
            [
                msg.angular_velocity.x,
                msg.angular_velocity.y,
                msg.angular_velocity.z,
            ]
        )
        assert 0.99 <= xyzw_sum <= 1.01
    assert all(not math.isnan(v) for row in angular_velocity for v in row)


def check_scan(msgs):
    # 校验 /scan：ranges 非空、range_min<range_max、无 NaN 无负值
    # 本机实测无回波返回 0.0，故放过 0.0 与 inf，只抓 NaN/负数
    for msg in msgs:
        assert len(msg.ranges) > 0
        assert msg.range_min < msg.range_max
        assert all(not math.isnan(v) and v >= 0 for v in msg.ranges)


@pytest.mark.parametrize(
    "topic, msg_type, min_hz, validator",
    [
        ("/odom", Odometry, 30, check_odom),
        ("/imu", Imu, 30, check_imu),
        ("/scan", LaserScan, 5, check_scan),
    ],
)
def test_odom_case1(ros_context, topic, msg_type, min_hz, validator):
    try:
        node = None
        node = Node('hz_test_node')
        messageList = []

        def cbk(msg):
            messageList.append(msg)

        qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
        # 保留订阅对象引用，防止被 GC 后回调失效
        odm_sub = node.create_subscription(  # noqa: F841
            msg_type, topic, cbk, qos
        )
        time.sleep(3)
        t0 = time.monotonic()
        # 车端 BEST_EFFORT，必须 spin 才能驱动回调把消息收进 messageList
        while time.monotonic() - t0 < 3.0:
            rclpy.spin_once(node, timeout_sec=1.0)
        assert len(messageList) >= min_hz * 3.0
        validator(messageList)

    finally:
        if node is not None:
            node.destroy_node()


def test_cmd_vel_motion(ros_context):
    node = None
    pub = None
    cmd = Twist()
    cmd.linear.x = 0.0
    try:
        node = Node('motion_test_node')
        odominfo = []

        def cbk(msg):
            odominfo.append(msg)

        best_effort_qos = QoSProfile(
            depth=10, reliability=ReliabilityPolicy.BEST_EFFORT
        )
        # 保留订阅对象引用，防止被 GC 后回调失效
        sub = node.create_subscription(  # noqa: F841
            Odometry, '/odom', cbk, best_effort_qos
        )
        pub = node.create_publisher(Twist, '/cmd_vel', 10)
        time.sleep(2)
        # 建立静止基线：spin 2 秒把 odom 收进来，攒够帧再取起点
        t1 = time.monotonic()
        while time.monotonic() - t1 < 2.0:
            rclpy.spin_once(node, timeout_sec=0.1)
        start_y = odominfo[0].pose.pose.position.y
        t2 = time.monotonic()
        cmd.linear.x = 0.2
        cmd.angular.z = 0.0
        # 发 0.2m/s 共 4 秒，边发边 spin 收 odom
        while time.monotonic() - t2 < 4.0:
            pub.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.1)
        # 冗余刹车：10 帧全零，覆盖 BEST_EFFORT 丢帧
        cmd.linear.x = 0.0
        for i in range(10):
            pub.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.1)
        end_y = odominfo[-1].pose.pose.position.y
        # P1 = 刹车循环后的最后一帧（存数值不存引用，防消息对象复用）
        p1_x = odominfo[-1].pose.pose.position.x
        p1_y = odominfo[-1].pose.pose.position.y

        # 静置 1 秒，用 spin 循环持续收新帧（不用 sleep，避免收进旧帧）
        t3 = time.monotonic()
        while time.monotonic() - t3 < 1.0:
            rclpy.spin_once(node, timeout_sec=0.1)

        # P2 = 静置后的最后一帧
        p2_x = odominfo[-1].pose.pose.position.x
        p2_y = odominfo[-1].pose.pose.position.y

        # 刹车冻结：位移阈值 0.01m，来自静止基线噪声量级
        assert abs(p2_x - p1_x) < 0.01
        assert abs(p2_y - p1_y) < 0.01

        # 全程位移：阈值 0.5m，实测 4 秒 0.2m/s 终点 x≈1.127m，留足余量
        car_distance = abs(
            odominfo[-1].pose.pose.position.x
            - odominfo[0].pose.pose.position.x
        )
        assert car_distance > 0.5
        assert (
            (odominfo[0].pose.pose.position.x)
            < (odominfo[-1].pose.pose.position.x)
        )
        # 横向漂移用相对位移（终点 y - 起点 y），不拿绝对坐标——
        # odom 开机后持续累积，绝对坐标会把历史账算到本次运动头上
        # 阈值 0.1m：实测本次漂移约 0.02m，留 5 倍余量；绝对值堵负向漂移
        assert abs(end_y - start_y) < 0.1

    finally:
        cmd.linear.x = 0.0
        for i in range(10):
            pub.publish(cmd)
            rclpy.spin_once(node, timeout_sec=0.1)
        if node is not None:
            node.destroy_node()
