import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from nav_msgs.msg import Odometry


class OdomSource(Node):
    """
    健康里程计数据源（Q9 测试环境）：匀速直线运动，x = speed * t.

    不依赖 Gazebo，纯 ROS2 节点，测试启动快、可重复，适合做注入基线.
    """

    def __init__(self):
        super().__init__("odom_source")
        self.declare_parameter("speed", 0.2)
        self.declare_parameter("rate", 10.0)
        self.speed = self.get_parameter("speed").value
        rate = self.get_parameter("rate").value

        self.pub = self.create_publisher(Odometry, "odom_raw", 10)
        self.start = self.get_clock().now()
        self.timer = self.create_timer(1.0 / rate, self.tick)
        self.get_logger().info(f"odom_source: speed={self.speed}, rate={rate}")

    def tick(self):
        elapsed = (self.get_clock().now() - self.start).nanoseconds / 1e9
        msg = Odometry()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "odom"
        msg.child_frame_id = "base_link"
        msg.pose.pose.position.x = self.speed * elapsed
        self.pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = OdomSource()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        # SIGINT（Ctrl+C）与 SIGTERM（killpg）都会让 spin 抛异常，
        # 接住它们才能正常走 finally，不留 stderr traceback。
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
