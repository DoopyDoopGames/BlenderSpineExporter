import bpy
import importlib
from collections import namedtuple
from . import calculation
from . import draw_order
from . import mesh_topology
from . import projection
from . import spine_material
from . import spine_settings
from . import spine_bone
from . import utilities

importlib.reload(calculation)
importlib.reload(spine_bone)
importlib.reload(utilities)

#region Types

Sample = namedtuple("Sample", [
    "frame",
    "keyframe",
    "time",
    "pose",
    "measurement"
])

#endregion

#region Constants

DEGENERATE_SCALE_RATIO = 1e-3
MINIMUM_DURATION = 1e-12
ANY_SLOPE = (float("-inf"), float("inf"))

#endregion

#region Frames

def calculate_frame_time(frame):
    render = bpy.context.scene.render
    return calculation.round_value(frame * render.fps_base / render.fps)

#endregion

#region Values

def scale_value(value):
    scaling_factor = resolve_scale_factor()
    return calculation.round_value(value * scaling_factor)

def normalize_value(value):
    scaling_factor = resolve_scale_factor()
    return value / scaling_factor

#endregion

#region Resolvers

def resolve_scale_factor():
    return bpy.context.scene.scaling_factor if bpy.context.scene.scaling_factor > 0 else 1

def resolve_scene_data():
    scene = bpy.context.scene
    camera = scene.camera
    render = scene.render
    aspect_ratio = render.resolution_x / render.resolution_y
    return scene, camera, aspect_ratio

def collect_exportable_objects(candidates):
    geometries = []
    for geometry in candidates:
        if is_exportable_object(geometry):
            geometries.append(geometry)
        child_geometries = collect_exportable_objects(geometry.children)
        geometries.extend(child_geometries)
    return geometries

def resolve_export_objects(rig):
    scene_roots = [scene_object for scene_object in bpy.context.scene.objects if scene_object.parent is None]
    candidates = rig.children if rig is not None else scene_roots
    return collect_exportable_objects(candidates)

def resolve_exportable_objects(parent_geometry):
    geometries = []
    for geometry in parent_geometry.children:
        if is_exportable_object(geometry):
            geometries.append(geometry)
        if geometry.children:
            geometries.extend(resolve_exportable_objects(geometry))
    return geometries

def resolve_name_suffix(suffix_base, index):
    return f"{suffix_base}_{index + 1}"

def resolve_legacy_name_base(geometry):
    name = geometry.name
    name = name.replace("_meshes", "")
    name = name.replace("_mesh", "")
    name = name.replace("_images", "")
    name = name.replace("_extra", "")
    name = name.replace("_transforms", "")
    return name

def resolve_name_base(geometry):
    settings = getattr(geometry, "spine_export", None)
    custom_name = settings.spine_name.strip() if settings is not None else ""
    explicit_name = custom_name if custom_name else geometry.name
    return resolve_legacy_name_base(geometry) if is_using_name_suffix(geometry) else explicit_name

def resolve_spine_mesh_name(geometry, polygon_index):
    mesh_name_base = resolve_name_base(geometry)
    mesh_name_suffix = resolve_name_suffix("mesh", polygon_index) if polygon_index is not None else "mesh"
    return f"{mesh_name_base}_{mesh_name_suffix}"

def resolve_spine_image_name(geometry, polygon_index):
    mesh_name_base = resolve_name_base(geometry)
    mesh_name_suffix = resolve_name_suffix("image", polygon_index) if polygon_index is not None else "image"
    return f"{mesh_name_base}_{mesh_name_suffix}"

def resolve_exportable_empty_ancestor(geometry):
    original_geometry = geometry.original
    ancestor = original_geometry.parent
    while ancestor is not None and ancestor.type != 'ARMATURE' and not is_exportable_parent_empty(ancestor):
        ancestor = ancestor.parent
    is_exportable_ancestor = ancestor is not None and is_exportable_parent_empty(ancestor)
    return ancestor if is_exportable_ancestor else None

def resolve_bones_by_name(bones):
    return { bone["name"]: bone_index for bone_index, bone in enumerate(bones) }

