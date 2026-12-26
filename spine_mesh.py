import importlib
from collections import namedtuple
from . import calculation
from . import mesh_topology
from . import projection
from . import spine_bone
from . import spine_rigid
from . import spine_settings
from . import spine_skinned
from . import spine_utilities

importlib.reload(spine_bone)

#region Types

MeshCorner = namedtuple("MeshCorner", [
    "vertex_index",
    "uv"
])

#endregion

#region Constants

UV_PRECISION = 5

#endregion

#region Corners

def build_corner(vertex_index, uv):
    rounded_uv = tuple(round(value, UV_PRECISION) for value in uv) if uv is not None else None
    return MeshCorner(vertex_index, rounded_uv)

def resolve_polygon_corners(polygon):
    uvs = polygon.uvs if polygon.uvs is not None else [None] * len(polygon.vertices)
    return [build_corner(vertex_index, uv) for vertex_index, uv in zip(polygon.vertices, uvs)]

def resolve_mesh_corner_order(topology, vertex_order):
    corners_by_vertex = {}
    for polygon in topology.polygons:
        for corner in resolve_polygon_corners(polygon):
            vertex_corners = corners_by_vertex.setdefault(corner.vertex_index, [])
            if corner not in vertex_corners:
                vertex_corners.append(corner)
    first_corners = [corners_by_vertex.get(vertex_index, [build_corner(vertex_index, None)])[0] for vertex_index in vertex_order]
    seam_corners = [corner for vertex_index in vertex_order for corner in corners_by_vertex.get(vertex_index, [])[1:]]
    return first_corners + seam_corners

#endregion

#region Mesh

def resolve_single_mesh_corners(topology):
    hull = resolve_hull(topology)
    vertex_order = resolve_vertex_order(topology, hull)
    return resolve_mesh_corner_order(topology, vertex_order), len(hull)

def resolve_single_mesh_vertex_order(topology):
    corners, _ = resolve_single_mesh_corners(topology)
    return [corner.vertex_index for corner in corners]

def export_spine_mesh_from_mesh(geometry, snapshot, context, bones_by_name):
    corners, hull_length = resolve_single_mesh_corners(snapshot.topology)
    vertex_order = [corner.vertex_index for corner in corners]
    vertices = export_attachment_vertices(geometry, snapshot.points, context, vertex_order, bones_by_name)
    triangles = export_spine_mesh_triangles_from_mesh(snapshot.topology, corners)
    uvs = [coordinate for corner in corners for coordinate in convert_uv_to_spine(corner.uv)]
    return vertices, uvs, triangles, hull_length

def resolve_boundary_neighbors(topology):
    usage_by_edge_key = mesh_topology.count_edge_usage(topology.polygons)
    neighbors_by_vertex = {}
    for edge_key, usage in usage_by_edge_key.items():
        if usage == 1:
            first_vertex, second_vertex = edge_key
            neighbors_by_vertex.setdefault(first_vertex, []).append(second_vertex)
            neighbors_by_vertex.setdefault(second_vertex, []).append(first_vertex)
    return neighbors_by_vertex

def walk_boundary_loop(start_vertex, neighbors_by_vertex, visited_vertices):
    loop = [start_vertex]
    visited_vertices.add(start_vertex)
    current_vertex = start_vertex
    next_vertex = find_unvisited_neighbor(current_vertex, neighbors_by_vertex, visited_vertices)
    while next_vertex is not None:
        loop.append(next_vertex)
        visited_vertices.add(next_vertex)
        current_vertex = next_vertex
        next_vertex = find_unvisited_neighbor(current_vertex, neighbors_by_vertex, visited_vertices)
    return loop

def find_unvisited_neighbor(vertex, neighbors_by_vertex, visited_vertices):
    unvisited_neighbors = [neighbor for neighbor in neighbors_by_vertex[vertex] if neighbor not in visited_vertices]
    return unvisited_neighbors[0] if unvisited_neighbors else None

def resolve_boundary_loops(topology):
    neighbors_by_vertex = resolve_boundary_neighbors(topology)
    visited_vertices = set()
    loops = []
    for vertex in sorted(neighbors_by_vertex):
        if vertex not in visited_vertices:
            loop = walk_boundary_loop(vertex, neighbors_by_vertex, visited_vertices)
            loops.append(loop)
    return loops

def resolve_hull(topology):
    loops = resolve_boundary_loops(topology)
    return max(loops, key=len) if loops else []

def resolve_vertex_order(topology, hull):
    hull_vertices = set(hull)
    interior_vertices = [vertex_index for vertex_index in range(len(topology.rest_points)) if vertex_index not in hull_vertices]
    return hull + interior_vertices

