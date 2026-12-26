import bpy
from collections import namedtuple
from . import projection

#region Types

MeshPolygon = namedtuple("MeshPolygon", [
    "index",
    "vertices",
    "material_index",
    "edge_keys",
    "uvs",
    "triangles"
])

MeshTopology = namedtuple("MeshTopology", [
    "rest_points",
    "polygons",
    "has_uv_map",
    "is_closed"
])

MeshSnapshot = namedtuple("MeshSnapshot", [
    "topology",
    "local_points",
    "points",
    "projection"
])

class TopologyChangedError(Exception):
    """The mesh of an exported object gains or loses vertices or faces while it is animated"""

#endregion

#region Edges

def count_edge_usage(polygons):
    usage_by_edge_key = {}
    for polygon in polygons:
        for edge_key in polygon.edge_keys:
            usage_by_edge_key[edge_key] = usage_by_edge_key.get(edge_key, 0) + 1
    return usage_by_edge_key

def are_polygons_closed(polygons):
    usage_by_edge_key = count_edge_usage(polygons)
    return bool(usage_by_edge_key) and all(usage == 2 for usage in usage_by_edge_key.values())

#endregion

#region Reading

def read_polygon_triangles(mesh):
    mesh.calc_loop_triangles()
    triangles_by_polygon = {}
    for loop_triangle in mesh.loop_triangles:
        loop_start = mesh.polygons[loop_triangle.polygon_index].loop_start
        corners = tuple(loop_index - loop_start for loop_index in loop_triangle.loops)
        triangles_by_polygon.setdefault(loop_triangle.polygon_index, []).append(corners)
    return triangles_by_polygon

def read_polygon_uvs(polygon, uv_layer):
    return tuple(tuple(uv_layer.data[loop_index].uv) for loop_index in polygon.loop_indices) if uv_layer is not None else None

def read_polygons(mesh):
    triangles_by_polygon = read_polygon_triangles(mesh)
    uv_layer = mesh.uv_layers.active
    polygons = []
    for polygon in mesh.polygons:
        vertices = tuple(polygon.vertices)
        edge_keys = tuple(polygon.edge_keys)
        uvs = read_polygon_uvs(polygon, uv_layer)
        triangles = tuple(triangles_by_polygon.get(polygon.index, ()))
        polygons.append(MeshPolygon(polygon.index, vertices, polygon.material_index, edge_keys, uvs, triangles))
    return tuple(polygons)

def read_points(mesh):
    return tuple(vertex.co.copy() for vertex in mesh.vertices)

def read_evaluated_mesh(geometry, read_mesh):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated_object = geometry.evaluated_get(depsgraph)
    mesh = evaluated_object.to_mesh()
    try:
        result = read_mesh(mesh)
    finally:
        evaluated_object.to_mesh_clear()
    return result

#endregion

#region Capture

def capture_topology(geometry):
    evaluated_points, polygons = read_evaluated_mesh(geometry, lambda mesh: (read_points(mesh), read_polygons(mesh)))
    original_mesh = geometry.data
    is_original_topology = len(original_mesh.vertices) == len(evaluated_points) and len(original_mesh.polygons) == len(polygons)
    rest_points = read_points(original_mesh) if is_original_topology else evaluated_points
    has_uv_map = bool(polygons) and polygons[0].uvs is not None
    is_closed = are_polygons_closed(polygons)
    return MeshTopology(rest_points, polygons, has_uv_map, is_closed)

def capture_topologies(geometries):
    return { geometry.name: capture_topology(geometry) for geometry in geometries if geometry.type == 'MESH' }

def capture_snapshot(geometry, topology):
    points, polygon_count = read_evaluated_mesh(geometry, lambda mesh: (read_points(mesh), len(mesh.polygons)))
    if len(points) != len(topology.rest_points) or polygon_count != len(topology.polygons):
        frame = bpy.context.scene.frame_current
        raise TopologyChangedError(f"'{geometry.name}' has a different number of vertices or faces at frame {frame} than in the setup pose. Spine meshes can't change their vertices: disable the modifier that does this, or set the object to Don't Export")
    world_points = tuple(geometry.matrix_world @ point for point in points)
    mesh_projection = projection.project_mesh(world_points)
    return MeshSnapshot(topology, points, world_points, mesh_projection)

def capture_snapshots(geometries, topologies):
    return { geometry.name: capture_snapshot(geometry, topologies[geometry.name]) for geometry in geometries if geometry.type == 'MESH' }

#endregion
