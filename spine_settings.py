import bpy

#region Export Modes

MODE_FROM_NAME = 'FROM_NAME'
MODE_NONE = 'NONE'
MODE_SINGLE_MESH = 'SINGLE_MESH'
MODE_MESH_PER_FACE = 'MESH_PER_FACE'
MODE_IMAGE_PER_FACE = 'IMAGE_PER_FACE'
MODE_POSITION_BONE = 'POSITION_BONE'
MODE_PLANE_BONE = 'PLANE_BONE'

ITEM_FROM_NAME = (MODE_FROM_NAME, "From Name Suffix", "Use the legacy name suffix (_mesh, _meshes, _images, _extra, _transforms)", 'SORTALPHA', 0)
ITEM_NONE = (MODE_NONE, "Don't Export", "Leave this object out of the Spine export", 'CANCEL', 1)
ITEM_SINGLE_MESH = (MODE_SINGLE_MESH, "Single Mesh", "One Spine mesh in one slot. Vertex Motion decides how it moves", 'MESH_DATA', 2)
ITEM_MESH_PER_FACE = (MODE_MESH_PER_FACE, "Mesh per Face", "A Spine mesh in its own slot for every face. Vertex Motion decides how they move", 'MESH_GRID', 3)
ITEM_IMAGE_PER_FACE = (MODE_IMAGE_PER_FACE, "Image per Face", "An attachment for every face, on a bone that follows the face. Quads that show a whole image become regions, other faces become meshes", 'IMAGE_DATA', 4)
ITEM_POSITION_BONE = (MODE_POSITION_BONE, "Position Bone", "A bone that follows the empty's position; exported children are attached to it", 'EMPTY_AXIS', 5)
ITEM_PLANE_BONE = (MODE_PLANE_BONE, "Plane Bone", "Bones that follow the empty's position, the plane it lies in as the camera sees it, and its spin within that plane", 'ORIENTATION_GIMBAL', 6)

MESH_MODE_ITEMS = [ITEM_FROM_NAME, ITEM_NONE, ITEM_SINGLE_MESH, ITEM_MESH_PER_FACE, ITEM_IMAGE_PER_FACE]
EMPTY_MODE_ITEMS = [ITEM_FROM_NAME, ITEM_NONE, ITEM_POSITION_BONE, ITEM_PLANE_BONE]
OTHER_MODE_ITEMS = [ITEM_FROM_NAME, ITEM_NONE]

LEGACY_MODES_BY_SUFFIX = (
    ("_meshes", MODE_MESH_PER_FACE),
    ("_mesh", MODE_SINGLE_MESH),
    ("_images", MODE_IMAGE_PER_FACE),
    ("_extra", MODE_POSITION_BONE),
    ("_transforms", MODE_PLANE_BONE),
)

LEGACY_RIG_SUFFIX = "_rig"

#endregion

#region Face Texture

FACE_TEXTURE_UV_MAP = 'UV_MAP'
FACE_TEXTURE_WHOLE_IMAGE = 'WHOLE_IMAGE'

FACE_TEXTURE_ITEMS = [
    (FACE_TEXTURE_UV_MAP, "From UV Map", "Each face shows the part of its image given by the mesh's active UV map"),
    (FACE_TEXTURE_WHOLE_IMAGE, "Whole Image", "Each quad face shows its whole image, like a card"),
]

#endregion

#region Vertex Motion

VERTEX_MOTION_BONES = 'BONES'
VERTEX_MOTION_DEFORM = 'DEFORM'
VERTEX_MOTION_RIGID = 'RIGID'
VERTEX_MOTION_SKINNED = 'SKINNED'

