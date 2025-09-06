#!/usr/bin/env python3
import math
import copy
import numpy as np
from scipy import signal
from scipy.interpolate import CubicSpline
from scipy.spatial.transform import Rotation as R

import rclpy
from rclpy.duration import Duration
from rclpy.node import Node
from sensor_msgs.msg import LaserScan
from geometry_msgs.msg import Point, Pose
from nav_msgs.msg import Odometry, OccupancyGrid
from visualization_msgs.msg import Marker, MarkerArray
from ackermann_msgs.msg import AckermannDriveStamped


class Utils:
    def __init__(self):
        pass

    def draw_marker(self, frame_id, stamp, position, publisher, color="red", id=0):
        if position is None:
            return
        marker = Marker()
        marker.header.frame_id = frame_id
        marker.header.stamp = stamp
        marker.id = id
        marker.type = marker.SPHERE
        marker.action = marker.ADD
        marker.scale.x = 0.25
        marker.scale.y = 0.25
        marker.scale.z = 0.25
        marker.color.a = 1.0
        if color == "red":
            marker.color.r = 1.0
        elif color == "green":
            marker.color.g = 1.0
        elif color == "blue":
            marker.color.b = 1.0
        marker.pose.position.x = position[0]
        marker.pose.position.y = position[1]
        marker.pose.position.z = 0.0
        publisher.publish(marker)

    def draw_marker_array(self, frame_id, stamp, positions, publisher):
        marker_array = MarkerArray()
        for i, position in enumerate(positions):
            if position is None:
                continue
            marker = Marker()
            marker.header.frame_id = frame_id
            marker.header.stamp = stamp
            marker.id = i
            marker.type = marker.SPHERE
            marker.action = marker.ADD
            marker.scale.x = 0.3
            marker.scale.y = 0.3
            marker.scale.z = 0.3
            marker.color.a = 1.0
            marker.color.r = 0.0
            marker.color.g = 1.0
            marker.color.b = 0.0
            marker.pose.position.x = position[0]
            marker.pose.position.y = position[1]
            marker.pose.position.z = 0.0
            marker.lifetime = Duration(seconds=0.1).to_msg()
            marker_array.markers.append(marker)
        publisher.publish(marker_array)

    def draw_lines(self, frame_id, stamp, path, publisher):
        points = []
        for i in range(len(path) - 1):
            a = path[i]
            b = path[i + 1]
            point = Point()
            point.x = a[0]
            point.y = a[1]
            points.append(copy.deepcopy(point))
            point.x = b[0]
            point.y = b[1]
            points.append(copy.deepcopy(point))

        line_list = Marker()
        line_list.header.frame_id = frame_id
        line_list.header.stamp = stamp
        line_list.id = 0
        line_list.type = line_list.LINE_LIST
        line_list.action = line_list.ADD
        line_list.scale.x = 0.1
        line_list.color.a = 1.0
        line_list.color.r = 0.0
        line_list.color.g = 1.0
        line_list.color.b = 0.0
        line_list.points = points
        publisher.publish(line_list)

    def traverse_grid(self, start, end):
        """
        Bresenham's line algorithm for fast voxel traversal
        """
        x1, y1 = start
        x2, y2 = end
        dx = x2 - x1
        dy = y2 - y1

        is_steep = abs(dy) > abs(dx)

        if is_steep:
            x1, y1 = y1, x1
            x2, y2 = y2, x2

        swapped = False
        if x1 > x2:
            x1, x2 = x2, x1
            y1, y2 = y2, y1
            swapped = True

        dx = x2 - x1
        dy = y2 - y1

        error = int(dx / 2.0)
        ystep = 1 if y1 < y2 else -1

        y = y1
        points = []
        for x in range(int(x1), int(x2) + 1):
            coord = (int(y), int(x)) if is_steep else (int(x), int(y))
            points.append(coord)
            error -= abs(dy)
            if error < 0:
                y += ystep
                error += dx

        if swapped:
            points.reverse()
        return points


