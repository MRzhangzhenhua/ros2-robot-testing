"""Q4 被测服务：模拟「移动 N 步」的 action server，带反馈与取消."""

import time

import rclpy
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from example_interfaces.action import Fibonacci

STEP_SECONDS = 0.3
MAX_STEPS = 20


class MoveServer(Node):
    def __init__(self):
        super().__init__("move_server")
        self._goal_handle = None
        self._server = ActionServer(
            self,
            Fibonacci,
            "move_distance",
            execute_callback=self.execute_callback,
            goal_callback=self.goal_callback,
            cancel_callback=self.cancel_callback,
        )
        self.get_logger().info("move_server ready on /move_distance")

    def goal_callback(self, goal_request):
        steps = goal_request.order
        if steps <= 0 or steps > MAX_STEPS:
            self.get_logger().error(
                f"GOAL_REJECTED out-of-range: order={steps}"
            )
            return GoalResponse.REJECT
        self.get_logger().info(f"GOAL_ACCEPTED order={steps}")
        return GoalResponse.ACCEPT

    def cancel_callback(self, goal_handle):
        self.get_logger().warn("CANCEL_ACCEPTED")
        return CancelResponse.ACCEPT

    def execute_callback(self, goal_handle):
        target = goal_handle.request.order
        done = []
        for step in range(1, target + 1):
            if goal_handle.is_cancel_requested:
                goal_handle.canceled()
                self.get_logger().warn(
                    f"CANCELED at step={step - 1} of {target}"
                )
                result = Fibonacci.Result()
                result.sequence = done
                return result

            time.sleep(STEP_SECONDS)
            done.append(step)
            feedback = Fibonacci.Feedback()
            feedback.sequence = list(done)
            goal_handle.publish_feedback(feedback)
            self.get_logger().info(f"FEEDBACK step={step} of {target}")

        goal_handle.succeed()
        self.get_logger().info(f"SUCCEEDED sequence={done}")
        result = Fibonacci.Result()
        result.sequence = done
        return result


def main(args=None):
    rclpy.init(args=args)
    node = MoveServer()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    try:
        executor.spin()
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown()
