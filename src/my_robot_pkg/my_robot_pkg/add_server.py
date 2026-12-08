"""Q3 被测服务：带业务边界校验的加法 service."""

import rclpy
from rclpy.node import Node
from example_interfaces.srv import AddTwoInts

MAX_ABS = 1000


class AddServer(Node):
    def __init__(self):
        super().__init__("add_server")
        self.srv = self.create_service(
            AddTwoInts, "add_ints", self.handle_add
        )
        self.get_logger().info("add_server ready on /add_ints")

    def handle_add(self, request, response):
        a, b = request.a, request.b
        self.get_logger().info(f"request: a={a}, b={b}")
        if abs(a) > MAX_ABS or abs(b) > MAX_ABS:
            response.sum = 0
            self.get_logger().error(
                f"REJECTED out-of-range: a={a}, b={b}"
            )
        else:
            response.sum = a + b
            self.get_logger().info(f"sum={response.sum}")
        return response


def main(args=None):
    rclpy.init(args=args)
    node = AddServer()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()
