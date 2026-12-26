import bpy_extras
from math import radians
from mathutils import Matrix, Vector
from mathutils import geometry as geometry_utilities
import importlib
from . import calculation
from . import spine_image
from . import spine_utilities
from . import utilities

importlib.reload(calculation)
importlib.reload(spine_utilities)

#region Constants

WORLD_ORIGIN = Vector((0.0, 0.0, 0.0))

PROJECTION_DERIVATIVE_STEP = 0.01

#endregion

#region Reference Points

def resolve_reference_point(geometry):
    ancestor = spine_utilities.resolve_exportable_empty_ancestor(geometry)
    return ancestor.matrix_world.translation if ancestor is not None else WORLD_ORIGIN

def project_point_relative_to_reference(point, geometry):
    reference_point = resolve_reference_point(geometry)
    reference_2d = project_point_to_camera(reference_point)
    point_2d = project_point_to_camera(point)
    return point_2d - reference_2d

#endregion

#region Mesh Projections

def project_vertices_to_camera(points, geometry):
    reference_point = resolve_reference_point(geometry)
    reference_2d = project_point_to_camera(reference_point)
    vertices_2d = []
    for point in points:
        point_2d = project_point_to_camera(point)
        vertices_2d.append({ "position": point_2d - reference_2d })
    return vertices_2d

def divide_by_length(vector, length):
    return vector / length if length > 0 else vector * 0

def project_face_to_camera(layout, points, geometry):
    corners = layout.corners
    width, height = layout.size
    origin_2d = project_point_to_camera(points[corners.origin])
    x_axis_2d = project_point_to_camera(points[corners.x_axis])
    y_axis_2d = project_point_to_camera(points[corners.y_axis])
    x_axis_per_world_unit = divide_by_length(x_axis_2d - origin_2d, width)
    y_axis_per_world_unit = divide_by_length(y_axis_2d - origin_2d, height)
    basis = calculation.decompose_basis_2d(x_axis_per_world_unit, y_axis_per_world_unit)
    center_point = spine_image.resolve_face_center(corners, points)
    position = project_point_relative_to_reference(center_point, geometry)
    return {
        "position": position,
        "rotation": basis["rotation"],
        "scale": basis["scale"],
        "shear": basis["shear"]
    }

#endregion

#region Facing

def calculate_projected_polygon_area(polygon_points):
    points_2d = [project_point_to_camera(point) for point in polygon_points]
    positions = [(point_2d.x, point_2d.y) for point_2d in points_2d]
    return calculation.calculate_signed_area(positions)

def is_plane_facing_camera(polygon_points):
    _, camera, _ = spine_utilities.resolve_scene_data()
    normal = geometry_utilities.normal(polygon_points)
    direction_to_camera = camera.matrix_world.translation - polygon_points[0]
    return normal.dot(direction_to_camera) > 0

def is_polygon_facing_camera(polygon_points):
    is_fully_in_front = all(is_point_in_front_of_camera(point) for point in polygon_points)
    return calculate_projected_polygon_area(polygon_points) > 0 if is_fully_in_front else is_plane_facing_camera(polygon_points)

def is_any_point_in_front_of_camera(points):
    return any(is_point_in_front_of_camera(point) for point in points)

#endregion

#region Empty Projections

def project_empty_to_camera(empty):
    if (spine_utilities.is_exportable_empty(empty)):
        return project_empty_position_to_camera(empty)
    return project_transforms_empty_to_camera(empty)

def project_empty_position_to_camera(empty):
    position = project_empty_point_to_camera(empty)
    return {
        "position": position
    }

def resolve_plane_matrix(empty):
    _, world_rotation, _ = empty.matrix_world.decompose()
    twist_degrees = calculation.calculate_twist_about_local_z(world_rotation)
    untwist = Matrix.Rotation(radians(-twist_degrees), 4, 'Z')
    plane_matrix = empty.matrix_world @ untwist
    return plane_matrix, twist_degrees

def project_direction_to_camera(origin, direction):
    offset = direction * PROJECTION_DERIVATIVE_STEP
    forward_point = origin + offset
    backward_point = origin - offset
    forward_2d = project_point_to_camera(forward_point)
    backward_2d = project_point_to_camera(backward_point)
    return (forward_2d - backward_2d) / (2 * PROJECTION_DERIVATIVE_STEP)

def project_plane_axes_to_camera(plane_matrix):
    origin = plane_matrix.translation
    x_axis_direction = plane_matrix.col[0].to_3d()
    y_axis_direction = plane_matrix.col[1].to_3d()
    x_axis_2d = project_direction_to_camera(origin, x_axis_direction)
    y_axis_2d = project_direction_to_camera(origin, y_axis_direction)
    return calculation.decompose_basis_2d(x_axis_2d, y_axis_2d)

def project_transforms_empty_to_camera(empty):
    position = project_empty_point_to_camera(empty)
    plane_matrix, twist_degrees = resolve_plane_matrix(empty)
    axes = project_plane_axes_to_camera(plane_matrix)
    return {
        "position": position,
        "axes": axes,
        "rotation": twist_degrees
    }

def project_empty_point_to_camera(empty):
    return project_point_relative_to_reference(empty.matrix_world.translation, empty)

#endregion

#region Camera

def calculate_missing_camera_distance(point):
    _, camera, _ = spine_utilities.resolve_scene_data()
    is_perspective = utilities.is_perspective_camera(camera)
    distance = -(camera.matrix_world.inverted() @ point).z if is_perspective else 0.0
    return camera.data.clip_start - distance if is_perspective else 0.0

def is_point_in_front_of_camera(point):
    return calculate_missing_camera_distance(point) <= 0

def push_in_front_of_camera(point):
    _, camera, _ = spine_utilities.resolve_scene_data()
    missing_distance = calculate_missing_camera_distance(point)
    view_direction = -camera.matrix_world.col[2].to_3d().normalized()
    return point + view_direction * missing_distance if missing_distance > 0 else point

def project_point_to_camera(point):
    scene, camera, aspect_ratio = spine_utilities.resolve_scene_data()
    visible_point = push_in_front_of_camera(point)
    point_2d = bpy_extras.object_utils.world_to_camera_view(scene, camera, visible_point)
    return calculation.convert_point_to_center_space(point_2d, aspect_ratio)

#endregion
