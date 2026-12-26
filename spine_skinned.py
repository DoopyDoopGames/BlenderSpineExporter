import bpy
import numpy
from collections import namedtuple
from mathutils import Vector
from . import calculation
from . import mesh_topology
from . import spine_bone
from . import spine_mesh
from . import spine_rigid
from . import spine_utilities
from . import utilities

#region Types

PartKey = namedtuple("PartKey", [
    "owner_name",
    "bone_name"
])

Influence = namedtuple("Influence", [
    "part_key",
    "weight",
    "local_pixel"
])

SkinPart = namedtuple("SkinPart", [
    "key",
    "bone_name",
    "axis_order",
    "is_flat",
    "extents",
    "length",
    "sample_points",
    "solver"
])

SkinRig = namedtuple("SkinRig", [
    "armature",
    "parts"
])

Skinning = namedtuple("Skinning", [
    "rigs",
    "influences_by_object",
    "armatures_by_object",
    "checked_vertices_by_object"
])

CheckedVertices = namedtuple("CheckedVertices", [
    "vertex_indices",
    "part_keys",
    "rows",
    "part_indices",
    "weighted_coordinates"
])

RestMesh = namedtuple("RestMesh", [
    "points",
    "groups"
])

class SkinningError(Exception):
    """A mesh can't be exported with the bones of its armature"""

#endregion

#region Constants

BONE_AXIS_ORDER = (1, 2, 0)
BONE_AXIS_ORDER_WITHOUT_Z = (1, 0, 2)
OBJECT_PART_NAME = ""
MINIMUM_WEIGHT = 1e-3
WEIGHT_PRECISION = 5
FRAME_POINT_WEIGHT = 0.05
SAMPLE_POINT_LIMIT = 40
CHECKED_VERTEX_LIMIT = 200

#endregion

#region Armature

def find_armature(geometry):
    armatures = [modifier.object for modifier in geometry.modifiers if modifier.type == 'ARMATURE' and modifier.object is not None and modifier.show_viewport]
    return armatures[0] if armatures else None

def resolve_armature(geometry):
    armature = find_armature(geometry)
    if armature is None:
        raise SkinningError(f"'{geometry.name}' is set to Skinned, but it has no Armature modifier. Add one, or choose another Vertex Motion")
    return armature

def read_rest_mesh(mesh):
    points = mesh_topology.read_points(mesh)
    groups = tuple(tuple((element.group, element.weight) for element in vertex.groups) for vertex in mesh.vertices)
    return RestMesh(points, groups)

def capture_rest_meshes(geometries, armatures):
    """The meshes as their modifiers leave them, but with the armatures at rest."""
    armature_data = list(dict.fromkeys(armature.data for armature in armatures.values()))
    pose_positions = [data.pose_position for data in armature_data]
    try:
        for data in armature_data:
            data.pose_position = 'REST'
        bpy.context.view_layer.update()
        rest_meshes = { geometry.name: mesh_topology.read_evaluated_mesh(geometry, read_rest_mesh) for geometry in geometries }
    finally:
        for data, pose_position in zip(armature_data, pose_positions):
            data.pose_position = pose_position
        bpy.context.view_layer.update()
    return rest_meshes

#endregion

#region Influences

def resolve_deforming_groups(geometry, armature):
    bones = armature.data.bones
    group_names = [group.name for group in geometry.vertex_groups]
    return { index: name for index, name in enumerate(group_names) if name in bones and bones[name].use_deform }

def normalize_weights(weights):
    kept_weights = { key: weight for key, weight in weights.items() if weight > MINIMUM_WEIGHT }
    total_weight = sum(kept_weights.values())
    return { key: weight / total_weight for key, weight in kept_weights.items() }

def resolve_vertex_weights(groups, deforming_groups):
    weights = {}
    for group_index, weight in groups:
        if group_index in deforming_groups:
            bone_name = deforming_groups[group_index]
            weights[bone_name] = weights.get(bone_name, 0.0) + weight
    normalized_weights = normalize_weights(weights)
    return normalized_weights if normalized_weights else { OBJECT_PART_NAME: 1.0 }

def build_part_key(geometry, armature, bone_name):
    is_object_part = bone_name == OBJECT_PART_NAME
    return PartKey(geometry.name, OBJECT_PART_NAME) if is_object_part else PartKey(armature.name, bone_name)

