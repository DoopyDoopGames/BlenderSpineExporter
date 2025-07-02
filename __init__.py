bl_info = {
    "name": "Blender to Spine Exporter Addon",
    "blender": (4, 2, 0),
    "category": "Tool",
}

#region Imports

import bmesh
import bpy
import bpy_extras
import json
import math
from mathutils import Vector, Matrix
import os

#endregion

#region Export Utilities

def resolve_scene_values():
    scene = bpy.context.scene
    camera = scene.camera
    render = scene.render
    aspect_ratio = render.resolution_x / render.resolution_y
    return scene, camera, aspect_ratio

def resolve_object(object):
    if object.type == 'MESH':
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated_object = object.evaluated_get(depsgraph)
        return evaluated_object

    return object

def resolve_object_basis(object):
    world_matrix = object.matrix_world
    return world_matrix.to_3x3()

def resolve_object_scale(basis):
    scale_x = basis.col[0].length
    scale_y = basis.col[1].length
    return Vector((scale_x, scale_y))

def resolve_object_rotation_angle(basis):
    x_axis = basis.col[0].xy
    return math.atan2(x_axis.y, x_axis.x)

def resolve_world_axes():
    return Vector((1, 0, 0)), Vector((0, 1, 0))

def resolve_animation_values(action):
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

def is_rig_selected():
    return bpy.context.object.type == 'ARMATURE'

def is_rig(object):
    return object.type == 'ARMATURE' and object.name.endswith("_rig")

def find_rig():
    if is_rig_selected():
        return bpy.context.object

    for object in bpy.context.scene.objects:
        if is_rig(object):
            return object

    return None

def is_exportable_single_mesh(object):
    return object.name.endswith("_single")

def is_exportable_separate_mesh(object):
    return object.name.endswith("_bones")

def is_exportable_empty(object):
    return object.name.endswith("_extra")

def is_exportable_transforms_empty(object):
    return object.name.endswith("_transforms")

def is_exportable_object(object):
    if object.visible_get():
        
        if object.type == 'MESH':
            return is_exportable_separate_mesh(object) or is_exportable_single_mesh(object)

        if object.type == 'EMPTY':
            return is_exportable_empty(object) or is_exportable_transforms_empty(object)
    
    return False

def find_exportable_objects(parent):
    objects = []

    for object in parent.children:
        if is_exportable_object(object):
            objects.append(object)

        if object.children:
            objects.extend(find_exportable_objects(object))

    return objects

def export_spine(exporter, message):
    rig = find_rig()

    if rig is not None:
        spine = exporter(rig)
        save_file(spine)
        notify_user(message)
        reset_animation(rig)
        reset_frames()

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

def calculate_frame_time(frame):
    return round_value(frame / bpy.context.scene.render.fps)

def calculate_angle_from_vertical(vector):
    return math.degrees(math.atan2(vector.x, vector.y))

def do_with_bmesh(object, action, *arguments):
    mesh = bmesh.new()
    mesh.from_mesh(object.data)
    result = action(mesh, *arguments)
    mesh.to_mesh(object.data)
    mesh.free()
    return result

def export_boundary_edges(object):
    return do_with_bmesh(object, export_boundary_edges_from_bmesh)

def export_boundary_edges_from_bmesh(mesh):
    boundary_edges = []

    for edge in mesh.edges:
        
        if edge.is_boundary:
            boundary_edges.append(edge)

    return boundary_edges

def export_boundary_vertices(object):
    return do_with_bmesh(object, export_boundary_vertices_from_bmesh)

def export_boundary_vertices_from_bmesh(mesh):
    boundary_vertices = []

    for vertex in mesh.verts:

        if vertex.is_boundary and vertex not in boundary_vertices:
            boundary_vertices.append(vertex)

    return boundary_vertices

def resolve_boundary_from_bmesh(mesh, object):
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

def resolve_boundary(object):
    boundary = do_with_bmesh(object, resolve_boundary_from_bmesh, object)
    return boundary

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

#endregion

#region Projection Utilities

def project_object_vertices_to_camera(object):
    evaluated_object = resolve_object(object)
    mesh = evaluated_object.to_mesh()

    vertices_2d = []
    for vertex in mesh.vertices:
        vertex_2d = project_vertex_to_camera(vertex, object)
        vertices_2d.append(vertex_2d)

    return vertices_2d

