#!/usr/bin/env python3
import rclpy
from rclpy.node import Node

import numpy as np
from sensor_msgs.msg import LaserScan
from ackermann_msgs.msg import AckermannDriveStamped
from math import isfinite
import time
import atexit

class WallFollow(Node):
    def __init__(self):
        super().__init__('wall_follow_node')

        lidarscan_topic = '/scan'
        drive_topic = '/drive'
        initialpose_topic = '/initialpose'

        self.lidar_sub = self.create_subscription(LaserScan, lidarscan_topic, self.scan_callback, 10)
        self.drive_pub = self.create_publisher(AckermannDriveStamped, drive_topic, 10)
        self.initalpose_pub = self.create_publisher(AckermannDriveStamped, initialpose_topic, 10)

        self.kp = 0.1
        self.kd = 0.0001
        self.ki = 0.0005
        self.lookahead_dist = 1.0

        self.integral = 0.0
        self.prev_error = 0.0
        self.error = 0.0
        self.current_reading_time = time.time()

        self.angle_min = 0
        self.angle_increment = 0

        self.b_dist = 0
        self.angle_offset = 0.0
        self.time = time.time()

    def get_range(self, range_data: [float], angle: float):
        index = int(np.floor((angle - self.angle_min) / self.angle_increment))
        return range_data[index]
    
    def get_dist(self, range_data: [float]):
        angle_b = np.pi/2
        angle_a = np.pi/4
        while (not isfinite(self.get_range(range_data, angle_a))) or (angle_a == angle_b):
            print('skipping a')
            angle_a += 0.02

        while (not isfinite(self.get_range(range_data, angle_b))) or (angle_a == angle_b):
            print('skipping b')
            angle_b += 0.02

        a = self.get_range(range_data, angle_a)
        b = self.get_range(range_data, angle_b)
        theta = angle_b - angle_a

        alpha = np.arctan2((a * np.cos(theta) - b), (a * np.sin(theta)))
        curr_dist = b * np.cos(alpha)
        lookahead_dist = curr_dist + self.lookahead_dist * np.sin(alpha)
        return lookahead_dist

    def pid_control(self, error):
        angle = 0.0

        previous_reading_time = self.current_reading_time
        self.current_reading_time = time.time()
        dt = (self.current_reading_time - previous_reading_time)

        self.integral = self.prev_error * dt
        derivative = (error - self.prev_error) / dt

        angle = -(self.kp * error + self.ki * self.integral + self.kd * derivative)

        self.prev_error = error

        self.angle_offset = self.angle_offset + angle

        drive_msg = AckermannDriveStamped()
        drive_msg.drive.speed = 1.0
        drive_msg.drive.steering_angle = 0.0 + self.angle_offset

        self.drive_pub.publish(drive_msg)


    def scan_callback(self, msg: LaserScan):

        self.angle_min = msg.angle_min
        self.angle_increment = msg.angle_increment
        curr_time = time.time()

        if(curr_time - self.time> 0.1):
            dist = self.get_dist(msg.ranges)
            print(f"error = {dist - self.b_dist}\noffset = {self.angle_offset}")
            self.pid_control(dist - self.b_dist)
            self.b_dist = dist
            self.time = time.time()
        else:
            drive_msg = AckermannDriveStamped()
            drive_msg.drive.speed = 1.0
            drive_msg.drive.steering_angle = 0.0 + self.angle_offset
            self.drive_pub.publish(drive_msg)



def main(args=None):
    rclpy.init(args=args)
    print("WallFollow Initialized")
    wall_follow_node = WallFollow()
    rclpy.spin(wall_follow_node)

    wall_follow_node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
