import bpy
import importlib
from . import calculation
from . import spine_bone
from . import utilities

importlib.reload(calculation)
importlib.reload(spine_bone)
importlib.reload(utilities)

#region Frames

def calculate_frame_time(frame):
    return calculation.round_value(frame / bpy.context.scene.render.fps)

#region

#region Values

def scale_value(value):
    scaling_factor = resolve_scale_factor()
    return calculation.round_value(value * scaling_factor)

def normalize_value(value):
    scaling_factor = resolve_scale_factor()
    return calculation.round_value(value / scaling_factor)

#endregion

#region Resolvers

def resolve_scale_factor():
    return bpy.context.scene.scaling_factor if bpy.context.scene.scaling_factor > 0 else 1

def resolve_scene_data():
    scene = bpy.context.scene
    camera = scene.camera
    render = scene.render
    aspect_ratio = render.resolution_x / render.resolution_y
    return scene, camera, aspect_ratio

def resolve_object(geometry):
    if geometry.type == 'MESH':
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated_object = geometry.evaluated_get(depsgraph)
        return evaluated_object
    return geometry

def resolve_exportable_objects(parent_geometry):
    geometries = []
    for geometry in parent_geometry.children:
        if is_exportable_object(geometry):
            geometries.append(geometry)
        if geometry.children:
            geometries.extend(resolve_exportable_objects(geometry))
    return geometries

def resolve_name_suffix(suffix_base, index):
    return f"{suffix_base}_{index + 1}"

def resolve_name_base(geometry):
    name = geometry.name
    name = name.replace("_meshes", "")
    name = name.replace("_mesh", "")
    name = name.replace("_images", "")
    name = name.replace("_extra", "")
    name = name.replace("_transforms", "")
    return name

def resolve_spine_mesh_name(geometry, polygon_index):
    mesh_name_base = resolve_name_base(geometry)
    mesh_name_suffix = resolve_name_suffix("mesh", polygon_index) if polygon_index is not None else "mesh"
    return f"{mesh_name_base}_{mesh_name_suffix}"

def resolve_spine_image_name(geometry, polygon_index):
    mesh_name_base = resolve_name_base(geometry)
    mesh_name_suffix = resolve_name_suffix("image", polygon_index) if polygon_index is not None else "image"
    return f"{mesh_name_base}_{mesh_name_suffix}"

def resolve_bones_by_name(bones):
    return { bone["name"]: bone_index for bone_index, bone in enumerate(bones) }

def resolve_slots_by_attachment_points(skins):
    attachments = skins[0]["attachments"]
    slots_by_attachment_points = {}
    for slot_name, attachment in attachments.items():
        for _, attachment_data in attachment.items():
            attachment_point = attachment_data.get("attachment_point")
            if attachment_point:
                slots_by_attachment_points[attachment_point] = slot_name
    return slots_by_attachment_points

def resolve_rig():
    if is_rig_selected():
        return bpy.context.object
    for object in bpy.context.scene.objects:
        if is_rig(object):
            return object
    return None

#endregion

#region Checkers

def is_exportable_single_mesh(geometry):
    return geometry.name.endswith("_mesh")

def is_exportable_separate_meshes(geometry):
    return geometry.name.endswith("_meshes")
    # if geometry.name.endswith("_meshes"):
    #     return True
    # _, camera, _ = resolve_scene_data()
    # return utilities.is_perspective_camera(camera) and geometry.name.endswith("_images")

def is_exportable_separate_images(geometry):
    return geometry.name.endswith("_images")
    # _, camera, _ = resolve_scene_data()
    # return not utilities.is_perspective_camera(camera) and geometry.name.endswith("_images")

def is_exportable_empty(geometry):
    return geometry.name.endswith("_extra")

def is_exportable_transforms_empty(geometry):
    return geometry.name.endswith("_transforms")

def is_exportable_object(geometry):
    if geometry.visible_get():
        if geometry.type == 'MESH':
            return is_exportable_separate_meshes(geometry) or is_exportable_single_mesh(geometry) or is_exportable_separate_images(geometry)
        if geometry.type == 'EMPTY':
            return is_exportable_empty(geometry) or is_exportable_transforms_empty(geometry)
    return False

def is_rig(geometry):
    return geometry.type == 'ARMATURE' and geometry.name.endswith("_rig")

def is_rig_selected():
    return is_rig(bpy.context.object)

#endregion

#region Animation

def resolve_keyframe_time(keyframe):
    return float(keyframe["translate"]["time"])

def resolve_keyframe_pose(keyframe):
    if keyframe is not None:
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

def _pose_pred_linear(a_pose, c_pose, t):
    return (
        a_pose[0] + (c_pose[0] - a_pose[0]) * t,
        a_pose[1] + (c_pose[1] - a_pose[1]) * t,
        calculation.interpolate_angle(a_pose[2], c_pose[2], t),
        a_pose[3] + (c_pose[3] - a_pose[3]) * t,
        a_pose[4] + (c_pose[4] - a_pose[4]) * t,
        a_pose[5] + (c_pose[5] - a_pose[5]) * t,
        a_pose[6] + (c_pose[6] - a_pose[6]) * t,
    )

def _pose_close_to_pred(pred, b_pose, eps_pos, eps_rot, eps_other):
    return (
        abs(pred[0] - b_pose[0]) <= eps_pos and
        abs(pred[1] - b_pose[1]) <= eps_pos and
        calculation.angle_diff(pred[2], b_pose[2]) <= eps_rot and
        abs(pred[3] - b_pose[3]) <= eps_other and
        abs(pred[4] - b_pose[4]) <= eps_other and
        abs(pred[5] - b_pose[5]) <= eps_other and
        abs(pred[6] - b_pose[6]) <= eps_other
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

#endregion

#region Bones

def find_spine_bone_index(bones, x, y):
    for index, bone in enumerate(bones):
        if abs(bone["x"] - x) < 1e-6 and abs(bone["y"] - y) < 1e-6:
            return index
    return -1

def find_spine_bone_by_name(bones, name):
    for bone in bones:
        if bone["name"] == name:
            return bone
    return None

#endregion

#region Draw Order

def calculate_draw_order(geometries):
    _, camera, _ = resolve_scene_data()
    depth_map = []
    for geometry in geometries:
        if geometry.type == 'MESH':
            if is_exportable_separate_images(geometry) or is_exportable_separate_meshes(geometry):
                for polygon in geometry.data.polygons:
                    attachment_point = spine_bone.resolve_spine_bone_name(geometry, polygon.index)
                    depth = utilities.get_polygon_depth(geometry, polygon, camera)
                    depth_map.append((attachment_point, depth))
            if is_exportable_single_mesh(geometry):
                attachment_point = spine_bone.resolve_spine_bone_name(geometry, 0)
                depth = utilities.get_geometry_depth(geometry, camera)
                depth_map.append((attachment_point, depth))
    depth_map.sort(key=lambda depth: (depth[1], depth[0]))
    return [item[0] for item in depth_map]

def calculate_spine_offsets(setup_order, current_order, slots_by_bone, last_offsets):
    if setup_order == current_order:
        return None
    offsets = []
    for current_index, bone_name in enumerate(current_order):
        setup_index = setup_order.index(bone_name)
        diff = current_index - setup_index
        if diff > 0:
            offsets.append({
                "slot": slots_by_bone[bone_name],
                "offset": diff
            })            
    return offsets if offsets and offsets != last_offsets else None

#endregion
