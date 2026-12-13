# LEAP ROS2 机器人测试作品集

[![AutoTestAction](https://github.com/MRzhangzhenhua/ros2-robot-testing/actions/workflows/test.yml/badge.svg)](https://github.com/MRzhangzhenhua/ros2-robot-testing/actions/workflows/test.yml)

本项目记录从 pytest 基础到 ROS2 实机测试的完整闭环：23 道问题、5 篇代表作、4 条真实缺陷、1 份实机数据资产。环境为 Ubuntu 22.04 + ROS2 Humble，小车通过 WiFi micro-ROS 与上位机通信。

## 仓库结构

```text
.
├── src/my_robot_pkg/            节点源码与 pytest 用例
│   └── tests/                   Q1–Q22 测试代码
├── tools/                       手动探测与工具脚本
├── data_bags/turn_stop_20261213 Q19 实机 rosbag 数据资产
├── docs/
│   ├── test-strategy.md          Q20 测试策略
│   ├── bug-analysis/             Q21 缺陷闭环记录
│   └── portfolio/STAR_故事.md    Q23 面试故事
├── .github/workflows/test.yml    CI 流水线
└── report.html                   测试报告示例
```

## 跑测试

```bash
source /opt/ros/humble/setup.bash
/usr/bin/python3 -m pytest src/my_robot_pkg/tests -q
colcon test --event-handlers console_direct+
```

CI 常态化跑稳定层；Gazebo 与实机相关用例按 marker 分层，本地按需跑。自动化中的 sudo 一律用 `sudo -n` 且 `check=True`。

## 五篇代表作

1. Q15 判据决定论：真值注入 + 连续帧判停，揭穿分辨率内假一致。
2. Q16 弱网三层背离：ping RTT ×18、odom hz 跌 3.9%、应用层延迟 +102.7ms。
3. Q17 状态机缺陷闭环：超时无回退，xPASS 可追踪。
4. Q18 自动注入 + 人工判据：BUG-03 第五次实证，P1 安全缺陷。
5. Q19 实机数据资产化：50s / 5186 条 bag，回放 `/cmd_vel` 轮子动且架空。

## 关键实测数据

- 里程误差 1.08%，往返闭环 0.83%，正反对称差 2.42%。
- 急停响应：Q14 速度归零 0.1407s vs Q15 连续 3 帧 0.2296s。
- 弱网应用层延迟中位数 114.7ms → 217.4ms。
- rosbag：`/odom` 2498 条约 50Hz，`/imu` 2493 条，`/cmd_vel` 195 条。

## 遗留缺陷

BUG-03 失联保护缺失（P1 安全，无 watchdog）、BUG-04 IMU 静态 yaw 漂移 0.50°/s、BUG-01 SLAM 建图糊、BUG-02 IMU 角速度字段待复核。详见 `docs/bug-analysis/缺陷闭环记录.md`。

安全提示：任何实机回放或故障注入前，小车必须架空，手放电源开关。
