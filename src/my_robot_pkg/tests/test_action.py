import os
import signal
import subprocess
import time

import pytest
import rclpy
from example_interfaces.action import Fibonacci
from rclpy.action import ActionClient
from rclpy.node import Node


def test_action_success(tmp_path):
    log = tmp_path / "action.log"
    with open(log, "w") as f:
        p = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "move_server"],
            stdout=f, stderr=subprocess.STDOUT, start_new_session=True,
        )
        pgid = p.pid

        try:
            rclpy.init()
            node = Node("test_action_node")
            client = ActionClient(node, Fibonacci, "move_distance")
            assert client.wait_for_server(timeout_sec=5.0), \
                "move server is not ready"
            feedbacks = []

            def on_feedback(msg):
                feedbacks.append(list(msg.feedback.sequence))

            goal_future = client.send_goal_async(
                goal=Fibonacci.Goal(order=5), feedback_callback=on_feedback,
            )
            rclpy.spin_until_future_complete(
                node, goal_future, timeout_sec=5.0,
            )
            goal_handle = goal_future.result()
            assert goal_handle.accepted
            result_future = goal_handle.get_result_async()
            rclpy.spin_until_future_complete(
                node, result_future, timeout_sec=5.0,
            )
            result = result_future.result().result
            assert list(result.sequence) == [1, 2, 3, 4, 5]
            assert feedbacks[-1] == [1, 2, 3, 4, 5]
        finally:
            os.killpg(pgid, signal.SIGTERM)
            dead_line = time.time() + 6
            while time.time() < dead_line:
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.02)
            rclpy.shutdown()


def test_action_cancel(tmp_path):
    log = tmp_path / "action.log"
    with open(log, "w") as f:
        p = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "move_server"],
            stdout=f, stderr=subprocess.STDOUT, start_new_session=True,
        )
        pgid = p.pid

        try:
            rclpy.init()
            node = Node("test_action_node")
            client = ActionClient(node, Fibonacci, "move_distance")
            assert client.wait_for_server(timeout_sec=5.0), \
                "move server is not ready"
            feedbacks = []

            def on_feedback(msg):
                feedbacks.append(list(msg.feedback.sequence))

            goal_future = client.send_goal_async(
                goal=Fibonacci.Goal(order=10), feedback_callback=on_feedback,
            )
            rclpy.spin_until_future_complete(
                node, goal_future, timeout_sec=5.0,
            )
            goal_handle = goal_future.result()
            assert goal_handle.accepted
            time.sleep(1.0)
            cancel_future = goal_handle.cancel_goal_async()
            rclpy.spin_until_future_complete(
                node, cancel_future, timeout_sec=5.0,
            )
            cancel_response = cancel_future.result()
            assert cancel_response.return_code == 0
            result_future = goal_handle.get_result_async()
            rclpy.spin_until_future_complete(
                node, result_future, timeout_sec=5.0,
            )
            result = result_future.result().result
            partial = list(result.sequence)
            assert 0 < len(partial) < 10
            assert "CANCELED" in (tmp_path / "action.log").read_text()
        finally:
            os.killpg(pgid, signal.SIGTERM)
            dead_line = time.time() + 6
            while time.time() < dead_line:
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.02)
            rclpy.shutdown()


@pytest.mark.parametrize(
    "order", [-1, 0, 21],
)
def test_action_rejected(order, tmp_path):
    log = tmp_path / "action.log"
    with open(log, "w") as f:
        p = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "move_server"],
            stdout=f, stderr=subprocess.STDOUT, start_new_session=True,
        )
        pgid = p.pid

        try:
            rclpy.init()
            node = Node("test_action_node")
            client = ActionClient(node, Fibonacci, "move_distance")
            assert client.wait_for_server(timeout_sec=5.0), \
                "move server is not ready"
            goal_future = client.send_goal_async(
                goal=Fibonacci.Goal(order=order),
            )
            rclpy.spin_until_future_complete(
                node, goal_future, timeout_sec=5.0,
            )
            goal_handle = goal_future.result()
            assert goal_handle.accepted is False
            assert "GOAL_REJECTED" in (tmp_path / "action.log").read_text()
        finally:
            os.killpg(pgid, signal.SIGTERM)
            dead_line = time.time() + 6
            while time.time() < dead_line:
                try:
                    os.killpg(pgid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.02)
            rclpy.shutdown()


def test_action_unavailable():
    try:
        rclpy.init()
        node = Node("test_no_action")
        client = ActionClient(node, Fibonacci, "move_distance")
        assert client.wait_for_server(timeout_sec=2.0) is False
    finally:
        rclpy.shutdown()