VERTEX_MOTION_ITEMS = [
    (VERTEX_MOTION_BONES, "Bones", "A bone per vertex follows the vertex; other things can be attached to these bones in Spine"),
    (VERTEX_MOTION_DEFORM, "Deform", "Vertices move with deform keys and no extra bones, for the lightest, cleanest import"),
    (VERTEX_MOTION_RIGID, "Rigid (Two Bones)", "Two bones carry the whole object. For objects that move, turn and scale but do not bend. Exact with an orthographic camera, approximate in perspective"),
    (VERTEX_MOTION_SKINNED, "Skinned (Two Bones per Bone)", "Two Spine bones for every bone of the armature that moves this mesh. Meshes on the same armature share them. Exact with an orthographic camera, approximate in perspective"),
]

#endregion

#region Back Faces

BACK_FACES_AUTO = 'AUTO'
BACK_FACES_HIDE = 'HIDE'
BACK_FACES_SHOW = 'SHOW'

BACK_FACES_ITEMS = [
    (BACK_FACES_AUTO, "Auto", "Hide faces turned away from the camera on closed meshes, or when the material has Backface Culling"),
    (BACK_FACES_HIDE, "Hide", "Always hide faces turned away from the camera"),
    (BACK_FACES_SHOW, "Show", "Never hide faces, even when they are turned away from the camera"),
]

#endregion

#region Setup Pose

SETUP_POSE_REST = 'REST'
SETUP_POSE_CURRENT = 'CURRENT'

SETUP_POSE_ITEMS = [
    (SETUP_POSE_REST, "Rest Pose", "Keyed rig bones at rest and everything else at the scene's start frame. The same on every export, so an Animations Only export fits a skeleton exported earlier"),
    (SETUP_POSE_CURRENT, "Current Frame", "Whatever the viewport shows now. An Animations Only export fits only a skeleton exported at this same frame and pose"),
]

#endregion

#region Include Options

INCLUDE_EVERYTHING = 'EVERYTHING'
INCLUDE_BONES_AND_ANIMATIONS = 'BONES_AND_ANIMATIONS'
INCLUDE_ANIMATIONS = 'ANIMATIONS'

INCLUDE_ITEMS = [
    (INCLUDE_EVERYTHING, "Everything", "Bones, slots, skins and animations"),
    (INCLUDE_BONES_AND_ANIMATIONS, "Bones and Animations", "Bones and animations, without slots and skins"),
    (INCLUDE_ANIMATIONS, "Animations Only", "Only animations, to import into an existing Spine skeleton"),
]

#endregion

#region Spine Version

SPINE_VERSION_4_2 = '4.2'
SPINE_VERSION_4_3 = '4.3'

SPINE_VERSION_ITEMS = [
    (SPINE_VERSION_4_2, "4.2", "Write a file for Spine 4.2"),
    (SPINE_VERSION_4_3, "4.3", "Write a file for Spine 4.3, which adds sliders"),
]

#endregion

#region Turn Axis

TURN_AXIS_X = 'X'
TURN_AXIS_Y = 'Y'
TURN_AXIS_Z = 'Z'

TURN_AXIS_ITEMS = [
    (TURN_AXIS_X, "X", "Turn around the world's X axis"),
    (TURN_AXIS_Y, "Y", "Turn around the world's Y axis"),
    (TURN_AXIS_Z, "Z", "Turn around the world's vertical axis"),
]

#endregion

#region Property Callbacks

def list_export_modes(settings, context):
    object_type = settings.id_data.type
    is_mesh = object_type == 'MESH'
    is_empty = object_type == 'EMPTY'
    other_items = EMPTY_MODE_ITEMS if is_empty else OTHER_MODE_ITEMS
    return MESH_MODE_ITEMS if is_mesh else other_items

def is_armature(scene, candidate):
    return candidate.type == 'ARMATURE'

def is_light(scene, candidate):
    return candidate.type == 'LIGHT'

#endregion

#region Property Groups

