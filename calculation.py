from math import atan2, degrees, pi
from mathutils import Vector

#region Angles

MINIMUM_SETUP_SCALE = 0.001
PIXEL_PRECISION = 3

def wrap_angle(angle):
    return (angle + 180.0) % 360.0 - 180.0

def unwrap_angle(angle, previous_angle):
    return wrap_angle(angle) if previous_angle is None else previous_angle + wrap_angle(angle - previous_angle)

def calculate_twist_about_local_z(rotation):
    twist_radians = 2.0 * atan2(rotation.z, rotation.w)
    twist_degrees = degrees(twist_radians)
    return wrap_angle(twist_degrees)

#endregion

#region Values

def round_value(value):
    return round(value, PIXEL_PRECISION)

def clamp_away_from_zero(value, minimum):
    signed_minimum = minimum if value >= 0 else -minimum
    return value if abs(value) >= minimum else signed_minimum

def clamp_setup_scale(scale):
    scale_x = clamp_away_from_zero(scale.x, MINIMUM_SETUP_SCALE)
    scale_y = clamp_away_from_zero(scale.y, MINIMUM_SETUP_SCALE)
    return Vector((scale_x, scale_y, scale.z))

#endregion

#region 2D

def calculate_signed_area(positions):
    doubled_area = 0.0
    for index, (x, y) in enumerate(positions):
        next_x, next_y = positions[(index + 1) % len(positions)]
        doubled_area += x * next_y - next_x * y
    return doubled_area / 2

def order_quad_corners(positions):
    bottom_left_corner = min(range(4), key=lambda corner: positions[corner][0] + positions[corner][1])
    first, second, third, fourth = [(bottom_left_corner + step) % 4 for step in range(4)]
    is_clockwise = calculate_signed_area(positions) < 0
    return (first, fourth, third, second) if is_clockwise else (first, second, third, fourth)

def solve_plane_coordinates(offset, x_axis, y_axis):
    x_axis_squared = x_axis.dot(x_axis)
    y_axis_squared = y_axis.dot(y_axis)
    axes_product = x_axis.dot(y_axis)
    x_product = offset.dot(x_axis)
    y_product = offset.dot(y_axis)
    determinant = x_axis_squared * y_axis_squared - axes_product * axes_product
    is_solvable = determinant > 1e-9 * x_axis_squared * y_axis_squared
    x = (x_product * y_axis_squared - y_product * axes_product) / determinant if is_solvable else 0.0
    y = (y_product * x_axis_squared - x_product * axes_product) / determinant if is_solvable else 0.0
    return x, y

def normalize_to_bounds(positions):
    x_values = [x for x, _ in positions]
    y_values = [y for _, y in positions]
    minimum_x, minimum_y = min(x_values), min(y_values)
    width = (max(x_values) - minimum_x) or 1.0
    height = (max(y_values) - minimum_y) or 1.0
    return tuple(((x - minimum_x) / width, (y - minimum_y) / height) for x, y in positions)

def convert_point_to_center_space(point, aspect_ratio):
    x = ((point.x - 0.5) * aspect_ratio) * 2
    y = (point.y - 0.5) * 2
    return Vector((x, y))

def decompose_basis_2d(x_axis_vector, y_axis_vector):
    rotation_radians = atan2(x_axis_vector.y, x_axis_vector.x)
    y_angle_radians = atan2(y_axis_vector.y, y_axis_vector.x)
    shear_y_degrees = degrees(y_angle_radians - rotation_radians - (pi / 2))
    shear_y = wrap_angle(shear_y_degrees)
    return {
        "rotation": degrees(rotation_radians),
        "scale": Vector((x_axis_vector.length, y_axis_vector.length, 1.0)),
        "shear": Vector((0.0, shear_y, 0.0))
    }

#endregion
