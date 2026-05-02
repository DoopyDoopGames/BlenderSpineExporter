import bpy_extras
from math import degrees, atan2, pi
from mathutils import Vector, Matrix
import importlib
from . import calculation
from . import spine_utilities

importlib.reload(calculation)
importlib.reload(spine_utilities)

#region Vertex Projections

def project_object_vertices_to_camera(geometry):
    evaluated_object = spine_utilities.resolve_object(geometry)
    mesh = evaluated_object.to_mesh()
    vertices_2d = []
    for vertex in mesh.vertices:
        vertex_2d = project_vertex_to_camera(vertex, geometry)
        vertices_2d.append(vertex_2d)
    return vertices_2d

def project_polygon_vertices_to_camera(geometry, polygon):
    vertices_2d = []
    for vertex_index in polygon.vertices:
        vertex = geometry.data.vertices[vertex_index]
        vertex_2d = project_vertex_to_camera(vertex, geometry)
        vertices_2d.append(vertex_2d)
    return vertices_2d

def project_vertex_to_camera(vertex, geometry):
    parent_coordinates = geometry.parent.matrix_world.translation if geometry.parent and geometry.parent.type == 'EMPTY' and spine_utilities.is_exportable_empty(geometry.parent) else Vector((0, 0, 0))
    parent_2d = project_point_to_camera(parent_coordinates)    
    coordinates = geometry.matrix_world @ vertex.co
    coordinates_2d = project_point_to_camera(coordinates)
    return { 
        "position": coordinates_2d - parent_2d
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
    current_x_axis_edge_length = x_axis_vector.length
    current_y_axis_edge_length = y_axis_vector.length
    base_x_axis_edge_length = (x_axis_vertex - origin_vertex).length
    base_y_axis_edge_length = (y_axis_vertex - origin_vertex).length
    scale_x = current_x_axis_edge_length / base_x_axis_edge_length if base_x_axis_edge_length > 0 else 0
    scale_y = current_y_axis_edge_length / base_y_axis_edge_length if base_y_axis_edge_length > 0 else 0
    rotation_radians = atan2(x_axis_vector.y, x_axis_vector.x)
    y_angle_radians = atan2(y_axis_vector.y, y_axis_vector.x)
    shear_y = degrees(y_angle_radians - rotation_radians - (pi / 2))
    center_2d = project_point_to_camera((origin_vertex + diagonal_vertex) / 2)
    parent_coordinates = geometry.parent.matrix_world.translation if (geometry.parent and geometry.parent.type == 'EMPTY') else Vector((0,0,0))
    parent_2d = project_point_to_camera(parent_coordinates)
    return {
        "position": center_2d - parent_2d,
        "rotation": degrees(rotation_radians),
        "scale": Vector((scale_x, scale_y, 1.0)),
        "shear": Vector((0, shear_y, 0))
    }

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

def project_transforms_empty_to_camera(empty):
    _, camera, _ = spine_utilities.resolve_scene_data()
    position = project_empty_point_to_camera(empty)
    rotation = degrees(empty.matrix_world.to_euler().z)
    x_angle, y_angle = calculation.calculate_orthographic_angles_from_camera_vertical(camera)
    shear_x = calculation.wrap_angle(90 - x_angle)
    shear_y = calculation.wrap_angle(y_angle)
    shear = Vector((shear_x, shear_y))
    return {
        "position": position,
        "rotation": rotation,
        "shear": shear
    }

def project_empty_point_to_camera(empty):
    parent = empty.parent if empty.parent and empty.parent.type == 'EMPTY' else None
    return project_world_point_to_camera(empty.matrix_world.translation, parent)

def project_world_point_to_camera(point, parent=None):
    point_2d = project_point_to_camera(point)
    if not parent:
        return point_2d
    parent_co = parent.matrix_world.translation
    parent_2d = project_point_to_camera(parent_co)
    delta_2d = point_2d - parent_2d
    return convert_delta_to_parent_local(delta_2d, parent)

def convert_delta_to_parent_local(delta_2d, parent):
    axis_x, axis_y = calculate_parent_axes_in_camera_2d(parent)
    matrix = Matrix(((axis_x.x, axis_y.x), (axis_x.y, axis_y.y)))
    if abs(matrix.determinant()) < 1e-9:
        return delta_2d
    local = matrix.inverted() @ Vector((delta_2d.x, delta_2d.y))
    local_delta = Vector((local.x, local.y))
    return local_delta

def calculate_parent_axes_in_camera_2d(parent):
    parent_coordinates = parent.matrix_world.translation
    basis = parent.matrix_world.to_3x3()
    parent_2d = project_point_to_camera(parent_coordinates)
    delta_x = parent_coordinates + basis.col[0]
    delta_y = parent_coordinates + basis.col[1]
    x = project_point_to_camera(delta_x)
    y = project_point_to_camera(delta_y)
    x_2d = x - parent_2d
    y_2d = y - parent_2d
    return x_2d, y_2d

def project_point_to_camera(point):
    scene, camera, aspect_ratio = spine_utilities.resolve_scene_data()
    point_2d = bpy_extras.object_utils.world_to_camera_view(scene, camera, point)
    return calculation.convert_point_to_center_space(point_2d, aspect_ratio)

#endregion
