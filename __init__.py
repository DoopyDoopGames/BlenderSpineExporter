bl_info = {
    "name": "Blender to Spine Exporter Addon",
    "blender": (4, 1, 1),
    "category": "Tool",
}

import bpy
import json
import math
import mathutils
from .mesh_exporter import *

def normalize_vertex_from_center(vertex_2d, aspect_ratio):
    x = ((vertex_2d.x - 0.5) * aspect_ratio) * 2
    y = (vertex_2d.y - 0.5) * 2
    return Vector((round(x, 3), round(y, 3)))

def resolve_bone_name(object, vertex_index):
    bone_name_suffix = "bone" if vertex_index == 0 else f"bone{vertex_index + 1}"
    return f"{object.name}_{bone_name_suffix}"

def resolve_bone_data(name, vertex_2d):
    return {
        "name": name,
        "parent": "root",
        "x": round(vertex_2d.x * 100, 3),
        "y": round(vertex_2d.y * 100, 3)
    }

def project_vertex_to_camera(vertex, object, scene, camera, aspect_ratio):
    camera_coordinates = object.matrix_world @ vertex.co
    vertex_2d = bpy_extras.object_utils.world_to_camera_view(scene, camera, camera_coordinates)
    return normalize_vertex_from_center(vertex_2d, aspect_ratio)

def project_vertices_to_camera(object):
    scene = bpy.context.scene
    camera = scene.camera

    if not camera:
        raise RuntimeError("No active camera in the scene")

    render = scene.render
    aspect_ratio = render.resolution_x / render.resolution_y

    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated_object = object.evaluated_get(depsgraph)

    mesh = evaluated_object.to_mesh()

    vertices_2d = []
    for vertex in mesh.vertices:
        vertex_2d = project_vertex_to_camera(vertex, object, scene, camera, aspect_ratio)
        vertices_2d.append(vertex_2d)

    return vertices_2d

def export_skeleton():
    return {
        "spine": "4.2"
    }

def export_bones(rig, objects):
    if rig.animation_data is not None:
        rig.animation_data_clear()

    bones = []
    bones.append({"name": "root", "x": 0, "y": 0})
    
    for object in objects:

        vertices_2d = project_vertices_to_camera(object)

        for vertex_index, vertex_2d in enumerate(vertices_2d):
            bone_name = resolve_bone_name(object, vertex_index)
            bone = resolve_bone_data(bone_name, vertex_2d)
            bones.append(bone)

    return bones

def resolve_keyframe_data(frame, translate):
    return {
        "time": round(frame / bpy.context.scene.render.fps, 3),
        "x": round(translate.x * 100, 3),
        "y": round(translate.y * 100, 3)
    }

def export_bone_translate_keyframes(object, bone, bone_index, start_frame, end_frame):
    scene = bpy.context.scene
    camera = scene.camera

    if not camera:
        raise RuntimeError("No active camera in the scene")

    render = scene.render
    aspect_ratio = render.resolution_x / render.resolution_y

    bone_position = Vector((bone["x"] / 100, bone["y"] / 100))
    keyframes = [{}]
    
    for frame in range(start_frame, end_frame + 1):
        bpy.context.scene.frame_set(frame)

        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated_object = object.evaluated_get(depsgraph)

        mesh = evaluated_object.to_mesh()
        vertex = mesh.vertices[bone_index]

        vertex_2d = project_vertex_to_camera(vertex, object, scene, camera, aspect_ratio)
        translate = vertex_2d - bone_position
        keyframe = resolve_keyframe_data(frame, translate)
        keyframes.append(keyframe)

    return keyframes

def export_animations(rig, objects, bones):
    animations = {}

    for action in bpy.data.actions:
            
        if action:
            scene = bpy.context.scene
            camera = scene.camera

            if not camera:
                raise RuntimeError("No active camera in the scene")

            render = scene.render
            aspect_ratio = render.resolution_x / render.resolution_y

            depsgraph = bpy.context.evaluated_depsgraph_get()
            animation_name = action.name
            start_frame = int(action.frame_range[0])
            end_frame = int(action.frame_range[1])
            animations[animation_name] = {
                "bones": {}
            }

            rig.animation_data_create()
            rig.animation_data.action = action

            for object in objects:
                evaluated_object = object.evaluated_get(depsgraph)

                for frame in range(start_frame, end_frame + 1):
                    bpy.context.scene.frame_set(frame)

                    for vertex_index, vertex in enumerate(evaluated_object.data.vertices):
                        bone_name = resolve_bone_name(object, vertex_index)
                        bone = next((b for b in bones if b["name"] == bone_name), None)

                        if bone:
                            bone_position = Vector((bone["x"] / 100, bone["y"] / 100))
                            if bone_name not in animations[animation_name]["bones"]:
                                animations[animation_name]["bones"][bone_name] = {
                                    "translate": []
                                }
                            vertex_2d = project_vertex_to_camera(vertex, evaluated_object, scene, camera, aspect_ratio)
                            translate = vertex_2d - bone_position
                            keyframe = resolve_keyframe_data(frame, translate)
                            animations[animation_name]["bones"][bone_name]["translate"].append(keyframe)


    return animations