def build_influences(geometry, armature, rest_mesh, scaling_factor):
    deforming_groups = resolve_deforming_groups(geometry, armature)
    mesh_to_armature = armature.matrix_world.inverted() @ geometry.matrix_world
    influences = []
    for point, groups in zip(rest_mesh.points, rest_mesh.groups):
        weights = resolve_vertex_weights(groups, deforming_groups)
        vertex_influences = []
        for bone_name, weight in weights.items():
            is_object_part = bone_name == OBJECT_PART_NAME
            local_point = point if is_object_part else armature.data.bones[bone_name].matrix_local.inverted() @ (mesh_to_armature @ point)
            part_key = build_part_key(geometry, armature, bone_name)
            vertex_influences.append(Influence(part_key, weight, tuple(local_point * scaling_factor)))
        influences.append(tuple(vertex_influences))
    return tuple(influences)

#endregion

#region Parts

def resolve_part_axes(key, extents):
    largest_extent = max(extents)
    is_flat_along = [extent <= spine_rigid.FLAT_RATIO * largest_extent for extent in extents]
    if key.bone_name == OBJECT_PART_NAME:
        axis_order, is_flat = spine_rigid.resolve_axis_order(extents)
    elif is_flat_along[2] and not is_flat_along[0]:
        axis_order, is_flat = BONE_AXIS_ORDER_WITHOUT_Z, True
    else:
        axis_order, is_flat = BONE_AXIS_ORDER, is_flat_along[0]
    return axis_order, is_flat

def order_axes(local_pixel, axis_order):
    return tuple(local_pixel[axis] for axis in axis_order)

