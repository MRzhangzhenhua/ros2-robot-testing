# ROS2 机器人测试学习项目

[![AutoTestAction](https://github.com/MRzhangzhenhua/ros2-robot-testing/actions/workflows/test.yml/badge.svg)](https://github.com/MRzhangzhenhua/ros2-robot-testing/actions/workflows/test.yml)

本项目记录 ROS2 测试工程师成长路线：从 pytest 基础到 ROS2 四大通信范式、Gazebo 仿真、CI/CD 工程化。

## 测试分层
- **CI 常态化跑**：27 条单元 / 协议 / lint 测试（不挑环境）/
- **本地单独跑**：2 条 Gazebo 仿真测试（打 `gazebo` marker，CI 跳过）

## 技术栈
ROS2 Humble · pytest · pytest-cov · GitHub Actions · Gazebo Classic