def export_spine(rig, objects):
    skeleton = export_skeleton()
    bones = export_bones(rig, objects)
    animations = export_animations(rig, objects, bones)

    return {
        "skeleton": skeleton,
        "bones": bones,
        "animations": animations
    }

def find_objects_for_export():
    objects = []

    for obj in bpy.context.scene.objects:
        if obj.type == 'MESH' and obj.name.startswith("bones_"):
            objects.append(obj)

    return objects

class BlenderSpineExporter(bpy.types.Operator):
    bl_idname = "object.blender_spine_exporter"
    bl_label = "Blender to Spine Exporter"
    
    def execute(self, context):
        rig = bpy.context.object
        objects = find_objects_for_export()
        spine = export_spine(rig, objects)
        output_filepath = bpy.path.abspath("//spine_export.json")

        bpy.context.window_manager.clipboard = json.dumps(spine, indent=2)

        with open(output_filepath, 'w') as f:
            json.dump(spine, f, indent=2)

        print(f"Spine exported to: {output_filepath}")

        return {'FINISHED'}

def export_mesh_uvs(obj):
    if obj.data.uv_layers:
        uv_layer = obj.data.uv_layers.active.data
        uv_data = []
        
        for _, uv in enumerate(uv_layer):
            uv_data.append(uv.uv.x)
            uv_data.append(uv.uv.y)

        return uv_data

def export_mesh_vertices(obj):
    vertices_2d = project_vertices_to_camera(obj)
    vertices = []
    for i, (x, y) in enumerate(vertices_2d):
        vertices.append(x * 100)
        vertices.append(y * 100)
    
    return vertices

def export_mesh_triangles(obj):
    obj.data.calc_loop_triangles()
    triangle_data = []
    for tri in obj.data.loop_triangles:
        vertices = tri.vertices
        triangle_data.append(vertices[0])
        triangle_data.append(vertices[1])
        triangle_data.append(vertices[2])

    return triangle_data

def export_mesh_hull(obj):
    return 4

def export_attachments(obj):
    name = obj.name
    uvs = export_mesh_uvs(obj)
    vertices = export_mesh_vertices(obj)
    triangles = export_mesh_triangles(obj)
    hull = export_mesh_hull(obj)
    attachment ={
        "type": "mesh",
        "uvs": uvs,
        "vertices": vertices,
        "triangles": triangles,
        "hull": hull
    }

    attachments = {}
    attachments[name] = {}
    attachments[name][name] = attachment

    return attachments

class BlenderMeshExporter(bpy.types.Operator):
    bl_idname = "object.blender_mesh_exporter"
    bl_label = "Blender to Spine Mesh Exporter"
    
    def execute(self, context):
        obj = bpy.context.object

        if obj and obj.type == 'MESH':
            skeleton = {
                "spine": "4.2"
            }
            bones = [
                {"name": "root", "x": 0, "y": 0}
            ]
            slots = [
                { "name": "plane", "bone": "root", "attachment": "plane" }
            ]
            skins = [
                {
                    "name": "default",
                    "attachments": export_attachments(obj),
                }
            ]
            data = {
                "skeleton": skeleton,
                "bones": bones,
                "slots": slots,
                "skins": skins,
            }

            output_filepath = bpy.path.abspath("//mesh_export.json")

            bpy.context.window_manager.clipboard = json.dumps(data, indent=2)

            with open(output_filepath, 'w') as f:
                json.dump(data, f, indent=2)

            print(f"Mesh data exported to: {output_filepath}")

            return {'FINISHED'}

        print("Selected object is not a mesh!")

        return {'CANCELLED'}

class BlenderSpineExporterPanel(bpy.types.Panel):
    bl_label = "Blender to Spine Exporter"
    bl_idname = "OBJECT_PT_blender_spine_exporter"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Tool"

    def draw(self, context):
        layout = self.layout
        layout.operator("object.blender_spine_exporter")
        layout.operator("object.blender_mesh_exporter")

def register():
    bpy.utils.register_class(BlenderSpineExporterPanel)
    bpy.utils.register_class(BlenderSpineExporter)
    bpy.utils.register_class(BlenderMeshExporter)

def unregister():
    bpy.utils.unregister_class(BlenderSpineExporterPanel)
    bpy.utils.unregister_class(BlenderSpineExporter)
    bpy.utils.unregister_class(BlenderMeshExporter)

if __name__ == "__main__":
    register()