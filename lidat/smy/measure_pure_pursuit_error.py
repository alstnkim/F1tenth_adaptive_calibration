#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from visualization_msgs.msg import Marker
from geometry_msgs.msg import PoseStamped
import math
import csv
import atexit

class PurePursuitErrorNode(Node):
    def __init__(self):
        super().__init__('pure_pursuit_error_node')

        # /current_waypoint 토픽 구독: 현재 웨이포인트
        self.current_waypoint_subscriber = self.create_subscription(
            Marker,
            '/current_waypoint',  # 실제 사용 토픽 이름
            self.current_waypoint_callback,
            10
        )
        
        # /pf/viz/inferred_pose 토픽 구독
        self.pose_subscriber = self.create_subscription(
            PoseStamped,
            '/pf/viz/inferred_pose',
            self.pose_callback,
            10
        )
        
        # 타이머: 1초 주기로 현재 위치와 웨이포인트를 동시에 출력
        self.timer_ = self.create_timer(1.0, self.timer_callback)

        # 초기 값 설정
        self.current_waypoint = None
        self.current_particle = None
        self.distance_errors = []  # Distance error 저장용 리스트

        # 종료 시 CSV 파일 저장
        atexit.register(self.save_to_csv)

        self.get_logger().info("PurePursuitErrorNode has been started.")

    def current_waypoint_callback(self, msg):
        """현재 웨이포인트를 저장"""
        self.current_waypoint = msg.pose.position

    def pose_callback(self, msg):
        """PoseStamped 메시지에서 현재 위치를 저장"""
        self.current_particle = msg.pose.position

    def timer_callback(self):
        """차량의 현재 위치와 웨이포인트를 동시에 출력"""
        if self.current_particle is None or self.current_waypoint is None:
            self.get_logger().info("Waiting for pose or waypoint messages...")
            return

        # 현재 웨이포인트 위치
        # x_wp = self.current_waypoint.x
        y_wp = self.current_waypoint.y

        # 현재 차량 위치
        # x_car = self.current_particle.x
        y_car = self.current_particle.y

        # 유클리드 거리 계산
        # distance_error = math.sqrt((y_wp - y_car)**2)
        distance_error = y_wp - y_car

        # Distance error 저장
        self.distance_errors.append(distance_error)


        # if(distance_error >= 0.2):
        # 차량 위치와 웨이포인트 출력
        self.get_logger().info(
        f"Car Position -> y: {y_car:.2f} | "
        f"Waypoint -> y: {y_wp:.2f} | "
        f"Distance Error: {distance_error:.2f} m"
        )



    def save_to_csv(self):
        """distance_error 값을 CSV 파일로 저장"""
        csv_file_path = './distance_errors.csv'
        try:
            with open(csv_file_path, mode='w', newline='') as csvfile:
                writer = csv.writer(csvfile)
                writer.writerow(['Index', 'Distance Error (m)'])  # 헤더 작성
                for idx, error in enumerate(self.distance_errors):
                    writer.writerow([idx, error])
            self.get_logger().info(f"Distance errors saved to {csv_file_path}")
        except IOError as e:
            self.get_logger().error(f"Failed to save distance errors to CSV: {e}")


def main(args=None):
    rclpy.init(args=args)
    node = PurePursuitErrorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
