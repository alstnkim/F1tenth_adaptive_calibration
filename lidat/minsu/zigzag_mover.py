#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from ackermann_msgs.msg import AckermannDriveStamped
import math
import time

class ZigzagAckermannMover(Node):
    def __init__(self):
        super().__init__('zigzag_acker_mover')
        self.publisher = self.create_publisher(AckermannDriveStamped, '/ackermann_cmd', 10)

        self.timer = self.create_timer(0.1, self.timer_callback)
        self.start_time = time.time()

        self.amplitude = 0.5       # 조향 각도 범위 (rad)
        self.period = 3.0          # 좌우 왕복 주기 (초)
        self.speed = 2.0           # 차량 속도 (m/s)

        self.get_logger().info("Zigzag Ackermann Mover started!")

    def timer_callback(self):
        elapsed = time.time() - self.start_time
        angle = 2 * math.pi * (elapsed % self.period) / self.period
        steering = self.amplitude * math.sin(angle)

        msg = AckermannDriveStamped()
        msg.drive.steering_angle = steering
        msg.drive.speed = self.speed

        self.publisher.publish(msg)
        self.get_logger().info(f"steering_angle: {steering:.2f}, speed: {self.speed:.2f}")

def main():
    rclpy.init()
    node = ZigzagAckermannMover()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()

