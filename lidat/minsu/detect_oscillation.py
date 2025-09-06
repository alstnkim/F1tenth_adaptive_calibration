import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from std_msgs.msg import Bool
import time
import subprocess
import argparse
import atexit

class Detect_OSCILLATION_NODE(Node):
    def __init__(self, gain):
        super().__init__('detect_oscillation')
        
        # 파라미터/변수 초기화
        self.steering_gain = gain
        self.time = time.time()
        self.count = 0
        self.dir = 0.0
        self.oscillation_n = 0
        self.isOscillation = False
        self.file_path = './log/angular.txt'
        self.sum = 0
        self.error_count = 0
        self.alpha = 0.9
        self.index = 0
        self.state = False

        self.file = open(self.file_path, 'w')
        self.file.write(f"--Steering angle: {gain}--\n")
        
        atexit.register(self.close_file)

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

        self.odom_subscription = self.create_subscription(
            Odometry,
            '/odom',
            self.listener_callback,
            10
        )

        self.get_logger().info(f"Steering Gain: {self.steering_gain}")

    def pp_state_callback(self, msg: Bool):
        self.pp_state = msg.data

    def pp_line_callback(self, msg: Bool):
        self.pp_line = msg.data

    def pp_time_callback(self, msg: Bool):
        self.pp_time = msg.data

    def listener_callback(self, msg):
        position = msg.pose.pose.position
        angular = msg.twist.twist.angular

        # 조향각의 절대값 평균
        if not self.isOscillation and abs(angular.z) > 0.5:
            self.sum = self.sum + abs(angular.z)
            self.error_count = self.error_count + 1

        # 직진 구간에서 조향각 파일에 저장
        if self.pp_line:
            self.state = True
            # self.save_angular_z_to_file(angular.z)
            # Oscillation 카운팅 로직
            if angular.z < -0.5 and self.dir >= 0.0:
                self.count += 1
                self.dir = angular.z
            elif angular.z > 0.5 and self.dir <= 0.0:
                self.count += 1
                self.dir = angular.z
            if self.count >= 3 and not self.isOscillation:
                print(f'---!!OSCIILATTION!!---')
                self.isOscillation = True
        else:
            if self.state:
                print(f'count = {self.count}')
                self.state = False
            self.count = 0
            # curr_time = time.time()
            # if curr_time - self.time > 3:
            #     if self.count >= 3:
            #         self.oscillation_n += 1
            #     self.count = 0
            #     self.time = curr_time
            
        # if self.oscillation_n >= 3 and not self.isOscillation:
        #     print(f'---!!OSCIILATTION!!---')
        #     self.isOscillation = True

        if self.pp_state:
            if self.isOscillation:
                self.execute_command()
                self.isOscillation = False
                self.oscillation_n = 0
                self.sum = 0
                self.error_count = 0

    def save_angular_z_to_file(self, angular_z):
        try:
            self.file.write(f"{angular_z}, ")
            self.index = self.index + 1
        except IOError as e:
            self.get_logger().error(f"Failed to write to file: {e}")

    def close_file(self):
        if self.file and not self.file.closed:
            self.file.close()
            print("File closed successfully.")

    def execute_command(self):
        try:
            # ROS 2 명령 실행
            error = self.sum / (self.error_count + 1)
            # self.steering_gain = self.steering_gain + 0.5
            self.steering_gain = round(self.steering_gain + round(error*self.alpha,2),2)
            subprocess.run(
                ["ros2", "param", "set", "/ackermann_to_vesc_node", "steering_angle_to_servo_gain", str(self.steering_gain)],
                check=True
            )
            try:
                self.file.write(f"\n--Steering angle: {self.steering_gain} && error: {error} && index: {self.index}--\n")
            except IOError as e:
                self.get_logger().error(f"Failed to write to file: {e}")
            print(f"Command executed: ROS 2 parameter updated.\nupdated gain: {self.steering_gain}")
        except subprocess.CalledProcessError as e:
            self.get_logger().error(f"Failed to execute command: {e}")


def main(args=None):
    parser = argparse.ArgumentParser(description="ROS2 Node with argument parsing")
    parser.add_argument('--gain', type=float, default=-1.0, help='The initial value of steering gain')
    
    rclpy.init(args=args)
    parsed_args = parser.parse_args()
    node = Detect_OSCILLATION_NODE(parsed_args.gain)

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        print("KeyboardInterrupt detected. Shutting down...")
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
