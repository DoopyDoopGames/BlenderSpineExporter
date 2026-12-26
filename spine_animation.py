import bpy
from collections import namedtuple
from mathutils import Vector
import importlib
from . import calculation
from . import draw_order
from . import export_context
from . import projection
from . import spine_bone
from . import spine_compaction
from . import spine_event
from . import spine_mesh
from . import spine_rigid
from . import spine_shading
from . import spine_turning
from . import spine_turntable
from . import spine_skinned
from . import spine_slot
from . import spine_utilities
from . import utilities

importlib.reload(projection)
importlib.reload(spine_bone)
importlib.reload(spine_utilities)
importlib.reload(utilities)

DEFORM_TOLERANCE = 0.15
DEFAULT_SKIN_NAME = "default"

AnimationSource = namedtuple("AnimationSource", [
    "name",
    "start",
    "end",
    "action"
])

AnimationSetup = namedtuple("AnimationSetup", [
    "bones",
    "draw_order",
    "slots_by_attachment_point",
    "visibility",
    "slot_colors",
    "pixels_by_geometry"
])

FrameStage = namedtuple("FrameStage", [
    "show_frame",
    "resolve_hidden_names",
    "is_adaptive"
])

def resolve_action_sources(rig):
    rig_actions = [action for action in utilities.resolve_rig_actions(rig) if action.spine_is_exported]
    sources = []
    for action in rig_actions:
        name, start, end = utilities.resolve_animation_action_data(action)
        sources.append(AnimationSource(name, start, end, action))
    return sources

def resolve_animation_sources(rig):
    scene = bpy.context.scene
    timeline_source = AnimationSource(scene.name, scene.frame_start, scene.frame_end, None)
    return resolve_action_sources(rig) if rig is not None else [timeline_source]

def resolve_source_frames(source, interval):
    frames = list(range(source.start, source.end + 1, interval))
    is_end_missing = bool(frames) and frames[-1] != source.end
    return frames + [source.end] if is_end_missing else frames

def prepare_animation_source(rig, source, setup_pose):
    if source.action is not None:
        utilities.apply_pose(rig, setup_pose)
        utilities.update_animation(rig, source.action)

def build_scene_stage(context, scene):
    resolve_hidden_names = lambda frame: export_context.resolve_hidden_names(context, frame)
    return FrameStage(scene.frame_set, resolve_hidden_names, scene.sampling_interval == 1)

def build_direction_stage(scene_stage, turning, target_states, angle):
    show_frame = lambda frame: spine_turning.show_turned_frame(turning, target_states, angle, frame)
    return FrameStage(show_frame, scene_stage.resolve_hidden_names, scene_stage.is_adaptive)

def build_turntable_stage(context, target_states):
    turntable = context.turntable
    show_frame = lambda step: spine_turning.show_turned_pose(turntable.turning, target_states, spine_turntable.resolve_step_angle(turntable, step))
    return FrameStage(show_frame, lambda step: context.setup_hidden_names, True)

def export_spine_animations(context, bones, initial_draw_order, slots_by_attachment_point, setup_visibility, slot_colors):
    rig, geometries = context.rig, context.objects
    animations = build_spine_animations()
    scene = bpy.context.scene
    setup_pose = utilities.capture_pose(rig) if rig is not None else None
    deformed_geometries = [geometry for geometry in geometries if spine_utilities.uses_deform(geometry)]
    setup_pixels_by_geometry = { geometry.name: spine_mesh.project_vertex_pixels(geometry, context.setup_snapshots[geometry.name].points) for geometry in deformed_geometries }
    bones_by_name = { bone["name"]: bone for bone in bones }
    setup = AnimationSetup(bones_by_name, initial_draw_order, slots_by_attachment_point, setup_visibility, slot_colors, setup_pixels_by_geometry)
    turntable_animations, rigid_deviations = export_turntable_animation(context, setup)
    scene_stage = build_scene_stage(context, scene)
    animation_sources = resolve_animation_sources(rig)
    for source in animation_sources:
        prepare_animation_source(rig, source, setup_pose)
        frames = resolve_source_frames(source, scene.sampling_interval)
        event_keys = spine_event.export_event_keys(source)
        if context.directions is None:
            source_deviations = export_animation(context, setup, animations, source.name, frames, source.start, scene_stage)
            animations[source.name] = spine_event.add_event_keys(animations[source.name], event_keys)
        else:
            source_deviations = export_directions(context, setup, animations, source, frames, event_keys, scene_stage)
        rigid_deviations = merge_deviations(rigid_deviations, source_deviations)
    animations.update(turntable_animations)
    remove_empty_bone_timelines(animations)
    compacted_animations = spine_compaction.compact_animations(animations)
    animations_with_slider = spine_turntable.switch_off_in_other_animations(context, compacted_animations)
    animations_with_spin = spine_turntable.add_spin_animation(context, animations_with_slider)
    return animations_with_spin, rigid_deviations

