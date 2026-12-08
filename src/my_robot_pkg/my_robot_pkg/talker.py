import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class Talker(Node):
    def __init__(self):
        super().__init__("talker")

        # Q2: 把话题名、频率、消息前缀改成运行时参数
        self.declare_parameter("topic_name", "chatter")
        self.declare_parameter("publish_rate", 1.0)
        self.declare_parameter("message", "hello")

        topic = self.get_parameter("topic_name").value
        rate = self.get_parameter("publish_rate").value
        self.msg_text = self.get_parameter("message").value

        self.pub = self.create_publisher(String, topic, 10)
        self.count = 0
        self.timer = self.create_timer(1.0 / rate, self.tick)
        self.get_logger().info(
            f"params: topic={topic}, rate={rate}, msg={self.msg_text}"
        )

    def tick(self):
        msg = String()
        msg.data = f"{self.msg_text} {self.count}"
        self.pub.publish(msg)
        self.get_logger().info(f"pub: {msg.data}")
        self.count += 1


def main(args=None):
    rclpy.init(args=args)
    node = Talker()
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
