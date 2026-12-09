import pytest
import launch
import launch_ros.actions
import launch_testing.actions
import launch_testing.markers
import unittest
import launch_testing.asserts


@pytest.mark.slow
@pytest.mark.launch_test
@launch_testing.markers.keep_alive
def generate_test_description():
    return launch.LaunchDescription([
        launch_ros.actions.Node(package="my_robot_pkg", executable="talker"),
        launch_ros.actions.Node(package="my_robot_pkg", executable="listener"),
        launch_testing.actions.ReadyToTest(),
    ])


class TestTalkerOutput(unittest.TestCase):
    def test_pub_log(self, proc_output):
        proc_output.assertWaitFor("pub:", timeout=10)
        proc_output.assertWaitFor("recv #", timeout=10)


@launch_testing.post_shutdown_test()
class TestShutdown(unittest.TestCase):
    def test_exit_codes(self, proc_info):
        launch_testing.asserts.assertExitCodes(proc_info)
