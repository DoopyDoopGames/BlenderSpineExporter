import bpy
import importlib
import os
from . import image_files
from . import spine_animation
from . import spine_attachment
from . import spine_bone
from . import spine_material
from . import spine_skeleton
from . import spine_skin
from . import spine_settings
from . import spine_slot
from . import spine_utilities
from . import utilities

importlib.reload(spine_animation)
importlib.reload(spine_bone)
importlib.reload(spine_skeleton)
importlib.reload(spine_skin)
importlib.reload(spine_slot)
importlib.reload(spine_utilities)
importlib.reload(utilities)

#region Pipeline

def export_pipeline(exporter, message):
    rig = spine_utilities.resolve_rig()
    problem = spine_utilities.find_export_problem(rig)
    if problem is not None:
        return 'ERROR', problem
    animation_state = utilities.capture_animation_state(rig)
    try:
        spine, exported_images = exporter(rig)
    finally:
        utilities.restore_animation_state(rig, animation_state)
    output_filepath = utilities.save_file(spine)
    image_files.write_image_files(output_filepath, exported_images)
    return 'INFO', f"{message} to: {output_filepath}"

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

def export_material_image_files(objects):
    images = spine_material.collect_material_images(objects)
    exported_images = []
    for image in images:
        source_path, content = spine_material.resolve_image_source(image)
        file_name = spine_material.resolve_image_file_name(image, source_path)
        if source_path is not None or content is not None:
            exported_images.append(image_files.ImageFile(file_name, source_path, content))
    return exported_images

def export_placeholder_image_file(existing_placeholder_path):
    file_name = spine_attachment.DEFAULT_ATTACHMENT_NAME + ".png"
    generated_content = image_files.build_placeholder_png() if existing_placeholder_path is None else None
    return image_files.ImageFile(file_name, existing_placeholder_path, generated_content)

def export_image_plan(objects, skins):
    needs_placeholder = uses_placeholder_image(skins)
    existing_placeholder_path = resolve_existing_placeholder_path()
    placeholder_files = [export_placeholder_image_file(existing_placeholder_path)] if needs_placeholder else []
    material_files = export_material_image_files(objects)
    is_tinted = needs_placeholder and existing_placeholder_path is None
    placeholder_colors = spine_utilities.calculate_placeholder_colors(objects) if is_tinted else {}
    return placeholder_files + material_files, placeholder_colors

def add_images_path(skeleton):
    return dict(skeleton, images="./" + image_files.IMAGES_FOLDER + "/")

#endregion

#region Exporters

def export_draw_order_context(objects, bones):
    bones_by_name = spine_utilities.resolve_bones_by_name(bones)
    draw_order = spine_utilities.calculate_draw_order(objects)
    skins = spine_skin.export_spine_skins(objects, bones, bones_by_name)
    slots_by_attachment_points = spine_utilities.resolve_slots_by_attachment_points(skins)
    visibility = spine_utilities.calculate_visibility(objects)
    return skins, draw_order, slots_by_attachment_points, visibility

def export_animations(rig):
    objects = spine_utilities.resolve_export_objects(rig)
    skeleton = spine_skeleton.export_spine_skeleton()
    bones = spine_bone.export_spine_bones(objects)
    _, draw_order, slots_by_attachment_points, visibility = export_draw_order_context(objects, bones)
    animations = spine_animation.export_spine_animations(rig, objects, bones, draw_order, slots_by_attachment_points, visibility)
    spine = {
        "skeleton": skeleton,
        "animations": animations
    }
    return spine, []

def export_bones_and_animations(rig):
    objects = spine_utilities.resolve_export_objects(rig)
    skeleton = spine_skeleton.export_spine_skeleton()
    bones = spine_bone.export_spine_bones(objects)
    _, draw_order, slots_by_attachment_points, visibility = export_draw_order_context(objects, bones)
    animations = spine_animation.export_spine_animations(rig, objects, bones, draw_order, slots_by_attachment_points, visibility)
    spine = {
        "skeleton": skeleton,
        "bones": bones,
        "animations": animations
    }
    return spine, []

def export_everything(rig):
    objects = spine_utilities.resolve_export_objects(rig)
    skeleton = spine_skeleton.export_spine_skeleton()
    bones = spine_bone.export_spine_bones(objects)
    skins, draw_order, slots_by_attachment_points, visibility = export_draw_order_context(objects, bones)
    exported_images, placeholder_colors = export_image_plan(objects, skins)
    slots = spine_slot.export_spine_slots(draw_order, slots_by_attachment_points, skins, visibility, placeholder_colors)
    animations = spine_animation.export_spine_animations(rig, objects, bones, draw_order, slots_by_attachment_points, visibility)
    skeleton_with_images = add_images_path(skeleton)
    spine = {
        "skeleton": skeleton_with_images,
        "bones": bones,
        "slots": slots,
        "skins": skins,
        "animations": animations
    }
    return spine, exported_images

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
