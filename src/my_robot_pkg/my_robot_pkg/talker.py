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
    finally:
        node.destroy_node()
        rclpy.shutdown()
