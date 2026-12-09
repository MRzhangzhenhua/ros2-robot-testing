"""
Q9 故障注入测试：delay / drop 两种注入的观察与断言.

说明：本文件为测试代码。导师只提供被测产品节点（odom_source.py /
fault_injector.py）与概念纠偏，测试用例由学习者亲手编写、亲手运行.
"""
import os
import signal
import subprocess
import time

import rclpy
from nav_msgs.msg import Odometry
from std_msgs.msg import String
import pytest


@pytest.mark.slow
def test_insertErro_case1():
    """
    Delay 模式：到达时刻 − 消息携带时间戳，显著大于 normal 基线.

    观察点不是「值差」——delay 下值和 stamp 都没变，值差恒为 0 会假绿；
    真正的证据是「消息迟到了多久」.
    """
    try:
        rclpy.init()
        node = rclpy.create_node('q9_delay_test_node')

        # 数据源：10Hz 持续发 /odom_raw，不依赖 Gazebo
        odom_source = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "odom_source"],
            start_new_session=True)
        time.sleep(2)
        odom_source_id = odom_source.pid

        # 注入器：delay 模式，每条消息 sleep(0.5) 后转发
        fault_injector = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "fault_injector",
             "--ros-args", "-p", "mode:=delay", "-p", "delay_sec:=0.5"],
            start_new_session=True)
        time.sleep(2)
        fault_injector_id = fault_injector.pid

        delays = []

        def on_dom_fault(msg):
            # 回调触发的瞬间就是「消息到达测试端」的时刻，取这里才准。
            # 必须用同源的 ROS 系统时钟：数据源打 stamp 用 get_clock().now()，
            # 这里也用它，相减才是真实延迟；time.monotonic() 基准不同会算出垃圾值。
            recv_ns = node.get_clock().now().nanoseconds
            stamp = msg.header.stamp
            msg_ns = stamp.sec * 1_000_000_000 + stamp.nanosec
            delays.append((recv_ns - msg_ns) / 1e9)

        # 订阅变量留引用，防止被 GC 回收后回调不再触发（Q8 的 F841 同类）
        odom_faulty_sub = node.create_subscription(  # noqa: F841
            Odometry, 'odom_faulty', on_dom_fault, 10)

        i = 0
        # 攒够 5 个样本即可，上限 150 次防话题断了死循环
        while len(delays) < 5 and i < 150:
            rclpy.spin_once(node, timeout_sec=0.1)
            i += 1

        print("延迟样本:", delays)
        assert len(delays) >= 5, f"只收到 {len(delays)} 条，检查注入器是否在发"
        # 阈值 0.4 不是「等于注入值 0.5」：实测 1.4 秒（0.5 注入 + 队列积压），
        # 这里只要求「相对 normal 基线（≈0.002 秒）有显著增大」，不写死数值。
        assert min(delays) > 0.4

    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
        for proc, pid in ((odom_source, odom_source_id),
                          (fault_injector, fault_injector_id)):
            if pid is None:
                continue
            try:
                os.killpg(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(pid, signal.SIGKILL)
                proc.wait()


@pytest.mark.slow
def test_drop_detected():
    """
    Drop 模式：三方证据——原始流照常 / 故障流静默 / 诊断码报警.

    观察点又换了一个维度：drop 下 odom_faulty 一条都不发，
    所以看的是「有没有消息」+「诊断码说了什么」，而不是值差或时间差.
    只验「收不到故障流」不够——话题名写错、注入器没起来也会收不到；
    必须同时验原始流在发、诊断码报 SENSOR_TIMEOUT，才能证明是主动丢弃.
    """
    node = None
    odom_source = None
    fault_injector = None
    odom_source_id = None
    fault_injector_id = None

    try:
        # 同一进程内两条用例连续跑，先确认上下文可用再 init，避免二次 init 报错
        if not rclpy.ok():
            rclpy.init()
        node = rclpy.create_node('q9_drop_test_node')

        # 数据源：10Hz 持续发 /odom_raw，全程不停——它是「静默证据」的前提
        odom_source = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "odom_source"],
            start_new_session=True)
        odom_source_id = odom_source.pid
        time.sleep(2)  # 等 DDS 发现完成（Q7 bag_replay --delay 的教训）

        # 注入器：drop 模式——收到 odom_raw 只发 SENSOR_TIMEOUT，不转发 odom_faulty
        fault_injector = subprocess.Popen(
            ["ros2", "run", "my_robot_pkg", "fault_injector",
             "--ros-args", "-p", "mode:=drop"],
            start_new_session=True)
        fault_injector_id = fault_injector.pid
        time.sleep(2)

        # 三路观察点，缺一不可
        raw_xs = []       # /odom_raw：原始流，证明数据源活着、链路正常
        faulty_xs = []    # /odom_faulty：故障流，期望全程 0 条（静默）
        statuses = []     # /fault_status：诊断码，期望 SENSOR_TIMEOUT（报警）

        def on_raw(msg):
            raw_xs.append(msg.pose.pose.position.x)

        def on_faulty(msg):
            faulty_xs.append(msg.pose.pose.position.x)

        def on_status(msg):
            # String 消息只有一个字段 data，类型就是 str，直接 append 即可
            statuses.append(msg.data)

        # 订阅变量留引用防 GC；回调里只做 append，不干重活
        raw_sub = node.create_subscription(  # noqa: F841
            Odometry, 'odom_raw', on_raw, 10)
        faulty_sub = node.create_subscription(  # noqa: F841
            Odometry, 'odom_faulty', on_faulty, 10)
        status_sub = node.create_subscription(  # noqa: F841
            String, 'fault_status', on_status, 10)

        # 2 秒时间窗口：monotonic 只量「过了多久」，不与消息 stamp 相减
        # （避开上次把 monotonic 和 ROS stamp 混用的坑）
        t0 = time.monotonic()
        while time.monotonic() - t0 < 2.0:
            rclpy.spin_once(node, timeout_sec=0.1)

        # 先观察三路数据形态
        print("raw 条数:", len(raw_xs))
        print("faulty 条数:", len(faulty_xs))
        print("status 集合:", set(statuses))

        # 三条强断言：三方交叉印证，证明「是主动丢弃」而非「链路挂了」
        assert len(raw_xs) > 0, "原始流无数据——链路本身有问题，静默证据无效"
        assert len(faulty_xs) == 0, f"drop 模式下仍收到 {len(faulty_xs)} 条故障流"
        assert "SENSOR_TIMEOUT" in statuses, f"诊断码未报警，实际={set(statuses)}"

    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
        for proc, pid in ((odom_source, odom_source_id),
                          (fault_injector, fault_injector_id)):
            if pid is None:
                continue
            try:
                os.killpg(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(pid, signal.SIGKILL)
                proc.wait()
