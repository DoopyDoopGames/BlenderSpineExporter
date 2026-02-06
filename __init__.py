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

#region Calculation

def angle_diff(a, b):
    d = (a - b) % 360.0

    if d > 180.0:
        d -= 360.0

    return abs(d)

def wrap_deg(a):
    return (a + 180.0) % 360.0 - 180.0

def angle_deg(v):
    return math.degrees(math.atan2(v.y, v.x))

def interpolate_angle_deg(a, c, t):
    diff = (c - a) % 360.0

    if diff > 180.0:
        diff -= 360.0

    return a + diff * t

def _pose_pred_linear(a_pose, c_pose, t):
    return (
        a_pose[0] + (c_pose[0] - a_pose[0]) * t,
        a_pose[1] + (c_pose[1] - a_pose[1]) * t,
        interpolate_angle_deg(a_pose[2], c_pose[2], t),
        a_pose[3] + (c_pose[3] - a_pose[3]) * t,
        a_pose[4] + (c_pose[4] - a_pose[4]) * t,
        a_pose[5] + (c_pose[5] - a_pose[5]) * t,
        a_pose[6] + (c_pose[6] - a_pose[6]) * t,
    )

def _pose_close_to_pred(pred, b_pose, eps_pos, eps_rot, eps_other):
    return (
        abs(pred[0] - b_pose[0]) <= eps_pos and
        abs(pred[1] - b_pose[1]) <= eps_pos and
        angle_diff(pred[2], b_pose[2]) <= eps_rot and
        abs(pred[3] - b_pose[3]) <= eps_other and
        abs(pred[4] - b_pose[4]) <= eps_other and
        abs(pred[5] - b_pose[5]) <= eps_other and
        abs(pred[6] - b_pose[6]) <= eps_other
    )

def angle_to_vertical(camera, world_dir: Vector, eps):
    world_to_cam = camera.matrix_world.inverted_safe().to_3x3()
    d_cam = world_to_cam @ world_dir
    vx, vy = d_cam.x, d_cam.y

    if (vx * vx + vy * vy) < eps:
        return None

    a = math.atan2(vx, vy)
    a = abs(a)
    a = min(a, math.pi - a)
    return math.degrees(a)

def calculate_orthographic_angles_to_vertical_xy(camera, eps=1e-10):
    ax = angle_to_vertical(camera, Vector((1.0, 0.0, 0.0)), eps)
    ay = angle_to_vertical(camera, Vector((0.0, 1.0, 0.0)), eps)
    return ax, ay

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

def resolve_keyframe_time(keyframe):
    return float(keyframe["translate"]["time"])

def resolve_keyframe_pose(keyframe):
    translate = keyframe.get("translate", {})
    rotate = keyframe.get("rotate", {})
    shear = keyframe.get("shear", {})
    scale = keyframe.get("scale", {})
    return (
        float(translate.get("x", 0.0)),
        float(translate.get("y", 0.0)),
        float(rotate.get("value", 0.0)),
        float(shear.get("x", 0.0)),
        float(shear.get("y", 0.0)),
        float(scale.get("x", 0.0)),
        float(scale.get("y", 0.0)),
    )

def simplify_push(state, frame, kf, emit_fn, eps_pos=0.01, eps_rot=0.1, eps_other=0.01):
    t = calculate_frame_time(frame)
    pose = resolve_keyframe_pose(kf)

    if not state.get("init", False):
        emit_fn(frame, kf)
        state["init"] = True
        state["A_time"] = t
        state["A_pose"] = pose
        state["B"] = None
        return

    if state["B"] is None:
        state["B"] = (frame, kf, t, pose)
        return

    b_frame, b_kf, b_time, b_pose = state["B"]
    a_time, a_pose = state["A_time"], state["A_pose"]

    denom = (t - a_time)
    if abs(denom) < 1e-12:
        emit_fn(b_frame, b_kf)
        state["A_time"] = b_time
        state["A_pose"] = b_pose
        state["B"] = (frame, kf, t, pose)
        return

    u = (b_time - a_time) / denom
    pred = _pose_pred_linear(a_pose, pose, u)

    if _pose_close_to_pred(pred, b_pose, eps_pos, eps_rot, eps_other):
        state["B"] = (frame, kf, t, pose)
    else:
        emit_fn(b_frame, b_kf)
        state["A_time"] = b_time
        state["A_pose"] = b_pose
        state["B"] = (frame, kf, t, pose)