class WaypointUtils:
    def __init__(
        self,
        node,
        L=1.7,
        interpolation_distance=0.05,
        filepath="/home/breath/f1tenth_ws/racelines/handong/.csv",
        min_lookahead=1.0,
        max_lookahead=3.0,
        min_lookahead_speed=3.0,
        max_lookahead_speed=6.0,
        filepath_2nd="/home/breath/f1tenth_ws/racelines/handong/oh.csv",
        lane_number=0,
    ):

        self.node = node
        self.L = L  # dynamic lookahead distance
        self.min_lookahead = min_lookahead
        self.max_lookahead = max_lookahead
        self.min_lookahead_speed = min_lookahead_speed
        self.max_lookahead_speed = max_lookahead_speed

        self.waypoints_world, self.velocities = self.load_and_interpolate_waypoints(
            file_path=filepath, interpolation_distance=interpolation_distance
        )

        # For competition, where I want to customize the lanes that I am using
        self.lane_number = lane_number
        self.waypoints_world_2nd, self.velocities_2nd = self.load_and_interpolate_waypoints(
            file_path=filepath_2nd, interpolation_distance=interpolation_distance
        )

        self.index = 0
        self.velocity_index = 0

    def transform_waypoints(self, waypoints, car_position, pose):
        # translation
        waypoints = waypoints - car_position

        # rotation
        quaternion = np.array([pose.orientation.x, pose.orientation.y, pose.orientation.z, pose.orientation.w])
        waypoints = R.inv(R.from_quat(quaternion)).apply(waypoints)

        return waypoints

    def load_and_interpolate_waypoints(self, file_path, interpolation_distance=0.05):
        # Read waypoints from csv, first two columns are x and y, third column is velocity
        points = np.genfromtxt(file_path, delimiter=",")[:, :2]
        velocities = np.genfromtxt(file_path, delimiter=",")[:, 2]

        # Add z-coordinate to be 0
        points = np.hstack((points, np.zeros((points.shape[0], 1))))

        if interpolation_distance != 0 and interpolation_distance is not None:
            # Calculate the cumulative distances between points
            distances = np.sqrt(np.sum(np.diff(points[:, :2], axis=0) ** 2, axis=1))
            cumulative_distances = np.insert(np.cumsum(distances), 0, 0)
            total_distance = cumulative_distances[-1]

            # New distance array
            segments = int(total_distance / interpolation_distance)
            new_distances = np.linspace(0, total_distance, segments)

            # Cubic spline interpolation
            cs_x = CubicSpline(cumulative_distances, points[:, 0])
            cs_y = CubicSpline(cumulative_distances, points[:, 1])
            cs_v = CubicSpline(cumulative_distances, velocities)

            interpolated_points = np.vstack((cs_x(new_distances), cs_y(new_distances))).T
            interpolated_velocities = cs_v(new_distances)

            # Add z-coordinate
            interpolated_points = np.hstack((interpolated_points, np.zeros((interpolated_points.shape[0], 1))))
            assert len(interpolated_points) == len(interpolated_velocities)
            return interpolated_points, interpolated_velocities
        else:
            return points, velocities

    def get_closest_waypoint_with_velocity(self, pose):
        # get current position of car
        if pose is None:
            return

        position = np.array([pose.position.x, pose.position.y, 0])

        # transform way-points from world to vehicle frame of reference
        if self.lane_number == 0:
            waypoints_car = self.transform_waypoints(self.waypoints_world, position, pose)
        else:
            waypoints_car = self.transform_waypoints(self.waypoints_world_2nd, position, pose)

        # get distance from car to all waypoints
        distances = np.linalg.norm(waypoints_car, axis=1)

        # get index of the closest waypoint
        self.velocity_index = np.argmin(distances)

        if self.lane_number == 0:
            return self.waypoints_world[self.velocity_index], self.velocities[self.velocity_index]
        else:
            return self.waypoints_world_2nd[self.velocity_index], self.velocities_2nd[self.velocity_index]

    def get_waypoint_stanley(self, pose):
        # get current position of car
        if pose is None:
            return
        position = np.array([pose.position.x, pose.position.y, 0])

        # transform way-points from world to vehicle frame of reference
        if self.lane_number == 0:
            waypoints_car = self.transform_waypoints(self.waypoints_world, position, pose)
        else:
            waypoints_car = self.transform_waypoints(self.waypoints_world_2nd, position, pose)

        # get distance from car to all waypoints
        distances = np.linalg.norm(waypoints_car, axis=1)

        # get index of the closest waypoint
        index = np.argmin(distances)

        if self.lane_number == 0:
            return waypoints_car[index], self.waypoints_world[index]
        else:
            return waypoints_car[index], self.waypoints_world_2nd[index]

    def get_waypoint(self, pose, target_velocity, fixed_lookahead=None):
        # get current position of car
        if pose is None:
            return
        position = np.array([pose.position.x, pose.position.y, 0])

        # transform way-points from world to vehicle frame of reference
        if self.lane_number == 0:
            waypoints_car = self.transform_waypoints(self.waypoints_world, position, pose)
        else:
            waypoints_car = self.transform_waypoints(self.waypoints_world_2nd, position, pose)

        # get distance from car to all waypoints
        distances = np.linalg.norm(waypoints_car, axis=1)

        # Dynamic lookahead distance
        if fixed_lookahead:
            self.L = fixed_lookahead
        else:
            self.L = min(
                max(
                    self.min_lookahead,
                    self.min_lookahead
                    + (self.max_lookahead - self.min_lookahead)
                    * (target_velocity - self.min_lookahead_speed)
                    / (self.max_lookahead_speed - self.min_lookahead_speed),
                ),
                self.max_lookahead,
            )

        # get indices of waypoints that are within L, sorted by descending distance
        indices_L = np.argsort(np.where(distances < self.L, distances, -1))[::-1]

        # set goal point to be the farthest valid waypoint within distance L
        for i in indices_L:
            # check waypoint is in front of car
            x = waypoints_car[i][0]
            if x > 0:
                self.index = i
                if self.lane_number == 0:
                    return waypoints_car[self.index], self.waypoints_world[self.index]
                else:
                    return waypoints_car[self.index], self.waypoints_world_2nd[self.index]
        return None, None