def resolve_slots_by_attachment_points(skins):
    attachments = skins[0]["attachments"]
    slots_by_attachment_points = {}
    for slot_name, attachment in attachments.items():
        for _, attachment_data in attachment.items():
            attachment_point = attachment_data.get("attachment_point")
            if attachment_point:
                slots_by_attachment_points[attachment_point] = slot_name
    return slots_by_attachment_points

def resolve_legacy_rig():
    legacy_rigs = [scene_object for scene_object in bpy.context.scene.objects if is_rig(scene_object)]
    first_legacy_rig = legacy_rigs[0] if legacy_rigs else None
    return bpy.context.object if is_rig_selected() else first_legacy_rig

def resolve_rig():
    picked_rig = getattr(bpy.context.scene, "spine_rig", None)
    return picked_rig if picked_rig is not None else resolve_legacy_rig()

def find_duplicate_names(objects):
    objects_by_name = {}
    for exported_object in objects:
        name_base = resolve_name_base(exported_object)
        objects_by_name.setdefault(name_base, []).append(exported_object.name)
    return { name: object_names for name, object_names in objects_by_name.items() if len(object_names) > 1 }

def describe_duplicate_names(duplicate_names):
    descriptions = [f"'{name}' ({', '.join(object_names)})" for name, object_names in duplicate_names.items()]
    return "Objects share a Spine name: " + "; ".join(descriptions)

def find_scene_problem(rig):
    scene = bpy.context.scene
    output_path = utilities.resolve_raw_output_path(scene)
    is_relative_output = output_path.startswith("//")
    is_in_tweak_mode = rig is not None and rig.animation_data is not None and rig.animation_data.use_tweak_mode
    problem = None
    if scene.camera is None:
        problem = "The scene has no active camera"
    elif is_relative_output and not bpy.data.filepath:
        problem = "Save the .blend file or choose an absolute output path"
    elif is_in_tweak_mode:
        problem = "Leave NLA tweak mode before exporting"
    return problem

def find_objects_problem(objects):
    duplicate_names = find_duplicate_names(objects)
    problem = None
    if not objects:
        problem = "Nothing to export: set 'Export As' on the objects to export (Object Properties > Spine Export)"
    elif duplicate_names:
        problem = describe_duplicate_names(duplicate_names)
    return problem

#endregion

#region Export Modes

MESH_MODES = (spine_settings.MODE_SINGLE_MESH, spine_settings.MODE_MESH_PER_FACE, spine_settings.MODE_IMAGE_PER_FACE)
EMPTY_MODES = (spine_settings.MODE_POSITION_BONE, spine_settings.MODE_PLANE_BONE)

def resolve_legacy_export_mode(geometry):
    matching_modes = [mode for suffix, mode in spine_settings.LEGACY_MODES_BY_SUFFIX if geometry.name.endswith(suffix)]
    return matching_modes[0] if matching_modes else spine_settings.MODE_NONE

def resolve_requested_export_mode(geometry):
    settings = getattr(geometry, "spine_export", None)
    requested_mode = settings.export_mode if settings is not None else spine_settings.MODE_FROM_NAME
    is_from_name = requested_mode == spine_settings.MODE_FROM_NAME
    return resolve_legacy_export_mode(geometry) if is_from_name else requested_mode

def is_mode_valid_for_type(mode, object_type):
    is_valid_mesh_mode = object_type == 'MESH' and mode in MESH_MODES
    is_valid_empty_mode = object_type == 'EMPTY' and mode in EMPTY_MODES
    return is_valid_mesh_mode or is_valid_empty_mode

def resolve_export_mode(geometry):
    requested_mode = resolve_requested_export_mode(geometry)
    is_valid = is_mode_valid_for_type(requested_mode, geometry.type)
    return requested_mode if is_valid else spine_settings.MODE_NONE

def resolve_vertex_motion(geometry):
    settings = getattr(geometry, "spine_export", None)
    return settings.vertex_motion if settings is not None else spine_settings.VERTEX_MOTION_BONES

