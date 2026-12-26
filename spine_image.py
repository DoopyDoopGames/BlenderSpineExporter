from collections import namedtuple
from . import calculation
from . import spine_settings
from . import spine_utilities

#region Types

FaceCorners = namedtuple("FaceCorners", [
    "origin",
    "x_axis",
    "y_axis",
    "diagonal"
])

FaceLayout = namedtuple("FaceLayout", [
    "corners",
    "size",
    "is_region",
    "local_points",
    "uvs"
])

#endregion

#region Constants

FULL_IMAGE_UVS = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
FULL_IMAGE_UV_TOLERANCE = 0.02
MINIMUM_UV_AREA = 1e-9
MINIMUM_FACE_SIZE = 1e-6

#endregion

#region Corners

def order_quad_corners_by_image(polygon, rest_points):
    has_usable_uvs = polygon.uvs is not None and abs(calculation.calculate_signed_area(polygon.uvs)) > MINIMUM_UV_AREA
    rest_positions = [(rest_points[vertex_index].x, rest_points[vertex_index].y) for vertex_index in polygon.vertices]
    positions = polygon.uvs if has_usable_uvs else rest_positions
    return calculation.order_quad_corners(positions)

def resolve_quad_corners(polygon, rest_points):
    corner_order = order_quad_corners_by_image(polygon, rest_points)
    origin, x_axis, diagonal, y_axis = [polygon.vertices[corner] for corner in corner_order]
    return FaceCorners(origin, x_axis, y_axis, diagonal)

def calculate_corner_area(vertices, corner, rest_points):
    origin = rest_points[vertices[corner]]
    next_point = rest_points[vertices[(corner + 1) % len(vertices)]]
    previous_point = rest_points[vertices[corner - 1]]
    return (next_point - origin).cross(previous_point - origin).length

def resolve_widest_corners(polygon, rest_points):
    vertices = polygon.vertices
    widest_corner = max(range(len(vertices)), key=lambda corner: calculate_corner_area(vertices, corner, rest_points))
    next_corner = (widest_corner + 1) % len(vertices)
    return FaceCorners(vertices[widest_corner], vertices[next_corner], vertices[widest_corner - 1], None)

def resolve_face_corners(polygon, rest_points):
    is_quad = len(polygon.vertices) == 4
    return resolve_quad_corners(polygon, rest_points) if is_quad else resolve_widest_corners(polygon, rest_points)

def resolve_face_center(corners, points):
    is_quad = corners.diagonal is not None
    first_vertex, second_vertex = (corners.origin, corners.diagonal) if is_quad else (corners.x_axis, corners.y_axis)
    return (points[first_vertex] + points[second_vertex]) / 2

def measure_face(corners, points):
    width = (points[corners.x_axis] - points[corners.origin]).length
    height = (points[corners.y_axis] - points[corners.origin]).length
    return width, height

def resolve_face_size(corners, points, rest_points):
    setup_size = measure_face(corners, points)
    rest_size = measure_face(corners, rest_points)
    return tuple(setup_length if setup_length > MINIMUM_FACE_SIZE else rest_length for setup_length, rest_length in zip(setup_size, rest_size))

#endregion

#region Layout

def calculate_local_points(polygon, corners, rest_points):
    center = resolve_face_center(corners, rest_points)
    x_axis = rest_points[corners.x_axis] - rest_points[corners.origin]
    y_axis = rest_points[corners.y_axis] - rest_points[corners.origin]
    return tuple(calculation.solve_plane_coordinates(rest_points[vertex_index] - center, x_axis, y_axis) for vertex_index in polygon.vertices)

def is_full_image(polygon, corners):
    uv_by_vertex = dict(zip(polygon.vertices, polygon.uvs))
    ordered_uvs = [uv_by_vertex[vertex_index] for vertex_index in (corners.origin, corners.x_axis, corners.diagonal, corners.y_axis)]
    return all(abs(value - full_value) <= FULL_IMAGE_UV_TOLERANCE for uv, full_uv in zip(ordered_uvs, FULL_IMAGE_UVS) for value, full_value in zip(uv, full_uv))

def is_region_face(polygon, corners, face_texture):
    is_quad = corners.diagonal is not None
    wants_whole_image = face_texture == spine_settings.FACE_TEXTURE_WHOLE_IMAGE or polygon.uvs is None
    return is_quad and (wants_whole_image or is_full_image(polygon, corners))

def calculate_face_layout(polygon, points, rest_points, face_texture):
    corners = resolve_face_corners(polygon, rest_points)
    size = resolve_face_size(corners, points, rest_points)
    is_region = is_region_face(polygon, corners, face_texture)
    local_points = calculate_local_points(polygon, corners, rest_points)
    uvs = polygon.uvs if polygon.uvs is not None else calculation.normalize_to_bounds(local_points)
    return FaceLayout(corners, size, is_region, local_points, uvs)

def resolve_face_layouts(geometry, snapshot):
    face_texture = spine_utilities.resolve_face_texture(geometry)
    rest_points = snapshot.topology.rest_points
    return [calculate_face_layout(polygon, snapshot.points, rest_points, face_texture) for polygon in snapshot.topology.polygons]

def resolve_face_pixel_size(layout):
    width, height = layout.size
    pixel_width = spine_utilities.scale_value(width)
    pixel_height = spine_utilities.scale_value(height)
    return pixel_width, pixel_height

#endregion
