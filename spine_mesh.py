import importlib
from . import calculation
from . import projection
from . import spine_bone
from . import spine_settings
from . import spine_utilities

importlib.reload(spine_bone)

#region Mesh

def resolve_single_mesh_vertex_order(mesh):
    hull = resolve_hull(mesh)
    return resolve_vertex_order(mesh, hull)

def export_spine_mesh_from_mesh(geometry, bones, bones_by_name):
    mesh = geometry.data
    hull = resolve_hull(mesh)
    vertex_order = resolve_vertex_order(mesh, hull)
    vertices = export_attachment_vertices(geometry, vertex_order, bones_by_name)
    triangles = export_spine_mesh_triangles_from_mesh(mesh, vertex_order)
    uvs = export_spine_mesh_uvs_from_mesh(mesh, vertex_order)
    return vertices, uvs, triangles, len(hull)

def count_edge_usage(mesh):
    usage_by_edge_key = {}
    for polygon in mesh.polygons:
        for edge_key in polygon.edge_keys:
            usage_by_edge_key[edge_key] = usage_by_edge_key.get(edge_key, 0) + 1
    return usage_by_edge_key

def is_mesh_closed(mesh):
    usage_by_edge_key = count_edge_usage(mesh)
    return bool(usage_by_edge_key) and all(usage == 2 for usage in usage_by_edge_key.values())

def resolve_boundary_neighbors(mesh):
    usage_by_edge_key = count_edge_usage(mesh)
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

def resolve_boundary_loops(mesh):
    neighbors_by_vertex = resolve_boundary_neighbors(mesh)
    visited_vertices = set()
    loops = []
    for vertex in sorted(neighbors_by_vertex):
        if vertex not in visited_vertices:
            loop = walk_boundary_loop(vertex, neighbors_by_vertex, visited_vertices)
            loops.append(loop)
    return loops

def resolve_hull(mesh):
    loops = resolve_boundary_loops(mesh)
    return max(loops, key=len) if loops else []

def resolve_vertex_order(mesh, hull):
    hull_vertices = set(hull)
    interior_vertices = [vertex.index for vertex in mesh.vertices if vertex.index not in hull_vertices]
    return hull + interior_vertices

def export_weighted_vertices(geometry, vertex_order, bones_by_name):
    vertices = []
    for vertex_index in vertex_order:
        bone_name = spine_bone.resolve_spine_bone_name(geometry, vertex_index)
        bone_index = bones_by_name[bone_name]
        vertices.extend([1, bone_index, 0, 0, 1])
    return vertices

def project_vertex_pixels(geometry):
    projected_vertices = projection.project_object_vertices_to_camera(geometry)
    scaling_factor = spine_utilities.resolve_scale_factor()
    return [(projected["position"].x * scaling_factor, projected["position"].y * scaling_factor) for projected in projected_vertices]

def export_unweighted_vertices(geometry, vertex_order):
    vertex_pixels = project_vertex_pixels(geometry)
    vertices = []
    for vertex_index in vertex_order:
        x, y = vertex_pixels[vertex_index]
        vertices.extend([calculation.round_value(x), calculation.round_value(y)])
    return vertices

def export_attachment_vertices(geometry, vertex_order, bones_by_name):
    is_deformed = spine_utilities.uses_deform(geometry)
    return export_unweighted_vertices(geometry, vertex_order) if is_deformed else export_weighted_vertices(geometry, vertex_order, bones_by_name)

def export_spine_mesh_triangles_from_mesh(mesh, vertex_order):
    position_by_vertex = { vertex_index: position for position, vertex_index in enumerate(vertex_order) }
    mesh.calc_loop_triangles()
    triangles = []
    for loop_triangle in mesh.loop_triangles:
        for vertex_index in loop_triangle.vertices:
            triangles.append(position_by_vertex[vertex_index])
    return triangles

def export_spine_mesh_uvs_from_mesh(mesh, vertex_order):
    uv_layer = mesh.uv_layers.active
    uv_by_vertex = {}
    for loop in mesh.loops:
        if loop.vertex_index not in uv_by_vertex:
            uv_by_vertex[loop.vertex_index] = uv_layer.data[loop.index].uv if uv_layer is not None else None
    uvs = []
    for vertex_index in vertex_order:
        uv = uv_by_vertex.get(vertex_index)
        uv_coordinates = convert_uv_to_spine(uv)
        uvs.extend(uv_coordinates)
    return uvs