def uses_deform(geometry):
    is_mesh_attachment = resolve_export_mode(geometry) in (spine_settings.MODE_SINGLE_MESH, spine_settings.MODE_MESH_PER_FACE)
    return is_mesh_attachment and resolve_vertex_motion(geometry) == spine_settings.VERTEX_MOTION_DEFORM

def uses_rigid_bones(geometry):
    is_mesh_attachment = resolve_export_mode(geometry) in (spine_settings.MODE_SINGLE_MESH, spine_settings.MODE_MESH_PER_FACE)
    return is_mesh_attachment and resolve_vertex_motion(geometry) == spine_settings.VERTEX_MOTION_RIGID

def uses_skinned_bones(geometry):
    is_mesh_attachment = resolve_export_mode(geometry) in (spine_settings.MODE_SINGLE_MESH, spine_settings.MODE_MESH_PER_FACE)
    return is_mesh_attachment and resolve_vertex_motion(geometry) == spine_settings.VERTEX_MOTION_SKINNED

def is_shaded(geometry):
    settings = getattr(geometry, "spine_export", None)
    return resolve_export_mode(geometry) in MESH_MODES and (settings is None or settings.use_shading)

def resolve_face_texture(geometry):
    settings = getattr(geometry, "spine_export", None)
    is_legacy = is_using_name_suffix(geometry)
    return spine_settings.FACE_TEXTURE_WHOLE_IMAGE if is_legacy else settings.face_texture

def is_using_name_suffix(geometry):
    settings = getattr(geometry, "spine_export", None)
    return settings is None or settings.export_mode == spine_settings.MODE_FROM_NAME

#endregion

#region Checkers

def is_exportable_single_mesh(geometry):
    return resolve_export_mode(geometry) == spine_settings.MODE_SINGLE_MESH

def is_exportable_separate_meshes(geometry):
    return resolve_export_mode(geometry) == spine_settings.MODE_MESH_PER_FACE

def is_exportable_separate_images(geometry):
    return resolve_export_mode(geometry) == spine_settings.MODE_IMAGE_PER_FACE

def is_exportable_empty(geometry):
    return resolve_export_mode(geometry) == spine_settings.MODE_POSITION_BONE

def is_exportable_transforms_empty(geometry):
    return resolve_export_mode(geometry) == spine_settings.MODE_PLANE_BONE

def is_in_visible_collection(geometry, layer_collection):
    is_visible_here = layer_collection.visible_get() and geometry.name in layer_collection.collection.objects
    return is_visible_here or any(is_in_visible_collection(geometry, child) for child in layer_collection.children)

def is_hidden_by_keys(geometry):
    is_keyed_hidden = geometry.hide_viewport and utilities.is_property_keyed(geometry, utilities.HIDE_VIEWPORT)
    return is_keyed_hidden and not geometry.hide_get() and is_in_visible_collection(geometry, bpy.context.view_layer.layer_collection)

def is_ever_visible(geometry):
    return geometry.visible_get() or is_hidden_by_keys(geometry)

def is_exportable_parent_empty(geometry):
    return is_exportable_empty(geometry) and is_ever_visible(geometry)

def is_exportable_object(geometry):
    mode = resolve_export_mode(geometry)
    return mode != spine_settings.MODE_NONE and is_ever_visible(geometry)

def resolve_rig_descendants(rig):
    return list(rig.children_recursive) if rig is not None else []

def find_objects_using_name_suffix(rig):
    descendants = resolve_rig_descendants(rig)
    return [descendant for descendant in descendants if is_using_name_suffix(descendant)]

def resolve_suffix_conversion(geometry):
    legacy_mode = resolve_legacy_export_mode(geometry)
    is_valid = is_mode_valid_for_type(legacy_mode, geometry.type)
    converted_mode = legacy_mode if is_valid else spine_settings.MODE_NONE
    converted_name = resolve_legacy_name_base(geometry) if is_valid else ""
    converted_face_texture = spine_settings.FACE_TEXTURE_WHOLE_IMAGE
    return converted_mode, converted_name, converted_face_texture

def is_rig(geometry):
    return geometry.type == 'ARMATURE' and geometry.name.endswith(spine_settings.LEGACY_RIG_SUFFIX)

