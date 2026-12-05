import bpy
from collections import namedtuple
import importlib
from . import projection
from . import calculation
from . import spine_bone
from . import spine_mesh
from . import spine_slot
from . import spine_utilities
from . import utilities

importlib.reload(projection)
importlib.reload(spine_bone)
importlib.reload(spine_utilities)
importlib.reload(utilities)

DEFORM_TOLERANCE = 0.15
DEFAULT_SKIN_NAME = "default"

AnimationSource = namedtuple("AnimationSource", ["name", "start", "end", "action"])

def resolve_action_sources(rig):
    rig_actions = utilities.resolve_rig_actions(rig)
    sources = []
    for action in rig_actions:
        name, start, end = utilities.resolve_animation_action_data(action)
        sources.append(AnimationSource(name, start, end, action))
    return sources

def resolve_animation_sources(rig):
    scene = bpy.context.scene
    timeline_source = AnimationSource(scene.name, scene.frame_start, scene.frame_end, None)
    return resolve_action_sources(rig) if rig is not None else [timeline_source]

def prepare_animation_source(rig, source, setup_pose):
    if source.action is not None:
        utilities.apply_pose(rig, setup_pose)
        utilities.update_animation(rig, source.action)

def export_spine_animations(rig, geometries, bones, initial_draw_order, slots_by_attachment_point, setup_visibility):
    animations = build_spine_animations()
    scene = bpy.context.scene
    setup_pose = utilities.capture_pose(rig) if rig is not None else None
    deformed_geometries = [geometry for geometry in geometries if spine_utilities.uses_deform(geometry)]
    setup_pixels_by_geometry = { geometry.name: spine_mesh.project_vertex_pixels(geometry) for geometry in deformed_geometries }
    animation_sources = resolve_animation_sources(rig)
    for source in animation_sources:
        name, start, end = source.name, source.start, source.end
        build_spine_bones_animation(animations, name)
        prepare_animation_source(rig, source, setup_pose)
        interval = scene.sampling_interval
        adaptive = (interval == 1)
        frames = list(range(start, end + 1, 1 if adaptive else interval))
        if frames[-1] != end: frames.append(end)
        draw_order_keyframes, attachment_timelines = export_slot_keyframes(scene, frames, start, geometries, initial_draw_order, slots_by_attachment_point, setup_visibility)
        deform_timelines = {}
        for geometry in deformed_geometries:
            geometry_timelines = export_deform_timelines(scene, frames, start, geometry, setup_pixels_by_geometry[geometry.name], adaptive)
            deform_timelines.update(geometry_timelines)

        bone_geometries = [geometry for geometry in geometries if not spine_utilities.uses_deform(geometry)]
        for geometry in bone_geometries:
            evaluated_geometry = spine_utilities.resolve_object(geometry)
            bone_states = {}
            for frame in frames:
                scene.frame_set(frame)
                key_frame = frame - start
                if geometry.type == 'MESH':
                    export_mesh_frames(geometry, evaluated_geometry, key_frame, bones, animations, name, bone_states, adaptive)
                elif geometry.type == 'EMPTY':
                    export_empty_frames(geometry, evaluated_geometry, key_frame, bones, animations, name, bone_states, adaptive)
            if adaptive:
                for b_name, state in bone_states.items():
                    def emit_flush(f, kf, bn=b_name):
                        try_build_spine_bone_animation(animations, name, bn)
                        update_spine_bone_animation(animations, name, bn, kf)
                    spine_utilities.simplify_flush(state["simplification"], emit_fn=emit_flush)

        if draw_order_keyframes:
            animations[name]["drawOrder"] = draw_order_keyframes
        if attachment_timelines:
            animations[name]["slots"] = { slot_name: { "attachment": keys } for slot_name, keys in attachment_timelines.items() }
        if deform_timelines:
            deform_by_slot = { slot_name: { spine_slot.DEFAULT_ATTACHMENT_NAME: { "deform": keys } } for slot_name, keys in deform_timelines.items() }
            animations[name]["attachments"] = { DEFAULT_SKIN_NAME: deform_by_slot }
    
    for anim_name, animation in animations.items():
        if "bones" in animation:
            for bone_name in list(animation["bones"].keys()):
                animation["bones"][bone_name] = prune_empty_keys(animation["bones"][bone_name])
                translate_frames = animation["bones"][bone_name].get("translate", [])
                if len(translate_frames) == 2:
                    if animation["bones"][bone_name]["translate"][0]["x"] == 0 and animation["bones"][bone_name]["translate"][0]["x"] == animation["bones"][bone_name]["translate"][1]["x"] and animation["bones"][bone_name]["translate"][0]["y"] == 0 and animation["bones"][bone_name]["translate"][0]["y"] == animation["bones"][bone_name]["translate"][1]["y"]:
                        del animation["bones"][bone_name]["translate"]
                if not animation["bones"][bone_name]:
                    del animation["bones"][bone_name]

    return animations