def merge_deviations(first_deviations, second_deviations):
    names = list(dict.fromkeys(list(first_deviations) + list(second_deviations)))
    return { name: max(first_deviations.get(name, 0.0), second_deviations.get(name, 0.0)) for name in names }

def export_directions(context, setup, animations, source, frames, event_keys, scene_stage):
    directions = context.directions
    target_states = spine_turning.capture_target_states(directions.turning)
    deviations = {}
    try:
        for angle in spine_turning.resolve_direction_angles(directions):
            name = spine_turning.resolve_direction_name(source.name, angle)
            stage = build_direction_stage(scene_stage, directions.turning, target_states, angle)
            direction_deviations = export_animation(context, setup, animations, name, frames, source.start, stage)
            animations[name] = spine_event.add_event_keys(animations[name], event_keys)
            deviations = merge_deviations(deviations, direction_deviations)
    finally:
        spine_turning.restore_targets(target_states)
    return deviations

def export_turntable_animation(context, setup):
    turntable = context.turntable
    animations = build_spine_animations()
    deviations = {}
    if turntable is not None:
        target_states = spine_turning.capture_target_states(turntable.turning)
        stage = build_turntable_stage(context, target_states)
        steps = list(range(turntable.step_count + 1))
        try:
            deviations = export_animation(context, setup, animations, turntable.animation_name, steps, 0, stage)
        finally:
            spine_turning.restore_targets(target_states)
        bone_animations = animations[turntable.animation_name]["bones"]
        animations[turntable.animation_name]["bones"] = { bone_name: spine_rigid.drop_identity_timelines(timelines) for bone_name, timelines in bone_animations.items() }
    return animations, deviations

def finish_bone_keys(animations, name, bone_states, adaptive):
    if adaptive:
        for b_name, state in bone_states.items():
            def emit_flush(f, kf, bn=b_name):
                try_build_spine_bone_animation(animations, name, bn)
                update_spine_bone_animation(animations, name, bn, kf)
            spine_utilities.simplify_flush(state["simplification"], emit_fn=emit_flush)

def drop_unused_timelines(animations, name, bone_states):
    for bone_name in bone_states:
        animations[name]["bones"][bone_name] = spine_rigid.drop_identity_timelines(animations[name]["bones"][bone_name])