def is_rig_selected():
    active_object = getattr(bpy.context, "object", None)
    return active_object is not None and is_rig(active_object)

#endregion

#region Animation

def resolve_keyframe_time(keyframe):
    return float(keyframe["translate"]["time"])

def resolve_keyframe_pose(keyframe):
    if keyframe is not None:
        translate = keyframe.get("translate", {})
        rotate = keyframe.get("rotate", {})
        shear = keyframe.get("shear", {})
        scale = keyframe.get("scale", {})
        return (
            float(translate.get("x", 0.0)),
            float(translate.get("y", 0.0)),
            float(rotate.get("value", 0.0)),
            float(shear.get("x", 0.0)),
            float(shear.get("y", 0.0)),
            float(scale.get("x", 0.0)),
            float(scale.get("y", 0.0)),
        )

def interpolate_pose(start_pose, end_pose, progress):
    return tuple(start_value + (end_value - start_value) * progress for start_value, end_value in zip(start_pose, end_pose))

def resolve_pose_tolerances(position_tolerance, rotation_tolerance, other_tolerance):
    return (position_tolerance, position_tolerance, rotation_tolerance, other_tolerance, other_tolerance, other_tolerance, other_tolerance)

def is_sample_on_segment(start_sample, end_sample, sample, tolerance, measure_pose):
    duration = end_sample.time - start_sample.time
    has_duration = abs(duration) > MINIMUM_DURATION
    progress = (sample.time - start_sample.time) / duration if has_duration else 0.0
    predicted_pose = interpolate_pose(start_sample.pose, end_sample.pose, progress)
    predicted_measurement = measure_pose(predicted_pose)
    return has_duration and all(abs(predicted_value - actual_value) <= tolerance for predicted_value, actual_value in zip(predicted_measurement, sample.measurement))

def are_samples_on_segment(start_sample, end_sample, samples, tolerance, measure_pose):
    return all(is_sample_on_segment(start_sample, end_sample, sample, tolerance, measure_pose) for sample in samples)

def resolve_continuous_angle(angle, previous_angle, can_flip):
    reference_angle = previous_angle if previous_angle is not None else 0.0
    direct_angle = calculation.unwrap_angle(angle, reference_angle)
    flipped_angle = calculation.unwrap_angle(angle + 180.0, reference_angle)
    use_flipped = can_flip and abs(flipped_angle - reference_angle) < abs(direct_angle - reference_angle)
    return (flipped_angle, True) if use_flipped else (direct_angle, False)

def negate_scale_axes(scale_values, axes):
    negated_scale_values = dict(scale_values)
    for axis in axes:
        negated_scale_values[axis] = -scale_values[axis]
    return negated_scale_values

def hold_degenerate_axis_angles(keyframe, previous_angles):
    held_keyframe = { timeline: dict(values) for timeline, values in keyframe.items() }
    rotate = held_keyframe.get("rotate", {})
    shear = held_keyframe.get("shear", {})
    scale = held_keyframe.get("scale", {})
    previous_rotation = previous_angles.get(("rotate", "value"))
    previous_shear_y = previous_angles.get(("shear", "y"))
    is_x_axis_degenerate = "x" in scale and abs(scale["x"]) < DEGENERATE_SCALE_RATIO
    is_y_axis_degenerate = "y" in scale and abs(scale["y"]) < DEGENERATE_SCALE_RATIO
    can_hold_rotation = is_x_axis_degenerate and "value" in rotate and "y" in shear and previous_rotation is not None
    can_hold_uniform_rotation = is_x_axis_degenerate and is_y_axis_degenerate and "value" in rotate and "y" not in shear and previous_rotation is not None
    can_hold_shear_y = is_y_axis_degenerate and "y" in shear and previous_shear_y is not None
    if can_hold_rotation:
        rotation_adjustment = rotate["value"] - previous_rotation
        rotate["value"] = previous_rotation
        shear["y"] = shear["y"] + rotation_adjustment
    if can_hold_uniform_rotation:
        rotate["value"] = previous_rotation
    if can_hold_shear_y:
        shear["y"] = previous_shear_y
    return held_keyframe

