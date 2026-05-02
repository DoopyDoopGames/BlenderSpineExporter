import bmesh
import bpy
import json
import os
import sys

#region Mesh

DEFAULT_FILENAME = "skeleton.json"

def do_with_bmesh(geometry, action, *arguments):
    mesh = bmesh.new()
    try:
        mesh.from_mesh(geometry.data)
        result = action(mesh, *arguments)
        mesh.to_mesh(geometry.data)
        geometry.data.update()
        return result
    finally:
        mesh.free()

#endregion

#region Animation

def resolve_animation_action_data(action):
    start_frame = int(action.frame_range[0])
    end_frame = int(action.frame_range[1])
    return action.name, start_frame, end_frame

def reset_animation(rig):
    if rig.animation_data is not None:
        rig.animation_data_clear()
    
def update_animation(rig, action):
    if rig.animation_data is None:
        rig.animation_data_create()
    rig.animation_data.action = action

def reset_frames():
    bpy.context.scene.frame_set(0)

#endregion

#region File

def resolve_output_filepath(skeleton_name):
    return os.path.join(bpy.path.abspath("//"), skeleton_name + ".json") if skeleton_name else DEFAULT_FILENAME

def save_file(spine):
    output_filepath = resolve_output_filepath(bpy.context.scene.skeleton_name)
    with open(output_filepath, 'w', encoding='utf-8') as f:
        json.dump(spine, f, indent=2, separators=(",", ":"), ensure_ascii=False)

def notify_user(message):
    output_filepath = resolve_output_filepath(bpy.context.scene.skeleton_name)
    print(f"{message} to: {output_filepath}")

#endregion

#region Blender

def get_geometry_depth(geometry, camera):
    min_depth = sys.float_info.max
    for polygon in geometry.data.polygons:
        depth = get_polygon_depth(geometry, polygon, camera)
        if depth < min_depth:
            min_depth = depth
    return min_depth

def get_polygon_depth(geometry, polygon, camera):
    vertex_0 = geometry.matrix_world @ geometry.data.vertices[polygon.vertices[0]].co
    vertex_2 = geometry.matrix_world @ geometry.data.vertices[polygon.vertices[2]].co
    center_world = (vertex_0 + vertex_2) / 2
    camera_space_position = camera.matrix_world.inverted() @ center_world
    return camera_space_position.z

def is_perspective_camera(camera):
    return camera.data.type == 'PERSP'

#endregion