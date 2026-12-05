import bpy
import json
import os
import sys
from collections import namedtuple

#region Types

AnimationState = namedtuple("AnimationState", [
    "had_animation_data",
    "action",
    "action_slot",
    "use_nla",
    "frame",
    "subframe",
    "pose",
])

ANIMATABLE_DATA_COLLECTIONS = (
    "objects",
    "meshes",
    "curves",
    "cameras",
    "lights",
    "materials",
    "shape_keys",
    "worlds",
    "scenes",
    "node_groups",
    "armatures",
    "grease_pencils",
    "lattices",
    "metaballs",
    "volumes",
    "pointclouds",
    "hair_curves",
    "speakers",
    "textures",
    "particles",
    "linestyles",
    "cache_files",
    "movieclips",
    "masks",
)
OBJECT_SLOT_TYPES = (
    "OBJECT",
    "UNSPECIFIED"
)
TRANSFORM_CHANNELS = (
    "location",
    "rotation_quaternion",
    "rotation_euler",
    "rotation_axis_angle",
    "scale"
)

#endregion

#region Animation

def resolve_animation_action_data(action):
    start_frame = int(action.frame_range[0])
    end_frame = int(action.frame_range[1])
    return action.name, start_frame, end_frame

def capture_animation_state(rig):
    scene = bpy.context.scene
    animation_data = rig.animation_data if rig is not None else None
    has_animation_data = animation_data is not None
    action = animation_data.action if has_animation_data else None
    action_slot = getattr(animation_data, "action_slot", None) if has_animation_data else None
    use_nla = animation_data.use_nla if has_animation_data else True
    pose = capture_pose(rig) if rig is not None else None
    return AnimationState(has_animation_data, action, action_slot, use_nla, scene.frame_current, scene.frame_subframe, pose)

def restore_rig_state(rig, state):
    if state.had_animation_data:
        restore_animation_data(rig.animation_data, state)
    elif rig.animation_data is not None:
        rig.animation_data_clear()
    apply_pose(rig, state.pose)

def restore_animation_state(rig, state):
    if rig is not None:
        restore_rig_state(rig, state)
    bpy.context.scene.frame_set(state.frame, subframe=state.subframe)

def restore_animation_data(animation_data, state):
    animation_data.action = state.action
    if state.action_slot is not None and hasattr(animation_data, "action_slot"):
        animation_data.action_slot = state.action_slot
    animation_data.use_nla = state.use_nla

def resolve_action_fcurves(action):
    has_layers = bool(getattr(action, "layers", None))
    fcurves = []
    if has_layers:
        for layer in action.layers:
            for strip in layer.strips:
                for channelbag in strip.channelbags:
                    fcurves.extend(channelbag.fcurves)
    else:
        fcurves.extend(getattr(action, "fcurves", []))
    return fcurves

def is_object_action(action):
    slots = getattr(action, "slots", None)
    is_object_slotted = any(slot.target_id_type in OBJECT_SLOT_TYPES for slot in slots) if slots else False
    is_object_legacy = getattr(action, "id_root", "OBJECT") in ("OBJECT", "")
    return is_object_slotted if slots else is_object_legacy

def is_data_path_valid(target, data_path):
    try:
        target.path_resolve(data_path)
        is_valid = True
    except ValueError:
        is_valid = False
    return is_valid

def animates_target(action, target):
    fcurves = resolve_action_fcurves(action)
    return any(is_data_path_valid(target, fcurve.data_path) for fcurve in fcurves)

def collect_strip_actions(strips):
    actions = set()
    for strip in strips:
        if strip.action is not None:
            actions.add(strip.action)
        nested_actions = collect_strip_actions(strip.strips)
        actions.update(nested_actions)
    return actions

def collect_actions_used_by(datablock):
    animation_data = getattr(datablock, "animation_data", None)
    actions = set()
    if animation_data is not None:
        if animation_data.action is not None:
            actions.add(animation_data.action)
        for track in animation_data.nla_tracks:
            track_actions = collect_strip_actions(track.strips)
            actions.update(track_actions)
    return actions

def collect_actions_used_by_others(rig):
    actions = set()
    for collection_name in ANIMATABLE_DATA_COLLECTIONS:
        for datablock in getattr(bpy.data, collection_name, []):
            if datablock != rig:
                datablock_actions = collect_actions_used_by(datablock)
                animating_actions = { action for action in datablock_actions if animates_target(action, datablock) }
                actions.update(animating_actions)
    return actions

def is_rig_action(action, rig, actions_used_by_rig, actions_used_by_others):
    is_unclaimed_rig_action = action not in actions_used_by_others and is_object_action(action) and animates_target(action, rig)
    return action in actions_used_by_rig or is_unclaimed_rig_action

def resolve_rig_actions(rig):
    actions_used_by_rig = collect_actions_used_by(rig)
    actions_used_by_others = collect_actions_used_by_others(rig)
    return [action for action in bpy.data.actions if is_rig_action(action, rig, actions_used_by_rig, actions_used_by_others)]

def capture_transform_channels(target):
    return { channel: tuple(getattr(target, channel)) for channel in TRANSFORM_CHANNELS }

def apply_transform_channels(target, channels):
    for channel, value in channels.items():
        setattr(target, channel, value)

def capture_pose(rig):
    object_channels = capture_transform_channels(rig)
    bone_channels = { pose_bone.name: capture_transform_channels(pose_bone) for pose_bone in rig.pose.bones }
    return object_channels, bone_channels

def apply_pose(rig, pose):
    object_channels, bone_channels = pose
    apply_transform_channels(rig, object_channels)
    for pose_bone in rig.pose.bones:
        channels = bone_channels.get(pose_bone.name)
        if channels is not None:
            apply_transform_channels(pose_bone, channels)

def update_animation(rig, action):
    if rig.animation_data is None:
        rig.animation_data_create()
    rig.animation_data.use_nla = False
    rig.animation_data.action = action
    assign_action_slot(rig.animation_data)

def assign_action_slot(animation_data):
    has_unassigned_slot = hasattr(animation_data, "action_slot") and animation_data.action_slot is None
    suitable_slots = list(animation_data.action_suitable_slots) if has_unassigned_slot else []
    if suitable_slots:
        animation_data.action_slot = suitable_slots[0]

#endregion

#region File

def resolve_raw_output_path(scene):
    file_name = (scene.skeleton_name or "skeleton") + ".json"
    configured_path = scene.spine_output_path.strip()
    is_folder = configured_path.endswith(("/", "\\"))
    folder_path = configured_path + file_name if is_folder else configured_path
    return folder_path if configured_path else "//" + file_name

def resolve_output_filepath(scene):
    raw_path = resolve_raw_output_path(scene)
    absolute_path = bpy.path.abspath(raw_path)
    has_extension = absolute_path.lower().endswith(".json")
    return absolute_path if has_extension else absolute_path + ".json"

def save_file(spine):
    output_filepath = resolve_output_filepath(bpy.context.scene)
    output_directory = os.path.dirname(output_filepath)
    os.makedirs(output_directory, exist_ok=True)
    with open(output_filepath, 'w', encoding='utf-8') as file:
        json.dump(spine, file, indent=2, separators=(",", ":"), ensure_ascii=False)
    return output_filepath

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
