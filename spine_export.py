import bpy
import importlib
import os
from . import export_context
from . import image_files
from . import mesh_topology
from . import spine_animation
from . import spine_attachment
from . import spine_bone
from . import spine_compaction
from . import spine_event
from . import spine_material
from . import spine_rigid
from . import spine_shading
from . import spine_skeleton
from . import spine_skin
from . import spine_skinned
from . import spine_settings
from . import spine_slot
from . import spine_turning
from . import spine_turntable
from . import spine_utilities
from . import utilities

importlib.reload(spine_animation)
importlib.reload(spine_bone)
importlib.reload(spine_skeleton)
importlib.reload(spine_skin)
importlib.reload(spine_slot)
importlib.reload(spine_utilities)
importlib.reload(utilities)

#region Setup

def apply_setup_pose(rig):
    scene = bpy.context.scene
    if scene.spine_setup_pose == spine_settings.SETUP_POSE_REST:
        if rig is not None:
            utilities.apply_rest_pose(rig)
        scene.frame_set(scene.frame_start)

def collect_exported_frames(rig):
    sources = spine_animation.resolve_animation_sources(rig)
    interval = bpy.context.scene.sampling_interval
    return sorted({ frame for source in sources for frame in spine_animation.resolve_source_frames(source, interval) })

def restore_setup_pose(rig, setup_state):
    bpy.context.scene.frame_set(setup_state.frame, subframe=setup_state.subframe)
    if rig is not None:
        utilities.apply_pose(rig, setup_state.pose)
    bpy.context.view_layer.update()

def export_objects(exporter, rig, objects):
    setup_state = utilities.capture_animation_state(rig)
    hide_states = utilities.capture_hide_states(objects)
    frames = collect_exported_frames(rig)
    setup_hidden_names, hidden_names_by_frame = utilities.capture_hidden_names(objects, frames)
    if hidden_names_by_frame:
        restore_setup_pose(rig, setup_state)
    try:
        utilities.keep_animated_objects_evaluated(hide_states)
        bpy.context.view_layer.update()
        animation_names = [source.name for source in spine_animation.resolve_animation_sources(rig)]
        scene = bpy.context.scene
        turning = spine_turning.resolve_turning(scene, rig, objects)
        directions = spine_turning.resolve_directions(scene, turning)
        turntable = spine_turntable.resolve_turntable(scene, turning, objects, animation_names)
        context = export_context.build_export_context(rig, objects, setup_hidden_names, hidden_names_by_frame, directions, turntable)
        spine, exported_images, deviations = exporter(context)
    finally:
        utilities.restore_hide_states(hide_states)
    return spine, exported_images, deviations

#endregion

#region Pipeline

def export_scene(exporter, rig):
    spine, exported_images, deviations = None, [], {}
    animation_state = utilities.capture_animation_state(rig)
    try:
        apply_setup_pose(rig)
        objects = spine_utilities.resolve_export_objects(rig)
        problem = spine_utilities.find_objects_problem(objects)
        if problem is None:
            spine, exported_images, deviations = export_objects(exporter, rig, objects)
    except (mesh_topology.TopologyChangedError, spine_turning.TurningError, spine_skinned.SkinningError) as error:
        problem = str(error)
    finally:
        utilities.restore_animation_state(rig, animation_state)
    return problem, spine, exported_images, deviations

def export_pipeline(exporter, message):
    rig = spine_utilities.resolve_rig()
    scene_problem = spine_utilities.find_scene_problem(rig)
    problem, spine, exported_images, deviations = export_scene(exporter, rig) if scene_problem is None else (scene_problem, None, [], {})
    if problem is None:
        output_filepath = utilities.save_file(spine)
        image_files.write_image_files(output_filepath, exported_images)
        deviation_note = spine_rigid.describe_deviations(deviations)
        exported_message = f"{message} to: {output_filepath}"
        result = ('INFO', exported_message) if deviation_note is None else ('WARNING', f"{exported_message}. {deviation_note}")
    else:
        result = 'ERROR', problem
    return result

#endregion

#region Images

def uses_placeholder_image(skins):
    attachments = skins[0]["attachments"]
    return any("path" not in attachment_data for attachment in attachments.values() for attachment_data in attachment.values())

def resolve_existing_placeholder_path():
    output_filepath = utilities.resolve_output_filepath(bpy.context.scene)
    output_directory = os.path.dirname(output_filepath)
    placeholder_path = os.path.join(output_directory, spine_attachment.DEFAULT_ATTACHMENT_NAME + ".png")
    return placeholder_path if os.path.isfile(placeholder_path) else None

def export_material_image_files(image_names):
    exported_images = {}
    for image, image_name in image_names.items():
        source_path, content = spine_material.resolve_image_source(image)
        file_name = spine_material.resolve_image_file_name(image, source_path, image_names)
        if image_name not in exported_images and (source_path is not None or content is not None):
            exported_images[image_name] = image_files.ImageFile(file_name, source_path, content)
    return list(exported_images.values())

