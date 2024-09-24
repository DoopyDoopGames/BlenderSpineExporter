
import bpy
import bpy_extras

def normalize_vertex_from_center(vertex_2d, aspect_ratio):
    x = (vertex_2d.x - 0.5) * 2 * aspect_ratio
    y = (vertex_2d.y - 0.5) * 2
    return Vector(x, y)

def resolve_bone_name(object, vertex_index):
    return f"{object.name}{"bone" if vertex_index == 0 else f"bone{vertex_index + 1}"}"

def resolve_bone_data(name, vertex_2d):
    return {
        "name": name,
        "parent": "root",
        "x": vertex_2d.x * 100,
        "y": vertex_2d.y * 100
    }

def project_vertex_to_camera(vertex, obj, scene, camera, aspect_ratio):
    camera_coordinates = obj.matrix_world @ vertex.co
    vertex_2d = bpy_extras.object_utils.world_to_camera_view(scene, camera, camera_coordinates)
    return normalize_vertex_from_center(vertex_2d, aspect_ratio)

def project_vertices_to_camera(object):
    scene = bpy.context.scene
    camera = scene.camera

    if not camera:
        raise RuntimeError("No active camera in the scene")

    render = scene.render
    aspect_ratio = render.resolution_x / render.resolution_y

    vertices_2d = []
    for vertex in object.data.vertices:
        vertex_2d = project_vertex_to_camera(vertex, object, scene, camera, aspect_ratio)
        vertices_2d.append(vertex_2d)

    return vertices_2d