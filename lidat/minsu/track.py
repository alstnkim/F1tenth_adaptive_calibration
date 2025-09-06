#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from visualization_msgs.msg import Marker
from geometry_msgs.msg import PoseStamped
import math
import csv
import atexit
from std_msgs.msg import Bool
import argparse
import subprocess
import signal
import sys

class Saving_Track_NODE(Node):
    def __init__(self):
        super().__init__('pure_pursuit_error_node')

        self.file_path = './log/track.txt'
        self.file = open(self.file_path, 'w')
        self.lab = 1  # Lab 카운트

        # /pf/viz/inferred_pose 토픽 구독
        self.pose_subscriber = self.create_subscription(
            PoseStamped,
            '/pf/viz/inferred_pose',
            self.pose_callback,
            10
        )
        
        self.timer_ = self.create_timer(0.04, self.timer_callback)
        self.pp_state = False
        self.pp_state_subscriber = self.create_subscription(
            Bool,
            '/pure_pursuit/state',
            self.pp_state_callback,
            10
        )
        
        # 초기 값 설정
        self.current_particle = None
        self.state = False

        # 종료 시 CSV 파일 저장
        atexit.register(self.save_to_csv)

        # Ctrl + Z 핸들러 등록
        signal.signal(signal.SIGTSTP, self.handle_sigtstp)

        self.get_logger().info("Saving_Track_NODE has been started.")

    def pp_state_callback(self, msg: Bool):
        self.pp_state = msg.data

    def pose_callback(self, msg):
        self.current_particle = msg.pose.position
      
    def timer_callback(self):
        if self.current_particle is not None:
            x_car = self.current_particle.x
            y_car = self.current_particle.y
            self.save_position_to_file(x_car,y_car)

    def handle_sigtstp(self, signum, frame):
        """ Ctrl + Z 입력 시 파일에 Lab 값을 기록 """
        print(f"--Lab {self.lab}--\n")
        self.file.write(f"--Lab {self.lab}--\n")
        self.lab += 1

    def save_position_to_file(self, x, y):
        try:
            self.file.write(f"{x},{y}, 1\n")
        except IOError as e:
            self.get_logger().error(f"Failed to write to file: {e}")

    def save_to_csv(self):
        if self.file and not self.file.closed:
            self.file.close()

def main(args=None):
    rclpy.init(args=args)
    node = Saving_Track_NODE()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
