import os

from setuptools import find_packages, setup

package_name = 'my_robot_pkg'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'),
            [
                os.path.join('launch', 'talker_listener.launch.py'),
                os.path.join('launch', 'turtlebot3_world_gt.launch.py'),
            ]),
        (os.path.join('share', package_name, 'models'),
            [os.path.join('models', 'turtlebot3_burger_p3d.sdf')]),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='zzh',
    maintainer_email='zzh@todo.todo',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
            'pytest-cov',
        ],
    },
    entry_points={
        'console_scripts': [
            'talker = my_robot_pkg.talker:main',
            'listener = my_robot_pkg.listener:main',
            'add_server = my_robot_pkg.add_server:main',
            'move_server = my_robot_pkg.move_server:main',
            'lifecycle_talker = my_robot_pkg.lifecycle_talker:main',
            'odom_source = my_robot_pkg.odom_source:main',
            'fault_injector = my_robot_pkg.fault_injector:main',
        ],
    },
)