def pick_evenly(items, limit):
    step = max(1, -(-len(items) // limit))
    return items[::step]

def build_frame_points(radius):
    return [(0.0, 0.0, 0.0), (radius, 0.0, 0.0), (0.0, radius, 0.0), (0.0, 0.0, radius)]

def calculate_weighted_solver(points, weights):
    coordinates = numpy.array(points, dtype=float)
    radius = max(numpy.abs(coordinates).max(), 1e-9)
    system = numpy.column_stack([coordinates / radius, numpy.ones(len(points))])
    row_weights = numpy.array(weights, dtype=float)
    normalized_solver = numpy.linalg.pinv(system * row_weights[:, None], rcond=spine_rigid.SOLVER_RATIO) * row_weights
    return normalized_solver / numpy.array([[radius], [radius], [radius], [1.0]])

def resolve_part_length(armature, key, scaling_factor):
    is_object_part = key.bone_name == OBJECT_PART_NAME
    return 0.0 if is_object_part else armature.data.bones[key.bone_name].length * scaling_factor

def build_part(key, part_influences, bone_name, length, needs_samples):
    local_pixels = [influence.local_pixel for influence in part_influences]
    extents = spine_rigid.measure_extents(local_pixels)
    axis_order, is_flat = resolve_part_axes(key, extents)
    radius = max(max(extents), length, 1.0)
    frame_points = build_frame_points(radius)
    samples = pick_evenly(part_influences, SAMPLE_POINT_LIMIT) if needs_samples else []
    sample_points = frame_points + [influence.local_pixel for influence in samples]
    sample_weights = [FRAME_POINT_WEIGHT] * len(frame_points) + [influence.weight for influence in samples]
    solver = calculate_weighted_solver(sample_points, sample_weights)
    return SkinPart(key, bone_name, axis_order, is_flat, order_axes(extents, axis_order), length, tuple(sample_points), solver)

def group_influences_by_part(influences_by_object, object_names):
    influences_by_part = {}
    for object_name in object_names:
        for vertex_influences in influences_by_object[object_name]:
            for influence in vertex_influences:
                influences_by_part.setdefault(influence.part_key, []).append(influence)
    return influences_by_part

def resolve_part_bone_name(key, names_by_object, used_names, has_many_armatures):
    is_object_part = key.bone_name == OBJECT_PART_NAME
    plain_name = names_by_object[key.owner_name] if is_object_part else key.bone_name
    needs_prefix = not is_object_part and (has_many_armatures or plain_name in used_names)
    return f"{key.owner_name}_{plain_name}" if needs_prefix else plain_name

#endregion

#region Checked Vertices

def build_checked_vertices(influences):
    vertex_indices = pick_evenly(range(len(influences)), CHECKED_VERTEX_LIMIT)
    checked_influences = [(row, influence) for row, vertex_index in enumerate(vertex_indices) for influence in influences[vertex_index]]
    part_keys = list(dict.fromkeys(influence.part_key for _, influence in checked_influences))
    part_index_by_key = { part_key: index for index, part_key in enumerate(part_keys) }
    rows = numpy.array([row for row, _ in checked_influences], dtype=int)
    part_indices = numpy.array([part_index_by_key[influence.part_key] for _, influence in checked_influences], dtype=int)
    weighted_coordinates = numpy.array([(*influence.local_pixel, 1.0) for _, influence in checked_influences]) * numpy.array([[influence.weight] for _, influence in checked_influences])
    return CheckedVertices(tuple(vertex_indices), part_keys, rows, part_indices, weighted_coordinates)

#endregion

#region Building

def build_skin_rig(armature, geometries, influences_by_object, used_names, has_many_armatures, needs_samples, scaling_factor):
    object_names = [geometry.name for geometry in geometries]
    names_by_object = { geometry.name: spine_utilities.resolve_name_base(geometry) for geometry in geometries }
    influences_by_part = group_influences_by_part(influences_by_object, object_names)
    parts = []
    for key, part_influences in influences_by_part.items():
        bone_name = resolve_part_bone_name(key, names_by_object, used_names, has_many_armatures)
        length = resolve_part_length(armature, key, scaling_factor)
        parts.append(build_part(key, part_influences, bone_name, length, needs_samples))
    return SkinRig(armature, sort_parts(armature, parts))

def sort_parts(armature, parts):
    bone_order = { bone.name: index for index, bone in enumerate(armature.data.bones) }
    return tuple(sorted(parts, key=lambda part: bone_order.get(part.key.bone_name, len(bone_order))))

def check_rest_meshes(rest_meshes, setup_snapshots):
    for name, rest_mesh in rest_meshes.items():
        if len(rest_mesh.points) != len(setup_snapshots[name].points):
            raise SkinningError(f"'{name}' has a different number of vertices when its armature is at rest. Choose another Vertex Motion for it")

def has_object_part(vertices_influences):
    return any(influence.part_key.bone_name == OBJECT_PART_NAME for vertex_influences in vertices_influences for influence in vertex_influences)

def resolve_used_names(objects, influences_by_object):
    """Names of the objects that get bones of their own, which the armature's bones must not repeat."""
    objects_with_bones = [geometry for geometry in objects if geometry.name not in influences_by_object or has_object_part(influences_by_object[geometry.name])]
    return { spine_utilities.resolve_name_base(geometry) for geometry in objects_with_bones }

def build_skinning(objects, setup_snapshots):
    skinned_objects = [geometry for geometry in objects if spine_utilities.uses_skinned_bones(geometry)]
    armatures_by_object = { geometry.name: resolve_armature(geometry) for geometry in skinned_objects }
    armatures = list(dict.fromkeys(armatures_by_object.values()))
    rest_meshes = capture_rest_meshes(skinned_objects, armatures_by_object) if skinned_objects else {}
    check_rest_meshes(rest_meshes, setup_snapshots)
    scaling_factor = spine_utilities.resolve_scale_factor()
    influences_by_object = { geometry.name: build_influences(geometry, armatures_by_object[geometry.name], rest_meshes[geometry.name], scaling_factor) for geometry in skinned_objects }
    used_names = resolve_used_names(objects, influences_by_object)
    _, camera, _ = spine_utilities.resolve_scene_data()
    needs_samples = utilities.is_perspective_camera(camera)
    rigs = []
    for armature in armatures:
        rig_objects = [geometry for geometry in skinned_objects if armatures_by_object[geometry.name] == armature]
        rigs.append(build_skin_rig(armature, rig_objects, influences_by_object, used_names, len(armatures) > 1, needs_samples, scaling_factor))
    checked_vertices_by_object = { name: build_checked_vertices(influences) for name, influences in influences_by_object.items() if influences }
    return Skinning(tuple(rigs), influences_by_object, armatures_by_object, checked_vertices_by_object)

#endregion

#region Projection

def resolve_part_matrix(armature, key):
    is_object_part = key.bone_name == OBJECT_PART_NAME
    return bpy.data.objects[key.owner_name].matrix_world.copy() if is_object_part else armature.matrix_world @ armature.pose.bones[key.bone_name].matrix

def calculate_part_affine(armature, part, scaling_factor):
    part_matrix = resolve_part_matrix(armature, part.key)
    world_points = [part_matrix @ (Vector(point) / scaling_factor) for point in part.sample_points]
    pixels = numpy.array(spine_mesh.project_vertex_pixels(armature, world_points))
    return part.solver @ pixels

def calculate_part_affines(skin_rig):
    scaling_factor = spine_utilities.resolve_scale_factor()
    return { part.key: calculate_part_affine(skin_rig.armature, part, scaling_factor) for part in skin_rig.parts }

def project_part(part, affine):
    ordered_rows = [affine[axis] for axis in part.axis_order] + [affine[3]]
    return spine_rigid.convert_affine_to_bones(ordered_rows)

def blend_checked_vertices(checked_vertices, affines):
    affine_table = numpy.array([affines[part_key] for part_key in checked_vertices.part_keys])
    contributions = numpy.einsum("ij,ijk->ik", checked_vertices.weighted_coordinates, affine_table[checked_vertices.part_indices])
    pixels = numpy.zeros((len(checked_vertices.vertex_indices), 2))
    numpy.add.at(pixels, checked_vertices.rows, contributions)
    return pixels

def measure_skin_deviation(skinning, geometry, snapshot, affines):
    checked_vertices = skinning.checked_vertices_by_object[geometry.name]
    armature = skinning.armatures_by_object[geometry.name]
    points = [snapshot.points[vertex_index] for vertex_index in checked_vertices.vertex_indices]
    front_flags = numpy.array([snapshot.projection.front_flags[vertex_index] for vertex_index in checked_vertices.vertex_indices], dtype=bool)
    true_pixels = numpy.array(spine_mesh.project_vertex_pixels(armature, points)).reshape(-1, 2)
    distances = numpy.linalg.norm(blend_checked_vertices(checked_vertices, affines) - true_pixels, axis=1)
    return float(distances[front_flags].max(initial=0.0))

#endregion

#region Bones

def resolve_part_bone_names(part):
    return part.bone_name + spine_rigid.AXES_BONE_SUFFIX, part.bone_name + spine_rigid.DEPTH_BONE_SUFFIX

def export_part_bones(part, affine, parent_name):
    axes_name, depth_name = resolve_part_bone_names(part)
    rigid_bones = spine_rigid.build_rigid_bones(axes_name, depth_name, parent_name, project_part(part, affine), part.is_flat)
    length = calculation.round_value(part.length)
    return [dict(rigid_bones[0], length=length)] + rigid_bones[1:] if length > 0 else rigid_bones

def export_skin_bones(skinning):
    bones = []
    for skin_rig in skinning.rigs:
        parent_name = spine_bone.resolve_bone_parent(skin_rig.armature)
        affines = calculate_part_affines(skin_rig)
        for part in skin_rig.parts:
            bones.extend(export_part_bones(part, affines[part.key], parent_name))
    return bones

#endregion

#region Vertices

def export_influence(influence, part, bones_by_name):
    axes_name, depth_name = resolve_part_bone_names(part)
    x, y, z = order_axes(influence.local_pixel, part.axis_order)
    rounded_depth = 0.0 if part.is_flat else calculation.round_value(2 * z)
    half_weight = round(influence.weight / 2, WEIGHT_PRECISION)
    if rounded_depth != 0:
        depth_influence = [bones_by_name[depth_name], rounded_depth, 0, half_weight]
        bone_influences = [[bones_by_name[axes_name], calculation.round_value(2 * x), calculation.round_value(2 * y), half_weight], depth_influence]
    else:
        bone_influences = [[bones_by_name[axes_name], calculation.round_value(x), calculation.round_value(y), round(influence.weight, WEIGHT_PRECISION)]]
    return bone_influences

def export_skinned_vertices(geometry, skinning, vertex_order, bones_by_name):
    parts_by_key = { part.key: part for skin_rig in skinning.rigs for part in skin_rig.parts }
    influences = skinning.influences_by_object[geometry.name]
    vertices = []
    for vertex_index in vertex_order:
        bone_influences = [bone_influence for influence in influences[vertex_index] for bone_influence in export_influence(influence, parts_by_key[influence.part_key], bones_by_name)]
        vertices.append(len(bone_influences))
        for bone_influence in bone_influences:
            vertices.extend(bone_influence)
    return vertices

#endregion
