import bpy
import json

from .utilities import *

def export_skeleton(object):
    return {
        "spine": "4.2"
    }

def export_bones(object):
    bones = []
    bones.append({"name": "root", "x": 0, "y": 0})
    vertices_2d = project_vertices_to_camera(object)

    for vertex_index, vertex_2d in enumerate(vertices_2d):
        bone_name = resolve_bone_name(object, vertex_index)
        bone = resolve_bone_data(bone_name, vertex_2d)
        bones.append(bone)

    return bones

def resolve_keyframe_data(frame, translate):
    return {
        "time": frame / bpy.context.scene.render.fps,
        "x": translate.x * 100,
        "y": translate.y * 100
    }

def export_bone_translate_keyframes(object, bone, vertex_index, start_frame, end_frame):
    scene = bpy.context.scene
    camera = scene.camera

    if not camera:
        raise RuntimeError("No active camera in the scene")

    render = scene.render
    aspect_ratio = render.resolution_x / render.resolution_y

    bone_position = Vector((bone.x / 100, bone.y / 100))
    keyframes = [{}]
    
    for frame in range(start_frame, end_frame + 1):
        bpy.context.scene.frame_set(frame)
        vertex = object.data.vertices[vertex_index]
        vertex_2d = project_vertex_to_camera(vertex, object, scene, camera, aspect_ratio)
        translate = bone_position - vertex_2d
        keyframe = resolve_keyframe_data(frame, translate)
        keyframes.append(keyframe)
    
    return keyframes

def export_animations(object, bones):
    if object and object.animation_data:
        action = object.animation_data.action
        animations = {}
        
        if action:
            animation_name = action.name
            start_frame = int(action.frame_range[0])
            end_frame = int(action.frame_range[1])
            animations[animation_name] = {
                "bones": {}
            }

            for bone_index, bone in enumerate(bones):
                if (bone_index > 0):
                    translate = export_bone_translate_keyframes(object, bone, bone_index - 1, start_frame, end_frame)
                    animations["animation"]["bones"][bone["name"]] = {
                        "translate": translate
                    }
    
        return animations

def export_spine(object):
    skeleton = export_skeleton(object)
    bones = export_bones(object)
    animations = export_animations(object, bones)

    return {
        "skeleton": skeleton,
        "bones": bones,
        "animations": animations
    }

class BlenderSpineExporter(bpy.types.Operator):
    bl_idname = "object.blender_spine_exporter"
    bl_label = "Blender to Spine Exporter"
    
    def execute(self, context):
        object = bpy.context.object

        if object and object.type == 'MESH':
            spine = export_spine(object)
            output_filepath = bpy.path.abspath("//spine_export.json")

            bpy.context.window_manager.clipboard = json.dumps(spine, indent=2)

            with open(output_filepath, 'w') as f:
                json.dump(spine, f, indent=2)

            print(f"Spine exported to: {output_filepath}")

            return {'FINISHED'}

        print("Selected object is not a mesh")

        return {'CANCELLED'}