class SpineObjectSettings(bpy.types.PropertyGroup):
    export_mode: bpy.props.EnumProperty(
        name="Export As",
        description="How this object is exported to Spine",
        items=list_export_modes,
        default=0,
    )
    face_texture: bpy.props.EnumProperty(
        name="Face Texture",
        description="Which part of the image each face shows",
        items=FACE_TEXTURE_ITEMS,
        default=FACE_TEXTURE_UV_MAP,
    )
    vertex_motion: bpy.props.EnumProperty(
        name="Vertex Motion",
        description="How the mesh's vertices are animated in Spine",
        items=VERTEX_MOTION_ITEMS,
        default=VERTEX_MOTION_BONES,
    )
    back_faces: bpy.props.EnumProperty(
        name="Back Faces",
        description="Whether faces turned away from the camera are hidden in Spine",
        items=BACK_FACES_ITEMS,
        default=BACK_FACES_AUTO,
    )
    use_shading: bpy.props.BoolProperty(
        name="Baked Shading",
        description="Let the scene's baked shading darken this object. Turn it off for things that glow or are painted with their own light, such as smoke, fire or sky",
        default=True,
    )
    spine_name: bpy.props.StringProperty(
        name="Spine Name",
        description="Base name of this object's Spine bones and attachments. Empty uses the object name",
        default="",
    )

#endregion

#region Copying

COPIED_OBJECT_SETTINGS = ("export_mode", "face_texture", "vertex_motion", "back_faces", "use_shading")

def copy_object_settings(source_settings, target_settings):
    for setting_name in COPIED_OBJECT_SETTINGS:
        setting_value = getattr(source_settings, setting_name)
        setattr(target_settings, setting_name, setting_value)

#endregion

#region Registration