def export_placeholder_image_file(existing_placeholder_path):
    file_name = spine_attachment.DEFAULT_ATTACHMENT_NAME + ".png"
    generated_content = image_files.build_placeholder_png() if existing_placeholder_path is None else None
    return image_files.ImageFile(file_name, existing_placeholder_path, generated_content)

def resolve_base_colors(context, skins):
    is_tinted = uses_placeholder_image(skins) and resolve_existing_placeholder_path() is None
    return spine_utilities.calculate_placeholder_colors(context.objects, context.setup_snapshots) if is_tinted else {}

def export_image_plan(context, skins):
    needs_placeholder = uses_placeholder_image(skins)
    existing_placeholder_path = resolve_existing_placeholder_path()
    placeholder_files = [export_placeholder_image_file(existing_placeholder_path)] if needs_placeholder else []
    material_files = export_material_image_files(context.image_names)
    return placeholder_files + material_files

def add_constraints(spine, context, animations):
    constraints = spine_turntable.build_constraints(context, animations)
    return dict(spine, constraints=constraints) if constraints else spine

def add_images_path(skeleton):
    return dict(skeleton, images="./" + image_files.IMAGES_FOLDER + "/")

#endregion

#region Exporters

def export_draw_order_context(context, bones):
    bones_by_name = spine_utilities.resolve_bones_by_name(bones)
    draw_order = spine_utilities.calculate_draw_order(context.objects, context.setup_snapshots)
    skins = spine_skin.export_spine_skins(context, bones_by_name)
    slots_by_attachment_points = spine_utilities.resolve_slots_by_attachment_points(skins)
    visibility = spine_utilities.calculate_visibility(context.objects, context.setup_snapshots, context.setup_hidden_names)
    base_colors = resolve_base_colors(context, skins)
    slot_colors = spine_shading.resolve_slot_colors(context, base_colors, visibility)
    return skins, draw_order, slots_by_attachment_points, visibility, slot_colors

def export_animations(context):
    skeleton = spine_skeleton.export_spine_skeleton()
    bones = spine_bone.export_spine_bones(context)
    _, draw_order, slots_by_attachment_points, visibility, slot_colors = export_draw_order_context(context, bones)
    animations, deviations = spine_animation.export_spine_animations(context, bones, draw_order, slots_by_attachment_points, visibility, slot_colors)
    spine = {
        "skeleton": skeleton,
        "animations": animations
    }
    return spine_event.add_event_definitions(spine), [], deviations

def export_bones_and_animations(context):
    skeleton = spine_skeleton.export_spine_skeleton()
    bones = spine_bone.export_spine_bones(context)
    _, draw_order, slots_by_attachment_points, visibility, slot_colors = export_draw_order_context(context, bones)
    animations, deviations = spine_animation.export_spine_animations(context, bones, draw_order, slots_by_attachment_points, visibility, slot_colors)
    spine = {
        "skeleton": skeleton,
        "bones": spine_turntable.add_control_bone(context, bones),
        "animations": animations
    }
    spine_with_events = spine_event.add_event_definitions(spine)
    return add_constraints(spine_with_events, context, animations), [], deviations

def export_everything(context):
    skeleton = spine_skeleton.export_spine_skeleton()
    bones = spine_bone.export_spine_bones(context)
    skins, draw_order, slots_by_attachment_points, visibility, slot_colors = export_draw_order_context(context, bones)
    exported_images = export_image_plan(context, skins)
    slots = spine_slot.export_spine_slots(draw_order, slots_by_attachment_points, skins, visibility, slot_colors.setup)
    animations, deviations = spine_animation.export_spine_animations(context, bones, draw_order, slots_by_attachment_points, visibility, slot_colors)
    skeleton_with_images = add_images_path(skeleton)
    spine = {
        "skeleton": skeleton_with_images,
        "bones": spine_turntable.add_control_bone(context, bones),
        "slots": slots,
        "skins": spine_compaction.compact_skins(skins),
        "animations": animations
    }
    spine_with_events = spine_event.add_event_definitions(spine)
    return add_constraints(spine_with_events, context, animations), exported_images, deviations

#endregion

#region Include

def resolve_exporter(include):
    exporters_by_include = {
        spine_settings.INCLUDE_EVERYTHING: (export_everything, "Everything was exported"),
        spine_settings.INCLUDE_BONES_AND_ANIMATIONS: (export_bones_and_animations, "Bones and animations were exported"),
        spine_settings.INCLUDE_ANIMATIONS: (export_animations, "Animations were exported"),
    }
    return exporters_by_include[include]

def export_with_scene_settings():
    exporter, message = resolve_exporter(bpy.context.scene.spine_include)
    return export_pipeline(exporter, message)

#endregion
