import importlib
from . import spine_bone
from . import utilities

importlib.reload(spine_bone)
importlib.reload(utilities)

#region Mesh

def export_spine_mesh_from_mesh(geometry, bones, bones_by_name):
    boundary = resolve_boundary(geometry)
    vertices = export_spine_mesh_vertices_from_mesh(geometry, boundary, bones, bones_by_name)
    triangles = export_spine_mesh_triangles_from_mesh(geometry, boundary)
    uvs = export_spine_mesh_uvs_from_mesh(geometry, boundary)
    hull = export_spine_mesh_hull_from_mesh(boundary)
    return vertices, uvs, triangles, hull

def resolve_boundary(geometry):
    boundary = utilities.do_with_bmesh(geometry, resolve_boundary_from_bmesh, geometry)
    return boundary

def resolve_boundary_from_bmesh(mesh):
    boundary_edges = export_boundary_edges_from_bmesh(mesh)
    boundary_vertices = export_boundary_vertices_from_bmesh(mesh)
    start_vertex = boundary_vertices[0]
    boundary_vertex_indices = [start_vertex.index]
    current_vertex = start_vertex
    while len(boundary_vertex_indices) < len(boundary_vertices):
        for edge in boundary_edges:
            if current_vertex in edge.verts:
                next_vertex = edge.other_vert(current_vertex)
                if next_vertex.index not in boundary_vertex_indices:
                    boundary_vertex_indices.append(next_vertex.index)
                    current_vertex = next_vertex
                    break
    return boundary_vertex_indices

def export_boundary_edges(geometry):
    return utilities.do_with_bmesh(geometry, export_boundary_edges_from_bmesh)

def export_boundary_edges_from_bmesh(mesh):
    boundary_edges = []
    for edge in mesh.edges:
        if edge.is_boundary:
            boundary_edges.append(edge)
    return boundary_edges

def export_boundary_vertices(geometry):
    return utilities.do_with_bmesh(geometry, export_boundary_vertices_from_bmesh)

def export_boundary_vertices_from_bmesh(mesh):
    boundary_vertices = []
    for vertex in mesh.verts:
        if vertex.is_boundary and vertex not in boundary_vertices:
            boundary_vertices.append(vertex)
    return boundary_vertices

def export_spine_mesh_vertices_from_mesh(geometry, boundary, bones, bones_by_name):
    vertices = []
    for vertex_index in boundary:
        bone_name = spine_bone.resolve_spine_bone_name(geometry, vertex_index)
        bone_index = bones_by_name[bone_name]
        vertices.append(1)
        vertices.append(bone_index)
        vertices.append(0)
        vertices.append(0)
        vertices.append(1)
    return vertices

def export_spine_mesh_triangles_from_mesh(geometry, boundary):
    return utilities.do_with_bmesh(geometry, resolve_triangles_from_bmesh, boundary)

def resolve_triangles_from_bmesh(mesh, boundary):
    triangles = []
    for face in mesh.faces:
        vertex1 = face.verts[0].index
        vertex2 = face.verts[1].index
        vertex3 = face.verts[2].index
        vertex4 = face.verts[3].index
        boundary_vertex1 = boundary.index(vertex1)
        boundary_vertex2 = boundary.index(vertex2)
        boundary_vertex3 = boundary.index(vertex3)
        boundary_vertex4 = boundary.index(vertex4)
        triangles.append(boundary_vertex1)
        triangles.append(boundary_vertex2)
        triangles.append(boundary_vertex3)
        triangles.append(boundary_vertex3)
        triangles.append(boundary_vertex4)
        triangles.append(boundary_vertex1)
    return triangles

def export_spine_mesh_uvs_from_mesh(geometry, boundary):
    length = len(boundary) * 2
    uvs = [None] * length 
    uv_layer = geometry.data.uv_layers.active.data
    for polygon in geometry.data.polygons:
        for loop_index in polygon.loop_indices:
            loop = geometry.data.loops[loop_index]
            vertex_index = loop.vertex_index
            boundary_index = boundary.index(vertex_index)
            uv = uv_layer[loop_index].uv
            u_index = boundary_index * 2
            v_index = boundary_index * 2 + 1
            uvs[u_index] = uv.x
            uvs[v_index] = uv.y
    return uvs

def export_spine_mesh_hull_from_mesh(boundary):
    return len(boundary)

#endregion

#region Polygon

def export_spine_mesh_from_polygon(geometry, polygon, bones, bones_by_name):
    vertices = export_spine_mesh_vertices_from_polygon(geometry, polygon, bones, bones_by_name)
    uvs = export_spine_mesh_uvs_from_polygon()
    triangles = export_spine_mesh_triangles_from_polygon()
    hull = export_spine_mesh_hull_from_polygon(polygon)
    return vertices, uvs, triangles, hull

def export_spine_mesh_vertices_from_polygon(geometry, polygon, bones, bones_by_name):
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
    vertices = []
    for vertex_index in vertex_indices:
        bone_name = spine_bone.resolve_spine_bone_name(geometry, vertex_index)
        bone_index = bones_by_name[bone_name]
        vertices.extend([1, bone_index, 0, 0, 1])
    return vertices

def export_spine_mesh_uvs_from_polygon():
    return [0, 1, 1, 1, 1, 0, 0, 0]

def export_spine_mesh_triangles_from_polygon():
    return [ 1, 2, 3, 1, 3, 0 ]

def export_spine_mesh_hull_from_polygon(polygon):
    return len(polygon.vertices)

#endregion