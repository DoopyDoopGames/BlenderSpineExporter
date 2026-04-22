import bpy
import math
from mathutils import Vector
import importlib
from . import projection
from . import spine_bone
from . import spine_utilities
from . import utilities

importlib.reload(projection)
importlib.reload(spine_bone)
importlib.reload(spine_utilities)
importlib.reload(utilities)

def export_spine_animations(rig, geometries, bones):
    animations = build_spine_animations()
    for action in bpy.data.actions:
        if action:
            animation_name, animation_start_frame, animation_end_frame = utilities.resolve_animation_action_data(action)            
            build_spine_bones_animation(animations, animation_name)
            utilities.update_animation(rig, action)
            for geometry in geometries:
                evaluated_object = spine_utilities.resolve_object(geometry)
                bone_states = {}
                sampling_interval = bpy.context.scene.sampling_interval
                adaptive = (sampling_interval == 1)
                step = 1 if adaptive else sampling_interval
                frames = list(range(animation_start_frame, animation_end_frame + 1, step))
                if frames[-1] != animation_end_frame:
                    frames.append(animation_end_frame)
                for frame in frames:
                    bpy.context.scene.frame_set(frame)
                    if geometry.type == 'MESH':
                        if spine_utilities.is_exportable_separate_images(geometry):
                            for polygon in geometry.data.polygons:
                                base_name = spine_bone.resolve_spine_bone_name(geometry, polygon.index)
                                def emit_for_bone(bn, f, kf):
                                        try_build_spine_bone_animation(animations, animation_name, bn)
                                        update_spine_bone_animation(animations, animation_name, bn, kf)
                                frame_name = base_name + "_frame"
                                child_name = base_name
                                frame_bone = spine_utilities.find_spine_bone_by_name(bones, frame_name)
                                child_bone = spine_utilities.find_spine_bone_by_name(bones, child_name)
                                if frame_bone:
                                    keyframe = export_vertex_spine_image_frame_animation_keyframe(frame_bone, frame, polygon, evaluated_object)
                                    if adaptive:
                                        state = bone_states.setdefault(frame_name, {})
                                        spine_utilities.simplify_push(state, frame, keyframe, emit_fn=lambda f, kf, bn=frame_name: emit_for_bone(bn, f, kf), eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
                                    else:
                                        emit_for_bone(frame_name, frame, keyframe)
                                if child_bone:
                                    keyframe = export_vertex_spine_image_animation_keyframe(child_bone, frame, evaluated_object)
                                    if adaptive:
                                        state = bone_states.setdefault(child_name, {})
                                        spine_utilities.simplify_push(state, frame, keyframe, emit_fn=lambda f, kf, bn=child_name: emit_for_bone(bn, f, kf), eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
                                    else:
                                        emit_for_bone(child_name, frame, keyframe)
                        else:
                            for vertex_index, vertex in enumerate(evaluated_object.data.vertices):
                                bone_name = spine_bone.resolve_spine_bone_name(geometry, vertex_index)
                                bone = spine_utilities.find_spine_bone_by_name(bones, bone_name)
                                if bone:
                                    keyframe = export_vertex_spine_mesh_animation_keyframe(bone, vertex, frame, evaluated_object)
                                    def emit_for_bone(bn, f, kf):
                                        try_build_spine_bone_animation(animations, animation_name, bn)
                                        update_spine_bone_animation(animations, animation_name, bn, kf)
                                    if adaptive:
                                        state = bone_states.setdefault(bone_name, {})
                                        spine_utilities.simplify_push(state, frame, keyframe, emit_fn=lambda f, kf, bn=bone_name: emit_for_bone(bn, f, kf), eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
                                    else:
                                        emit_for_bone(bone_name, frame, keyframe)
                    elif geometry.type == 'EMPTY':
                        base_name = spine_utilities.resolve_name_base(geometry)
                        def emit_for_bone(bn, f, kf):
                            try_build_spine_bone_animation(animations, animation_name, bn)
                            update_spine_bone_animation(animations, animation_name, bn, kf)
                        if spine_utilities.is_exportable_transforms_empty(geometry):
                            frame_name = base_name + "_frame"
                            child_name = base_name
                            frame_bone = spine_utilities.find_spine_bone_by_name(bones, frame_name)
                            child_bone = spine_utilities.find_spine_bone_by_name(bones, child_name)
                            if frame_bone:
                                keyframe = export_transform_empty_frame_animation_keyframe(frame_bone, frame, evaluated_object)
                                if adaptive:
                                    state = bone_states.setdefault(frame_name, {})
                                    spine_utilities.simplify_push(state, frame, keyframe, emit_fn=lambda f, kf, bn=frame_name: emit_for_bone(bn, f, kf), eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
                                else:
                                    emit_for_bone(frame_name, frame, keyframe)
                            if child_bone:
                                keyframe = export_transform_empty_animation_keyframe(child_bone, frame, evaluated_object)
                                if adaptive:
                                    state = bone_states.setdefault(child_name, {})
                                    spine_utilities.simplify_push(state, frame, keyframe, emit_fn=lambda f, kf, bn=child_name: emit_for_bone(bn, f, kf), eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
                                else:
                                    emit_for_bone(child_name, frame, keyframe)
                        else:
                            bone = spine_utilities.find_spine_bone_by_name(bones, base_name)
                            if bone:
                                keyframe = export_empty_spine_animation_keyframe(bone, frame, evaluated_object)
                                if adaptive:
                                    state = bone_states.setdefault(base_name, {})
                                    spine_utilities.simplify_push(state, frame, keyframe, emit_fn=lambda f, kf, bn=base_name: emit_for_bone(bn, f, kf), eps_pos=0.15, eps_rot=0.1, eps_other=0.01)
                                else:
                                    emit_for_bone(base_name, frame, keyframe)
                if adaptive:
                    for bone_name, state in bone_states.items():
                        spine_utilities.simplify_flush(state, emit_fn=lambda f, kf, bn=bone_name: emit_for_bone(bn, f, kf))
    return animations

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

def export_vertex_spine_image_animation_keyframe(child_bone, frame, geometry):
    rotation = math.degrees(geometry.matrix_world.to_euler().z)
    transformation = {
        "rotation": rotation - child_bone.get("rotation", 0.0) + 90,
        "shear": child_bone.get("shear", Vector((0, 0, 0))),
        "scale": child_bone.get("scale", Vector((1, 1, 1))),
    }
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
        "rotation": rotation - child_bone.get("rotation", 0.0) + 90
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