def make_keyframe_continuous(keyframe, previous_angles):
    held_keyframe = hold_degenerate_axis_angles(keyframe, previous_angles)
    continuous_keyframe = { timeline: dict(values) for timeline, values in held_keyframe.items() }
    current_angles = dict(previous_angles)
    scale_values = continuous_keyframe.get("scale", {})
    channels = (
        ("rotate", "value", ("x", "y")),
        ("shear", "x", ("x",)),
        ("shear", "y", ("y",)),
    )
    for timeline, channel, flipped_scale_axes in channels:
        timeline_values = continuous_keyframe.get(timeline, {})
        if channel in timeline_values:
            can_flip = all(axis in scale_values for axis in flipped_scale_axes)
            previous_angle = previous_angles.get((timeline, channel))
            angle, flipped = resolve_continuous_angle(timeline_values[channel], previous_angle, can_flip)
            timeline_values[channel] = angle
            current_angles[(timeline, channel)] = angle
            if flipped:
                scale_values = negate_scale_axes(scale_values, flipped_scale_axes)
    if "scale" in continuous_keyframe:
        continuous_keyframe["scale"] = scale_values
    return continuous_keyframe, current_angles

def build_sample(frame, keyframe, pose, measurement=None):
    time = calculate_frame_time(frame)
    return Sample(frame, keyframe, time, pose, measurement)

def simplify_push(state, frame, keyframe, emit_fn, eps_pos=0.01, eps_rot=0.1, eps_other=0.01):
    pose = resolve_keyframe_pose(keyframe)
    sample = build_sample(frame, keyframe, pose)
    tolerances = resolve_pose_tolerances(eps_pos, eps_rot, eps_other)
    simplify_push_linear(state, sample, tolerances, emit_fn)

def simplify_push_values(state, frame, keyframe, values, tolerance, emit_fn):
    pose = tuple(values)
    sample = build_sample(frame, keyframe, pose)
    tolerances = (tolerance,) * len(pose)
    simplify_push_linear(state, sample, tolerances, emit_fn)

def narrow_slopes(slopes, anchor, sample, tolerances):
    """The slopes from the anchor that still pass every value within its tolerance."""
    duration = sample.time - anchor.time
    has_duration = duration > MINIMUM_DURATION
    narrowed_slopes = []
    for (lowest, highest), start, value, tolerance in zip(slopes, anchor.pose, sample.pose, tolerances):
        lowest_here = (value - tolerance - start) / duration if has_duration else float("inf")
        highest_here = (value + tolerance - start) / duration if has_duration else float("-inf")
        narrowed_slopes.append((max(lowest, lowest_here), min(highest, highest_here)))
    return narrowed_slopes

def are_slopes_kept(slopes, anchor, sample):
    duration = sample.time - anchor.time
    has_duration = duration > MINIMUM_DURATION
    return has_duration and all(lowest <= (value - start) / duration <= highest for (lowest, highest), start, value in zip(slopes, anchor.pose, sample.pose))

def simplify_push_linear(state, sample, tolerances, emit_fn):
    any_slopes = [ANY_SLOPE] * len(sample.pose)
    if "anchor" not in state:
        emit_fn(sample.frame, sample.keyframe)
        state.update(anchor=sample, candidate=None, slopes=any_slopes)
    elif state["candidate"] is None:
        state["candidate"] = sample
    else:
        slopes = narrow_slopes(state["slopes"], state["anchor"], state["candidate"], tolerances)
        if are_slopes_kept(slopes, state["anchor"], sample):
            state.update(candidate=sample, slopes=slopes)
        else:
            candidate = state["candidate"]
            emit_fn(candidate.frame, candidate.keyframe)
            state.update(anchor=candidate, candidate=sample, slopes=any_slopes)

