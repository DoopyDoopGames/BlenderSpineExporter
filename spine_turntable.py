from collections import namedtuple
from mathutils import Vector
from . import image_files
from . import projection
from . import spine_bone
from . import spine_settings
from . import spine_turning
from . import spine_utilities

#region Types

Turntable = namedtuple("Turntable", [
    "turning",
    "step_count",
    "animation_name",
    "spin_animation_name",
    "control_bone_name",
    "has_control"
])

#endregion

#region Constants

TURNTABLE_NAME = "turntable"
SPIN_SUFFIX = "_spin"
CONTROL_BONE_SUFFIX = "_control"
CONTROL_BONE_LENGTH = 100
CONTROL_BONE_MARGIN = 40
CONTROL_BONE_COLOR = "ffb300ff"

#endregion

#region Building

def find_free_name(name, used_names):
    lowered_names = { used_name.lower() for used_name in used_names }
    return image_files.find_free_name(name, lowered_names)

def build_turntable(scene, turning, objects, animation_names):
    animation_name = find_free_name(TURNTABLE_NAME, animation_names)
    spin_animation_name = find_free_name(TURNTABLE_NAME + SPIN_SUFFIX, animation_names)
    object_names = [spine_utilities.resolve_name_base(geometry) for geometry in objects]
    control_bone_name = find_free_name(TURNTABLE_NAME + CONTROL_BONE_SUFFIX, object_names)
    has_control = scene.spine_version == spine_settings.SPINE_VERSION_4_3
    return Turntable(turning, scene.spine_turntable_steps, animation_name, spin_animation_name, control_bone_name, has_control)

def resolve_turntable(scene, turning, objects, animation_names):
    return build_turntable(scene, turning, objects, animation_names) if scene.spine_use_turntable else None

def resolve_step_angle(turntable, step):
    return spine_turning.FULL_TURN_DEGREES * step / turntable.step_count

#endregion

#region Control

def collect_turning_points(context):
    turning_names = [geometry.name for geometry in context.objects if geometry.name in context.setup_snapshots and spine_turning.is_turning(context.turntable.turning, geometry)]
    return [point for name in turning_names for point in context.setup_snapshots[name].points]

def build_control_bone(context):
    """A bone below the turning objects. Its rotation is the turn, one degree for one degree."""
    turntable = context.turntable
    scaling_factor = spine_utilities.resolve_scale_factor()
    origin_2d = projection.project_point_to_camera(projection.WORLD_ORIGIN)
    pivot_2d = projection.project_point_to_camera(turntable.turning.pivot) - origin_2d
    turning_points = collect_turning_points(context)
    heights = [projection.project_point_to_camera(point).y - origin_2d.y for point in turning_points]
    lowest_height = min(heights, default=pivot_2d.y)
    position = Vector((pivot_2d.x, lowest_height - CONTROL_BONE_MARGIN / scaling_factor))
    bone = spine_bone.build_spine_bone_data(turntable.control_bone_name, "root", { "position": position })
    return dict(bone, length=CONTROL_BONE_LENGTH, color=CONTROL_BONE_COLOR)

def add_control_bone(context, bones):
    has_control = context.turntable is not None and context.turntable.has_control
    return bones + [build_control_bone(context)] if has_control else bones

def build_slider(turntable, duration):
    return {
        "type": "slider",
        "name": turntable.animation_name,
        "loop": True,
        "animation": turntable.animation_name,
        "time": duration,
        "bone": turntable.control_bone_name,
        "property": "rotate",
        "scale": duration / spine_turning.FULL_TURN_DEGREES,
        "local": True,
    }

def measure_timeline_duration(timeline_container):
    if isinstance(timeline_container, dict):
        duration = max([timeline_container.get("time", 0.0)] + [measure_timeline_duration(value) for value in timeline_container.values()])
    elif isinstance(timeline_container, list):
        duration = max((measure_timeline_duration(value) for value in timeline_container if isinstance(value, dict)), default=0.0)
    else:
        duration = 0.0
    return duration

def build_constraints(context, animations):
    turntable = context.turntable
    has_control = turntable is not None and turntable.has_control
    duration = measure_timeline_duration(animations[turntable.animation_name]) if has_control else 0.0
    return [build_slider(turntable, duration)] if duration > 0 else []

def needs_slider_off(turntable, animation_name, animation):
    return animation_name != turntable.animation_name and any(animation.values())

def switch_off_in_other_animations(context, animations):
    """The slider would overwrite the bones that the other animations move, so they turn it off."""
    turntable = context.turntable
    has_slider = len(build_constraints(context, animations)) > 0
    names_to_change = [name for name, animation in animations.items() if has_slider and needs_slider_off(turntable, name, animation)]
    slider_off = { "slider": { turntable.animation_name: { "mix": [{ "value": 0 }] } } } if has_slider else {}
    return { name: dict(animation, **slider_off) if name in names_to_change else animation for name, animation in animations.items() }

def build_spin_animation(turntable, duration):
    rotate_keys = [{ "time": 0.0 }, { "time": duration, "value": spine_turning.FULL_TURN_DEGREES }]
    return { "bones": { turntable.control_bone_name: { "rotate": rotate_keys } } }

def add_spin_animation(context, animations):
    """The slider holds the model while its own animation plays, so the full turn is played with the control bone."""
    constraints = build_constraints(context, animations)
    spin_animations = { context.turntable.spin_animation_name: build_spin_animation(context.turntable, constraint["time"]) for constraint in constraints }
    return dict(animations, **spin_animations)

#endregion
