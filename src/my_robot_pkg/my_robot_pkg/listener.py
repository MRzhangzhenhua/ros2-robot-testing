import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class Listener(Node):
    def __init__(self):
        super().__init__("listener")
        self.count = 0
        self.sub = self.create_subscription(
            String, "chatter", self.on_msg, 10)

    def on_msg(self, msg):
        self.count += 1
        # 注意：rclpy 的 logger 输出到 stderr，测试抓日志时要合并 stderr
        self.get_logger().info(f"recv #{self.count}: {msg.data}")


def main(args=None):
    rclpy.init(args=args)
    node = Listener()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        # SIGINT（launch 关节点 / Ctrl+C）时 spin 抛 KeyboardInterrupt，
        # 接住它让 main 正常返回 exit 0，而不是被信号终止成 exit -2。
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
