"""
Q4 · Action 动作测试（Future 签收法，两/三遍 spin）.

范式：Action —— send_goal → spin 收 goal_handle → get_result → spin 收 result.
与 Service 的区别：Action 有 feedback 流、可取消、目标可被拒绝，要多次 spin.
被测：move_server 提供 Fibonacci 动作（模拟移动 N 步）.
契约坑：接口名是 Fibonacci，但返回的是 1..N 递增序列而非真斐波那契数列.
场景：正常完成（验 accepted + feedback + result）、取消、被拒参数化、服务不可用.
"""

import os
import signal
import subprocess
import time

import pytest
import rclpy
from example_interfaces.action import Fibonacci
from rclpy.action import ActionClient
from rclpy.node import Node


@pytest.mark.smoke
def test_action_success(tmp_path):
    """正常完成：目标被接受 → 收到 feedback → 最终 result 是 1..5 递增序列."""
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

            # 第一遍 Future：发送目标，spin 拿到 goal_handle
            goal_future = client.send_goal_async(
                goal=Fibonacci.Goal(order=5), feedback_callback=on_feedback,
            )
            rclpy.spin_until_future_complete(
                node, goal_future, timeout_sec=5.0,
            )
            goal_handle = goal_future.result()
            assert goal_handle.accepted
            # 第二遍 Future：凭 goal_handle 取最终结果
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


@pytest.mark.regression
def test_action_cancel(tmp_path):
    """取消场景：目标执行中取消，验取消返回码 + 部分结果 + 日志 CANCELED 三处."""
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
            time.sleep(1.0)  # 让它先跑几步，取消才有"部分结果"可验
            # 第三遍 Future：取消请求（Action 独有）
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


@pytest.mark.regression
@pytest.mark.parametrize(
    "order", [-1, 0, 21],
)
def test_action_rejected(order, tmp_path):
    """非法参数化：-1/0/21 都应被拒，验 accepted=False + 日志 GOAL_REJECTED."""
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


@pytest.mark.regression
def test_action_unavailable():
    """异常状态：服务端不存在时 wait_for_server 应在超时后返回 False."""
    try:
        rclpy.init()
        node = Node("test_no_action")
        client = ActionClient(node, Fibonacci, "move_distance")
        assert client.wait_for_server(timeout_sec=2.0) is False
    finally:
        rclpy.shutdown()
