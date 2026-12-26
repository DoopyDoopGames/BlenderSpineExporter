from collections import namedtuple
from mathutils import Color, Vector
from mathutils import geometry as geometry_utilities
from . import projection
from . import spine_bone
from . import spine_utilities
from . import utilities

#region Types

ShadingSettings = namedtuple("ShadingSettings", [
    "light",
    "shadow_color"
])

LightState = namedtuple("LightState", [
    "direction",
    "position",
    "color"
])

SlotColors = namedtuple("SlotColors", [
    "base",
    "setup"
])

#endregion

#region Constants

DEFAULT_LIGHT_DIRECTION = Vector((-0.45, 0.65, 0.6)).normalized()
WHITE = (1.0, 1.0, 1.0)
WHITE_SLOT_COLOR = "ffffffff"
CHANNEL_MAXIMUM = 255
COLOR_TOLERANCE = 1.5

#endregion

#region Light

def normalize_light_color(color):
    brightest_channel = max(color)
    return tuple(channel / brightest_channel for channel in color) if brightest_channel > 0 else WHITE

def rank_light(light):
    is_sun = light.data.type == 'SUN'
    return (0 if is_sun else 1, light.name)

def find_scene_light(scene):
    visible_lights = [scene_object for scene_object in scene.objects if scene_object.type == 'LIGHT' and scene_object.visible_get()]
    return min(visible_lights, key=rank_light, default=None)

def resolve_light(scene):
    return scene.spine_light if scene.spine_light is not None else find_scene_light(scene)

def resolve_shading_settings(scene):
    light = resolve_light(scene)
    shadow_color = tuple(scene.spine_shadow_color)
    return ShadingSettings(light, shadow_color) if scene.spine_use_shading else None

def capture_light_state(shading_settings):
    light = shading_settings.light
    if light is None:
        _, camera, _ = spine_utilities.resolve_scene_data()
        camera_rotation = camera.matrix_world.to_quaternion()
        light_state = LightState(camera_rotation @ DEFAULT_LIGHT_DIRECTION, None, WHITE)
    else:
        color = normalize_light_color(tuple(light.data.color))
        is_sun = light.data.type == 'SUN'
        sun_direction = light.matrix_world.to_quaternion() @ Vector((0.0, 0.0, 1.0))
        light_state = LightState(sun_direction, None, color) if is_sun else LightState(None, light.matrix_world.translation.copy(), color)
    return light_state

def resolve_direction_to_light(light_state, point):
    return light_state.direction if light_state.position is None else (light_state.position - point).normalized()

def resolve_direction_to_camera(camera, point):
    is_perspective = utilities.is_perspective_camera(camera)
    view_axis = camera.matrix_world.col[2].to_3d()
    return camera.matrix_world.translation - point if is_perspective else view_axis

#endregion

#region Shade

def calculate_visible_normal(points, direction_to_camera):
    normal = geometry_utilities.normal(points)
    return normal if normal.dot(direction_to_camera) >= 0 else -normal

def calculate_face_shade(points, direction_to_camera, light_state, shadow_color):
    center = sum(points, Vector((0.0, 0.0, 0.0))) / len(points)
    normal = calculate_visible_normal(points, direction_to_camera)
    direction_to_light = resolve_direction_to_light(light_state, center)
    light_amount = max(0.0, normal.dot(direction_to_light))
    return tuple(shadow + (light - shadow) * light_amount for shadow, light in zip(shadow_color, light_state.color))

def average_shades(shades, weights):
    total_weight = sum(weights)
    has_weight = total_weight > 0
    channels = zip(*shades)
    return tuple(sum(value * weight for value, weight in zip(channel, weights)) / total_weight for channel in channels) if has_weight else WHITE

def convert_shade_to_channels(shade):
    display_color = Color(shade).from_scene_linear_to_srgb()
    return tuple(min(max(channel, 0.0), 1.0) for channel in display_color)

def resolve_polygon_points(polygon, snapshot):
    return [snapshot.points[vertex_index] for vertex_index in polygon.vertices]

def calculate_polygon_shade(polygon, snapshot, camera, light_state, shadow_color):
    points = resolve_polygon_points(polygon, snapshot)
    direction_to_camera = resolve_direction_to_camera(camera, points[0])
    return calculate_face_shade(points, direction_to_camera, light_state, shadow_color)

