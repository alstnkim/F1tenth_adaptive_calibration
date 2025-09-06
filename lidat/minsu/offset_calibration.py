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


class Detect_SKEWED_NODE(Node):
    def __init__(self,offset):
        super().__init__('pure_pursuit_error_node')

        self.steering_offset = offset
        self.alpha = 0.1
        self.isSkewed = False
        self.file_path = './log/error.txt'
        self.file = open(self.file_path, 'w')
        self.file.write(f"--Steering offset: {offset}--\n")
        self.index = 0
        self.exindex = 0

        
        # /current_waypoint 토픽 구독: 현재 웨이포인트
        self.current_waypoint_subscriber = self.create_subscription(
            Marker,
            '/current_waypoint',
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

        self.pp_state = False
        
        self.pp_state_subscriber = self.create_subscription(
            Bool,
            '/pure_pursuit/state',
            self.pp_state_callback,
            10
        )

        self.pp_line = False
        
        self.pp_line_subscriber = self.create_subscription(
            Bool,
            '/pure_pursuit/line',
            self.pp_line_callback,
            10
        )

        
        # 타이머 삭제 -> pose_callback에서 직접 처리
        # self.timer_ = self.create_timer(1.0, self.timer_callback)

        # 초기 값 설정
        self.current_waypoint = None
        self.current_particle = None
        self.distance_errors = []  # Distance error 저장용 리스트

        self.state = False
        self.avg = 0

        # 종료 시 CSV 파일 저장
        atexit.register(self.save_to_csv)

        self.get_logger().info("PurePursuitErrorNode has been started.")
    def pp_state_callback(self, msg: Bool):
        self.pp_state = msg.data

    def pp_line_callback(self, msg: Bool):
        self.pp_line = msg.data

    def current_waypoint_callback(self, msg):
        """현재 웨이포인트를 저장"""
        self.current_waypoint = msg.pose.position

    def pose_callback(self, msg):
        """
        PoseStamped 메시지 수신될 때마다,
        current_waypoint가 있다면 거리 계산 & 로그
        """
        self.current_particle = msg.pose.position

        if self.current_waypoint is None:
            self.get_logger().info("Waiting for waypoint...")
            return


        # 직진 구간에서 조향각 파일에 저장
        if self.pp_line:
                       # 현재 웨이포인트 위치
            x_wp = self.current_waypoint.x
            y_wp = self.current_waypoint.y
            # 현재 차량 위치
            x_car = self.current_particle.x
            y_car = self.current_particle.y
            delta_x = x_car - x_wp
            delta_y = y_car - y_wp
            if(delta_x > 0):
                distance_error = - math.sqrt((delta_x)**2 + (delta_y)**2)
            else :
                distance_error = math.sqrt((delta_x)**2 + (delta_y)**2)   
            self.distance_errors.append(distance_error)
            self.state = True
            self.index += 1
            self.save_error_to_file(distance_error)
        else:
            if self.state:
                self.state = False
                self.avg = sum(self.distance_errors) / len(self.distance_errors)
                self.distance_errors.clear()
                print(f'avg: {self.avg}')
                if abs(self.avg) >= 0.05:
                    self.isSkewed = True

        if self.isSkewed and self.pp_state:
            self.isSkewed = False
            if self.index - self.exindex > 50:
                print(f'{self.index}')
                self.execute_command()
                self.exindex = self.index

    def save_error_to_file(self, angular_z):
        try:
            self.file.write(f"{angular_z}, ")
        except IOError as e:
            self.get_logger().error(f"Failed to write to file: {e}")

    def save_to_csv(self):
        """distance_error 값을 CSV 파일로 저장"""
        csv_file_path = './log/offset/distance_errors.csv'
        try:
            with open(csv_file_path, mode='w', newline='') as csvfile:
                writer = csv.writer(csvfile)
                writer.writerow(['Index', 'Distance Error (m)'])  # 헤더 작성
                for idx, error in enumerate(self.distance_errors):
                    writer.writerow([idx, error])
            self.get_logger().info(f"Distance errors saved to {csv_file_path}")
        except IOError as e:
            self.get_logger().error(f"Failed to save distance errors to CSV: {e}")
    
    def execute_command(self):
        try:
            # ROS 2 명령 실행
            # self.offset = self.offset + 0.5
            self.steering_offset = round(self.steering_offset + round(self.avg*self.alpha,2),2)
            subprocess.run(
                ["ros2", "param", "set", "/ackermann_to_vesc_node", "steering_angle_to_servo_offset", str(self.steering_offset)],
                check=True
            )
            try:
                self.file.write(f"\n--Steering offset: {self.steering_offset} && avg: {self.avg} && index: {self.index}--\n")
            except IOError as e:
                self.get_logger().error(f"Failed to write to file: {e}")
            print(f"Command executed: ROS 2 parameter updated.\nupdated offset: {self.steering_offset}")
        except subprocess.CalledProcessError as e:
            self.get_logger().error(f"Failed to execute command: {e}")


def main(args=None):
    parser = argparse.ArgumentParser(description="ROS2 Node with argument parsing")
    parser.add_argument('--offset', type=float, default=0.51, help='The initial value of steering offset')
    rclpy.init(args=args)
    # node = PurePursuitErrorNode()
    parsed_args = parser.parse_args()
    node = Detect_SKEWED_NODE(parsed_args.offset)

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
