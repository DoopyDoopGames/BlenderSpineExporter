from math import atan2, degrees, pi
from mathutils import Vector

#region Angles

X_AXIS = Vector((1.0, 0.0, 0.0))
Y_AXIS = Vector((0.0, 1.0, 0.0))

def angle_diff(angle_a, angle_b):
    d = (angle_a - angle_b) % 360.0
    if d > 180.0:
        d -= 360.0
    return abs(d)

def wrap_angle(angle):
    return (angle + 180.0) % 360.0 - 180.0

def interpolate_angle(angle_a, angle_b, progress):
    diff = angle_diff(angle_a, angle_b)
    return angle_a + diff * progress

def calculate_orthographic_angle_from_camera_vertical(camera, world_direction: Vector, eps=1e-10):
    world_to_camera = camera.matrix_world.inverted_safe().to_3x3()
    camera_direction = world_to_camera @ world_direction
    vx, vy = camera_direction.x, camera_direction.y
    if (vx * vx + vy * vy) < eps:
        return None
    angle = atan2(vx, vy)
    angle = abs(angle)
    angle = min(angle, pi - angle)
    return degrees(angle)

def calculate_orthographic_angles_from_camera_vertical(camera, eps=1e-10):
    angle_x = calculate_orthographic_angle_from_camera_vertical(camera, X_AXIS, eps)
    angle_y = calculate_orthographic_angle_from_camera_vertical(camera, Y_AXIS, eps)
    return angle_x, angle_y

def calculate_angle_from_vertical(vector):
    angle = atan2(vector.x, vector.y)
    return degrees(angle)

#endregion

#region Values

def round_value(value):
    return round(value, 3)

#endregion

#region 2D

def convert_point_to_center_space(point, aspect_ratio):
    x = round_value(((point.x - 0.5) * aspect_ratio) * 2)
    y = round_value((point.y - 0.5) * 2)
    return Vector((x, y))

#endregion
