"""
Q6 · Lifecycle 节点状态机测试（Service Future 签收法 + Topic 副作用观察）.

范式：改状态走 change_state / get_state 两个服务（call_async → spin → result），
      验副作用（active 后发话题）用订阅观察法.
被测：lifecycle_talker 节点，四状态流转 unconfigured → inactive → active，
      再 deactivate 回 inactive、cleanup 回 unconfigured；active 时 0.2s 发一条话题.

强断言设计：每次状态转换都验双重证据 —— change_state 的 success + 再 get_state 的状态码，
            防止"服务端说收到但状态没变"的假绿.

场景覆盖：正常（configure/activate）、副作用（话题数据）、异常状态（deactivate 停发）、
          回退（cleanup）、时序资源（清理无残留）.
"""

import subprocess
import rclpy
import os
import signal
from lifecycle_msgs.msg import State, Transition
from lifecycle_msgs.srv import GetState, ChangeState
from std_msgs.msg import String
import pytest


@pytest.mark.smoke
def test_lifecycle_case1(tmp_path):
    log = tmp_path / "lifecycle.log"
    with open(log, "w") as f:
        p = subprocess.Popen(["ros2", "run", "my_robot_pkg", "lifecycle_talker"],
                             stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
        pgid = p.pid
        try:
            rclpy.init()
            node = rclpy.create_node("lifecycle_test_node")
            # GetState 客户端：全程用它查询当前状态码
            client = node.create_client(GetState, '/lifecycle_talker/get_state')
            assert client.wait_for_service(timeout_sec=5) is True

            # 起点断言：节点刚起来应停在 unconfigured
            future = client.call_async(GetState.Request())
            rclpy.spin_until_future_complete(node, future, timeout_sec=5)

            resp = future.result()
            assert resp is not None, "5 秒内没收到 get_state 响应"
            state_id = resp.current_state.id
            assert state_id == State.PRIMARY_STATE_UNCONFIGURED

            # ChangeState 客户端：所有状态转换都走它
            change_client = node.create_client(ChangeState, '/lifecycle_talker/change_state')
            # 第一步转换：configure → inactive
            change_req = ChangeState.Request()
            change_req.transition.id = Transition.TRANSITION_CONFIGURE
            change_future = change_client.call_async(change_req)
            rclpy.spin_until_future_complete(node, change_future, timeout_sec=5)
            change_req_result = change_future.result()
            assert change_req_result is not None, "5 秒内没收到 change_state 响应"
            # 证据1：服务端响应 success（只证明转换被接受）
            assert change_req_result.success is True
            # 证据2：再查状态，证明确实变成了 inactive（防假绿）
            state_future = client.call_async(GetState.Request())
            rclpy.spin_until_future_complete(node, state_future, timeout_sec=5)
            state_resp = state_future.result()
            assert state_resp is not None, "configure 后没收到状态响应"
            assert state_resp.current_state.id == State.PRIMARY_STATE_INACTIVE

            # 订阅必须在 activate 之前建好：DDS 发现要时间，建晚了收不到头几条
            received = []
            # 保留引用防止订阅对象被垃圾回收，否则回调不触发
            sub = node.create_subscription(  # noqa: F841
                String, 'lifecycle_chatter', lambda msg: received.append(msg.data), 10)
            rclpy.spin_once(node, timeout_sec=0.2)  # 让 DDS 完成发现

            # 第二步转换：activate → active
            change_req = ChangeState.Request()
            change_req.transition.id = Transition.TRANSITION_ACTIVATE
            change_future = change_client.call_async(change_req)
            rclpy.spin_until_future_complete(node, change_future, timeout_sec=5)
            change_resp = change_future.result()
            assert change_resp is not None, "activate 没收到响应"
            assert change_resp.success is True
            state_future = client.call_async(GetState.Request())
            rclpy.spin_until_future_complete(node, state_future, timeout_sec=5)
            state_resp = state_future.result()
            assert state_resp is not None, "active 后没收到状态响应"
            assert state_resp.current_state.id == State.PRIMARY_STATE_ACTIVE

            # 副作用观察：active 后应持续发话题
            # spin_until_future_complete 只驱动 Future，不会持续收话题，这里要单独 spin
            for i in range(10):
                rclpy.spin_once(node, timeout_sec=0.2)
            # 先证明有数据（all([]) 恒真，必须先验非空）
            assert len(received) > 0, "active 后没收到 lifecycle_chatter"
            # 再证明数据都是被测节点发的格式（防别的话题串进来的噪声）
            assert all(s.startswith("lifecycle ") for s in received)

            # 第三步转换：deactivate → inactive（同时应停止发话题）
            change_req = ChangeState.Request()
            change_req.transition.id = Transition.TRANSITION_DEACTIVATE
            deactive_future = change_client.call_async(change_req)
            rclpy.spin_until_future_complete(node, deactive_future, timeout_sec=5)
            change_req_result = deactive_future.result()
            assert change_req_result is not None, "5 秒内没收到 change_state 响应"
            assert change_req_result.success is True

            state_future = client.call_async(GetState.Request())
            rclpy.spin_until_future_complete(node, state_future, timeout_sec=5)
            state_resp = state_future.result()
            assert state_resp is not None, "configure 后没收到状态响应"
            assert state_resp.current_state.id == State.PRIMARY_STATE_INACTIVE

            # 验停发：DDS 里可能还有在途消息，直接断言 len==0 会 flaky
            # 标准套路：先收干净 → 清空 → 再观察 → 断言不再增长
            for _ in range(5):
                rclpy.spin_once(node, timeout_sec=0.2)
            received.clear()
            for _ in range(10):
                rclpy.spin_once(node, timeout_sec=0.2)
            assert len(received) == 0, "deactivate 后话题仍在发"

            # 第四步转换：cleanup → unconfigured，回到起点
            change_req = ChangeState.Request()
            change_req.transition.id = Transition.TRANSITION_CLEANUP
            clean_future = change_client.call_async(change_req)
            rclpy.spin_until_future_complete(node, clean_future, timeout_sec=5)
            change_req_result = clean_future.result()
            assert change_req_result is not None, "5 秒内没收到 change_state 响应"
            assert change_req_result.success is True

            state_future = client.call_async(GetState.Request())
            rclpy.spin_until_future_complete(node, state_future, timeout_sec=5)
            state_resp = state_future.result()
            assert state_resp is not None, "configure 后没收到状态响应"
            assert state_resp.current_state.id == State.PRIMARY_STATE_UNCONFIGURED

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
