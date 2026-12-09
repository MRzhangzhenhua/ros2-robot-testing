"""
Q6 · Lifecycle 非法跳级测试（揭穿框架真实行为）.

场景：从 unconfigured 直接发 ACTIVATE（跳过 configure），期望系统拒绝.

重要发现（本用例的价值所在）：
ROS2 Humble 的 LifecycleNode 对非法跳级不是"优雅返回 success=False"，
而是服务端状态机抛 RCLError 且未捕获 → 服务不回响应 → 节点进程崩溃退出.
因果链：node.py:326 trigger_transition_by_id 抛异常 → __on_change_state 无 try/except
       → executor 的 _spin_once_impl 重新抛出 → rclpy.spin 冒泡 → 进程退出.

因此断言不验 success（拿不到响应），而验两个真实观察点：
1. 日志里有状态机拒绝的 WARN 记录；
2. 节点进程确实异常退出（退出码非 0）.

这是"测试揭穿框架文档未写清行为"的典型案例 —— 用例绿不代表系统正确，
它如实记录了缺陷行为，应作为 bug 报给开发.
"""

import subprocess
import rclpy
import os
import signal
from lifecycle_msgs.msg import State, Transition
from lifecycle_msgs.srv import GetState, ChangeState
import pytest


@pytest.mark.regression
def test_lifecycle_illegal(tmp_path):
    log = tmp_path / "lifecycle.log"
    with open(log, "w") as f:
        p = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "lifecycle_talker",
             "--ros-args", "-r", "__node:=lifecycle_talker_illegal"],
            stdout=f, stderr=subprocess.STDOUT, start_new_session=True,
        )
        pgid = p.pid
        try:
            rclpy.init()
            node = rclpy.create_node("lifecycle_test_node")
            client = node.create_client(GetState, '/lifecycle_talker_illegal/get_state')
            assert client.wait_for_service(timeout_sec=5) is True

            future = client.call_async(GetState.Request())
            rclpy.spin_until_future_complete(node, future, timeout_sec=5)

            resp = future.result()
            assert resp is not None, "5 秒内没收到 get_state 响应"
            state_id = resp.current_state.id
            assert state_id == State.PRIMARY_STATE_UNCONFIGURED
            change_client = node.create_client(
                ChangeState, '/lifecycle_talker_illegal/change_state')

            # 非法跳级：unconfigured 直接 ACTIVATE，跳过 configure
            change_req = ChangeState.Request()
            change_req.transition.id = Transition.TRANSITION_ACTIVATE
            change_future = change_client.call_async(change_req)
            # 注意：这里拿不到正常响应 —— 服务端抛异常不回话，result() 会是 None
            rclpy.spin_until_future_complete(node, change_future, timeout_sec=5)
            # 证据1：日志里有状态机拒绝的 WARN（"No transition matching ... unconfigured"）
            log_text = log.read_text()
            assert "unconfigured" in log_text.lower(), "日志里没有状态机拒绝跳级的记录"
            # 证据2：异常冒泡导致节点进程崩溃，退出码非 0（正常退出是 0）
            exit_code = p.wait(timeout=5)
            assert exit_code != 0, f"节点应该因非法跳级异常退出，实际退出码 {exit_code}"

        finally:
            node.destroy_node()
            rclpy.shutdown()
            try:
                os.killpg(pgid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(pgid, signal.SIGKILL)
                p.wait()
                raise AssertionError("lifecycle_talker 未在 5 秒内退出")