def export_weighted_vertices(geometry, vertex_order, bones_by_name):
    vertices = []
    for vertex_index in vertex_order:
        bone_name = spine_bone.resolve_spine_bone_name(geometry, vertex_index)
        bone_index = bones_by_name[bone_name]
        vertices.extend([1, bone_index, 0, 0, 1])
    return vertices

def project_vertex_pixels(geometry, points):
    projected_vertices = projection.project_vertices_to_camera(points, geometry)
    scaling_factor = spine_utilities.resolve_scale_factor()
    return [(projected["position"].x * scaling_factor, projected["position"].y * scaling_factor) for projected in projected_vertices]

def export_unweighted_vertices(geometry, points, vertex_order):
    vertex_pixels = project_vertex_pixels(geometry, points)
    vertices = []
    for vertex_index in vertex_order:
        x, y = vertex_pixels[vertex_index]
        vertices.extend([calculation.round_value(x), calculation.round_value(y)])
    return vertices

def export_attachment_vertices(geometry, points, context, vertex_order, bones_by_name):
    if geometry.name in context.rigid_layouts:
        vertices = spine_rigid.export_rigid_vertices(geometry, context.rigid_layouts[geometry.name], vertex_order, bones_by_name)
    elif spine_utilities.uses_skinned_bones(geometry):
        vertices = spine_skinned.export_skinned_vertices(geometry, context.skinning, vertex_order, bones_by_name)
    elif spine_utilities.uses_deform(geometry):
        vertices = export_unweighted_vertices(geometry, points, vertex_order)
    else:
        vertices = export_weighted_vertices(geometry, vertex_order, bones_by_name)
    return vertices

def export_spine_mesh_triangles_from_mesh(topology, corners):
    position_by_corner = { corner: position for position, corner in enumerate(corners) }
    triangles = []
    for polygon in topology.polygons:
        polygon_corners = resolve_polygon_corners(polygon)
        for triangle in polygon.triangles:
            triangles.extend(position_by_corner[polygon_corners[corner_index]] for corner_index in triangle)
    return triangles

def convert_uv_to_spine(uv):
    return [uv[0], 1.0 - uv[1]] if uv is not None else [0.0, 0.0]

#endregion

#region Polygon

def is_whole_image_polygon(geometry, polygon):
    face_texture = spine_utilities.resolve_face_texture(geometry)
    is_quad = len(polygon.vertices) == 4
    wants_whole_image = face_texture == spine_settings.FACE_TEXTURE_WHOLE_IMAGE or polygon.uvs is None
    return is_quad and wants_whole_image

def resolve_polygon_vertex_order(geometry, polygon, rest_points):
    is_whole_image = is_whole_image_polygon(geometry, polygon)
    return resolve_whole_image_vertex_order(polygon, rest_points) if is_whole_image else list(polygon.vertices)

def resolve_whole_image_vertex_order(polygon, rest_points):
    positions = [(rest_points[vertex_index].x, rest_points[vertex_index].y) for vertex_index in polygon.vertices]
    corner_order = calculation.order_quad_corners(positions)
    return [polygon.vertices[corner] for corner in corner_order]

def export_spine_mesh_from_polygon(geometry, polygon, snapshot, context, bones_by_name):
    vertex_order = resolve_polygon_vertex_order(geometry, polygon, snapshot.topology.rest_points)
    vertices = export_attachment_vertices(geometry, snapshot.points, context, vertex_order, bones_by_name)
    is_whole_image = is_whole_image_polygon(geometry, polygon)
    uvs = export_whole_image_uvs() if is_whole_image else export_polygon_uvs(polygon.uvs or [None] * len(polygon.vertices))
    triangles = export_whole_image_triangles() if is_whole_image else flatten_triangles(polygon)
    hull = len(polygon.vertices)
    return vertices, uvs, triangles, hull

def export_spine_mesh_from_face_layout(polygon, layout, pixel_size):
    pixel_width, pixel_height = pixel_size
    vertices = []
    for x, y in layout.local_points:
        vertices.extend([calculation.round_value(x * pixel_width), calculation.round_value(y * pixel_height)])
    uvs = export_polygon_uvs(layout.uvs)
    triangles = flatten_triangles(polygon)
    hull = len(polygon.vertices)
    return vertices, uvs, triangles, hull

def flatten_triangles(polygon):
    return [corner_index for triangle in polygon.triangles for corner_index in triangle]

def export_polygon_uvs(uvs):
    return [coordinate for uv in uvs for coordinate in convert_uv_to_spine(uv)]

def export_whole_image_uvs():
    return [0, 1, 1, 1, 1, 0, 0, 0]

def export_whole_image_triangles():
    return [1, 2, 3, 1, 3, 0]

#endregion
