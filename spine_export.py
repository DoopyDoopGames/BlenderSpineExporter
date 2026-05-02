import importlib
from . import spine_animation
from . import spine_bone
from . import spine_skeleton
from . import spine_skin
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

def export_pipeline(exporter, message):
    rig = spine_utilities.resolve_rig()
    if rig is not None:
        spine = exporter(rig)
        utilities.save_file(spine)
        utilities.reset_frames()
        utilities.reset_animation(rig)
        utilities.notify_user(message)
    return {'FINISHED'}

def export_animations(rig):
    objects = spine_utilities.resolve_exportable_objects(rig)
    skeleton = spine_skeleton.export_spine_skeleton()
    bones = spine_bone.export_spine_bones(objects)
    animations = spine_animation.export_spine_animations(rig, objects, bones)
    return {
        "skeleton": skeleton,
        "animations": animations
    }

def export_bones_and_animations(rig):
    objects = spine_utilities.resolve_exportable_objects(rig)
    skeleton = spine_skeleton.export_spine_skeleton()
    bones = spine_bone.export_spine_bones(objects)
    animations = spine_animation.export_spine_animations(rig, objects, bones)
    return {
        "skeleton": skeleton,
        "bones": bones,
        "animations": animations
    }

def export_everything(rig):
    objects = spine_utilities.resolve_exportable_objects(rig)
    skeleton = spine_skeleton.export_spine_skeleton()
    bones = spine_bone.export_spine_bones(objects)
    bones_by_name = spine_utilities.resolve_bones_by_name(bones)
    draw_order = spine_utilities.calculate_draw_order(objects)
    skins = spine_skin.export_spine_skins(objects, bones, bones_by_name)
    slots_by_attachment_points = spine_utilities.resolve_slots_by_attachment_points(skins)
    slots = spine_slot.export_spine_slots(draw_order, slots_by_attachment_points, skins)
    animations = spine_animation.export_spine_animations(rig, objects, bones, draw_order, slots_by_attachment_points)
    return {
        "skeleton": skeleton,
        "bones": bones,
        "slots": slots,
        "skins": skins,
        "animations": animations
    }
