bl_info = {
    "name": "Blender to Spine Exporter Addon",
    "blender": (4, 2, 0),
    "category": "Tool",
}

#region Imports

import os
import bpy
import bpy_extras
import json
from mathutils import Vector

#endregion

#region Export Utilities

def reset_animation(rig):
    if rig.animation_data is not None:
        rig.animation_data_clear()

def find_rig():
    selected_object = bpy.context.object

    if selected_object.type == 'ARMATURE':
        return selected_object

    for object in bpy.context.scene.objects:
        if object.type == 'ARMATURE' and object.name.startswith("rig_"):
            return object

    return None

def find_objects_for_export(rig):
    objects = []

    for object in rig.children:
        if object.type == 'MESH' and object.name.startswith("bones_"):
            objects.append(object)

    return objects

def export_spine(spine, exporter, message):
    rig = find_rig()

    if rig is not None:
        spine = exporter(rig)
        save_file(spine)
        notify_user(message)

    return {'FINISHED'}

def save_file(spine):
    output_filepath = resolve_output_filepath()

    with open(output_filepath, 'w') as f:
        json.dump(spine, f, indent=2)


def notify_user(message):
    output_filepath = resolve_output_filepath()
    print(f"{message} to: {output_filepath}")

def resolve_output_filepath():
    return os.path.join(bpy.path.abspath("//"), bpy.context.scene.skeleton_name + ".json") if bpy.context.scene.skeleton_name else "skeleton.json"

#endregion

#region Projection Utilities

def project_object_vertices_to_camera(object):
    scene = bpy.context.scene
    camera = scene.camera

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

def project_polygon_vertices_to_camera(object, polygon):
    scene = bpy.context.scene
    camera = scene.camera

    render = scene.render
    aspect_ratio = render.resolution_x / render.resolution_y

    vertices_2d = []
    for vertex_index in polygon.vertices:
        vertex = object.data.vertices[vertex_index]
        vertex_2d = project_vertex_to_camera(vertex, object, scene, camera, aspect_ratio)
        vertices_2d.append(vertex_2d)

    return vertices_2d

def project_vertex_to_camera(vertex, object, scene, camera, aspect_ratio):
    camera_coordinates = object.matrix_world @ vertex.co
    vertex_2d = bpy_extras.object_utils.world_to_camera_view(scene, camera, camera_coordinates)
    return normalize_vertex_from_center(vertex_2d, aspect_ratio)

def normalize_vertex_from_center(vertex_2d, aspect_ratio):
    x = round_value(((vertex_2d.x - 0.5) * aspect_ratio) * 2)
    y = round_value((vertex_2d.y - 0.5) * 2)
    return Vector((x, y))

def resolve_scale_factor():
    return bpy.context.scene.scaling_factor if bpy.context.scene.scaling_factor > 0 else 1

def scale_value(value):
    scaling_factor = resolve_scale_factor()
    return round_value(value * scaling_factor)

def normalize_value(value):
    scaling_factor = resolve_scale_factor()
    return round_value(value / scaling_factor)

def round_value(value):
    return round(value, 3)

#endregion

#region Spine Utilities

def create_spine_bone_array():
    bones = []
    bones.append({
        "name": "root",
        "x": 0,
        "y": 0
    })
    return bones

def resolve_spine_bone_name(object, vertex_index):
    bone_name_suffix = "bone" if vertex_index == 0 else f"bone{vertex_index + 1}"
    return f"{object.name}_{bone_name_suffix}"

def resolve_spine_bone_data(name, vertex_2d):
    return {
        "name": name,
        "parent": "root",
        "x": scale_value(vertex_2d.x),
        "y": scale_value(vertex_2d.y)
    }

def find_spine_bone_index(bones, x, y):
    for bone in bones:
        if bone["x"] == x and bone["y"] == y:
            return bones.index(bone)
    return -1

def resolve_keyframe_data(frame, translate):
    return {
        "time": round_value(frame / bpy.context.scene.render.fps),
        "x": scale_value(translate.x),
        "y": scale_value(translate.y)
    }

