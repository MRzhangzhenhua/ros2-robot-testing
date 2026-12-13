# LEAP ROS2 小车测试策略

版本：v1.0 ｜ 日期：2026-12-13 ｜ 作者：栀子花（导师秦曼陪跑）

## 1. 背景与目标

LEAP ROS2 二驱小车是服务机器人学习平台：上位机 Ubuntu 22.04 + ROS2 Humble，WiFi micro-ROS 连接底盘，话题包括 `/odom`、`/cmd_vel`、`/imu`、`/scan`、`/battery_state`。本项目用 23 道题完成从 pytest 基础到实机验收、工程化与面试作品集的闭环。

质量目标：

- 核心通信与运动功能 100% 覆盖，缺陷有证据、有登记、有复现路径。
- 实机测试全程架空，电源开关可立即断电，杜绝安全事故。
- 仿真与实机结论分清可信边界，不用仿真假一致冒充实机真值。
- 测试可重复：CI 跑稳定层，实机层手动打点，数据层用 rosbag 固化。

## 2. 测试分层

| 层级 | 测什么 | 工具与命令 | 代表章节 | 执行频率 | 准出证据 |
|---|---|---|---|---|---|
| 单元层 | 纯 Python 逻辑、状态机、参数化 | `/usr/bin/python3 -m pytest`、`unittest.mock.patch` | Q0、Q17 | 每次提交 | `5 passed, 1 xfailed` |
| 集成层 | 多节点协作、launch 启动、Service/Action 契约 | `ros2 launch`、`launch_testing`、`colcon test` | Q1–Q7 | 每次提交 | `25 tests, 0 failures` |
| 仿真层 | 运动误差、真值注入、故障注入、场景覆盖 | `gzserver`、`p3d` 插件、`/ground_truth` | Q8、Q9、Q15 | 每日/关键节点 | 连续帧判据、真值误差微米级 |
| 实机层 | 真实运动、链路健康、协议一致、失联保护、安全 | `ros2 topic hz/echo/pub`、`tc/netem`、`docker kill` | Q13–Q19 | 关键节点/手动打点 | 架空证据、人工判据、BUG 记录 |
| 数据层 | 真实数据资产化与回放影响 | `ros2 bag record/info/play` | Q5、Q19 | 按需 | 50s/5186 条 bag，回放驱动执行器 |

原则：越往上越真实、越慢、越稀缺。能用仿真回答的问题不占实机时间；涉及地面物理、失联安全、执行器行为的问题必须实机。

## 3. 准入与准出

准入标准：

- 代码已合入，`colcon build` 通过，`source install/setup.bash` 后话题可发现。
- 环境体检通过：ROS2 Humble、系统 Python pytest、Agent 容器在线、话题名与频率符合预期。
- 实机准入：小车架空、手在电源开关、电池电量充足、无人员在车轮半径内。

准出标准：

- CI 层 100% 通过，零 flaky（连续 3 轮同结果）。
- 实机层手动用例全部有证据：终端输出、视频/照片描述、数值记录至少两类。
- P0/P1 缺陷为 0；若存在 P1，必须登记复现步骤与规避方案。BUG-03 当前为 P1，准出时标注“受控放行/待固件修复”。
- 缺陷逃逸率目标小于 5%；严重缺陷必须可复现。

## 4. 风险与应对

| 风险 | 表现 | 应对策略 | 证据章节 |
|---|---|---|---|
| 实机安全风险 | 失联后轮子持续转、回放 `/cmd_vel` 导致动作 | 架空、手放电源开关、告警人工判据、BUG-03 登记 | Q18、Q19 |
| 仿真保真度风险 | 同一判据下仿真与实机结论不同 | 用真值注入与判据决定论，明确可信边界 | Q15 |
| QoS 不兼容 | CLI 能收，代码收不到 | 显式 BEST_EFFORT，查 `ros2 topic info -v` | Q13、Q5 |
| 弱网指标背离 | ping 惨烈但业务延迟只涨一点 | 三层指标同测：ICMP / odom hz / 应用层延迟 | Q16 |
| flaky 风险 | sleep 假设、共享状态、顺序依赖 | 事件同步、fixture 隔离、连续多轮验证 | Q7、Q10、Q11、Q22 |
| 工具误当被测对象 | 把 rosbag/mock 本身当测试目标 | 明确工具归位表：工具不测，测系统行为 | Q17、Q19 |

## 5. 度量指标

| 指标 | 目标 | 当前实测 |
|---|---|---|
| CI 用例通过率 | 100% | 27 tests 0 failures |
| 行覆盖率 | 至少 70%，并注明子进程未 trace 的边界 | CI 报告已生成，Q7 曾揭穿 69.93% 假象 |
| flaky 率 | 小于 1% | 关键套件连续 3–5 轮全绿 |
| 缺陷逃逸率 | 小于 5% | 4 条遗留缺陷全部有证据与章节映射 |
| 应用层延迟 | 弱网下可量化 | 114.7ms → 217.4ms |
| 里程误差 | 实机外部真值小于 2% | 1.08% |
| 数据资产 | 可回放、可核对 | 50.0316s / 5186 条 / 2.9 MiB |

## 6. 工具链与关键命令

```bash
source /opt/ros/humble/setup.bash
/usr/bin/python3 -m pytest
colcon test --event-handlers console_direct+
ros2 topic list
ros2 topic hz /odom
ros2 topic echo /odom --once
ros2 topic pub --rate 10 /cmd_vel geometry_msgs/msg/Twist '{linear: {x: 0.2}, angular: {z: 0.0}}'
ros2 bag record -o turn_stop_20261213 -t /odom /cmd_vel /imu
ros2 bag info turn_stop_20261213
ros2 bag play turn_stop_20261213
tc qdisc add dev wlp3s0 root netem delay 100ms loss 10%
tc qdisc del dev wlp3s0 root
```

注意：自动化中 `sudo` 必须写成 `sudo -n` 且 `check=True`；rosbag 回放 `/cmd_vel` 前必须架空小车。

## 7. 面试话术

> 我按风险把测试分成单元、集成、仿真、实机、数据五层。CI 跑稳定层，实机层用人工判据补软件不可观测的安全项，数据层用 rosbag 固化真实世界输入。准入看环境与架空安全，准出看通过率、覆盖率、flaky 率和 P0/P1 缺陷。我不会被单一指标骗到——Q16 的三层背离和 Q15 的判据决定论都说明，测试结论必须建立在正确的观察点和判据上。
