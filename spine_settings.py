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
ITEM_SINGLE_MESH = (MODE_SINGLE_MESH, "Single Mesh", "One Spine mesh attachment, with a bone per vertex", 'MESH_DATA', 2)
ITEM_MESH_PER_FACE = (MODE_MESH_PER_FACE, "Mesh per Face", "A Spine mesh attachment for every quad face, with a bone per vertex", 'MESH_GRID', 3)
ITEM_IMAGE_PER_FACE = (MODE_IMAGE_PER_FACE, "Image per Face", "A Spine region attachment for every quad face, on a bone that follows the face", 'IMAGE_DATA', 4)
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

VERTEX_MOTION_ITEMS = [
    (VERTEX_MOTION_BONES, "Bones", "A bone per vertex follows the vertex; other things can be attached to these bones in Spine"),
    (VERTEX_MOTION_DEFORM, "Deform", "Vertices move with deform keys and no extra bones, for the lightest, cleanest import"),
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

#region Property Callbacks

def list_export_modes(settings, context):
    object_type = settings.id_data.type
    is_mesh = object_type == 'MESH'
    is_empty = object_type == 'EMPTY'
    other_items = EMPTY_MODE_ITEMS if is_empty else OTHER_MODE_ITEMS
    return MESH_MODE_ITEMS if is_mesh else other_items

def is_armature(scene, candidate):
    return candidate.type == 'ARMATURE'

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
        description="Which part of the image each face of a Mesh per Face object shows",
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
    spine_name: bpy.props.StringProperty(
        name="Spine Name",
        description="Base name of this object's Spine bones and attachments. Empty uses the object name",
        default="",
    )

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
    bpy.types.Scene.sampling_interval = bpy.props.IntProperty(
        name="Sample Every",
        description="Sample animations every n-th frame. 1 samples every frame and removes redundant keys",
        default=1,
        min=1,
    )

def unregister_properties():
    del bpy.types.Scene.sampling_interval
    del bpy.types.Scene.spine_depth_tolerance
    del bpy.types.Scene.scaling_factor
    del bpy.types.Scene.skeleton_name
    del bpy.types.Scene.spine_include
    del bpy.types.Scene.spine_output_path
    del bpy.types.Scene.spine_rig
    del bpy.types.Object.spine_export
    bpy.utils.unregister_class(SpineObjectSettings)

#endregion
