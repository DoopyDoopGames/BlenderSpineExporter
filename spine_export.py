from .spine_animation import export_spine_animations
from .spine_bone import export_spine_bones
from .spine_skeleton import export_spine_skeleton
from .spine_skin import export_spine_skins
from .spine_slot import export_spine_slots
from .spine_utilities import resolve_exportable_objects, resolve_bones_by_name, reset_frames, resolve_rig
from .utilities import save_file, notify_user, reset_animation

def export_pipeline(exporter, message):
    rig = resolve_rig()
    print(rig is not None)
    if rig is not None:
        spine = exporter(rig)
        save_file(spine)
        reset_animation(rig)
        reset_frames()
        notify_user(message)
    return {'FINISHED'}

def export_animations(rig):
    objects = resolve_exportable_objects(rig)
    skeleton = export_spine_skeleton()
    bones = export_spine_bones(objects)
    animations = export_spine_animations(rig, objects, bones)
    return {
        "skeleton": skeleton,
        "animations": animations
    }

def export_bones_and_animations(rig):
    objects = resolve_exportable_objects(rig)
    skeleton = export_spine_skeleton()
    bones = export_spine_bones(objects)
    animations = export_spine_animations(rig, objects, bones)
    return {
        "skeleton": skeleton,
        "bones": bones,
        "animations": animations
    }

def export_everything(rig):
    objects = resolve_exportable_objects(rig)
    skeleton = export_spine_skeleton()
    bones = export_spine_bones(objects)
    bones_by_name = resolve_bones_by_name(bones)
    skins = export_spine_skins(objects, bones, bones_by_name)
    slots = export_spine_slots(skins)
    animations = export_spine_animations(rig, objects, bones)
    return {
        "skeleton": skeleton,
        "bones": bones,
        "slots": slots,
        "skins": skins,
        "animations": animations
    }