def register_properties():
    bpy.utils.register_class(SpineObjectSettings)
    bpy.types.Object.spine_export = bpy.props.PointerProperty(type=SpineObjectSettings, override={'LIBRARY_OVERRIDABLE'})
    bpy.types.Scene.spine_rig = bpy.props.PointerProperty(
        name="Rig",
        description="Armature whose actions become Spine animations and whose children are exported. Without a rig, every object with an export mode is exported and the scene's frame range becomes one animation",
        type=bpy.types.Object,
        poll=is_armature,
    )
    bpy.types.Scene.spine_output_path = bpy.props.StringProperty(
        name="Output",
        description="Where the Spine JSON is written. Empty writes '<Skeleton Name>.json' next to the .blend file",
        subtype='FILE_PATH',
        default="",
    )
    bpy.types.Scene.spine_include = bpy.props.EnumProperty(
        name="Include",
        description="What the exported file contains",
        items=INCLUDE_ITEMS,
        default=INCLUDE_EVERYTHING,
    )
    bpy.types.Scene.spine_version = bpy.props.EnumProperty(
        name="Spine Version",
        description="The version of Spine that opens the file",
        items=SPINE_VERSION_ITEMS,
        default=SPINE_VERSION_4_2,
    )
    bpy.types.Scene.spine_use_events = bpy.props.BoolProperty(
        name="Events",
        description="Turn named markers into Spine events. With a rig, the markers of each action are used, otherwise the markers of the timeline",
        default=True,
    )
    bpy.types.Action.spine_is_exported = bpy.props.BoolProperty(
        name="Export to Spine",
        description="Export this action as a Spine animation",
        default=True,
    )
    bpy.types.Scene.spine_use_turntable = bpy.props.BoolProperty(
        name="Turntable",
        description="Add an animation that turns the model all the way around. In Spine 4.3, a control bone turns the model by hand, and the animation turntable_spin plays the full turn",
        default=False,
    )
    bpy.types.Scene.spine_use_directions = bpy.props.BoolProperty(
        name="Directions",
        description="Export every animation once for each direction that the model can face, for isometric and top-down games. The turn in degrees is added to the animation's name: walk_000, walk_045",
        default=False,
    )
    bpy.types.Scene.spine_direction_count = bpy.props.IntProperty(
        name="Count",
        description="How many directions the full turn is divided into",
        default=8,
        min=2,
        max=32,
    )
    bpy.types.Scene.spine_turntable_object = bpy.props.PointerProperty(
        name="Turn",
        description="The object that turns around its origin, together with its children. Empty turns the rig, or everything that is exported",
        type=bpy.types.Object,
    )
    bpy.types.Scene.spine_turntable_axis = bpy.props.EnumProperty(
        name="Axis",
        description="The world axis that the model turns around",
        items=TURN_AXIS_ITEMS,
        default=TURN_AXIS_Z,
    )
    bpy.types.Scene.spine_turntable_steps = bpy.props.IntProperty(
        name="Steps",
        description="How many angles of the full turn are sampled. 72 is one every 5 degrees",
        default=72,
        min=8,
        max=720,
    )
    bpy.types.Scene.spine_use_shading = bpy.props.BoolProperty(
        name="Baked Shading",
        description="Darken faces that turn away from the light, with color keys on their Spine slots. A Single Mesh object gets one shade for the whole mesh",
        default=False,
    )
    bpy.types.Scene.spine_light = bpy.props.PointerProperty(
        name="Light",
        description="Where the light comes from. Its direction and color are used, its strength is not. Empty uses the scene's first sun, then any other visible light, then light from the upper left of the picture",
        type=bpy.types.Object,
        poll=is_light,
    )
    bpy.types.Scene.spine_shadow_color = bpy.props.FloatVectorProperty(
        name="Shadow Color",
        description="Color of faces that get no light. Fully lit faces keep their texture's own color",
        subtype='COLOR',
        size=3,
        min=0.0,
        max=1.0,
        default=(0.2, 0.2, 0.2),
    )
    bpy.types.Scene.spine_setup_pose = bpy.props.EnumProperty(
        name="Setup Pose",
        description="The pose that becomes the Spine setup pose. All animation keys are relative to it",
        items=SETUP_POSE_ITEMS,
        default=SETUP_POSE_REST,
    )
    bpy.types.Scene.skeleton_name = bpy.props.StringProperty(
        name="Skeleton Name",
        description="File name used when no output path is set",
        default="skeleton",
    )
    bpy.types.Scene.scaling_factor = bpy.props.FloatProperty(
        name="Scale",
        description="Spine pixels per half of the camera frame's height (250 makes the frame 500 pixels tall)",
        default=250.0,
        min=0.001,
    )
    bpy.types.Scene.spine_depth_tolerance = bpy.props.FloatProperty(
        name="Depth Tolerance",
        description="Pieces whose depths differ by less than this keep their drawing order, so near-equal depths do not make them flicker in front of each other",
        subtype='DISTANCE',
        unit='LENGTH',
        default=0.01,
        min=0.0,
    )
    bpy.types.Scene.spine_use_readable_file = bpy.props.BoolProperty(
        name="Readable File",
        description="Write the JSON with line breaks and indents. Spine doesn't need them, and they make the file more than twice as large",
        default=False,
    )
    bpy.types.Scene.sampling_interval = bpy.props.IntProperty(
        name="Sample Every",
        description="Sample animations every n-th frame. 1 samples every frame and removes redundant keys",
        default=1,
        min=1,
    )

def unregister_properties():
    del bpy.types.Scene.sampling_interval
    del bpy.types.Scene.spine_use_readable_file
    del bpy.types.Scene.spine_depth_tolerance
    del bpy.types.Scene.scaling_factor
    del bpy.types.Scene.skeleton_name
    del bpy.types.Scene.spine_setup_pose
    del bpy.types.Scene.spine_shadow_color
    del bpy.types.Scene.spine_light
    del bpy.types.Scene.spine_use_shading
    del bpy.types.Scene.spine_turntable_steps
    del bpy.types.Scene.spine_turntable_axis
    del bpy.types.Scene.spine_turntable_object
    del bpy.types.Scene.spine_direction_count
    del bpy.types.Scene.spine_use_directions
    del bpy.types.Scene.spine_use_turntable
    del bpy.types.Action.spine_is_exported
    del bpy.types.Scene.spine_use_events
    del bpy.types.Scene.spine_version
    del bpy.types.Scene.spine_include
    del bpy.types.Scene.spine_output_path
    del bpy.types.Scene.spine_rig
    del bpy.types.Object.spine_export
    bpy.utils.unregister_class(SpineObjectSettings)

#endregion