def resolve_spine_mesh_name(object, polygon_index):
    mesh_name_suffix = "mesh" if polygon_index == 0 else f"mesh{polygon_index + 1}"
    return f"{object.name}_{mesh_name_suffix}"

#endregion

#region Spine Skeleton

def export_spine_skeleton():
    return {
        "spine": "4.2"
    }

#endregion

#region Spine Bone

def export_spine_bones(objects):
    bones = create_spine_bone_array()
    
    for object in objects:

        vertices_2d = project_object_vertices_to_camera(object)

        for vertex_index, vertex_2d in enumerate(vertices_2d):
            bone_name = resolve_spine_bone_name(object, vertex_index)
            bone = resolve_spine_bone_data(bone_name, vertex_2d)
            bones.append(bone)

    return bones

#endregion

#region Spine Animation

def export_spine_animations(rig, objects, bones):
    animations = {}

    for action in bpy.data.actions:
            
        if action:
            scene = bpy.context.scene
            camera = scene.camera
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
                        bone_name = resolve_spine_bone_name(object, vertex_index)
                        bone = next((b for b in bones if b["name"] == bone_name), None)

                        if bone:
                            bone_x = normalize_value(bone["x"])
                            bone_y = normalize_value(bone["y"])
                            bone_position = Vector((bone_x, bone_y))
                            if bone_name not in animations[animation_name]["bones"]:
                                animations[animation_name]["bones"][bone_name] = {
                                    "translate": []
                                }
                            vertex_2d = project_vertex_to_camera(vertex, evaluated_object, scene, camera, aspect_ratio)
                            translate = vertex_2d - bone_position
                            keyframe = resolve_keyframe_data(frame, translate)
                            animations[animation_name]["bones"][bone_name]["translate"].append(keyframe)

    return animations

#endregion

#region Spine Mesh

def export_spine_mesh_vertices(object, polygon, bones):
    vertices_2d = project_polygon_vertices_to_camera(object, polygon)
    vertices = []
    for index, (x, y) in enumerate(vertices_2d):
        bone_x = scale_value(x)
        bone_y = scale_value(y)
        bone_index = find_spine_bone_index(bones, bone_x, bone_y)
        vertices.append(1)
        vertices.append(bone_index)
        vertices.append(0)
        vertices.append(0)
        vertices.append(1)
    
    return vertices

def export_spine_mesh_uvs():
    return [ 1, 1, 0, 1, 0, 0, 1, 0 ]

def export_spine_mesh_triangles():
    return [ 1, 2, 3, 1, 3, 0 ]

def export_spine_mesh_hull():
    return 4

#endregion

#region Spine Skin

def export_spine_skins(objects, bones):
    skins = []
    skin = export_spine_skin(objects, bones, "default")
    skins.append(skin)
    
    return skins

def export_spine_skin(objects, bones, skin):
    attachments = export_spine_attachments(objects, bones)

    return {
        "name": skin,
        "attachments": attachments
    }

def export_spine_attachments(objects, bones):
    attachments = {}

    for object in objects:

        for polygon in object.data.polygons:
            name = resolve_spine_mesh_name(object, polygon.index)
            vertices = export_spine_mesh_vertices(object, polygon, bones)
            uvs = export_spine_mesh_uvs()
            triangles = export_spine_mesh_triangles()
            hull = export_spine_mesh_hull()
            attachment ={
                "type": "mesh",
                "uvs": uvs,
                "vertices": vertices,
                "triangles": triangles,
                "hull": hull
            }
            attachments[name] = {}
            attachments[name]["plane"] = attachment

    return attachments

#endregion

#region Spine Slot

def export_spine_slots(skins):
    slots = []
    meshes = skins[0]["attachments"]

    for mesh_name in meshes.keys():
        slot = export_spine_slot(mesh_name)
        slots.append(slot)

    return slots

def export_spine_slot(mesh_name):
    return {
        "name": mesh_name,
        "bone": "root",
        "attachment": "plane"
    }

