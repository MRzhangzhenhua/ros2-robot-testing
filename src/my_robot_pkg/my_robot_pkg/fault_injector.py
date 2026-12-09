import random
import time

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from nav_msgs.msg import Odometry
from std_msgs.msg import String


class FaultInjector(Node):
    """
    故障注入器（Q9 被测产品）：订阅 odom_raw，按 mode 改写后发布 odom_faulty.

    模式：
      normal 原样转发；noise 加高斯噪声 sigma；delay 延迟 delay_sec 秒；
      drop 完全不转发；nan 把 x 置为 NaN；stale 把时间戳回拨 stale_sec 秒。
    诊断码发布到 fault_status：OK / SENSOR_TIMEOUT / INVALID_DATA。
    """

    def __init__(self):
        super().__init__("fault_injector")
        self.declare_parameter("mode", "normal")
        self.declare_parameter("noise_sigma", 0.05)
        self.declare_parameter("delay_sec", 0.5)
        self.declare_parameter("stale_sec", 5.0)

        self.mode = self.get_parameter("mode").value
        self.sigma = self.get_parameter("noise_sigma").value
        self.delay_sec = self.get_parameter("delay_sec").value
        self.stale_sec = self.get_parameter("stale_sec").value

        self.sub = self.create_subscription(
            Odometry, "odom_raw", self.on_odom, 10)
        self.pub = self.create_publisher(Odometry, "odom_faulty", 10)
        self.status_pub = self.create_publisher(String, "fault_status", 10)
        self.get_logger().info(
            f"fault_injector: mode={self.mode}, sigma={self.sigma}, "
            f"delay={self.delay_sec}, stale={self.stale_sec}")

    def on_odom(self, msg):
        # SIGTERM 清理时 signal handler 会先 shutdown context；若回调正在处理
        # 消息，此时 publish 会抛 RCLError。context 已关就安全退出。
        if not rclpy.ok():
            return
        if self.mode == "drop":
            self.status_pub.publish(String(data="SENSOR_TIMEOUT"))
            return

        out = Odometry()
        out.header = msg.header
        out.pose.pose.position.x = msg.pose.pose.position.x
        out.pose.pose.position.y = msg.pose.pose.position.y
        status = "OK"

        if self.mode == "noise":
            out.pose.pose.position.x += random.gauss(0.0, self.sigma)
            out.pose.pose.position.y += random.gauss(0.0, self.sigma)
        elif self.mode == "delay":
            time.sleep(self.delay_sec)
        elif self.mode == "nan":
            out.pose.pose.position.x = float("nan")
            status = "INVALID_DATA"
        elif self.mode == "stale":
            out.header.stamp.sec -= int(self.stale_sec)
            status = "SENSOR_TIMEOUT"

        # delay 模式在回调里 sleep，SIGTERM 可能在 sleep 期间关掉 context，
        # 醒来后再 publish 就会抛 RCLError——发布前再确认一次。
        if not rclpy.ok():
            return
        self.pub.publish(out)
        self.status_pub.publish(String(data=status))


def main(args=None):
    rclpy.init(args=args)
    node = FaultInjector()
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
