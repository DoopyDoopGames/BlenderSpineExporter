import numpy
from collections import namedtuple
from math import atan2, cos, degrees, radians, sin
from mathutils import Vector
from . import calculation
from . import projection
from . import spine_bone
from . import spine_mesh
from . import spine_utilities

#region Types

RigidLayout = namedtuple("RigidLayout", [
    "origin",
    "axis_order",
    "local_pixels",
    "extents",
    "is_flat",
    "solver"
])

RigidProjection = namedtuple("RigidProjection", [
    "axes",
    "depth",
    "deviation"
])

#endregion

#region Constants

AXES_BONE_SUFFIX = "_axes"
DEPTH_BONE_SUFFIX = "_depth"
INHERIT_ONLY_TRANSLATION = "onlyTranslation"

FLAT_RATIO = 1e-5
SOLVER_RATIO = 1e-5
IDENTITY_TOLERANCE = 1e-4
RIGID_TOLERANCE = 0.1
REPORTED_DEVIATION = 1.0

#endregion

#region Layout

def resolve_origin(local_points):
    minimum = [min(point[axis] for point in local_points) for axis in range(3)]
    maximum = [max(point[axis] for point in local_points) for axis in range(3)]
    is_origin_inside = all(minimum[axis] <= 0 <= maximum[axis] for axis in range(3))
    center = Vector([(minimum[axis] + maximum[axis]) / 2 for axis in range(3)])
    return Vector((0.0, 0.0, 0.0)) if is_origin_inside else center

def measure_extents(offsets):
    return [max(abs(offset[axis]) for offset in offsets) for axis in range(3)]

def resolve_axis_order(extents):
    thinnest_axis = min((2, 1, 0), key=lambda axis: extents[axis])
    is_flat = extents[thinnest_axis] <= FLAT_RATIO * max(extents)
    depth_axis = thinnest_axis if is_flat else 2
    return ((depth_axis + 1) % 3, (depth_axis + 2) % 3, depth_axis), is_flat

def calculate_affine_solver(local_pixels):
    points = numpy.array(local_pixels, dtype=float)
    radius = max(numpy.abs(points).max(), 1e-9)
    system = numpy.column_stack([points / radius, numpy.ones(len(points))])
    normalized_solver = numpy.linalg.pinv(system, rcond=SOLVER_RATIO)
    return normalized_solver / numpy.array([[radius], [radius], [radius], [1.0]])

def build_rigid_layout(local_points, scaling_factor):
    origin = resolve_origin(local_points)
    offsets = [point - origin for point in local_points]
    axis_order, is_flat = resolve_axis_order(measure_extents(offsets))
    ordered_offsets = [[offset[axis] * scaling_factor for axis in axis_order] for offset in offsets]
    local_pixels = tuple((x, y, 0.0 if is_flat else z) for x, y, z in ordered_offsets)
    extents = tuple(measure_extents(local_pixels))
    solver = calculate_affine_solver(local_pixels)
    return RigidLayout(origin, axis_order, local_pixels, extents, is_flat, solver)

def resolve_rigid_layouts(objects, snapshots):
    scaling_factor = spine_utilities.resolve_scale_factor()
    rigid_objects = [geometry for geometry in objects if spine_utilities.uses_rigid_bones(geometry) and snapshots[geometry.name].points]
    return { geometry.name: build_rigid_layout(snapshots[geometry.name].local_points, scaling_factor) for geometry in rigid_objects }

#endregion

#region Projection

def measure_deviation(layout, affine, vertex_pixels, points):
    system = numpy.column_stack([numpy.array(layout.local_pixels, dtype=float), numpy.ones(len(points))])
    distances = numpy.linalg.norm(system @ affine - vertex_pixels, axis=1)
    visible_distances = [distance for distance, point in zip(distances, points) if projection.is_point_in_front_of_camera(point)]
    return float(max(visible_distances, default=0.0))

def convert_affine_to_bones(affine):
    x_axis, y_axis, z_axis, position = [Vector((float(x), float(y))) for x, y in affine]
    axes_basis = calculation.decompose_basis_2d(x_axis, y_axis)
    position_units = position / spine_utilities.resolve_scale_factor()
    axes = dict(axes_basis, position=position_units)
    depth_rotation = degrees(atan2(z_axis.y, z_axis.x))
    depth = { "rotation": depth_rotation, "scale": Vector((z_axis.length, z_axis.length, 1.0)) }
    return axes, depth

def project_rigid_to_camera(layout, points, geometry):
    vertex_pixels = numpy.array(spine_mesh.project_vertex_pixels(geometry, points))
    affine = layout.solver @ vertex_pixels
    axes, depth = convert_affine_to_bones(affine)
    deviation = measure_deviation(layout, affine, vertex_pixels, points)
    return RigidProjection(axes, depth, deviation)