def resolve_deform_attachments(geometry):
    is_single_mesh = spine_utilities.is_exportable_single_mesh(geometry)
    single_mesh_attachments = [(spine_utilities.resolve_spine_mesh_name(geometry, None), spine_mesh.resolve_single_mesh_vertex_order(geometry.data))] if is_single_mesh else []
    face_attachments = [] if is_single_mesh else [(spine_utilities.resolve_spine_mesh_name(geometry, polygon.index), spine_mesh.resolve_polygon_vertex_order(geometry, polygon)) for polygon in geometry.data.polygons]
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

def export_deform_timelines(scene, frames, start, geometry, setup_pixels, adaptive):
    attachments = resolve_deform_attachments(geometry)
    timelines = { slot_name: [] for slot_name, _ in attachments }
    simplification_states = { slot_name: {} for slot_name, _ in attachments }
    for frame in frames:
        scene.frame_set(frame)
        key_frame = frame - start
        vertex_pixels = spine_mesh.project_vertex_pixels(geometry)
        for slot_name, vertex_order in attachments:
            offsets = calculate_deform_offsets(vertex_pixels, setup_pixels, vertex_order)
            keyframe = build_deform_keyframe(key_frame, offsets)
            emit = lambda emitted_frame, emitted_keyframe, timeline=timelines[slot_name]: timeline.append(emitted_keyframe)
            if adaptive:
                spine_utilities.simplify_push_values(simplification_states[slot_name], key_frame, keyframe, offsets, DEFORM_TOLERANCE, emit)
            else:
                emit(key_frame, keyframe)
    for slot_name, state in simplification_states.items():
        emit = lambda emitted_frame, emitted_keyframe, timeline=timelines[slot_name]: timeline.append(emitted_keyframe)
        spine_utilities.simplify_flush(state, emit)
    return { slot_name: keys for slot_name, keys in timelines.items() if any("vertices" in key for key in keys) }

def find_visibility_changes(previous_visibility, visibility):
    return { attachment_point: is_visible for attachment_point, is_visible in visibility.items() if previous_visibility.get(attachment_point, True) != is_visible }

def build_attachment_keyframe(frame, is_visible):
    return {
        "time": spine_utilities.calculate_frame_time(frame),
        "name": spine_slot.DEFAULT_ATTACHMENT_NAME if is_visible else None
    }

def export_slot_keyframes(scene, frames, start, geometries, initial_draw_order, slots_by_attachment_point, setup_visibility):
    setup_order = spine_utilities.filter_slotted_draw_order(initial_draw_order, slots_by_attachment_point)
    previous_order = setup_order
    previous_draw_order = initial_draw_order
    sticky_depths = {}
    depth_tolerance = getattr(scene, "spine_depth_tolerance", 0.0)
    previous_visibility = setup_visibility
    draw_order_keyframes = []
    attachment_timelines = {}
    for frame in frames:
        scene.frame_set(frame)
        key_frame = frame - start
        depth_map = spine_utilities.calculate_depths(geometries)
        sticky_depths = spine_utilities.update_sticky_depths(sticky_depths, depth_map, depth_tolerance)
        draw_order = spine_utilities.order_by_sticky_depths(sticky_depths, previous_draw_order)
        previous_draw_order = draw_order
        current_order = spine_utilities.filter_slotted_draw_order(draw_order, slots_by_attachment_point)
        if current_order != previous_order:
            keyframe = spine_utilities.build_draw_order_keyframe(key_frame, setup_order, current_order, slots_by_attachment_point)
            draw_order_keyframes.append(keyframe)
            previous_order = current_order
        visibility = spine_utilities.calculate_visibility(geometries)
        visibility_changes = find_visibility_changes(previous_visibility, visibility)
        for attachment_point, is_visible in visibility_changes.items():
            slot_name = slots_by_attachment_point.get(attachment_point)
            if slot_name is not None:
                attachment_keyframe = build_attachment_keyframe(key_frame, is_visible)
                attachment_timelines.setdefault(slot_name, []).append(attachment_keyframe)
        previous_visibility = visibility
    return draw_order_keyframes, attachment_timelines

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