#endregion

#region Exporters

def export_animations(rig):
    reset_animation(rig)
    
    objects = find_objects_for_export(rig)
    skeleton = export_spine_skeleton()
    bones = export_spine_bones(objects)
    animations = export_spine_animations(rig, objects, bones)

    return {
        "skeleton": skeleton,
        "animations": animations
    }

def export_bones_and_animations(rig):
    reset_animation(rig)
    
    objects = find_objects_for_export(rig)
    skeleton = export_spine_skeleton()
    bones = export_spine_bones(objects)
    animations = export_spine_animations(rig, objects, bones)

    return {
        "skeleton": skeleton,
        "bones": bones,
        "animations": animations
    }

def export_everything(rig):
    reset_animation(rig)

    objects = find_objects_for_export(rig)
    skeleton = export_spine_skeleton()
    bones = export_spine_bones(objects)
    skins = export_spine_skins(objects, bones)
    slots = export_spine_slots(skins)
    animations = export_spine_animations(rig, objects, bones)

    return {
        "skeleton": skeleton,
        "bones": bones,
        "slots": slots,
        "skins": skins,
        "animations": animations
    }

#endregion

#region Operators

class BlenderToSpineExporter(bpy.types.Operator):
    bl_idname = "object.blender_to_spine_exporter"
    bl_label = "Export Bones, Meshes and Animations"
    
    def execute(self, context):
        return export_spine(export_everything, "Everything was exported")

class BlenderToSpineAnimationsExporter(bpy.types.Operator):
    bl_idname = "object.blender_to_spine_animations_exporter"
    bl_label = "Export Animations"
    
    def execute(self, context):
        return export_spine(export_animations, "Animations were exported")

class BlenderToSpineBonesAndAnimationsExporter(bpy.types.Operator):
    bl_idname = "object.blender_to_spine_bones_and_animations_exporter"
    bl_label = "Export Bones and Animations"
    
    def execute(self, context):
        return export_spine(export_bones_and_animations, "Bones and Animations were exported")

#endregion

#region Panel

class BlenderToSpineExporterPanel(bpy.types.Panel):
    bl_label = "Blender to Spine Exporter"
    bl_idname = "BLENDER_TO_SPINE_EXPORTER_PT_Panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Tool"

    def draw(self, context):
        layout = self.layout
        scene = context.scene

        layout.prop(scene, "skeleton_name")
        layout.prop(scene, "scaling_factor")
        layout.operator("object.blender_to_spine_exporter")
        layout.operator("object.blender_to_spine_animations_exporter")
        layout.operator("object.blender_to_spine_bones_and_animations_exporter")

#endregion

#region Properties

def register_properties():
    bpy.types.Scene.skeleton_name = bpy.props.StringProperty(
        name="Skeleton Name",
        description="Spine Skeleton name",
        default=os.path.basename(bpy.data.filepath) if bpy.data.filepath else "skeleton"
    )

    bpy.types.Scene.scaling_factor = bpy.props.FloatProperty(
        name="Scaling factor",
        description="Spine coordinates scaling factor",
        default=250.0
    )

def unregister_properties():
    del bpy.types.Scene.skeleton_name
    del bpy.types.Scene.scaling_factor

#endregion

#region Bootstrap

def register():
    bpy.utils.register_class(BlenderToSpineExporterPanel)
    bpy.utils.register_class(BlenderToSpineExporter)
    bpy.utils.register_class(BlenderToSpineAnimationsExporter)
    bpy.utils.register_class(BlenderToSpineBonesAndAnimationsExporter)

def unregister():
    bpy.utils.unregister_class(BlenderToSpineExporterPanel)
    bpy.utils.unregister_class(BlenderToSpineExporter)
    bpy.utils.unregister_class(BlenderToSpineAnimationsExporter)
    bpy.utils.unregister_class(BlenderToSpineBonesAndAnimationsExporter)

if __name__ == "__main__":
    register()

#endregion