def simplify_push_measured(state, frame, keyframe, tolerance, measure_pose, emit_fn):
    pose = resolve_keyframe_pose(keyframe)
    sample = build_sample(frame, keyframe, pose, measure_pose(pose))
    if "anchor" not in state:
        emit_fn(sample.frame, sample.keyframe)
        state.update(anchor=sample, candidate=None, dropped=[])
    elif state["candidate"] is None:
        state["candidate"] = sample
    else:
        trial_dropped = state["dropped"] + [state["candidate"]]
        if are_samples_on_segment(state["anchor"], sample, trial_dropped, tolerance, measure_pose):
            state.update(candidate=sample, dropped=trial_dropped)
        else:
            candidate = state["candidate"]
            emit_fn(candidate.frame, candidate.keyframe)
            state.update(anchor=candidate, candidate=sample, dropped=[])

def simplify_flush(state, emit_fn):
    candidate = state.get("candidate")
    if candidate is not None:
        emit_fn(candidate.frame, candidate.keyframe)
        state["candidate"] = None

#endregion

#region Bones

def find_spine_bone_index(bones, x, y):
    for index, bone in enumerate(bones):
        if abs(bone["x"] - x) < 1e-6 and abs(bone["y"] - y) < 1e-6:
            return index
    return -1

#endregion

#region Draw Order

def calculate_depths(geometries, snapshots):
    _, camera, _ = resolve_scene_data()
    world_to_camera = camera.matrix_world.inverted()
    depth_map = []
    for geometry in geometries:
        if is_exportable_separate_images(geometry) or is_exportable_separate_meshes(geometry):
            snapshot = snapshots[geometry.name]
            attachment_points = spine_bone.resolve_spine_bone_names(geometry, len(snapshot.topology.polygons))
            for polygon, attachment_point in zip(snapshot.topology.polygons, attachment_points):
                depth = utilities.get_polygon_depth(polygon, snapshot.points, world_to_camera)
                depth_map.append((attachment_point, depth))
        elif is_exportable_single_mesh(geometry):
            attachment_point = spine_bone.resolve_spine_bone_name(geometry, 0)
            depth = utilities.get_mesh_depth(snapshots[geometry.name], world_to_camera)
            depth_map.append((attachment_point, depth))
    return depth_map

def calculate_draw_order(geometries, snapshots):
    depth_map = calculate_depths(geometries, snapshots)
    sorted_depth_map = sorted(depth_map, key=lambda entry: (entry[1], entry[0]))
    return [attachment_point for attachment_point, _ in sorted_depth_map]

def update_sticky_depths(sticky_depths, depth_map, tolerance):
    updated_sticky_depths = {}
    for attachment_point, depth in depth_map:
        sticky_depth = sticky_depths.get(attachment_point)
        has_moved = sticky_depth is None or abs(depth - sticky_depth) > tolerance / 2
        updated_sticky_depths[attachment_point] = depth if has_moved else sticky_depth
    return updated_sticky_depths

def order_by_sticky_depths(sticky_depths, previous_order):
    previous_index_by_attachment_point = { attachment_point: index for index, attachment_point in enumerate(previous_order) }
    unknown_index = len(previous_index_by_attachment_point)
    sort_key = lambda attachment_point: (sticky_depths[attachment_point], previous_index_by_attachment_point.get(attachment_point, unknown_index), attachment_point)
    return sorted(sticky_depths, key=sort_key)

#endregion

#region Visibility

def resolve_back_faces(geometry):
    settings = getattr(geometry, "spine_export", None)
    return settings.back_faces if settings is not None else spine_settings.BACK_FACES_AUTO

def hides_back_face(back_faces, material, is_closed):
    is_material_culled = spine_material.is_backface_culled(material)
    hides_automatically = back_faces == spine_settings.BACK_FACES_AUTO and (is_closed or is_material_culled)
    return back_faces == spine_settings.BACK_FACES_HIDE or hides_automatically

def resolve_hiding_by_material(geometry, topology):
    back_faces = resolve_back_faces(geometry)
    polygons_by_material = { polygon.material_index: polygon for polygon in topology.polygons }
    hiding_by_material = {}
    for material_index, polygon in polygons_by_material.items():
        material = spine_material.resolve_polygon_material(geometry, polygon)
        hiding_by_material[material_index] = hides_back_face(back_faces, material, topology.is_closed)
    return hiding_by_material