def calculate_mesh_shade(geometry, snapshot, camera, light_state, shadow_color):
    visible_polygons = [polygon for polygon in snapshot.topology.polygons if spine_utilities.is_polygon_visible(geometry, polygon, snapshot)]
    shades = [calculate_polygon_shade(polygon, snapshot, camera, light_state, shadow_color) for polygon in visible_polygons]
    visible_points = [resolve_polygon_points(polygon, snapshot) for polygon in visible_polygons]
    areas = [abs(projection.calculate_projected_polygon_area(points)) for points in visible_points]
    return average_shades(shades, areas)

def calculate_shades(context, snapshots, visibility):
    """The shade of every visible slot, as display channels from 0 to 1. Hidden slots have no shade."""
    _, camera, _ = spine_utilities.resolve_scene_data()
    light_state = capture_light_state(context.shading_settings)
    shadow_color = context.shading_settings.shadow_color
    shaded_objects = [geometry for geometry in context.objects if spine_utilities.is_shaded(geometry)]
    shades = {}
    for geometry in shaded_objects:
        snapshot = snapshots[geometry.name]
        if spine_utilities.is_exportable_single_mesh(geometry):
            attachment_point = spine_bone.resolve_spine_bone_name(geometry, 0)
            if visibility[attachment_point]:
                shades[attachment_point] = calculate_mesh_shade(geometry, snapshot, camera, light_state, shadow_color)
        else:
            for polygon in snapshot.topology.polygons:
                attachment_point = spine_bone.resolve_spine_bone_name(geometry, polygon.index)
                if visibility[attachment_point]:
                    shades[attachment_point] = calculate_polygon_shade(polygon, snapshot, camera, light_state, shadow_color)
    return { attachment_point: convert_shade_to_channels(shade) for attachment_point, shade in shades.items() }

#endregion

#region Slot Colors

def parse_channels(color):
    return tuple(int(color[start:start + 2], 16) for start in (0, 2, 4))

def tint_channels(shade, base_color):
    base_channels = parse_channels(base_color)
    return tuple(channel * base_channel for channel, base_channel in zip(shade, base_channels))

def format_channels(channels):
    return "".join(f"{min(max(round(channel), 0), CHANNEL_MAXIMUM):02x}" for channel in channels)

def shade_slot_color(shade, base_color):
    return format_channels(tint_channels(shade, base_color)) + base_color[6:]

def shade_slot_colors(base_colors, shades):
    shaded_colors = { attachment_point: shade_slot_color(shade, base_colors.get(attachment_point, WHITE_SLOT_COLOR)) for attachment_point, shade in shades.items() }
    return dict(base_colors, **shaded_colors)

def resolve_slot_colors(context, base_colors, setup_visibility):
    is_shading = context.shading_settings is not None
    setup_shades = calculate_shades(context, context.setup_snapshots, setup_visibility) if is_shading else {}
    setup_colors = shade_slot_colors(base_colors, setup_shades)
    return SlotColors(base_colors, setup_colors)

#endregion

#region Keys

def build_color_keyframe(frame, channels):
    time = spine_utilities.calculate_frame_time(frame)
    return { "time": time, "color": format_channels(channels) }

def push_color_keys(color_states, frame, shades, base_colors, is_adaptive):
    for attachment_point, shade in shades.items():
        state = color_states.setdefault(attachment_point, { "keys": [], "simplification": {} })
        channels = tint_channels(shade, base_colors.get(attachment_point, WHITE_SLOT_COLOR))
        keyframe = build_color_keyframe(frame, channels)
        emit = lambda emitted_frame, emitted_keyframe, keys=state["keys"]: keys.append(emitted_keyframe)
        if is_adaptive:
            spine_utilities.simplify_push_values(state["simplification"], frame, keyframe, channels, COLOR_TOLERANCE, emit)
        else:
            emit(frame, keyframe)

def finish_color_keys(color_states, setup_colors):
    color_timelines = {}
    for attachment_point, state in color_states.items():
        keys = state["keys"]
        spine_utilities.simplify_flush(state["simplification"], lambda frame, keyframe: keys.append(keyframe))
        setup_color = setup_colors.get(attachment_point, WHITE_SLOT_COLOR)[:6]
        if any(key["color"] != setup_color for key in keys):
            color_timelines[attachment_point] = keys
    return color_timelines

#endregion