def export_animation(context, setup, animations, name, frames, start, stage):
    adaptive = stage.is_adaptive
    build_spine_bones_animation(animations, name)
    deformed_geometries = [geometry for geometry in context.objects if spine_utilities.uses_deform(geometry)]
    bone_geometries = [geometry for geometry in context.objects if not spine_utilities.uses_deform(geometry) and not spine_utilities.uses_skinned_bones(geometry)]
    slot_state = build_slot_state(setup)
    deform_states = { geometry.name: build_deform_state(context, geometry) for geometry in deformed_geometries }
    bone_states_by_geometry = { geometry.name: {} for geometry in bone_geometries }
    bone_states_by_armature = { skin_rig.armature.name: {} for skin_rig in context.skinning.rigs }
    rigid_deviations = {}
    for frame in frames:
        stage.show_frame(frame)
        key_frame = frame - start
        snapshots = export_context.capture_frame_snapshots(context)
        hidden_names = stage.resolve_hidden_names(frame)
        export_slot_frame(context, setup, slot_state, snapshots, hidden_names, key_frame, adaptive)
        for geometry in deformed_geometries:
            export_deform_frame(geometry, snapshots[geometry.name], deform_states[geometry.name], setup.pixels_by_geometry[geometry.name], key_frame, adaptive)
        for geometry in bone_geometries:
            bone_states = bone_states_by_geometry[geometry.name]
            geometry_deviations = export_geometry_frame(context, setup, geometry, snapshots, animations, name, bone_states, key_frame, adaptive)
            rigid_deviations = merge_deviations(rigid_deviations, geometry_deviations)
        for skin_rig in context.skinning.rigs:
            bone_states = bone_states_by_armature[skin_rig.armature.name]
            skin_deviations = export_skin_frames(context, skin_rig, snapshots, key_frame, setup.bones, animations, name, bone_states, adaptive)
            rigid_deviations = merge_deviations(rigid_deviations, skin_deviations)

    for geometry_name, bone_states in bone_states_by_geometry.items():
        finish_bone_keys(animations, name, bone_states, adaptive)
        if geometry_name in context.rigid_layouts:
            drop_unused_timelines(animations, name, bone_states)
    for bone_states in bone_states_by_armature.values():
        finish_bone_keys(animations, name, bone_states, adaptive)
        drop_unused_timelines(animations, name, bone_states)

    slot_timelines = finish_slot_timelines(setup, slot_state)
    deform_timelines = finish_deform_timelines(deform_states)
    if slot_state["draw_order_keyframes"]:
        animations[name]["drawOrder"] = slot_state["draw_order_keyframes"]
    if slot_timelines:
        animations[name]["slots"] = slot_timelines
    if deform_timelines:
        deform_by_slot = { slot_name: { spine_slot.DEFAULT_ATTACHMENT_NAME: { "deform": keys } } for slot_name, keys in deform_timelines.items() }
        animations[name]["attachments"] = { DEFAULT_SKIN_NAME: deform_by_slot }
    return rigid_deviations

def export_geometry_frame(context, setup, geometry, snapshots, animations, name, bone_states, key_frame, adaptive):
    deviations = {}
    if geometry.name in context.rigid_layouts:
        deviations[geometry.name] = export_rigid_frames(context, geometry, snapshots[geometry.name], key_frame, setup.bones, animations, name, bone_states, adaptive)
    elif geometry.type == 'MESH':
        export_mesh_frames(context, geometry, snapshots[geometry.name], key_frame, setup.bones, animations, name, bone_states, adaptive)
    elif geometry.type == 'EMPTY':
        export_empty_frames(geometry, key_frame, setup.bones, animations, name, bone_states, adaptive)
    return deviations

def is_translate_unused(translate_frames):
    return len(translate_frames) == 2 and all(frame["x"] == 0 and frame["y"] == 0 for frame in translate_frames)

def remove_empty_bone_timelines(animations):
    for animation in animations.values():
        for bone_name in list(animation["bones"].keys()):
            bone_animation = prune_empty_keys(animation["bones"][bone_name])
            if is_translate_unused(bone_animation.get("translate", [])):
                del bone_animation["translate"]
            if bone_animation:
                animation["bones"][bone_name] = bone_animation
            else:
                del animation["bones"][bone_name]

def resolve_deform_attachments(geometry, topology):
    is_single_mesh = spine_utilities.is_exportable_single_mesh(geometry)
    single_mesh_attachments = [(spine_utilities.resolve_spine_mesh_name(geometry, None), spine_mesh.resolve_single_mesh_vertex_order(topology))] if is_single_mesh else []
    face_attachments = [] if is_single_mesh else [(spine_utilities.resolve_spine_mesh_name(geometry, polygon.index), spine_mesh.resolve_polygon_vertex_order(geometry, polygon, topology.rest_points)) for polygon in topology.polygons]
    return single_mesh_attachments + face_attachments