def project_polygon_vertices_to_camera(object, polygon):
    vertices_2d = []
    for vertex_index in polygon.vertices:
        vertex = object.data.vertices[vertex_index]
        vertex_2d = project_vertex_to_camera(vertex, object)
        vertices_2d.append(vertex_2d)

    return vertices_2d

def project_vertex_to_camera(vertex, object):
    parent_coordinates = object.parent.matrix_world.translation if object.parent and object.parent.type == 'EMPTY' else Vector((0, 0, 0))
    parent_2d = project_point_to_camera(parent_coordinates)    
    coordinates = object.matrix_world @ vertex.co
    coordinates_2d = project_point_to_camera(coordinates)
    return { 
        "position": coordinates_2d - parent_2d
    }

def project_empty_to_camera(empty):
    if (is_exportable_empty(empty)):
        return project_empty_position_to_camera(empty)
    return project_empty_transforms_to_camera(empty)

def project_empty_position_to_camera(empty):
    return { 
        "position": project_empty_point_to_camera(empty)
    }

def project_empty_transforms_to_camera(empty):
    basis = resolve_object_basis(empty)
    angle = resolve_object_rotation_angle(basis)
    scale = resolve_object_scale(basis)
    axis_x_2d, axis_y_2d = project_axes_to_camera(angle)

    point_2d = project_empty_point_to_camera(empty)
    shear_2d = project_shear_to_camera(axis_x_2d, axis_y_2d)
    scale_2d = project_scale_to_camera(scale, axis_x_2d, axis_y_2d)

    return { 
        "position": point_2d,
        "scale": scale_2d,
        "shear": shear_2d
    }

def project_empty_point_to_camera(empty):
    coordinates = empty.matrix_world.translation
    return project_point_to_camera(coordinates)

def project_point_to_camera(point):
    scene, camera, aspect_ratio = resolve_scene_values()
    point_2d = bpy_extras.object_utils.world_to_camera_view(scene, camera, point)
    return normalize_point_from_center(point_2d, aspect_ratio)

def normalize_point_from_center(point_2d, aspect_ratio):
    x = round_value(((point_2d.x - 0.5) * aspect_ratio) * 2)
    y = round_value((point_2d.y - 0.5) * 2)
    return Vector((x, y))

def project_shear_to_camera(axis_x_2d, axis_y_2d):
    normalized_axis_x_2d = axis_x_2d.normalized()
    normalized_axis_y_2d = axis_y_2d.normalized()

    shear_x = 90 - calculate_angle_from_vertical(normalized_axis_x_2d)
    shear_y = -1 * calculate_angle_from_vertical(normalized_axis_y_2d)
    return Vector((shear_x, shear_y))

def project_scale_to_camera(scale, axis_x_2d, axis_y_2d):
    scale_x = axis_x_2d.length * scale.x
    scale_y = axis_y_2d.length * scale.y
    return Vector((scale_x, scale_y))

def project_axes_to_camera(angle):
    scene, camera, aspect_ratio = resolve_scene_values()
    camera_inverted = camera.matrix_world.inverted()
    world_x, world_y = resolve_world_axes()

    rotation_matrix = Matrix.Rotation(angle, 4, 'Z')
    rotated_world_x = rotation_matrix @ world_x
    rotated_world_y = rotation_matrix @ world_y

    camera_3x3 = camera_inverted.to_3x3()
    camera_x = camera_3x3 @ rotated_world_x
    camera_y = camera_3x3 @ rotated_world_y

    axis_x_2d = Vector((camera_x.x, camera_x.y))
    axis_y_2d = Vector((camera_y.x, camera_y.y))
    return axis_x_2d, axis_y_2d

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

def resolve_name_base(object):
    name = object.name
    name = name.replace("_bones", "")
    name = name.replace("_single", "")
    name = name.replace("_extra", "")
    name = name.replace("_transforms", "")
    return name

def resolve_name_suffix(suffix_base, index):
    return f"{suffix_base}_{index + 1}"

def resolve_spine_bone_name(object, vertex_index):
    bone_name_base = resolve_name_base(object)
    bone_name_suffix = resolve_name_suffix("bone", vertex_index)
    return f"{bone_name_base}_{bone_name_suffix}"

def resolve_bone_parent(object):
    if object.parent and object.parent.type == 'EMPTY':
        name = resolve_name_base(object.parent)
        return name
    return "root"