#endregion

#region Bones

def resolve_axes_bone_name(geometry):
    return spine_utilities.resolve_name_base(geometry) + AXES_BONE_SUFFIX

def resolve_depth_bone_name(geometry):
    return spine_utilities.resolve_name_base(geometry) + DEPTH_BONE_SUFFIX

def build_rigid_bones(axes_name, depth_name, parent_name, projected_bones, is_flat):
    axes, depth = projected_bones
    axes_transforms = dict(axes, scale=calculation.clamp_setup_scale(axes["scale"]))
    depth_transforms = dict(depth, scale=calculation.clamp_setup_scale(depth["scale"]))
    axes_bone = spine_bone.build_spine_bone_data(axes_name, parent_name, axes_transforms)
    depth_bone_data = spine_bone.build_spine_bone_data(depth_name, axes_name, depth_transforms)
    depth_bone = dict(depth_bone_data, inherit=INHERIT_ONLY_TRANSLATION)
    return [axes_bone] if is_flat else [axes_bone, depth_bone]

def export_rigid_bones(geometry, layout, points, parent_name):
    rigid_projection = project_rigid_to_camera(layout, points, geometry)
    axes_name = resolve_axes_bone_name(geometry)
    depth_name = resolve_depth_bone_name(geometry)
    projected_bones = (rigid_projection.axes, rigid_projection.depth)
    return build_rigid_bones(axes_name, depth_name, parent_name, projected_bones, layout.is_flat)

#endregion

#region Vertices

def export_rigid_vertex(local_pixel, axes_bone_index, depth_bone_index):
    x, y, z = local_pixel
    rounded_z = calculation.round_value(2 * z)
    two_bones = [2, axes_bone_index, calculation.round_value(2 * x), calculation.round_value(2 * y), 0.5, depth_bone_index, rounded_z, 0, 0.5]
    one_bone = [1, axes_bone_index, calculation.round_value(x), calculation.round_value(y), 1]
    return two_bones if rounded_z != 0 else one_bone

def export_flat_vertices(layout, vertex_order):
    return [calculation.round_value(coordinate) for vertex_index in vertex_order for coordinate in layout.local_pixels[vertex_index][:2]]

def export_rigid_vertices(geometry, layout, vertex_order, bones_by_name):
    if layout.is_flat:
        vertices = export_flat_vertices(layout, vertex_order)
    else:
        axes_name = resolve_axes_bone_name(geometry)
        depth_name = resolve_depth_bone_name(geometry)
        axes_bone_index = bones_by_name[axes_name]
        depth_bone_index = bones_by_name[depth_name]
        vertices = [value for vertex_index in vertex_order for value in export_rigid_vertex(layout.local_pixels[vertex_index], axes_bone_index, depth_bone_index)]
    return vertices

#endregion

#region Key Reduction

def calculate_axis_tip(angle, length):
    return length * cos(radians(angle)), length * sin(radians(angle))

def calculate_bone_pixels(bone, extents, pose):
    """What a bone's keys do to the picture: where it is and where the ends of its axes are, in pixels."""
    x, y, rotation, shear_x, shear_y, scale_x, scale_y = pose
    world_rotation = bone.get("rotation", 0.0) + rotation
    x_angle = world_rotation + bone.get("shearX", 0.0) + shear_x
    y_angle = world_rotation + 90.0 + bone.get("shearY", 0.0) + shear_y
    x_tip = calculate_axis_tip(x_angle, extents[0] * bone.get("scaleX", 1.0) * scale_x)
    y_tip = calculate_axis_tip(y_angle, extents[1] * bone.get("scaleY", 1.0) * scale_y)
    return (x, y) + x_tip + y_tip

def is_identity_timeline(timeline_name, keys):
    identity = 1.0 if timeline_name == "scale" else 0.0
    return all(abs(value - identity) <= IDENTITY_TOLERANCE for key in keys for channel, value in key.items() if channel != "time")

def drop_identity_timelines(bone_animation):
    return { timeline_name: keys for timeline_name, keys in bone_animation.items() if not is_identity_timeline(timeline_name, keys) }

#endregion

#region Report

def describe_deviations(deviations):
    noticeable = [(name, deviation) for name, deviation in deviations.items() if deviation > REPORTED_DEVIATION]
    sorted_deviations = sorted(noticeable, key=lambda entry: -entry[1])
    descriptions = [f"{name} (up to {deviation:.0f} px)" for name, deviation in sorted_deviations]
    return "Two-bone motion is not exact for: " + ", ".join(descriptions) + ". Use Bones or Deform where it shows" if descriptions else None

#endregion