def is_polygon_visible(polygon, snapshot, hiding_by_material):
    is_in_front = projection.is_any_vertex_in_front_of_camera(polygon, snapshot)
    return is_in_front and (not hiding_by_material[polygon.material_index] or projection.is_polygon_facing_camera(polygon, snapshot))

def find_visible_polygons(geometry, snapshot):
    hiding_by_material = resolve_hiding_by_material(geometry, snapshot.topology)
    return [polygon for polygon in snapshot.topology.polygons if is_polygon_visible(polygon, snapshot, hiding_by_material)]

def resolve_displayed_mesh(geometry):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    return geometry.evaluated_get(depsgraph).data if len(geometry.modifiers) > 0 else geometry.data

def explain_back_faces(geometry):
    back_faces = resolve_back_faces(geometry)
    displayed_mesh = resolve_displayed_mesh(geometry)
    is_closed = mesh_topology.are_polygons_closed(displayed_mesh.polygons)
    is_material_culled = spine_material.is_any_material_backface_culled(geometry)
    if back_faces != spine_settings.BACK_FACES_AUTO:
        explanation = (back_faces == spine_settings.BACK_FACES_HIDE, "set to Hide" if back_faces == spine_settings.BACK_FACES_HIDE else "set to Show")
    elif is_closed:
        explanation = (True, "closed mesh")
    elif is_material_culled:
        explanation = (True, "material Backface Culling")
    else:
        explanation = (False, "open mesh")
    return explanation

def calculate_visibility(geometries, snapshots, hidden_names):
    visibility_by_attachment_point = {}
    for geometry in geometries:
        is_shown = geometry.name not in hidden_names
        if is_exportable_separate_images(geometry) or is_exportable_separate_meshes(geometry):
            snapshot = snapshots[geometry.name]
            visible_indices = { polygon.index for polygon in find_visible_polygons(geometry, snapshot) } if is_shown else set()
            attachment_points = spine_bone.resolve_spine_bone_names(geometry, len(snapshot.topology.polygons))
            for polygon, attachment_point in zip(snapshot.topology.polygons, attachment_points):
                visibility_by_attachment_point[attachment_point] = polygon.index in visible_indices
        elif is_exportable_single_mesh(geometry):
            attachment_point = spine_bone.resolve_spine_bone_name(geometry, 0)
            visibility_by_attachment_point[attachment_point] = is_shown and len(find_visible_polygons(geometry, snapshots[geometry.name])) > 0
    return visibility_by_attachment_point

def calculate_placeholder_colors(geometries, snapshots):
    colors_by_attachment_point = {}
    for geometry in geometries:
        is_per_face = is_exportable_separate_images(geometry) or is_exportable_separate_meshes(geometry)
        if is_per_face or is_exportable_single_mesh(geometry):
            polygons = snapshots[geometry.name].topology.polygons
            colored_polygons = polygons if is_per_face else polygons[:1]
            for polygon in colored_polygons:
                material = spine_material.resolve_polygon_material(geometry, polygon)
                if spine_material.find_material_image(material) is None:
                    attachment_point = spine_bone.resolve_spine_bone_name(geometry, polygon.index)
                    colors_by_attachment_point[attachment_point] = spine_material.resolve_placeholder_color(geometry, polygon.index)
    return colors_by_attachment_point

#endregion

#region Draw Order Offsets

def filter_slotted_draw_order(depth_order, slots_by_attachment_point):
    return [attachment_point for attachment_point in depth_order if attachment_point in slots_by_attachment_point]

def build_draw_order_keyframe(frame, setup_order, visible_order, slots_by_attachment_point):
    arranged_order, moved_names = draw_order.arrange_order(setup_order, visible_order)
    offsets = draw_order.calculate_offsets(setup_order, arranged_order, moved_names)
    keyframe = { "time": calculate_frame_time(frame) }
    if offsets:
        keyframe["offsets"] = [{ "slot": slots_by_attachment_point[attachment_point], "offset": offset } for attachment_point, offset in offsets]
    return keyframe, arranged_order

#endregion
