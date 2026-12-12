"""Q15 测试专用 launch：turtlebot3_world + ground truth 真值话题。

与官方 turtlebot3_world.launch.py 的唯一区别：spawn 的模型文件换成
models/turtlebot3_burger_p3d.sdf —— 它在官方模型基础上只多挂了一个
libgazebo_ros_p3d.so 插件，发布 /ground_truth (nav_msgs/Odometry)。
被测行为（diff_drive 参数、轮距、传感器）一个字未改，符合黑盒原则。

用法：
    export TURTLEBOT3_MODEL=burger
    source /opt/ros/humble/setup.bash
    ros2 launch my_robot_pkg turtlebot3_world_gt.launch.py
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    pkg_gazebo_ros = get_package_share_directory('gazebo_ros')
    tb3_gazebo = get_package_share_directory('turtlebot3_gazebo')
    our_pkg = get_package_share_directory('my_robot_pkg')

    use_sim_time = LaunchConfiguration('use_sim_time', default='true')
    x_pose = LaunchConfiguration('x_pose', default='-2.0')
    y_pose = LaunchConfiguration('y_pose', default='-0.5')

    world = os.path.join(tb3_gazebo, 'worlds', 'turtlebot3_world.world')
    # 关键：模型文件指向我们带 p3d 插件的副本
    model_with_gt = os.path.join(
        our_pkg, 'models', 'turtlebot3_burger_p3d.sdf'
    )

    gzserver_cmd = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_gazebo_ros, 'launch', 'gzserver.launch.py')
        ),
        launch_arguments={'world': world}.items(),
    )

    gzclient_cmd = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_gazebo_ros, 'launch', 'gzclient.launch.py')
        )
    )

    robot_state_publisher_cmd = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                tb3_gazebo, 'launch', 'robot_state_publisher.launch.py'
            )
        ),
        launch_arguments={'use_sim_time': use_sim_time}.items(),
    )

    # 直接写 spawn 节点，指向带 p3d 的模型副本（不用官方 spawn launch）
    from launch_ros.actions import Node

    spawn_with_gt = Node(
        package='gazebo_ros',
        executable='spawn_entity.py',
        arguments=[
            '-entity', 'burger',
            '-file', model_with_gt,
            '-x', x_pose,
            '-y', y_pose,
            '-z', '0.01',
        ],
        output='screen',
    )

    ld = LaunchDescription()
    ld.add_action(gzserver_cmd)
    ld.add_action(gzclient_cmd)
    ld.add_action(robot_state_publisher_cmd)
    ld.add_action(spawn_with_gt)
    return ld