def create_spine_bone_array():
    bones = []
    bones.append({
        "name": "root",
        "x": 0,
        "y": 0
    })
    return bones

def resolve_spine_bone_data(name, parent, point_2d):
    spine_bone_data = {
        "name": name,
        "parent": parent,
    }

    if "position" in point_2d:
        spine_bone_data["x"] = scale_value(point_2d["position"].x)
        spine_bone_data["y"] = scale_value(point_2d["position"].y)
    
    if "shear" in point_2d:
        spine_bone_data["shearX"] = point_2d["shear"].x
        spine_bone_data["shearY"] = point_2d["shear"].y
    
    if "scale" in point_2d:
        spine_bone_data["scaleX"] = point_2d["scale"].x
        spine_bone_data["scaleY"] = point_2d["scale"].y

    return spine_bone_data

def find_spine_bone_index(bones, x, y):
    for bone in bones:
        if bone["x"] == x and bone["y"] == y:
            return bones.index(bone)
    return -1

def find_spine_bone_by_name(bones, name):
    for bone in bones:
        if bone["name"] == name:
            return bone
    return None

def resolve_spine_keyframe_data(frame, translate):
    keyframe = {
        "time": calculate_frame_time(frame)
    }

    if "x" in translate:
        keyframe["x"] = scale_value(translate["x"])
    
    if "y" in translate:
        keyframe["y"] = scale_value(translate["y"])

    if "shearX" in translate:
        keyframe["shearX"] = translate["shearX"]

    if "shearY" in translate:
        keyframe["shearY"] = translate["shearY"]
    
    if "scaleX" in translate:
        keyframe["scaleX"] = translate["scaleX"]

    if "scaleY" in translate:
        keyframe["scaleY"] = translate["scaleY"]

    return keyframe

def resolve_spine_mesh_name(object, polygon_index):
    mesh_name_base = resolve_name_base(object)
    mesh_name_suffix = resolve_name_suffix("mesh", polygon_index) if polygon_index is not None else "mesh"
    return f"{mesh_name_base}_{mesh_name_suffix}"

def create_spine_animations():
    return {}

def create_spine_animation(animations, animation_name):
    animations[animation_name] = {
        "bones": {}
    }

def create_spine_bones_animation(animations, animation_name):
    animations[animation_name] = {
        "bones": {}
    }

def try_create_spine_bone_animation(animations, animation_name, bone_name):
    if bone_name not in animations[animation_name]["bones"]:
        create_spine_bone_animation(animations, animation_name, bone_name)

def create_spine_bone_animation(animations, animation_name, bone_name):
    animations[animation_name]["bones"][bone_name] = {
        "translate": []
    }

def update_spine_bone_animation(animations, animation_name, bone_name, keyframe):
    animations[animation_name]["bones"][bone_name]["translate"].append(keyframe)

def update_spine_attachment(name, vertices, uvs, triangles, hull, attachments):
    attachment = resolve_spine_attachment_data(vertices, uvs, triangles, hull)
    attachments[name] = {}
    attachments[name]["plane"] = attachment

def resolve_spine_attachment_data(vertices, uvs, triangles, hull):
    return {
        "type": "mesh",
        "vertices": vertices,
        "uvs": uvs,
        "triangles": triangles,
        "hull": hull
    }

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

        if (object.type == 'MESH'):
            vertices_2d = project_object_vertices_to_camera(object)

            for vertex_index, vertex_2d in enumerate(vertices_2d):
                bone_name = resolve_spine_bone_name(object, vertex_index)
                bone_parent = resolve_bone_parent(object)
                bone = resolve_spine_bone_data(bone_name, bone_parent, vertex_2d)
                bones.append(bone)
        
        if (object.type == 'EMPTY'):
            empty_2d = project_empty_to_camera(object)
            bone_name = resolve_name_base(object)
            bone_parent = resolve_bone_parent(object)
            bone = resolve_spine_bone_data(bone_name, bone_parent, empty_2d)
            bones.append(bone)

    return bones

#endregion

#region Spine Animation