def simplify_flush(state, emit_fn):
    if state.get("B") is not None:
        b_frame, b_kf, b_time, b_pose = state["B"]
        emit_fn(b_frame, b_kf)
        state["A_time"] = b_time
        state["A_pose"] = b_pose
        state["B"] = None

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

def generate_bones_by_name_table(bones):
    return { bone["name"]: bone_index for bone_index, bone in enumerate(bones) }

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
        json.dump(spine, f, indent=2, separators=(",", ":"), ensure_ascii=False)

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

def convert_delta_to_parent_local(delta_2d, parent):
    axis_x, axis_y = calculate_parent_axes_in_camera_2d(parent)
    matrix = Matrix(((axis_x.x, axis_y.x), (axis_x.y, axis_y.y)))

    if abs(matrix.determinant()) < 1e-9:
        return delta_2d

    local = matrix.inverted() @ Vector((delta_2d.x, delta_2d.y))
    local_delta = Vector((local.x, local.y))
    return local_delta

def calculate_parent_axes_in_camera_2d(parent):
    parent_coordinates = parent.matrix_world.translation
    basis = parent.matrix_world.to_3x3()
    parent_2d = project_point_to_camera(parent_coordinates)
    delta_x = parent_coordinates + basis.col[0]
    delta_y = parent_coordinates + basis.col[1]
    x = project_point_to_camera(delta_x)
    y = project_point_to_camera(delta_y)
    x_2d = x - parent_2d
    y_2d = y - parent_2d
    return x_2d, y_2d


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
    parent_coordinates = object.parent.matrix_world.translation if object.parent and object.parent.type == 'EMPTY' and is_exportable_empty(object.parent) else Vector((0, 0, 0))
    parent_2d = project_point_to_camera(parent_coordinates)    
    coordinates = object.matrix_world @ vertex.co
    coordinates_2d = project_point_to_camera(coordinates)
    return { 
        "position": coordinates_2d - parent_2d
    }

def project_empty_to_camera(empty):
    if (is_exportable_empty(empty)):
        return project_empty_position_to_camera(empty)
    return project_transforms_empty_to_camera(empty)

def project_empty_position_to_camera(empty):
    return { 
        "position": project_empty_point_to_camera(empty)
    }

def project_transforms_empty_to_camera(empty):
    position = project_empty_point_to_camera(empty)
    rotation = math.degrees(empty.matrix_world.to_euler().z) + 90
    return {
        "position": position,
        "rotation": rotation,
    }

def project_empty_point_to_camera(empty):
    parent = empty.parent if empty.parent and empty.parent.type == 'EMPTY' else None
    return project_world_point_to_camera(empty.matrix_world.translation, parent)

def project_world_point_to_camera(world_co, parent=None):
    point_2d = project_point_to_camera(world_co)

    if not parent:
        return point_2d

    parent_co = parent.matrix_world.translation
    parent_2d = project_point_to_camera(parent_co)
    delta_2d = point_2d - parent_2d
    return convert_delta_to_parent_local(delta_2d, parent)

def project_point_to_camera(point):
    scene, camera, aspect_ratio = resolve_scene_values()
    point_2d = bpy_extras.object_utils.world_to_camera_view(scene, camera, point)
    return normalize_point_from_center(point_2d, aspect_ratio)

def normalize_point_from_center(point_2d, aspect_ratio):
    x = round_value(((point_2d.x - 0.5) * aspect_ratio) * 2)
    y = round_value((point_2d.y - 0.5) * 2)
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
    current_object = object.parent
    while current_object is not None:
        if current_object.type == 'EMPTY' and is_exportable_empty(current_object):
            return resolve_name_base(current_object)
        current_object = current_object.parent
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
    
    if "rotation" in point_2d:
        spine_bone_data["rotation"] = point_2d["rotation"]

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