def calculate_deform_offsets(vertex_pixels, setup_pixels, vertex_order):
    offsets = []
    for vertex_index in vertex_order:
        x, y = vertex_pixels[vertex_index]
        setup_x, setup_y = setup_pixels[vertex_index]
        offsets.extend([x - setup_x, y - setup_y])
    return offsets

def build_deform_keyframe(frame, offsets):
    keyframe = { "time": spine_utilities.calculate_frame_time(frame) }
    rounded_offsets = [calculation.round_value(offset) for offset in offsets]
    if any(offset != 0 for offset in rounded_offsets):
        keyframe["vertices"] = rounded_offsets
    return keyframe

def build_deform_state(context, geometry):
    topology = context.setup_snapshots[geometry.name].topology
    attachments = resolve_deform_attachments(geometry, topology)
    timelines = { slot_name: [] for slot_name, _ in attachments }
    simplification_states = { slot_name: {} for slot_name, _ in attachments }
    return { "attachments": attachments, "timelines": timelines, "simplification": simplification_states }

def export_deform_frame(geometry, snapshot, deform_state, setup_pixels, key_frame, adaptive):
    vertex_pixels = spine_mesh.project_vertex_pixels(geometry, snapshot.points)
    for slot_name, vertex_order in deform_state["attachments"]:
        offsets = calculate_deform_offsets(vertex_pixels, setup_pixels, vertex_order)
        keyframe = build_deform_keyframe(key_frame, offsets)
        emit = lambda emitted_frame, emitted_keyframe, timeline=deform_state["timelines"][slot_name]: timeline.append(emitted_keyframe)
        if adaptive:
            spine_utilities.simplify_push_values(deform_state["simplification"][slot_name], key_frame, keyframe, offsets, DEFORM_TOLERANCE, emit)
        else:
            emit(key_frame, keyframe)

def finish_deform_timelines(deform_states):
    finished_timelines = {}
    for deform_state in deform_states.values():
        for slot_name, simplification_state in deform_state["simplification"].items():
            timeline = deform_state["timelines"][slot_name]
            spine_utilities.simplify_flush(simplification_state, lambda emitted_frame, emitted_keyframe: timeline.append(emitted_keyframe))
            if any("vertices" in key for key in timeline):
                finished_timelines[slot_name] = timeline
    return finished_timelines

def find_visibility_changes(previous_visibility, visibility):
    return { attachment_point: is_visible for attachment_point, is_visible in visibility.items() if previous_visibility.get(attachment_point, True) != is_visible }

def build_attachment_keyframe(frame, is_visible):
    return {
        "time": spine_utilities.calculate_frame_time(frame),
        "name": spine_slot.DEFAULT_ATTACHMENT_NAME if is_visible else None
    }

def merge_slot_timelines(attachment_timelines, color_timelines, slots_by_attachment_point):
    slot_timelines = { slot_name: { "attachment": keys } for slot_name, keys in attachment_timelines.items() }
    for attachment_point, keys in color_timelines.items():
        slot_name = slots_by_attachment_point[attachment_point]
        slot_timelines.setdefault(slot_name, {})["rgb"] = keys
    return slot_timelines

def build_slot_state(setup):
    return {
        "previous_order": spine_utilities.filter_slotted_draw_order(setup.draw_order, setup.slots_by_attachment_point),
        "previous_depth_order": setup.draw_order,
        "previous_visibility": setup.visibility,
        "sticky_depths": {},
        "draw_order_keyframes": [],
        "attachment_timelines": {},
        "color_states": {},
    }