def export_spine_animations(rig, objects, bones):
    animations = create_spine_animations()

    for action in bpy.data.actions:

        if action:
            animation_name, animation_start_frame, animation_end_frame = resolve_animation_values(action)            
            create_spine_bones_animation(animations, animation_name)
            update_animation(rig, action)

            for object in objects:
                evaluated_object = resolve_object(object)

                for frame in range(animation_start_frame, animation_end_frame + 1):
                    bpy.context.scene.frame_set(frame)

                    if object.type == 'MESH':

                        for vertex_index, vertex in enumerate(evaluated_object.data.vertices):
                            bone_name = resolve_spine_bone_name(object, vertex_index)
                            bone = find_spine_bone_by_name(bones, bone_name)

                            if bone:
                                keyframe = export_vertex_spine_animation_keyframe(bone, vertex, frame, evaluated_object)
                                try_create_spine_bone_animation(animations, animation_name, bone_name)
                                update_spine_bone_animation(animations, animation_name, bone_name, keyframe)
                    
                    if object.type == 'EMPTY':

                        bone_name = resolve_name_base(object)
                        bone = find_spine_bone_by_name(bones, bone_name)

                        if bone:
                            keyframe = export_empty_spine_animation_keyframe(bone, frame, evaluated_object)
                            try_create_spine_bone_animation(animations, animation_name, bone_name)
                            update_spine_bone_animation(animations, animation_name, bone_name, keyframe)

    return animations

def export_vertex_spine_animation_keyframe(bone, vertex, frame, object):
    point_2d = project_vertex_to_camera(vertex, object)
    translate = resolve_bone_translate(bone, point_2d)
    keyframe = resolve_spine_keyframe_data(frame, translate)
    return keyframe

def export_empty_spine_animation_keyframe(bone, frame, object):
    point_2d = project_empty_to_camera(object)
    translate = resolve_bone_translate(bone, point_2d)
    keyframe = resolve_spine_keyframe_data(frame, translate)
    return keyframe

def resolve_bone_translate(bone, point_2d):
    translate = {}

    if "position" in point_2d: 
        translate["x"] = point_2d["position"].x - bone["x"] if "x" in bone else 0
        translate["y"] = point_2d["position"].y - bone["y"] if "y" in bone else 0

    if "shear" in point_2d:
        translate["shearX"] = point_2d["shear"].x - bone["shearX"] if "shearX" in bone else 0
        translate["shearY"] = point_2d["shear"].y - bone["shearY"] if "shearY" in bone else 0

    if "scale" in point_2d:
        translate["scaleX"] = point_2d["scale"].x - bone["scaleX"] if "scaleX" in bone else 0
        translate["scaleY"] = point_2d["scale"].y - bone["scaleY"] if "scaleY" in bone else 0

    return translate

#endregion

#region Spine Mesh

def export_spine_mesh_parameters_from_polygon(object, polygon, bones):
    vertices = export_spine_mesh_vertices_from_polygon(object, polygon, bones)
    uvs = export_spine_mesh_uvs_from_polygon()
    triangles = export_spine_mesh_triangles_from_polygon()
    hull = export_spine_mesh_hull_from_polygon(object)
    return vertices, uvs, triangles, hull

def export_spine_mesh_vertices_from_polygon(object, polygon, bones):
    vertices_2d = project_polygon_vertices_to_camera(object, polygon)
    vertices = []

    for _, (x, y) in enumerate(vertices_2d):
        bone_x = scale_value(x)
        bone_y = scale_value(y)
        bone_index = find_spine_bone_index(bones, bone_x, bone_y)
        vertices.append(1)
        vertices.append(bone_index)
        vertices.append(0)
        vertices.append(0)
        vertices.append(1)
    
    return vertices

def export_spine_mesh_uvs_from_polygon():
    return [ 1, 1, 0, 1, 0, 0, 1, 0 ]

def export_spine_mesh_triangles_from_polygon():
    return [ 1, 2, 3, 1, 3, 0 ]

def export_spine_mesh_hull_from_polygon(object):
    return len(object.data.vertices)

def export_spine_mesh_parameters_from_mesh(object, bones):
    boundary = resolve_boundary(object)
    vertices = export_spine_mesh_vertices_from_mesh(object, boundary, bones)
    triangles = export_spine_mesh_triangles_from_mesh(object, boundary)
    uvs = export_spine_mesh_uvs_from_mesh(object, boundary)
    hull = export_spine_mesh_hull_from_mesh(boundary)
    return vertices, uvs, triangles, hull

