import bpy_extras
from math import radians
from mathutils import Matrix, Vector
import importlib
from . import calculation
from . import spine_utilities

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

#region Vertex Projections

def project_object_vertices_to_camera(geometry):
    evaluated_object = spine_utilities.resolve_object(geometry)
    mesh = evaluated_object.to_mesh()
    vertices_2d = []
    for vertex in mesh.vertices:
        vertex_2d = project_vertex_to_camera(vertex, geometry)
        vertices_2d.append(vertex_2d)
    evaluated_object.to_mesh_clear()
    return vertices_2d

def project_vertex_to_camera(vertex, geometry):
    coordinates = geometry.matrix_world @ vertex.co
    position = project_point_relative_to_reference(coordinates, geometry)
    return {
        "position": position
    }

def project_object_polygon_centers_to_camera(geometry):
    centers_2d = []
    for polygon in geometry.data.polygons:
        center_2d = project_object_polygon_center_to_camera(polygon, geometry)
        centers_2d.append(center_2d)
    return centers_2d

def project_object_polygon_center_to_camera(polygon, geometry):
    origin_vertex = geometry.matrix_world @ geometry.data.vertices[polygon.vertices[0]].co
    diagonal_vertex = geometry.matrix_world @ geometry.data.vertices[polygon.vertices[2]].co
    x_axis_vertex = geometry.matrix_world @ geometry.data.vertices[polygon.vertices[1]].co
    y_axis_vertex = geometry.matrix_world @ geometry.data.vertices[polygon.vertices[3]].co
    origin_point = project_point_to_camera(origin_vertex)
    x_axis_point = project_point_to_camera(x_axis_vertex)
    y_axis_point = project_point_to_camera(y_axis_vertex)
    x_axis_vector = x_axis_point - origin_point
    y_axis_vector = y_axis_point - origin_point
    base_x_axis_edge_length = (x_axis_vertex - origin_vertex).length
    base_y_axis_edge_length = (y_axis_vertex - origin_vertex).length
    x_axis_per_world_unit = x_axis_vector / base_x_axis_edge_length if base_x_axis_edge_length > 0 else x_axis_vector * 0
    y_axis_per_world_unit = y_axis_vector / base_y_axis_edge_length if base_y_axis_edge_length > 0 else y_axis_vector * 0
    basis = calculation.decompose_basis_2d(x_axis_per_world_unit, y_axis_per_world_unit)
    center_point = (origin_vertex + diagonal_vertex) / 2
    position = project_point_relative_to_reference(center_point, geometry)
    return {
        "position": position,
        "rotation": basis["rotation"],
        "scale": basis["scale"],
        "shear": basis["shear"]
    }

#endregion

#region Facing

def calculate_projected_polygon_area(polygon, geometry):
    points_2d = []
    for vertex_index in polygon.vertices:
        world_point = geometry.matrix_world @ geometry.data.vertices[vertex_index].co
        point_2d = project_point_to_camera(world_point)
        points_2d.append(point_2d)
    doubled_area = 0.0
    for index, point_2d in enumerate(points_2d):
        next_point_2d = points_2d[(index + 1) % len(points_2d)]
        doubled_area += point_2d.x * next_point_2d.y - next_point_2d.x * point_2d.y
    return doubled_area / 2

def is_polygon_facing_camera(polygon, geometry):
    projected_area = calculate_projected_polygon_area(polygon, geometry)
    return projected_area > 0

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

def project_point_to_camera(point):
    scene, camera, aspect_ratio = spine_utilities.resolve_scene_data()
    point_2d = bpy_extras.object_utils.world_to_camera_view(scene, camera, point)
    return calculation.convert_point_to_center_space(point_2d, aspect_ratio)

#endregion