def export_draw_order_frame(context, setup, slot_state, snapshots, visibility, key_frame):
    depth_tolerance = getattr(bpy.context.scene, "spine_depth_tolerance", 0.0)
    depth_map = spine_utilities.calculate_depths(context.objects, snapshots)
    sticky_depths = spine_utilities.update_sticky_depths(slot_state["sticky_depths"], depth_map, depth_tolerance)
    depth_order = spine_utilities.order_by_sticky_depths(sticky_depths, slot_state["previous_depth_order"])
    slot_state.update(sticky_depths=sticky_depths, previous_depth_order=depth_order)
    current_order = spine_utilities.filter_slotted_draw_order(depth_order, setup.slots_by_attachment_point)
    visible_order = draw_order.filter_visible(current_order, visibility)
    shown_order = draw_order.filter_visible(slot_state["previous_order"], visibility)
    if visible_order != shown_order:
        setup_order = spine_utilities.filter_slotted_draw_order(setup.draw_order, setup.slots_by_attachment_point)
        keyframe, arranged_order = spine_utilities.build_draw_order_keyframe(key_frame, setup_order, visible_order, setup.slots_by_attachment_point)
        slot_state["draw_order_keyframes"].append(keyframe)
        slot_state["previous_order"] = arranged_order

def export_visibility_frame(setup, slot_state, visibility, key_frame):
    visibility_changes = find_visibility_changes(slot_state["previous_visibility"], visibility)
    for attachment_point, is_visible in visibility_changes.items():
        slot_name = setup.slots_by_attachment_point.get(attachment_point)
        if slot_name is not None:
            attachment_keyframe = build_attachment_keyframe(key_frame, is_visible)
            slot_state["attachment_timelines"].setdefault(slot_name, []).append(attachment_keyframe)
    slot_state["previous_visibility"] = visibility

def export_slot_frame(context, setup, slot_state, snapshots, hidden_names, key_frame, adaptive):
    visibility = spine_utilities.calculate_visibility(context.objects, snapshots, hidden_names)
    export_draw_order_frame(context, setup, slot_state, snapshots, visibility, key_frame)
    export_visibility_frame(setup, slot_state, visibility, key_frame)
    if context.shading_settings is not None:
        shades = spine_shading.calculate_shades(context, snapshots, visibility)
        spine_shading.push_color_keys(slot_state["color_states"], key_frame, shades, setup.slot_colors.base, adaptive)

def finish_slot_timelines(setup, slot_state):
    color_timelines = spine_shading.finish_color_keys(slot_state["color_states"], setup.slot_colors.setup)
    return merge_slot_timelines(slot_state["attachment_timelines"], color_timelines, setup.slots_by_attachment_point)

def prune_empty_keys(data):
    if not isinstance(data, dict):
        return data    
    pruned = {}
    for key, value in data.items():
        if isinstance(value, dict):
            cleaned_value = prune_empty_keys(value)
            if cleaned_value:
                pruned[key] = cleaned_value
        elif isinstance(value, list):
            if len(value) > 0:
                pruned[key] = value
        elif value is not None:
            pruned[key] = value            
    return pruned

def export_mesh_frames(context, geometry, snapshot, frame, bones, animations, anim_name, bone_states, adaptive):
    if spine_utilities.is_exportable_separate_images(geometry):
        layouts = context.face_layouts[geometry.name]
        base_names = spine_bone.resolve_spine_bone_names(geometry, len(layouts))
        for base_name, layout in zip(base_names, layouts):
            projected_face = projection.project_face_to_camera(layout, snapshot.points, geometry)
            for suffix, export_function in [("_frame", export_face_frame_animation_keyframe), ("", export_face_animation_keyframe)]:
                bone_name = base_name + suffix
                bone = bones.get(bone_name)
                keyframe = export_function(bone, frame, projected_face)
                process_keyframe(animations, anim_name, bone_name, frame, keyframe, bone_states, adaptive)
    else:
        projected_vertices = projection.project_vertices_to_camera(snapshot.points, geometry)
        bone_names = spine_bone.resolve_spine_bone_names(geometry, len(projected_vertices))
        for bone_name, projected_vertex in zip(bone_names, projected_vertices):
            bone = bones.get(bone_name)
            keyframe = export_vertex_animation_keyframe(bone, frame, projected_vertex)
            process_keyframe(animations, anim_name, bone_name, frame, keyframe, bone_states, adaptive)

