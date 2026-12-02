cd ~/ros2_ws
source install/setup.bash
for i in 1 2 3 4 5;do
    echo "=== 第 $i 次 ==="
    colcon test --packages-select my_robot_pkg >/dev/null 2>&1
    colcon test-result --verbose | grep "Summary:"
done