def export_mesh_frames(geometry, evaluated_geometry, frame, bones, animations, anim_name, bone_states, adaptive):
    if spine_utilities.is_exportable_separate_images(geometry):
        for polygon in geometry.data.polygons:
            base_name = spine_bone.resolve_spine_bone_name(geometry, polygon.index)
            for suffix, export_function in [("_frame", export_vertex_spine_image_frame_animation_keyframe),  ("", export_vertex_spine_image_animation_keyframe)]:
                bone_name = base_name + suffix
                bone = spine_utilities.find_spine_bone_by_name(bones, bone_name)
                if bone:
                    kf = export_function(bone, frame, polygon, evaluated_geometry)
                    process_keyframe(animations, anim_name, bone_name, frame, kf, bone_states, adaptive)
    else:
        for vertex_index, vertex in enumerate(evaluated_geometry.data.vertices):
            bone_name = spine_bone.resolve_spine_bone_name(geometry, vertex_index)
            bone = spine_utilities.find_spine_bone_by_name(bones, bone_name)
            if bone:
                kf = export_vertex_spine_mesh_animation_keyframe(bone, vertex, frame, evaluated_geometry)
                process_keyframe(animations, anim_name, bone_name, frame, kf, bone_states, adaptive)

def export_empty_frames(geometry, evaluated_geometry, frame, bones, animations, anim_name, bone_states, adaptive):
    base_name = spine_utilities.resolve_name_base(geometry)    
    if spine_utilities.is_exportable_transforms_empty(geometry):
        suffixes_and_export_functions = [
            ("_frame", export_transform_empty_frame_animation_keyframe),
            ("_axes", export_transform_empty_axes_animation_keyframe),
            ("", export_transform_empty_animation_keyframe),
        ]
        for suffix, export_function in suffixes_and_export_functions:
            bone_name = base_name + suffix
            bone = spine_utilities.find_spine_bone_by_name(bones, bone_name)
            if bone:
                kf = export_function(bone, frame, evaluated_geometry)
                process_keyframe(animations, anim_name, bone_name, frame, kf, bone_states, adaptive)
    else:
        bone = spine_utilities.find_spine_bone_by_name(bones, base_name)
        if bone:
            kf = export_empty_spine_animation_keyframe(bone, frame, evaluated_geometry)
            process_keyframe(animations, anim_name, base_name, frame, kf, bone_states, adaptive)

def process_keyframe(animations, anim_name, bone_name, frame, keyframe, bone_states, is_adaptive):
    def emit(f, kf):
        try_build_spine_bone_animation(animations, anim_name, bone_name)
        update_spine_bone_animation(animations, anim_name, bone_name, kf)
    state = bone_states.setdefault(bone_name, { "simplification": {}, "angles": {} })
    continuous_keyframe, continuous_angles = spine_utilities.make_keyframe_continuous(keyframe, state["angles"])
    state["angles"] = continuous_angles
    if is_adaptive:
        spine_utilities.simplify_push(state["simplification"], frame, continuous_keyframe, emit_fn=emit, eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
    else:
        emit(frame, continuous_keyframe)

def export_vertex_spine_mesh_animation_keyframe(bone, vertex, frame, geometry):
    point_2d = projection.project_vertex_to_camera(vertex, geometry)
    transformation = spine_bone.resolve_bone_transformation(bone, point_2d)
    keyframe = resolve_spine_keyframe_data(frame, transformation)
    return keyframe

def export_vertex_spine_image_frame_animation_keyframe(frame_bone, frame, polygon, geometry):
    point_2d = projection.project_object_polygon_center_to_camera(polygon, geometry)
    base_x = spine_utilities.normalize_value(frame_bone.get("x", 0.0))
    base_y = spine_utilities.normalize_value(frame_bone.get("y", 0.0))
    transformation = {
        "x": point_2d["position"].x - base_x,
        "y": point_2d["position"].y - base_y,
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

def export_vertex_spine_image_animation_keyframe(child_bone, frame, polygon, geometry):
    point_2d = projection.project_object_polygon_center_to_camera(polygon, geometry)
    transformation = resolve_affine_key_transformation(child_bone, point_2d)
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
