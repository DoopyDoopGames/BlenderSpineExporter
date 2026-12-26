import importlib
from . import calculation
from . import projection
from . import spine_compaction
from . import spine_rigid
from . import spine_skinned
from . import spine_utilities

importlib.reload(calculation)
importlib.reload(projection)
importlib.reload(spine_utilities)

def export_spine_bones(context):
    bones = build_spine_bone_array()
    for geometry in context.objects:
        if (geometry.type == 'MESH'):
            if spine_utilities.is_exportable_separate_images(geometry):
                points = context.setup_snapshots[geometry.name].points
                layouts = context.face_layouts[geometry.name]
                vertices_2d = [projection.project_face_to_camera(layout, points, geometry) for layout in layouts]
                bone_parent = resolve_bone_parent(geometry)
                for vertex_index, vertex_2d in enumerate(vertices_2d):
                    bone_name = resolve_spine_bone_name(geometry, vertex_index)
                    frame_bone_name = bone_name + "_frame"
                    frame_bone_transforms = {
                        "position": vertex_2d["position"],
                    }
                    frame_bone = build_spine_bone_data(frame_bone_name, bone_parent, frame_bone_transforms)
                    bones.append(frame_bone)
                    setup_scale = calculation.clamp_setup_scale(vertex_2d["scale"])
                    bone_transforms = {
                        "rotation": vertex_2d["rotation"],
                        "scale": setup_scale,
                        "shear": vertex_2d["shear"],
                    }
                    bone = build_spine_bone_data(bone_name, frame_bone_name, bone_transforms)
                    bones.append(bone)
            elif geometry.name in context.rigid_layouts:
                points = context.setup_snapshots[geometry.name].points
                bone_parent = resolve_bone_parent(geometry)
                rigid_bones = spine_rigid.export_rigid_bones(geometry, context.rigid_layouts[geometry.name], points, bone_parent)
                bones.extend(rigid_bones)
            elif not spine_utilities.uses_deform(geometry) and not spine_utilities.uses_skinned_bones(geometry):
                vertices_2d = projection.project_vertices_to_camera(context.setup_snapshots[geometry.name].points, geometry)
                bone_parent = resolve_bone_parent(geometry)
                for vertex_index, vertex_2d in enumerate(vertices_2d):
                    bone_name = resolve_spine_bone_name(geometry, vertex_index)
                    bone = build_spine_bone_data(bone_name, bone_parent, vertex_2d)
                    bones.append(bone)
        elif (geometry.type == 'EMPTY'):
            empty_2d = projection.project_empty_to_camera(geometry)
            bone_name = spine_utilities.resolve_name_base(geometry)
            bone_parent = resolve_bone_parent(geometry)
            if spine_utilities.is_exportable_transforms_empty(geometry):
                frame_bone_name = bone_name + "_frame"
                frame_bone_transforms = {
                    "position": empty_2d["position"]
                }
                frame_bone = build_spine_bone_data(frame_bone_name, bone_parent, frame_bone_transforms)
                bones.append(frame_bone)
                axes_bone_name = bone_name + "_axes"
                axes = empty_2d["axes"]
                axes_setup_scale = calculation.clamp_setup_scale(axes["scale"])
                axes_bone_transforms = {
                    "rotation": axes["rotation"],
                    "scale": axes_setup_scale,
                    "shear": axes["shear"],
                }
                axes_bone = build_spine_bone_data(axes_bone_name, frame_bone_name, axes_bone_transforms)
                bones.append(axes_bone)
                bone_transforms = {
                    "rotation": empty_2d["rotation"],
                }
                bone = build_spine_bone_data(bone_name, axes_bone_name, bone_transforms)
                bones.append(bone)
            else:
                bone = build_spine_bone_data(bone_name, bone_parent, empty_2d)
                bones.append(bone)
    skin_bones = spine_skinned.export_skin_bones(context.skinning)
    return bones + skin_bones

def resolve_bone_transformation(bone, point_2d):
    transformation = {}
    if "position" in point_2d: 
        base_x = spine_utilities.normalize_value(bone.get("x", 0.0))
        base_y = spine_utilities.normalize_value(bone.get("y", 0.0))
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

def resolve_spine_bone_name(geometry, bone_index):
    bone_name_base = spine_utilities.resolve_name_base(geometry)
    bone_name_suffix = spine_utilities.resolve_name_suffix("bone", bone_index)
    return f"{bone_name_base}_{bone_name_suffix}"

def resolve_spine_bone_names(geometry, count):
    bone_name_base = spine_utilities.resolve_name_base(geometry)
    bone_name_suffixes = [spine_utilities.resolve_name_suffix("bone", index) for index in range(count)]
    return [f"{bone_name_base}_{suffix}" for suffix in bone_name_suffixes]

def resolve_bone_parent(geometry):
    ancestor = spine_utilities.resolve_exportable_empty_ancestor(geometry)
    return spine_utilities.resolve_name_base(ancestor) if ancestor is not None else "root"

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
        spine_bone_data["x"] = spine_utilities.scale_value(point_2d["position"].x)
        spine_bone_data["y"] = spine_utilities.scale_value(point_2d["position"].y)
    if "shear" in point_2d:
        spine_bone_data["shearX"] = point_2d["shear"].x
        spine_bone_data["shearY"] = point_2d["shear"].y
    if "scale" in point_2d:
        spine_bone_data["scaleX"] = point_2d["scale"].x
        spine_bone_data["scaleY"] = point_2d["scale"].y
    if "rotation" in point_2d:
        spine_bone_data["rotation"] = point_2d["rotation"]
    return spine_compaction.round_bone(spine_bone_data)