def export_two_bone_keys(axes_name, depth_name, projected_bones, extents, is_flat, frame, bones, animations, anim_name, bone_states, adaptive):
    projected_axes, projected_depth = projected_bones
    width_extent, height_extent, depth_extent = extents
    axes_channel = (axes_name, projected_axes, (width_extent, height_extent))
    depth_channel = (depth_name, projected_depth, (depth_extent, 0.0))
    channels = [axes_channel] if is_flat else [axes_channel, depth_channel]
    for bone_name, projected_bone, bone_extents in channels:
        bone = bones.get(bone_name)
        keyframe = export_rigid_animation_keyframe(bone, frame, projected_bone)
        measure_pose = lambda pose, measured_bone=bone, measured_extents=bone_extents: spine_rigid.calculate_bone_pixels(measured_bone, measured_extents, pose)
        process_keyframe(animations, anim_name, bone_name, frame, keyframe, bone_states, adaptive, measure_pose)

def export_rigid_frames(context, geometry, snapshot, frame, bones, animations, anim_name, bone_states, adaptive):
    layout = context.rigid_layouts[geometry.name]
    rigid_projection = spine_rigid.project_rigid_to_camera(layout, snapshot.points, geometry)
    axes_name = spine_rigid.resolve_axes_bone_name(geometry)
    depth_name = spine_rigid.resolve_depth_bone_name(geometry)
    projected_bones = (rigid_projection.axes, rigid_projection.depth)
    export_two_bone_keys(axes_name, depth_name, projected_bones, layout.extents, layout.is_flat, frame, bones, animations, anim_name, bone_states, adaptive)
    return rigid_projection.deviation

def export_skin_frames(context, skin_rig, snapshots, frame, bones, animations, anim_name, bone_states, adaptive):
    affines = spine_skinned.calculate_part_affines(skin_rig)
    for part in skin_rig.parts:
        axes_name, depth_name = spine_skinned.resolve_part_bone_names(part)
        projected_bones = spine_skinned.project_part(part, affines[part.key])
        export_two_bone_keys(axes_name, depth_name, projected_bones, part.extents, part.is_flat, frame, bones, animations, anim_name, bone_states, adaptive)
    rig_objects = [geometry for geometry in context.objects if context.skinning.armatures_by_object.get(geometry.name) == skin_rig.armature]
    return { geometry.name: spine_skinned.measure_skin_deviation(context.skinning, geometry, snapshots[geometry.name], affines) for geometry in rig_objects }

def export_empty_frames(geometry, frame, bones, animations, anim_name, bone_states, adaptive):
    base_name = spine_utilities.resolve_name_base(geometry)    
    if spine_utilities.is_exportable_transforms_empty(geometry):
        suffixes_and_export_functions = [
            ("_frame", export_transform_empty_frame_animation_keyframe),
            ("_axes", export_transform_empty_axes_animation_keyframe),
            ("", export_transform_empty_animation_keyframe),
        ]
        for suffix, export_function in suffixes_and_export_functions:
            bone_name = base_name + suffix
            bone = bones.get(bone_name)
            if bone:
                kf = export_function(bone, frame, geometry)
                process_keyframe(animations, anim_name, bone_name, frame, kf, bone_states, adaptive)
    else:
        bone = bones.get(base_name)
        if bone:
            kf = export_empty_spine_animation_keyframe(bone, frame, geometry)
            process_keyframe(animations, anim_name, base_name, frame, kf, bone_states, adaptive)

