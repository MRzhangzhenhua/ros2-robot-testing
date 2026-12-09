"""
Q6 · TF 静态坐标变换测试（Topic 观察法变体）.

范式：TF 本质是订阅 /tf_static 的观察法 —— TransformListener 订阅后填 Buffer，
      测试再从 Buffer 查变换，不主动发请求.
被测：static_transform_publisher 发布 base_link → laser 的静态变换 (0.1, 0, 0.2).
三类场景：正常（正向 x/y/z）、边界（逆向查询自动取负）、非法（查不存在的 frame 抛异常）.

关键坑位：
1. Buffer 第一次查会抛异常（数据还没到），必须 spin + 重试，不能查一次就断言；
2. listener 必须用变量接住，否则被 GC 回收，数据永远进不了 Buffer；
3. 清理用 p.wait(timeout=5) 而非信号 0 轮询 —— 后者会被僵尸进程骗（僵尸仍"存在"）.
"""

import subprocess
import pytest
import rclpy
from tf2_ros import Buffer, TransformListener, LookupException
import os
import signal
from rclpy.time import Time


@pytest.mark.smoke
def test_static_transform(tmp_path):
    log = tmp_path / "tf_log.log"
    with open(log, "w") as f:
        # 新式参数格式：--x/--y/--z/--frame-id/--child-frame-id（旧位置参数本版不识别）
        p = subprocess.Popen(
            ["ros2", "run", "tf2_ros", "static_transform_publisher",
             "--x", "0.1", "--y", "0", "--z", "0.2",
             "--frame-id", "base_link", "--child-frame-id", "laser"],
            stdout=f, stderr=subprocess.STDOUT, start_new_session=True,
        )
        pgid = p.pid
        try:
            rclpy.init()
            node = rclpy.create_node('tf_test_node')
            buffer = Buffer()
            # 接住返回值防止监听器被垃圾回收，否则 Buffer 永远收不到 TF 数据
            listener = TransformListener(buffer, node)  # noqa: F841
            t = None
            # TF 数据异步到达，第一次查通常抛异常；spin + 重试直到查到
            for i in range(0, 10):
                rclpy.spin_once(node, timeout_sec=0.5)
                try:
                    t = buffer.lookup_transform('base_link', 'laser', Time())
                    break
                except Exception:
                    continue
            # 哨兵断言：查不到时给清晰失败，而不是 UnboundLocalError
            assert t is not None
            # 正常场景：正向三轴数值，浮点容差比较（不只看单一证据）
            assert abs(t.transform.translation.x - 0.1) < 0.01
            assert abs(t.transform.translation.y - 0.0) < 0.01
            assert abs(t.transform.translation.z - 0.2) < 0.01
            # 边界场景：反向查询，Buffer 自动求逆（平移取负）
            t_inv = buffer.lookup_transform('laser', 'base_link', Time())
            assert abs(t_inv.transform.translation.x + 0.1) < 0.01
            assert abs(t_inv.transform.translation.y - 0.0) < 0.01
            assert abs(t_inv.transform.translation.z + 0.2) < 0.01
            # 非法场景：查从未发布的 frame 应抛 LookupException（异常断言用 pytest.raises）
            with pytest.raises(LookupException):
                buffer.lookup_transform('base_link', 'no_such_frame', Time())

        finally:
            try:
                os.killpg(pgid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(pgid, signal.SIGKILL)
                p.wait()
                raise AssertionError("static_transform_publisher 未在 5 秒内退出")
