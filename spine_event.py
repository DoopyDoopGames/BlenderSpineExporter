import re
import bpy
from . import spine_utilities

#region Constants

UNNAMED_MARKER_PATTERN = re.compile(r"^F_-?\d+$")

#endregion

#region Markers

def is_event_marker(marker):
    is_named = bool(marker.name.strip()) and UNNAMED_MARKER_PATTERN.match(marker.name) is None
    is_camera_switch = getattr(marker, "camera", None) is not None
    return is_named and not is_camera_switch

def resolve_markers(scene, source):
    source_markers = source.action.pose_markers if source.action is not None else scene.timeline_markers
    markers = list(source_markers) if scene.spine_use_events else []
    return [marker for marker in markers if is_event_marker(marker) and source.start <= marker.frame <= source.end]

#endregion

#region Export

def export_event_keys(source):
    markers = resolve_markers(bpy.context.scene, source)
    sorted_markers = sorted(markers, key=lambda marker: marker.frame)
    return [{ "time": spine_utilities.calculate_frame_time(marker.frame - source.start), "name": marker.name.strip() } for marker in sorted_markers]

def add_event_keys(animation, event_keys):
    return dict(animation, events=event_keys) if event_keys else animation

def add_event_definitions(spine):
    event_names = dict.fromkeys(key["name"] for animation in spine["animations"].values() for key in animation.get("events", []))
    definitions = { event_name: {} for event_name in event_names }
    return dict(spine, events=definitions) if definitions else spine

#endregion
