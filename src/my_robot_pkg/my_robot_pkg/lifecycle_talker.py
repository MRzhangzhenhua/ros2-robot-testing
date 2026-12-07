import rclpy
from rclpy.lifecycle import LifecycleNode, TransitionCallbackReturn
from std_msgs.msg import String


class LifecycleTalker(LifecycleNode):
    """被测生命周期节点：按状态机发布 lifecycle_chatter 话题."""

    def __init__(self):
        super().__init__(
            'lifecycle_talker', enable_communication_interface=True,
        )
        self.publisher = None
        self.timer = None
        self.count = 0
        self.get_logger().info('LC_CREATED')

    def on_configure(self, state):
        self.declare_parameter('message', 'lifecycle')
        self.get_logger().info('LC_CONFIGURED')
        return TransitionCallbackReturn.SUCCESS

    def on_activate(self, state):
        self.publisher = self.create_publisher(String, 'lifecycle_chatter', 10)
        self.timer = self.create_timer(0.2, self._publish)
        self.get_logger().info('LC_ACTIVATED')
        return TransitionCallbackReturn.SUCCESS

    def on_deactivate(self, state):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        self.get_logger().info('LC_DEACTIVATED')
        return TransitionCallbackReturn.SUCCESS

    def on_cleanup(self, state):
        self.publisher = None
        self.get_logger().info('LC_CLEANED')
        return TransitionCallbackReturn.SUCCESS

    def _publish(self):
        msg = String()
        msg.data = f'lifecycle {self.count}'
        self.publisher.publish(msg)
        self.count += 1
        self.get_logger().info(f'PUB: {msg.data}')


def main(args=None):
    rclpy.init(args=args)
    node = LifecycleTalker()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