def process_keyframe(animations, anim_name, bone_name, frame, keyframe, bone_states, is_adaptive, measure_pose=None):
    def emit(f, kf):
        try_build_spine_bone_animation(animations, anim_name, bone_name)
        update_spine_bone_animation(animations, anim_name, bone_name, kf)
    state = bone_states.setdefault(bone_name, { "simplification": {}, "angles": {} })
    continuous_keyframe, continuous_angles = spine_utilities.make_keyframe_continuous(keyframe, state["angles"])
    state["angles"] = continuous_angles
    if is_adaptive and measure_pose is not None:
        spine_utilities.simplify_push_measured(state["simplification"], frame, continuous_keyframe, spine_rigid.RIGID_TOLERANCE, measure_pose, emit)
    elif is_adaptive:
        spine_utilities.simplify_push(state["simplification"], frame, continuous_keyframe, emit_fn=emit, eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
    else:
        emit(frame, continuous_keyframe)

def export_vertex_animation_keyframe(bone, frame, projected_vertex):
    transformation = spine_bone.resolve_bone_transformation(bone, projected_vertex)
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def export_face_frame_animation_keyframe(frame_bone, frame, projected_face):
    base_x = spine_utilities.normalize_value(frame_bone.get("x", 0.0))
    base_y = spine_utilities.normalize_value(frame_bone.get("y", 0.0))
    transformation = {
        "x": projected_face["position"].x - base_x,
        "y": projected_face["position"].y - base_y,
    }
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def resolve_affine_key_transformation(bone, affine):
    return {
        "shearX": affine["shear"].x - bone.get("shearX", 0.0),
        "shearY": affine["shear"].y - bone.get("shearY", 0.0),
        "scaleX": affine["scale"].x / bone.get("scaleX", 1.0),
        "scaleY": affine["scale"].y / bone.get("scaleY", 1.0),
        "rotation": affine["rotation"] - bone.get("rotation", 0.0),
    }

def export_rigid_animation_keyframe(bone, frame, projected_bone):
    has_position = "position" in projected_bone
    has_shear = "shear" in projected_bone
    affine = projected_bone if has_shear else dict(projected_bone, shear=Vector((0.0, 0.0)))
    affine_transformation = resolve_affine_key_transformation(bone, affine)
    uniform_transformation = { channel: value for channel, value in affine_transformation.items() if has_shear or channel not in ("shearX", "shearY") }
    position_transformation = {
        "x": projected_bone["position"].x - spine_utilities.normalize_value(bone["x"]),
        "y": projected_bone["position"].y - spine_utilities.normalize_value(bone["y"]),
    } if has_position else {}
    transformation = dict(position_transformation, **uniform_transformation)
    return resolve_spine_keyframe_data(frame, transformation)

def export_face_animation_keyframe(face_bone, frame, projected_face):
    transformation = resolve_affine_key_transformation(face_bone, projected_face)
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def export_empty_spine_animation_keyframe(bone, frame, geometry):
    point_2d = projection.project_empty_to_camera(geometry)
    transformation = spine_bone.resolve_bone_transformation(bone, point_2d)
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def export_transform_empty_frame_animation_keyframe(frame_bone, frame, geometry):
    point_2d = projection.project_empty_position_to_camera(geometry)
    base_x = spine_utilities.normalize_value(frame_bone.get("x", 0.0))
    base_y = spine_utilities.normalize_value(frame_bone.get("y", 0.0))
    transformation = {
        "x": point_2d["position"].x - base_x,
        "y": point_2d["position"].y - base_y,
    }
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def export_transform_empty_axes_animation_keyframe(axes_bone, frame, geometry):
    projected_empty = projection.project_transforms_empty_to_camera(geometry)
    transformation = resolve_affine_key_transformation(axes_bone, projected_empty["axes"])
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def export_transform_empty_animation_keyframe(child_bone, frame, geometry):
    projected_empty = projection.project_transforms_empty_to_camera(geometry)
    transformation = {
        "rotation": projected_empty["rotation"] - child_bone.get("rotation", 0.0)
    }
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def resolve_spine_keyframe_data(frame, transformation):
    time = spine_utilities.calculate_frame_time(frame)
    keyframe = {}
    if "x" in transformation or "y" in transformation:
        translate = { "time": time }
        if "x" in transformation:
            translate["x"] = spine_utilities.scale_value(transformation["x"])
        if "y" in transformation:
            translate["y"] = spine_utilities.scale_value(transformation["y"])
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

def build_spine_animations():
    return {}

def build_spine_bones_animation(animations, animation_name):
    animations[animation_name] = {
        "bones": {}
    }

def try_build_spine_bone_animation(animations, animation_name, bone_name):
    if bone_name not in animations[animation_name]["bones"]:
        build_spine_bone_animation(animations, animation_name, bone_name)

def build_spine_bone_animation(animations, animation_name, bone_name):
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