def resolve_spine_keyframe_data(frame, transformation):
    time = calculate_frame_time(frame)
    keyframe = {}

    if "x" in transformation or "y" in transformation:
        translate = { "time": time }
        if "x" in transformation:
            translate["x"] = scale_value(transformation["x"])
        if "y" in transformation:
            translate["y"] = scale_value(transformation["y"])
        keyframe["translate"] = translate

    if "rotation" in transformation:
        keyframe["rotate"] = {
            "time": time,
            "value": transformation["rotation"]
        }

    if "shearX" in transformation or "shearY" in transformation:
        shear = { "time": time }
        if "shearX" in transformation:
            shear["x"] = transformation["shearX"]
        if "shearY" in transformation:
            shear["y"] = transformation["shearY"]
        keyframe["shear"] = shear

    if "scaleX" in transformation or "scaleY" in transformation:
        scale = { "time": time }
        if "scaleX" in transformation:
            scale["x"] = transformation["scaleX"]
        if "scaleY" in transformation:
            scale["y"] = transformation["scaleY"]
        keyframe["scale"] = scale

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
        "translate": [],
        "rotate": [],
        "shear": [],
        "scale": [],
    }

def update_spine_bone_animation(animations, animation_name, bone_name, keyframe):
    bone_animation = animations[animation_name]["bones"][bone_name]

    if "translate" in keyframe:
        bone_animation["translate"].append(keyframe["translate"])
    
    if "rotate" in keyframe:
        bone_animation["rotate"].append(keyframe["rotate"])
    
    if "shear" in keyframe:
        bone_animation["shear"].append(keyframe["shear"])
    
    if "scale" in keyframe:
        bone_animation["scale"].append(keyframe["scale"])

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
        
        elif (object.type == 'EMPTY'):
            empty_2d = project_empty_to_camera(object)
            bone_name = resolve_name_base(object)
            bone_parent = resolve_bone_parent(object)
            
            if is_exportable_transforms_empty(object):
                frame_empty_2d = project_empty_position_to_camera(object)
                frame_bone_name = bone_name + "_frame"
                frame_bone = resolve_spine_bone_data(frame_bone_name, bone_parent, frame_empty_2d)                
                _, camera, _ = resolve_scene_values()
                x_angle, y_angle = calculate_orthographic_angles_to_vertical_xy(camera)
                frame_bone["shearX"] = wrap_deg(90 - x_angle)
                frame_bone["shearY"] = wrap_deg(y_angle)
                child_setup_2d = {
                    "position": Vector((0.0, 0.0)),
                    "rotation": empty_2d["rotation"],
                    "scale": Vector((1.0, 1.0)),
                    "shear": Vector((0.0, 0.0)),
                }
                bone = resolve_spine_bone_data(bone_name, frame_bone_name, child_setup_2d)
                bones.append(frame_bone)
                bones.append(bone)

            else:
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

                bone_states = {}
                sampling_interval = bpy.context.scene.sampling_interval
                adaptive = (sampling_interval == 1)
                step = 1 if adaptive else sampling_interval
                frames = list(range(animation_start_frame, animation_end_frame + 1, step))
                if frames[-1] != animation_end_frame:
                    frames.append(animation_end_frame)

                for frame in frames:
                    bpy.context.scene.frame_set(frame)

                    if object.type == 'MESH':

                        for vertex_index, vertex in enumerate(evaluated_object.data.vertices):
                            bone_name = resolve_spine_bone_name(object, vertex_index)
                            bone = find_spine_bone_by_name(bones, bone_name)

                            if bone:
                                keyframe = export_vertex_spine_animation_keyframe(bone, vertex, frame, evaluated_object)
                                def emit_for_bone(bone_name, f, kf):
                                    try_create_spine_bone_animation(animations, animation_name, bone_name)
                                    update_spine_bone_animation(animations, animation_name, bone_name, kf)

                                if adaptive:
                                    state = bone_states.setdefault(bone_name, {})
                                    simplify_push(state, frame, keyframe, emit_fn=lambda f, kf, bn=bone_name: emit_for_bone(bn, f, kf), eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
                                else:
                                    emit_for_bone(bone_name, frame, keyframe)
                    
                    elif object.type == 'EMPTY':

                        base_name = resolve_name_base(object)

                        def emit_for_bone(bn, f, kf):
                            try_create_spine_bone_animation(animations, animation_name, bn)
                            update_spine_bone_animation(animations, animation_name, bn, kf)

                        if is_exportable_transforms_empty(object):
                            frame_name = base_name + "_frame"
                            child_name = base_name
                            frame_bone = find_spine_bone_by_name(bones, frame_name)
                            child_bone = find_spine_bone_by_name(bones, child_name)

                            if frame_bone:
                                keyframe = export_transform_empty_frame_animation_keyframe(frame_bone, frame, evaluated_object)

                                if adaptive:
                                    state = bone_states.setdefault(frame_name, {})
                                    simplify_push(state, frame, keyframe, emit_fn=lambda f, kf, bn=frame_name: emit_for_bone(bn, f, kf), eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
                                else:
                                    emit_for_bone(frame_name, frame, keyframe)

                            if child_bone:
                                keyframe = export_transform_empty_animation_keyframe(child_bone, frame, evaluated_object)

                                if adaptive:
                                    state = bone_states.setdefault(child_name, {})
                                    simplify_push(state, frame, keyframe, emit_fn=lambda f, kf, bn=child_name: emit_for_bone(bn, f, kf), eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
                                else:
                                    emit_for_bone(child_name, frame, keyframe)

                        else:
                            bone = find_spine_bone_by_name(bones, base_name)
                            
                            if bone:
                                keyframe = export_empty_spine_animation_keyframe(bone, frame, evaluated_object)

                                if adaptive:
                                    state = bone_states.setdefault(base_name, {})
                                    simplify_push(state, frame, keyframe, emit_fn=lambda f, kf, bn=base_name: emit_for_bone(bn, f, kf), eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
                                else:
                                    emit_for_bone(base_name, frame, keyframe)
                
                if adaptive:
                    for bone_name, state in bone_states.items():
                        simplify_flush(state, emit_fn=lambda f, kf, bn=bone_name: emit_for_bone(bn, f, kf))

    return animations

def export_vertex_spine_animation_keyframe(bone, vertex, frame, object):
    point_2d = project_vertex_to_camera(vertex, object)
    transformation = resolve_bone_transformation(bone, point_2d)
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def export_empty_spine_animation_keyframe(bone, frame, object):
    point_2d = project_empty_to_camera(object)
    transformation = resolve_bone_transformation(bone, point_2d)
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def export_transform_empty_frame_animation_keyframe(frame_bone, frame, obj):
    point_2d = project_empty_position_to_camera(obj)
    base_x = normalize_value(frame_bone.get("x", 0.0))
    base_y = normalize_value(frame_bone.get("y", 0.0))
    transformation = {
        "x": point_2d["position"].x - base_x,
        "y": point_2d["position"].y - base_y,
    }
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def export_transform_empty_animation_keyframe(child_bone, frame, obj):
    rotation = math.degrees(obj.matrix_world.to_euler().z)
    transformation = {
        "rotation": rotation - child_bone.get("rotation", 0.0) + 90
    }
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def resolve_bone_transformation(bone, point_2d):
    transformation = {}

    if "position" in point_2d: 
        base_x = normalize_value(bone.get("x", 0.0))
        base_y = normalize_value(bone.get("y", 0.0))
        transformation["x"] = point_2d["position"].x - base_x
        transformation["y"] = point_2d["position"].y - base_y

    if "shear" in point_2d:
        transformation["shearX"] = point_2d["shear"].x - bone.get("shearX", 0.0)
        transformation["shearY"] = point_2d["shear"].y - bone.get("shearY", 0.0)

    if "scale" in point_2d:
        transformation["scaleX"] = point_2d["scale"].x - bone.get("scaleX", 0.0)
        transformation["scaleY"] = point_2d["scale"].y - bone.get("scaleY", 0.0)
    
    if "rotation" in point_2d:
        transformation["rotation"] = point_2d["rotation"] - bone.get("rotation", 0.0)

    return transformation

#endregion

#region Spine Mesh

def export_spine_mesh_parameters_from_polygon(object, polygon, bones, bones_by_name):
    vertices = export_spine_mesh_vertices_from_polygon(object, polygon, bones, bones_by_name)
    uvs = export_spine_mesh_uvs_from_polygon()
    triangles = export_spine_mesh_triangles_from_polygon()
    hull = export_spine_mesh_hull_from_polygon(polygon)
    return vertices, uvs, triangles, hull

def export_spine_mesh_vertices_from_polygon(object, polygon, bones, bones_by_name):
    vertices = []

    for vertex_index in polygon.vertices:
        bone_name = resolve_spine_bone_name(object, vertex_index)
        bone_index = bones_by_name[bone_name]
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

def export_spine_mesh_hull_from_polygon(polygon):
    return len(polygon.vertices)

def export_spine_mesh_parameters_from_mesh(object, bones, bones_by_name):
    boundary = resolve_boundary(object)
    vertices = export_spine_mesh_vertices_from_mesh(object, boundary, bones, bones_by_name)
    triangles = export_spine_mesh_triangles_from_mesh(object, boundary)
    uvs = export_spine_mesh_uvs_from_mesh(object, boundary)
    hull = export_spine_mesh_hull_from_mesh(boundary)
    return vertices, uvs, triangles, hull

def export_spine_mesh_vertices_from_mesh(object, boundary, bones, bones_by_name):
    vertices = []

    for vertex_index in boundary:
        bone_name = resolve_spine_bone_name(object, vertex_index)
        bone_index = bones_by_name[bone_name]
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

def export_spine_skins(objects, bones, bones_by_name):
    skins = []
    skin = export_spine_skin(objects, bones, "default", bones_by_name)
    skins.append(skin)
    
    return skins

def export_spine_skin(objects, bones, skin, bones_by_name):
    attachments = export_spine_attachments(objects, bones, bones_by_name)

    return {
        "name": skin,
        "attachments": attachments
    }

def export_spine_attachments(objects, bones, bones_by_name):
    attachments = {}

    for object in objects:
        
        if is_exportable_single_mesh(object):
            export_spine_attachments_as_single_mesh(object, attachments, bones, bones_by_name)
        elif is_exportable_separate_mesh(object):
            export_spine_attachments_as_separate_meshes(object, attachments, bones, bones_by_name)

    return attachments

def export_spine_attachments_as_single_mesh(object, attachments, bones, bones_by_name):
    name = resolve_spine_mesh_name(object, None)
    vertices, uvs, triangles, hull = export_spine_mesh_parameters_from_mesh(object, bones, bones_by_name)
    update_spine_attachment(name, vertices, uvs, triangles, hull, attachments)

def export_spine_attachments_as_separate_meshes(object, attachments, bones, bones_by_name):
    if getattr(object, "data", None) and getattr(object.data, "polygons", None):
        for polygon in object.data.polygons:
            name = resolve_spine_mesh_name(object, polygon.index)
            vertices, uvs, triangles, hull = export_spine_mesh_parameters_from_polygon(object, polygon, bones, bones_by_name)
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
    bones_by_name = generate_bones_by_name_table(bones)
    skins = export_spine_skins(objects, bones, bones_by_name)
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
        layout.prop(scene, "sampling_interval")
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

    bpy.types.Scene.sampling_interval = bpy.props.IntProperty(
        name="Frame Sampling Interval",
        description="Capture animations every #-th frame",
        default=1,
        min=1
    )

def unregister_properties():
    del bpy.types.Scene.skeleton_name
    del bpy.types.Scene.scaling_factor
    del bpy.types.Scene.sampling_interval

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