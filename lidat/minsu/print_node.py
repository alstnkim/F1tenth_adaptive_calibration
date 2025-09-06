import rclpy
from rclpy.node import Node
from vesc_msgs.msg import VescImuStamped
from nav_msgs.msg import Odometry
from rclpy.qos import QoSProfile, QoSDurabilityPolicy, QoSHistoryPolicy

class ThrottledImuEcho(Node):
    def __init__(self):
        super().__init__('throttled_imu_echo')
        qos = QoSProfile(
            history=QoSHistoryPolicy.KEEP_LAST,
            depth=1,
            durability=QoSDurabilityPolicy.VOLATILE
        )
        self.subscription = self.create_subscription(
            Odometry,
            '/odom',
            self.listener_callback,
            1)

    def listener_callback(self, msg):
        # angular_velocity 데이터만 가져옴
        # angular_velocity = msg.imu.angular_velocity
        # if(angular_velocity.z > 0.7):
        #     print(f'angular_velocity={angular_velocity.z}')
        position = msg.pose.pose.position
        angular = msg.twist.twist.angular
        # print(f'Position: x={position.x}, y={position.y}, z={position.z}')
        print(f'angular={angular.z}')

def main(args=None):
    rclpy.init(args=args)
    node = ThrottledImuEcho()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()
