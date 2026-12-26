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

HideState = namedtuple("HideState", [
    "geometry",
    "hide_viewport",
    "muted_fcurves"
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
REST_TRANSFORM = {
    "location": (0.0, 0.0, 0.0),
    "rotation_quaternion": (1.0, 0.0, 0.0, 0.0),
    "rotation_euler": (0.0, 0.0, 0.0),
    "rotation_axis_angle": (0.0, 0.0, 1.0, 0.0),
    "scale": (1.0, 1.0, 1.0),
}
HIDE_VIEWPORT = "hide_viewport"
HIDE_RENDER = "hide_render"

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

def reset_keyed_channels(channels, path_prefix, keyed_data_paths):
    return { channel: REST_TRANSFORM[channel] if path_prefix + channel in keyed_data_paths else value for channel, value in channels.items() }

def resolve_bone_path_prefix(bone_name):
    escaped_name = bpy.utils.escape_identifier(bone_name)
    return f'pose.bones["{escaped_name}"].'

def calculate_rest_pose(pose, keyed_data_paths):
    object_channels, bone_channels = pose
    rest_object_channels = reset_keyed_channels(object_channels, "", keyed_data_paths)
    rest_bone_channels = {}
    for bone_name, channels in bone_channels.items():
        path_prefix = resolve_bone_path_prefix(bone_name)
        rest_bone_channels[bone_name] = reset_keyed_channels(channels, path_prefix, keyed_data_paths)
    return rest_object_channels, rest_bone_channels

def apply_rest_pose(rig):
    rig_actions = resolve_rig_actions(rig)
    keyed_data_paths = { fcurve.data_path for action in rig_actions for fcurve in resolve_action_fcurves(action) }
    current_pose = capture_pose(rig)
    rest_pose = calculate_rest_pose(current_pose, keyed_data_paths)
    if rig.animation_data is not None:
        rig.animation_data.use_nla = False
        rig.animation_data.action = None
    apply_pose(rig, rest_pose)

def assign_action_slot(animation_data):
    has_unassigned_slot = hasattr(animation_data, "action_slot") and animation_data.action_slot is None
    suitable_slots = list(animation_data.action_suitable_slots) if has_unassigned_slot else []
    if suitable_slots:
        animation_data.action_slot = suitable_slots[0]

#endregion

#region Animated Visibility

def resolve_slot_fcurves(action, slot):
    has_layers = bool(getattr(action, "layers", None))
    channelbags = [channelbag for layer in action.layers for strip in layer.strips for channelbag in strip.channelbags] if has_layers else []
    slot_fcurves = [fcurve for channelbag in channelbags if slot is not None and channelbag.slot_handle == slot.handle for fcurve in channelbag.fcurves]
    return slot_fcurves if has_layers else resolve_action_fcurves(action)

def collect_strip_fcurves(strips):
    fcurves = []
    for strip in strips:
        if strip.action is not None:
            action_slot = getattr(strip, "action_slot", None)
            fcurves.extend(resolve_slot_fcurves(strip.action, action_slot))
        nested_fcurves = collect_strip_fcurves(strip.strips)
        fcurves.extend(nested_fcurves)
    return fcurves

def collect_active_fcurves(geometry):
    animation_data = geometry.animation_data
    fcurves = []
    if animation_data is not None:
        if animation_data.action is not None:
            action_slot = getattr(animation_data, "action_slot", None)
            fcurves.extend(resolve_slot_fcurves(animation_data.action, action_slot))
        for track in animation_data.nla_tracks:
            track_fcurves = collect_strip_fcurves(track.strips)
            fcurves.extend(track_fcurves)
    return [fcurve for fcurve in fcurves if not fcurve.mute]

def collect_property_fcurves(geometry, data_path):
    return [fcurve for fcurve in collect_active_fcurves(geometry) if fcurve.data_path == data_path]

def is_property_keyed(geometry, data_path):
    return len(collect_property_fcurves(geometry, data_path)) > 0

def find_hidden_names(viewport_keyed_objects, render_keyed_objects):
    hidden_in_viewport = { geometry.name for geometry in viewport_keyed_objects if geometry.hide_viewport }
    hidden_in_render = { geometry.name for geometry in render_keyed_objects if geometry.hide_render }
    return frozenset(hidden_in_viewport | hidden_in_render)

def capture_hidden_names(objects, frames):
    scene = bpy.context.scene
    viewport_keyed_objects = [geometry for geometry in objects if is_property_keyed(geometry, HIDE_VIEWPORT)]
    render_keyed_objects = [geometry for geometry in objects if is_property_keyed(geometry, HIDE_RENDER)]
    setup_hidden_names = find_hidden_names(viewport_keyed_objects, render_keyed_objects)
    hidden_names_by_frame = {}
    if viewport_keyed_objects or render_keyed_objects:
        for frame in frames:
            scene.frame_set(frame)
            hidden_names_by_frame[frame] = find_hidden_names(viewport_keyed_objects, render_keyed_objects)
    return setup_hidden_names, hidden_names_by_frame

def capture_hide_states(objects):
    hide_states = []
    for geometry in objects:
        fcurves = collect_property_fcurves(geometry, HIDE_VIEWPORT)
        if fcurves:
            hide_states.append(HideState(geometry, geometry.hide_viewport, fcurves))
    return hide_states

def apply_hide_states_mute(hide_states, is_muted):
    for hide_state in hide_states:
        for fcurve in hide_state.muted_fcurves:
            fcurve.mute = is_muted

def keep_animated_objects_evaluated(hide_states):
    apply_hide_states_mute(hide_states, True)
    for hide_state in hide_states:
        hide_state.geometry.hide_viewport = False

def restore_hide_states(hide_states):
    for hide_state in hide_states:
        hide_state.geometry.hide_viewport = hide_state.hide_viewport
    apply_hide_states_mute(hide_states, False)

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
    indentation = 2 if bpy.context.scene.spine_use_readable_file else None
    content = json.dumps(spine, indent=indentation, separators=(",", ":"), ensure_ascii=False)
    with open(output_filepath, 'w', encoding='utf-8') as file:
        file.write(content)
    return output_filepath

#endregion

#region Blender

def get_polygon_depth(polygon, points, world_to_camera):
    center_world = (points[polygon.vertices[0]] + points[polygon.vertices[2]]) / 2
    camera_space_position = world_to_camera @ center_world
    return camera_space_position.z

def get_mesh_depth(snapshot, world_to_camera):
    depths = [get_polygon_depth(polygon, snapshot.points, world_to_camera) for polygon in snapshot.topology.polygons]
    return min(depths, default=sys.float_info.max)

def is_perspective_camera(camera):
    return camera.data.type == 'PERSP'

#endregion