class StanleyAvoidance(Node):
    def __init__(self):
        super().__init__("stanley_avoidance_node")

        # Load parameters from YAML
        self.declare_parameter("waypoints_path", "/home/breath/f1tenth_ws/racelines/handong/oh.csv")
        self.declare_parameter("waypoints_path_2nd", "/home/breath/f1tenth_ws/racelines/handong/oh.csv")
        self.declare_parameter("scan_topic", "/scan")
        self.declare_parameter("odom_topic", "/pf/pose/odom")
        self.declare_parameter("drive_topic", "/drive")
        self.declare_parameter("rviz_current_waypoint_topic", "/current_waypoint")
        self.declare_parameter("rviz_lookahead_waypoint_topic", "/lookahead_waypoint")
        self.declare_parameter("stanley_avoidance_path_topic", "/stanley_avoidance_path")
        self.declare_parameter("stanley_avoidance_path_array_topic", "/stanley_avoidance_path_array")
        self.declare_parameter("occupancy_grid_topic", "/occupancy_grid")

        self.declare_parameter("grid_width_meters", 6.0)
        self.declare_parameter("K_p", 0.5)
        self.declare_parameter("K_p_obstacle", 0.8)
        self.declare_parameter("K_E", 1.0)
        self.declare_parameter("K_H", 0.5)
        self.declare_parameter("min_lookahead", 1.5)
        self.declare_parameter("max_lookahead", 2.5)
        self.declare_parameter("min_lookahead_speed", 3.0)
        self.declare_parameter("max_lookahead_speed", 6.0)
        self.declare_parameter("interpolation_distance", 0.05)
        self.declare_parameter("velocity_min", 1.0)
        self.declare_parameter("velocity_max", 2.0)
        self.declare_parameter("velocity_percentage", 0.8)
        self.declare_parameter("steering_limit", 25.0)
        self.declare_parameter("cells_per_meter", 20)

        self.declare_parameter("lane_number", 0)

        # New parameters for steering smoothing
        self.declare_parameter("steering_rate_limit", 10.0)
        self.declare_parameter("steering_lowpass_constant", 0.5)

        # Load parameters
        self.waypoints_world_path = str(self.get_parameter("waypoints_path").value)
        self.waypoints_world_path_2nd = str(self.get_parameter("waypoints_path_2nd").value)
        self.scan_topic = str(self.get_parameter("scan_topic").value)
        self.odom_topic = str(self.get_parameter("odom_topic").value)
        self.drive_topic = str(self.get_parameter("drive_topic").value)
        self.rviz_current_waypoint_topic = str(self.get_parameter("rviz_current_waypoint_topic").value)
        self.rviz_lookahead_waypoint_topic = str(self.get_parameter("rviz_lookahead_waypoint_topic").value)
        self.stanley_avoidance_path_topic = str(self.get_parameter("stanley_avoidance_path_topic").value)
        self.stanley_avoidance_path_array_topic = str(self.get_parameter("stanley_avoidance_path_array_topic").value)
        self.occupancy_grid_topic = str(self.get_parameter("occupancy_grid_topic").value)
        self.L = float(self.get_parameter("max_lookahead").value)
        self.grid_width_meters = float(self.get_parameter("grid_width_meters").value)
        self.K_E = float(self.get_parameter("K_E").value)
        self.K_H = float(self.get_parameter("K_H").value)
        self.K_p = float(self.get_parameter("K_p").value)
        self.K_p_obstacle = float(self.get_parameter("K_p_obstacle").value)
        self.interpolation_distance = float(self.get_parameter("interpolation_distance").value)
        self.velocity_min = float(self.get_parameter("velocity_min").value)
        self.velocity_max = float(self.get_parameter("velocity_max").value)
        self.velocity_percentage = float(self.get_parameter("velocity_percentage").value)
        self.steering_limit = float(self.get_parameter("steering_limit").value)
        self.CELLS_PER_METER = int(self.get_parameter("cells_per_meter").value)
        self.lane_number = int(self.get_parameter("lane_number").value)  # Dynamically change lanes

        self.steering_rate_limit = np.radians(float(self.get_parameter("steering_rate_limit").value))
        self.steering_lowpass_constant = float(self.get_parameter("steering_lowpass_constant").value)

        min_lookahead = float(self.get_parameter("min_lookahead").value)
        max_lookahead = float(self.get_parameter("max_lookahead").value)
        min_lookahead_speed = float(self.get_parameter("min_lookahead_speed").value)
        max_lookahead_speed = float(self.get_parameter("max_lookahead_speed").value)

        # hyper-parameters
        self.waypoint_utils = WaypointUtils(
            node=self,
            L=self.L,
            interpolation_distance=self.interpolation_distance,
            filepath=self.waypoints_world_path,
            min_lookahead=min_lookahead,
            max_lookahead=max_lookahead,
            min_lookahead_speed=min_lookahead_speed,
            max_lookahead_speed=max_lookahead_speed,
            filepath_2nd=self.waypoints_world_path_2nd,
            lane_number=self.lane_number,
        )

        self.utils = Utils()

        self.odom_sub = self.create_subscription(Odometry, self.odom_topic, self.odom_callback, 1)
        self.scan_sub = self.create_subscription(LaserScan, self.scan_topic, self.scan_callback, 1)

        # publishers
        self.create_timer(1.0, self.timer_callback)
        self.drive_pub = self.create_publisher(AckermannDriveStamped, self.drive_topic, 10)
        self.current_waypoint_pub = self.create_publisher(Marker, self.rviz_current_waypoint_topic, 10)
        self.waypoint_pub = self.create_publisher(Marker, self.rviz_lookahead_waypoint_topic, 10)
        self.stanley_avoidance_path_pub = self.create_publisher(Marker, self.stanley_avoidance_path_topic, 10)
        self.stanley_avoidance_path_array_pub = self.create_publisher(MarkerArray, self.stanley_avoidance_path_array_topic, 10)
        self.occupancy_grid_pub = self.create_publisher(OccupancyGrid, self.occupancy_grid_topic, 10)

        # constants
        self.MAX_RANGE = self.L - 0.1
        self.MIN_ANGLE = np.radians(0)
        self.MAX_ANGLE = np.radians(180)
        self.ANGLE_OFFSET = np.radians(45)
        self.IS_OCCUPIED = 100
        self.IS_FREE = 0

        # class variables
        self.grid_height = int(self.L * self.CELLS_PER_METER)
        self.grid_width = int(self.grid_width_meters * self.CELLS_PER_METER)
        self.CELL_Y_OFFSET = (self.grid_width // 2) - 1
        self.occupancy_grid = np.full(shape=(self.grid_height, self.grid_width), fill_value=-1, dtype=int)
        self.current_pose = None
        self.current_pose_wheelbase_front = None
        self.goal_pos = None
        self.closest_wheelbase_rear_point = None
        self.obstacle_detected = False
        self.target_velocity = 0.0

        # Steering smoothing variables
        self.previous_steering_angle = 0.0  # Initialize previous steering angle
        self.last_time = self.get_clock().now()  # Initialize last time

    def timer_callback(self):
        # Update parameters from YAML
        self.waypoints_world_path = str(self.get_parameter("waypoints_path").value)
        self.waypoints_world_path_2nd = str(self.get_parameter("waypoints_path_2nd").value)
        self.K_E = float(self.get_parameter("K_E").value)
        self.K_H = float(self.get_parameter("K_H").value)
        self.K_p = float(self.get_parameter("K_p").value)
        self.K_p_obstacle = float(self.get_parameter("K_p_obstacle").value)
        self.interpolation_distance = float(self.get_parameter("interpolation_distance").value)
        self.velocity_min = float(self.get_parameter("velocity_min").value)
        self.velocity_max = float(self.get_parameter("velocity_max").value)
        self.velocity_percentage = float(self.get_parameter("velocity_percentage").value)
        self.steering_limit = float(self.get_parameter("steering_limit").value)
        self.CELLS_PER_METER = int(self.get_parameter("cells_per_meter").value)

        self.steering_rate_limit = np.radians(float(self.get_parameter("steering_rate_limit").value))
        self.steering_lowpass_constant = float(self.get_parameter("steering_lowpass_constant").value)

        self.waypoint_utils.min_lookahead = float(self.get_parameter("min_lookahead").value)
        self.waypoint_utils.max_lookahead = float(self.get_parameter("max_lookahead").value)
        self.waypoint_utils.min_lookahead_speed = float(self.get_parameter("min_lookahead_speed").value)
        self.waypoint_utils.max_lookahead_speed = float(self.get_parameter("max_lookahead_speed").value)

        self.waypoint_utils.lane_number = int(self.get_parameter("lane_number").value)  # Dynamically change lanes

    def local_to_grid(self, x, y):
        i = int(x * -self.CELLS_PER_METER + (self.grid_height - 1))
        j = int(y * -self.CELLS_PER_METER + self.CELL_Y_OFFSET)
        return (i, j)

    def local_to_grid_parallel(self, x, y):
        i = np.round(x * -self.CELLS_PER_METER + (self.grid_height - 1)).astype(int)
        j = np.round(y * -self.CELLS_PER_METER + self.CELL_Y_OFFSET).astype(int)
        return i, j

    def grid_to_local(self, point):
        i, j = point[0], point[1]
        x = (i - (self.grid_height - 1)) / -self.CELLS_PER_METER
        y = (j - self.CELL_Y_OFFSET) / -self.CELLS_PER_METER
        return (x, y)

    def odom_callback(self, pose_msg: Odometry):
        """
        The pose callback when subscribed to particle filter's inferred pose
        """
        self.current_pose = pose_msg.pose.pose

        current_pose_quaternion = np.array(
            [
                self.current_pose.orientation.x,
                self.current_pose.orientation.y,
                self.current_pose.orientation.z,
                self.current_pose.orientation.w,
            ]
        )

        # 33cm in front of base_link
        self.current_pose_wheelbase_front = Pose()
        current_pose_xyz = R.from_quat(current_pose_quaternion).apply((0.33, 0, 0)) + (
            self.current_pose.position.x,
            self.current_pose.position.y,
            0,
        )
        self.current_pose_wheelbase_front.position.x = current_pose_xyz[0]
        self.current_pose_wheelbase_front.position.y = current_pose_xyz[1]
        self.current_pose_wheelbase_front.position.z = current_pose_xyz[2]
        self.current_pose_wheelbase_front.orientation = self.current_pose.orientation

        # obtain pure pursuit waypoint (base_link frame)
        self.closest_wheelbase_rear_point, self.target_velocity = self.waypoint_utils.get_closest_waypoint_with_velocity(
            self.current_pose
        )

        self.utils.draw_marker(
            pose_msg.header.frame_id,
            pose_msg.header.stamp,
            self.closest_wheelbase_rear_point,
            self.current_waypoint_pub,
            color="blue",
        )

        self.goal_pos, goal_pos_world = self.waypoint_utils.get_waypoint(self.current_pose, self.target_velocity)

        self.utils.draw_marker(pose_msg.header.frame_id, pose_msg.header.stamp, goal_pos_world, self.waypoint_pub, color="red")

    def populate_occupancy_grid(self, ranges, angle_increment):
        """
        Populate occupancy grid using lidar scans and save
        the data in class member variable self.occupancy_grid.
        """
        # reset empty occupacny grid
        self.occupancy_grid = np.full(shape=(self.grid_height, self.grid_width), fill_value=self.IS_FREE, dtype=int)

        ranges = np.array(ranges)
        indices = np.arange(len(ranges))
        thetas = (indices * angle_increment) - self.ANGLE_OFFSET
        xs = ranges * np.sin(thetas)
        ys = ranges * np.cos(thetas) * -1

        i, j = self.local_to_grid_parallel(xs, ys)

        occupied_indices = np.where((i >= 0) & (i < self.grid_height) & (j >= 0) & (j < self.grid_width))
        self.occupancy_grid[i[occupied_indices], j[occupied_indices]] = self.IS_OCCUPIED

    def publish_occupancy_grid(self, frame_id, stamp):
        """
        Publish populated occupancy grid to ros2 topic
        """
        oc = OccupancyGrid()
        oc.header.frame_id = frame_id
        oc.header.stamp = stamp
        oc.info.origin.position.y -= ((self.grid_width / 2) + 1) / self.CELLS_PER_METER
        oc.info.width = self.grid_height
        oc.info.height = self.grid_width
        oc.info.resolution = 1 / self.CELLS_PER_METER
        oc.data = np.fliplr(np.rot90(self.occupancy_grid, k=1)).flatten().tolist()
        self.occupancy_grid_pub.publish(oc)

    def convolve_occupancy_grid(self):
        kernel = np.ones(shape=[2, 2])
        self.occupancy_grid = signal.convolve2d(
            self.occupancy_grid.astype("int"), kernel.astype("int"), boundary="symm", mode="same"
        )
        self.occupancy_grid = np.clip(self.occupancy_grid, -1, 100)

    def apply_steering_smoothing(self, desired_angle, delta_time):
        # Limit steering angle rate
        max_delta_angle = self.steering_rate_limit * delta_time
        angle_difference = desired_angle - self.previous_steering_angle
        if abs(angle_difference) > max_delta_angle:
            desired_angle = self.previous_steering_angle + np.sign(angle_difference) * max_delta_angle

        # Apply low-pass filter
        smoothed_angle = (
            self.steering_lowpass_constant * desired_angle +
            (1 - self.steering_lowpass_constant) * self.previous_steering_angle
        )

        self.previous_steering_angle = smoothed_angle
        return smoothed_angle

    def drive_to_target(self, point, K_p):
        """
        Using the pure pursuit derivation
        """
        # calculate curvature/steering angle
        L = np.linalg.norm(point)
        y = point[1]
        angle = K_p * (2 * y) / (L**2)
        angle = np.clip(angle, -np.radians(self.steering_limit), np.radians(self.steering_limit))

        # Time delta
        current_time = self.get_clock().now()
        delta_time = (current_time - self.last_time).nanoseconds / 1e9  # Convert to seconds
        self.last_time = current_time

        # Apply steering smoothing
        angle = self.apply_steering_smoothing(angle, delta_time)

        # determine velocity
        if self.obstacle_detected and self.velocity_percentage > 0.0:
            if np.degrees(angle) < 10.0:
                velocity = self.velocity_max
            elif np.degrees(angle) < 20.0:
                velocity = (self.velocity_max + self.velocity_min) / 2
            else:
                velocity = self.velocity_min
        else:
            # Set velocity to velocity of racing line
            velocity = self.target_velocity * self.velocity_percentage

        # publish drive message
        drive_msg = AckermannDriveStamped()
        drive_msg.drive.speed = velocity
        drive_msg.drive.steering_angle = angle
        self.get_logger().info(
            f"Obstacle: {self.obstacle_detected} ... lookahead: {self.waypoint_utils.L:.2f} ... index: {self.waypoint_utils.index} ... Speed: {velocity:.2f}m/s ... Steering Angle: {np.degrees(angle):.2f} ... K_p: {self.K_p} ... K_p_obstacle: {self.K_p_obstacle} ... velocity_percentage: {self.velocity_percentage:.2f}"
        )
        self.drive_pub.publish(drive_msg)

    def drive_to_target_stanley(self):
        """
        Using the stanley method derivation
        """
        K_V = 0
        # calculate curvature/steering angle
        closest_wheelbase_front_point_car, closest_wheelbase_front_point_world = self.waypoint_utils.get_waypoint_stanley(
            self.current_pose_wheelbase_front
        )

        path_heading = math.atan2(
            closest_wheelbase_front_point_world[1] - self.closest_wheelbase_rear_point[1],
            closest_wheelbase_front_point_world[0] - self.closest_wheelbase_rear_point[0],
        )
        current_heading = math.atan2(
            self.current_pose_wheelbase_front.position.y - self.current_pose.position.y,
            self.current_pose_wheelbase_front.position.x - self.current_pose.position.x,
        )

        if current_heading < 0:
            current_heading += 2 * math.pi
        if path_heading < 0:
            path_heading += 2 * math.pi

        # calculate the errors
        crosstrack_error = math.atan2(
            self.K_E * closest_wheelbase_front_point_car[1], K_V + self.target_velocity
        )  # y value in car frame
        heading_error = path_heading - current_heading
        if heading_error > math.pi:
            heading_error -= 2 * math.pi
        elif heading_error < -math.pi:
            heading_error += 2 * math.pi

        heading_error *= self.K_H

        # Calculate the steering angle using the Stanley controller formula
        angle = heading_error + crosstrack_error

        self.get_logger().info(
            f"heading_error: {heading_error:.2f} ... crosstrack_error: {crosstrack_error:.2f} angle: {np.degrees(angle):.2f}"
        )
        self.get_logger().info(f"current_heading: {current_heading:.2f} ... path_heading: {path_heading:.2f}")

        angle = np.clip(angle, -np.radians(self.steering_limit), np.radians(self.steering_limit))

        # Time delta
        current_time = self.get_clock().now()
        delta_time = (current_time - self.last_time).nanoseconds / 1e9  # Convert to seconds
        self.last_time = current_time

        # Apply steering smoothing
        angle = self.apply_steering_smoothing(angle, delta_time)

        velocity = self.target_velocity * self.velocity_percentage

        drive_msg = AckermannDriveStamped()
        drive_msg.drive.speed = velocity
        drive_msg.drive.steering_angle = angle
        self.drive_pub.publish(drive_msg)

    def scan_callback(self, scan_msg):
        """
        LaserScan callback, update occupancy grid and perform local planning
        """
        # make sure we obtain initial pose and goal point
        if (self.current_pose is None) or (self.goal_pos is None):
            return

        # populate occupancy grid
        self.populate_occupancy_grid(scan_msg.ranges, scan_msg.angle_increment)
        self.convolve_occupancy_grid()
        self.publish_occupancy_grid(scan_msg.header.frame_id, scan_msg.header.stamp)

        # get path planned in occupancy grid space
        path_local = []

        current_pos = np.array(self.local_to_grid(0, 0))
        goal_pos = np.array(self.local_to_grid(self.goal_pos[0], self.goal_pos[1]))
        target = None
        path_local = [self.grid_to_local(current_pos)]
        MARGIN = int(self.CELLS_PER_METER * 0.15)  # 0.15m margin on each side

        if self.check_collision(current_pos, goal_pos, margin=MARGIN):
            self.obstacle_detected = True

            shifts = [i * (-1 if i % 2 else 1) for i in range(1, 21)]

            found = False
            for shift in shifts:
                # We consider various points to the left and right of the goal position
                new_goal = goal_pos + np.array([0, shift])

                # If we are currently super close to the wall, this logic doesn't work
                if not self.check_collision(current_pos, new_goal, margin=int(1.5 * MARGIN)):
                    target = self.grid_to_local(new_goal)
                    found = True
                    path_local.append(target)
                    self.get_logger().info("Found condition 1")
                    break

            if not found:
                # This means that the obstacle is very close to us, we need even steeper turns
                middle_grid_point = np.array(current_pos + (goal_pos - current_pos) / 2).astype(int)

                for shift in shifts:
                    new_goal = middle_grid_point + np.array([0, shift])
                    if not self.check_collision(current_pos, new_goal, margin=int(1.5 * MARGIN)):
                        target = self.grid_to_local(new_goal)
                        found = True
                        path_local.append(target)
                        self.get_logger().info("Found condition 2")
                        break

            if not found:
                # Try again with a looser collision checker
                middle_grid_point = np.array(current_pos + (goal_pos - current_pos) / 2).astype(int)

                for shift in shifts:
                    new_goal = middle_grid_point + np.array([0, shift])
                    if not self.check_collision_loose(current_pos, new_goal, margin=MARGIN):
                        target = self.grid_to_local(new_goal)
                        found = True
                        path_local.append(target)
                        self.get_logger().info("Found condition 3")
                        break

        else:
            self.obstacle_detected = False
            target = self.grid_to_local(goal_pos)
            path_local.append(target)

        if target:
            if self.obstacle_detected:
                self.drive_to_target(target, self.K_p_obstacle)
            else:
                self.drive_to_target_stanley()
        else:
            self.get_logger().info("Could not find a target path, halting vehicle")
            # publish drive message
            drive_msg = AckermannDriveStamped()
            drive_msg.drive.speed = 0.0
            drive_msg.drive.steering_angle = 0.0
            self.drive_pub.publish(drive_msg)

        # Visualization
        self.utils.draw_marker_array(scan_msg.header.frame_id, scan_msg.header.stamp, path_local, self.stanley_avoidance_path_array_pub)
        self.utils.draw_lines(scan_msg.header.frame_id, scan_msg.header.stamp, path_local, self.stanley_avoidance_path_pub)

    def check_collision(self, cell_a, cell_b, margin=0):
        """
        Checks whether the path between two cells
        in the occupancy grid is collision free.
        """
        for i in range(-margin, margin + 1):  # for the margin, check
            cell_a_margin = (cell_a[0], cell_a[1] + i)
            cell_b_margin = (cell_b[0], cell_b[1] + i)
            for cell in self.utils.traverse_grid(cell_a_margin, cell_b_margin):
                if (cell[0] * cell[1] < 0) or (cell[0] >= self.grid_height) or (cell[1] >= self.grid_width):
                    continue
                try:
                    if self.occupancy_grid[cell] == self.IS_OCCUPIED:
                        return True
                except:
                    self.get_logger().info(f"Sampled point is out of bounds: {cell}")
                    return True
        return False

    def check_collision_loose(self, cell_a, cell_b, margin=0):
        """
        Looser collision checking method.
        """
        for i in range(-margin, margin + 1):  # for the margin, check
            cell_a_margin = (int((cell_a[0] + cell_b[0]) / 2), int((cell_a[1] + cell_b[1]) / 2) + i)
            cell_b_margin = (cell_b[0], cell_b[1] + i)
            for cell in self.utils.traverse_grid(cell_a_margin, cell_b_margin):
                if (cell[0] * cell[1] < 0) or (cell[0] >= self.grid_height) or (cell[1] >= self.grid_width):
                    continue
                try:
                    if self.occupancy_grid[cell] == self.IS_OCCUPIED:
                        return True
                except:
                    self.get_logger().info(f"Sampled point is out of bounds: {cell}")
                    return True
        return False


def main(args=None):
    rclpy.init(args=args)
    print("Stanley Avoidance Initialized")
    stanley_avoidance_node = StanleyAvoidance()
    rclpy.spin(stanley_avoidance_node)

    stanley_avoidance_node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