def export_spine_mesh_vertices_from_mesh(object, boundary, bones):
    vertices_2d = project_object_vertices_to_camera(object)
    vertices = []

    for vertex_index in boundary:
        x = vertices_2d[vertex_index].x
        y = vertices_2d[vertex_index].y
        bone_x = scale_value(x)
        bone_y = scale_value(y)
        bone_index = find_spine_bone_index(bones, bone_x, bone_y)
        vertices.append(1)
        vertices.append(bone_index)
        vertices.append(0)
        vertices.append(0)
        vertices.append(1)
    
    return vertices

def export_spine_mesh_triangles_from_mesh(object, boundary):
    return do_with_bmesh(object, resolve_triangles_from_bmesh, boundary)

def export_spine_mesh_uvs_from_mesh(object, boundary):
    length = len(boundary) * 2
    uvs = [None] * length 
    uv_layer = object.data.uv_layers.active.data

    for polygon in object.data.polygons:

        for loop_index in polygon.loop_indices:
            loop = object.data.loops[loop_index]
            vertex_index = loop.vertex_index
            boundary_index = boundary.index(vertex_index)
            uv = uv_layer[boundary_index].uv
            u_index = boundary_index * 2
            v_index = boundary_index * 2 + 1
            uvs[u_index] = uv.x
            uvs[v_index] = uv.y

    return uvs

def export_spine_mesh_hull_from_mesh(boundary):
    return len(boundary)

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
        
        if is_exportable_single_mesh(object):
            export_spine_attachments_as_single_mesh(object, attachments, bones)
        elif is_exportable_separate_mesh(object):
            export_spine_attachments_as_separate_meshes(object, attachments, bones)

    return attachments

def export_spine_attachments_as_single_mesh(object, attachments, bones):
    name = resolve_spine_mesh_name(object, None)
    vertices, uvs, triangles, hull = export_spine_mesh_parameters_from_mesh(object, bones)
    update_spine_attachment(name, vertices, uvs, triangles, hull, attachments)

def export_spine_attachments_as_separate_meshes(object, attachments, bones):
    if getattr(object, "data", None) and getattr(object.data, "polygons", None):
        for polygon in object.data.polygons:
            name = resolve_spine_mesh_name(object, polygon.index)
            vertices, uvs, triangles, hull = export_spine_mesh_parameters_from_polygon(object, polygon, bones)
            update_spine_attachment(name, vertices, uvs, triangles, hull, attachments)

#endregion

#region Spine Slot

def export_spine_slots(skins):
    slots = []
    meshes = skins[0]["attachments"]

    for mesh_name in meshes.keys():
        slot = export_spine_slot(mesh_name)
        slots.append(slot)

    return slots

def export_spine_slot(name):
    return {
        "name": name,
        "bone": "root",
        "attachment": "plane"
    }

#endregion

#region Exporters

def export_animations(rig):
    objects = find_exportable_objects(rig)
    skeleton = export_spine_skeleton()
    bones = export_spine_bones(objects)
    animations = export_spine_animations(rig, objects, bones)

    return {
        "skeleton": skeleton,
        "animations": animations
    }

def export_bones_and_animations(rig):
    objects = find_exportable_objects(rig)
    skeleton = export_spine_skeleton()
    bones = export_spine_bones(objects)
    animations = export_spine_animations(rig, objects, bones)

    return {
        "skeleton": skeleton,
        "bones": bones,
        "animations": animations
    }

def export_everything(rig):
    objects = find_exportable_objects(rig)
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
        default="skeleton"
    )

    bpy.types.Scene.scaling_factor = bpy.props.FloatProperty(
        name="Scaling Factor",
        description="Spine coordinates scaling factor",
        default=250.0
    )

def unregister_properties():
    del bpy.types.Scene.skeleton_name
    del bpy.types.Scene.scaling_factor

#endregion

#region Bootstrap

def register():
    register_properties()
    bpy.utils.register_class(BlenderToSpineExporterPanel)
    bpy.utils.register_class(BlenderToSpineExporter)
    bpy.utils.register_class(BlenderToSpineAnimationsExporter)
    bpy.utils.register_class(BlenderToSpineBonesAndAnimationsExporter)

def unregister():
    unregister_properties()
    bpy.utils.unregister_class(BlenderToSpineExporterPanel)
    bpy.utils.unregister_class(BlenderToSpineExporter)
    bpy.utils.unregister_class(BlenderToSpineAnimationsExporter)
    bpy.utils.unregister_class(BlenderToSpineBonesAndAnimationsExporter)

if __name__ == "__main__":
    register()

#endregion