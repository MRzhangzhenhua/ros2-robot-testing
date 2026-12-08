from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    """同时拉起 talker 与 listener 两个节点，供 launch 与 rosbag 测试使用."""
    return LaunchDescription([
        Node(
            package="my_robot_pkg",
            executable="talker",
            name="talker",
            parameters=[{"message": "bag", "publish_rate": 5.0}],
        ),
        Node(
            package="my_robot_pkg",
            executable="listener",
            name="listener",
        ),
    ])