def convert_uv_to_spine(uv):
    return [uv.x, 1.0 - uv.y] if uv is not None else [0.0, 0.0]

#endregion

#region Polygon

def group_loop_triangles_by_polygon(mesh):
    mesh.calc_loop_triangles()
    loop_triangles_by_polygon = {}
    for loop_triangle in mesh.loop_triangles:
        loop_triangles_by_polygon.setdefault(loop_triangle.polygon_index, []).append(loop_triangle)
    return loop_triangles_by_polygon

def is_whole_image_polygon(geometry, polygon):
    face_texture = spine_utilities.resolve_face_texture(geometry)
    is_quad = len(polygon.vertices) == 4
    has_uv_map = geometry.data.uv_layers.active is not None
    wants_whole_image = face_texture == spine_settings.FACE_TEXTURE_WHOLE_IMAGE or not has_uv_map
    return is_quad and wants_whole_image

def resolve_polygon_vertex_order(geometry, polygon):
    is_whole_image = is_whole_image_polygon(geometry, polygon)
    return resolve_whole_image_vertex_order(geometry, polygon) if is_whole_image else list(polygon.vertices)

def export_spine_mesh_from_polygon(geometry, polygon, bones, bones_by_name, loop_triangles):
    vertex_order = resolve_polygon_vertex_order(geometry, polygon)
    vertices = export_attachment_vertices(geometry, vertex_order, bones_by_name)
    if is_whole_image_polygon(geometry, polygon):
        uvs = export_spine_mesh_uvs_from_polygon()
        triangles = export_spine_mesh_triangles_from_polygon()
    else:
        uvs = export_spine_mesh_uvs_from_polygon_loops(geometry.data, polygon)
        triangles = export_spine_mesh_triangles_from_loop_triangles(polygon, loop_triangles)
    hull = export_spine_mesh_hull_from_polygon(polygon)
    return vertices, uvs, triangles, hull

def export_spine_mesh_uvs_from_polygon_loops(mesh, polygon):
    uv_layer = mesh.uv_layers.active
    uvs = []
    for loop_index in polygon.loop_indices:
        uv = uv_layer.data[loop_index].uv if uv_layer is not None else None
        uv_coordinates = convert_uv_to_spine(uv)
        uvs.extend(uv_coordinates)
    return uvs

def export_spine_mesh_triangles_from_loop_triangles(polygon, loop_triangles):
    position_by_vertex = { vertex_index: position for position, vertex_index in enumerate(polygon.vertices) }
    triangles = []
    for loop_triangle in loop_triangles:
        for vertex_index in loop_triangle.vertices:
            triangles.append(position_by_vertex[vertex_index])
    return triangles

def resolve_whole_image_vertex_order(geometry, polygon):
    vertex_indices = list(polygon.vertices)
    vertices_coordinates = [geometry.data.vertices[vertex_index].co for vertex_index in vertex_indices]
    min_value = float('inf')
    bottom_left_loop_index = 0
    for vertex_index, vertex_coordinates in enumerate(vertices_coordinates):
        value = vertex_coordinates.x + vertex_coordinates.y 
        if value < min_value:
            min_value = value
            bottom_left_loop_index = vertex_index
    vertex_indices = vertex_indices[bottom_left_loop_index:] + vertex_indices[:bottom_left_loop_index]
    vertices_coordinates = vertices_coordinates[bottom_left_loop_index:] + vertices_coordinates[:bottom_left_loop_index]
    area = 0
    for vertex_index in range(4):
        vertex_1 = vertices_coordinates[vertex_index]
        vertex_2 = vertices_coordinates[(vertex_index + 1) % 4]
        area += (vertex_2.x - vertex_1.x) * (vertex_2.y + vertex_1.y)
    if area > 0:
        vertex_indices = [vertex_indices[0], vertex_indices[3], vertex_indices[2], vertex_indices[1]]
    return vertex_indices

def export_spine_mesh_uvs_from_polygon():
    return [0, 1, 1, 1, 1, 0, 0, 0]

def export_spine_mesh_triangles_from_polygon():
    return [ 1, 2, 3, 1, 3, 0 ]

def export_spine_mesh_hull_from_polygon(polygon):
    return len(polygon.vertices)

#endregion
