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
    # vertices = []
    # for vertex_index in polygon.vertices:
    #     bone_name = spine_bone.resolve_spine_bone_name(geometry, vertex_index)
    #     bone_index = bones_by_name[bone_name]
    #     vertices.append(1)
    #     vertices.append(bone_index)
    #     vertices.append(0)
    #     vertices.append(0)
    #     vertices.append(1)
    # return vertices

    mesh = geometry.data
    # 1. Get the 4 vertex indices and their local coordinates
    # We stay in local space to avoid 'world rotation' confusion
    indices = list(polygon.vertices)
    coords = [mesh.vertices[i].co for i in indices]

    # 2. Find the "Bottom-Left" corner index within the existing loop
    # We use (x + y) as a heuristic: the lowest value is the bottom-left-most
    min_val = float('inf')
    bl_loop_idx = 0
    for i, co in enumerate(coords):
        # Weighting x and y equally to find the 'lowest-leftest' corner
        val = co.x + co.y 
        if val < min_val:
            min_val = val
            bl_loop_idx = i

    # Shift the indices list so the Bottom-Left vertex is at index 0
    # e.g., [2, 3, 0, 1] -> [0, 1, 2, 3]
    indices = indices[bl_loop_idx:] + indices[:bl_loop_idx]
    coords = coords[bl_loop_idx:] + coords[:bl_loop_idx]

    # 3. Determine Winding Order (Shoelace Formula)
    # This tells us if the quad goes CCW or CW
    area = 0
    for i in range(4):
        v1 = coords[i]
        v2 = coords[(i + 1) % 4]
        area += (v2.x - v1.x) * (v2.y + v1.y)
    
    # If area > 0, it's Clockwise. Spine expects CCW for [BL, TL, TR, BR].
    # If it's CW, we flip the remaining 3 vertices to make it CCW.
    if area > 0:
        # Keep BL at index 0, but reverse the rest: [BL, BR, TR, TL] -> [BL, TL, TR, BR]
        indices = [indices[0], indices[3], indices[2], indices[1]]

    # 4. Map to Spine format
    vertices = []
    for vertex_index in indices:
        bone_name = spine_bone.resolve_spine_bone_name(mesh, vertex_index)
        bone_index = bones_by_name[bone_name]
        # [num_bones, bone_index, bind_x, bind_y, weight]
        vertices.extend([1, bone_index, 0, 0, 1])
    return vertices

def export_spine_mesh_uvs_from_polygon():
    return [0, 1, 1, 1, 1, 0, 0, 0]

def export_spine_mesh_triangles_from_polygon():
    return [ 1, 2, 3, 1, 3, 0 ]

def export_spine_mesh_hull_from_polygon(polygon):
    return len(polygon.vertices)

#endregion