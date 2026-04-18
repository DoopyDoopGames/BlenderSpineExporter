from mathutils import Vector
from .calculation import calculate_orthographic_angles_from_camera_vertical, wrap_angle
from .projection import project_object_vertices_to_camera, project_empty_to_camera, project_empty_position_to_camera
from .spine_utilities import resolve_scene_data, scale_value, normalize_value, resolve_name_base, is_exportable_empty, resolve_name_suffix, is_exportable_transforms_empty

def export_spine_bones(geometries):
    bones = build_spine_bone_array()
    for geometry in geometries:
        if (geometry.type == 'MESH'):
            vertices_2d = project_object_vertices_to_camera(geometry)
            bone_parent = resolve_bone_parent(geometry)
            for vertex_index, vertex_2d in enumerate(vertices_2d):
                bone_name = resolve_spine_bone_name(geometry, vertex_index)
                bone = build_spine_bone_data(bone_name, bone_parent, vertex_2d)
                bones.append(bone)
        elif (geometry.type == 'EMPTY'):
            empty_2d = project_empty_to_camera(geometry)
            bone_name = resolve_name_base(geometry)
            bone_parent = resolve_bone_parent(geometry)
            if is_exportable_transforms_empty(geometry):
                frame_empty_2d = project_empty_position_to_camera(geometry)
                frame_bone_name = bone_name + "_frame"
                frame_bone = build_spine_bone_data(frame_bone_name, bone_parent, frame_empty_2d)                
                _, camera, _ = resolve_scene_data()
                x_angle, y_angle = calculate_orthographic_angles_from_camera_vertical(camera)
                frame_bone["shearX"] = wrap_angle(90 - x_angle)
                frame_bone["shearY"] = wrap_angle(y_angle)
                bones.append(frame_bone)
                transforms_empty_2d = {
                    "position": Vector((0.0, 0.0)),
                    "rotation": empty_2d["rotation"],
                    "scale": Vector((1.0, 1.0)),
                    "shear": Vector((0.0, 0.0)),
                }
                bone = build_spine_bone_data(bone_name, frame_bone_name, transforms_empty_2d)
                bones.append(bone)
            else:
                bone = build_spine_bone_data(bone_name, bone_parent, empty_2d)
                bones.append(bone)
    return bones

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

def resolve_spine_bone_name(geometry, vertex_index):
    bone_name_base = resolve_name_base(geometry)
    bone_name_suffix = resolve_name_suffix("bone", vertex_index)
    return f"{bone_name_base}_{bone_name_suffix}"

def resolve_bone_parent(geometry):
    current_object = geometry.parent
    while current_object is not None:
        if current_object.type == 'EMPTY' and is_exportable_empty(current_object):
            return resolve_name_base(current_object)
        current_object = current_object.parent
    return "root"

def build_spine_bone_array():
    bones = []
    bones.append({
        "name": "root",
        "x": 0,
        "y": 0
    })
    return bones

def build_spine_bone_data(name, parent, point_2d):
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
