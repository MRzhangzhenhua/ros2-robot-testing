import pytest
import rclpy


@pytest.fixture(scope="session")
def ros_context():
    rclpy.init()
    yield
    if rclpy.ok():
        rclpy.shutdown()