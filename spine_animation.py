import bpy
import math
import importlib
from . import projection
from . import spine_bone
from . import spine_utilities
from . import utilities

importlib.reload(projection)
importlib.reload(spine_bone)
importlib.reload(spine_utilities)
importlib.reload(utilities)

def export_spine_animations(rig, geometries, bones, initial_draw_order, slots_by_attachment_point):
    animations = build_spine_animations()
    scene = bpy.context.scene
    for action in bpy.data.actions:
        if not action: continue
        name, start, end = utilities.resolve_animation_action_data(action)
        build_spine_bones_animation(animations, name)
        utilities.update_animation(rig, action)
        interval = scene.sampling_interval
        adaptive = (interval == 1)
        frames = list(range(start, end + 1, 1 if adaptive else interval))
        if frames[-1] != end: frames.append(end)

        draw_order_keyframes = []
        last_offsets = None
        for frame in frames:
            scene.frame_set(frame)
            current_draw_order = spine_utilities.calculate_draw_order(geometries)
            offsets = spine_utilities.calculate_spine_offsets(initial_draw_order, current_draw_order, slots_by_attachment_point, last_offsets)
            if offsets:
                draw_order_keyframes.append({
                    "time": spine_utilities.calculate_frame_time(frame),
                    "offsets": offsets
                })
                last_offsets = offsets

        for geometry in geometries:
            evaluated_geometry = spine_utilities.resolve_object(geometry)
            bone_states = {}
            for frame in frames:
                scene.frame_set(frame)
                if geometry.type == 'MESH':
                    export_mesh_frames(geometry, evaluated_geometry, frame, bones, animations, name, bone_states, adaptive)
                elif geometry.type == 'EMPTY':
                    export_empty_frames(geometry, evaluated_geometry, frame, bones, animations, name, bone_states, adaptive)
            if adaptive:
                for b_name, state in bone_states.items():
                    def emit_flush(f, kf, bn=b_name):
                        try_build_spine_bone_animation(animations, name, bn)
                        update_spine_bone_animation(animations, name, bn, kf)
                    spine_utilities.simplify_flush(state, emit_fn=emit_flush)

        if draw_order_keyframes:
            animations[name]["drawOrder"] = draw_order_keyframes
    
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
        for suffix, export_function in [("_frame", export_transform_empty_frame_animation_keyframe),  ("", export_transform_empty_animation_keyframe)]:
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
    if is_adaptive:
        state = bone_states.setdefault(bone_name, {})
        spine_utilities.simplify_push(state, frame, keyframe,  emit_fn=emit, eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
    else:
        emit(frame, keyframe)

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

def export_vertex_spine_image_animation_keyframe(child_bone, frame, polygon, geometry):
    point_2d = projection.project_object_polygon_center_to_camera(polygon, geometry)
    transformation = {}
    if "shear" in point_2d:
        transformation["shearX"] = point_2d["shear"].x - child_bone["shearX"]
        transformation["shearY"] = point_2d["shear"].y - child_bone["shearY"]
    if "scale" in point_2d:
        transformation["scaleX"] = point_2d["scale"].x / child_bone["scaleX"]
        transformation["scaleY"] = point_2d["scale"].y / child_bone["scaleY"]
    if "rotation" in point_2d:
        transformation["rotation"] = point_2d["rotation"] - child_bone["rotation"]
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

def export_transform_empty_animation_keyframe(child_bone, frame, geometry):
    rotation = math.degrees(geometry.matrix_world.to_euler().z)
    transformation = {
        "rotation": rotation - child_bone.get("rotation", 0.0)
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
