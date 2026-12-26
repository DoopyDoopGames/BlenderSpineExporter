import bpy
from collections import namedtuple
from . import mesh_topology
from . import spine_image
from . import spine_material
from . import spine_rigid
from . import spine_shading
from . import spine_skinned
from . import spine_utilities

#region Types

ExportContext = namedtuple("ExportContext", [
    "rig",
    "objects",
    "setup_snapshots",
    "face_layouts",
    "rigid_layouts",
    "skinning",
    "setup_hidden_names",
    "hidden_names_by_frame",
    "image_names",
    "shading_settings",
    "directions",
    "turntable",
])

#endregion

#region Building

def resolve_face_layouts_by_name(objects, snapshots):
    image_objects = [geometry for geometry in objects if spine_utilities.is_exportable_separate_images(geometry)]
    return { geometry.name: spine_image.resolve_face_layouts(geometry, snapshots[geometry.name]) for geometry in image_objects }

def build_export_context(rig, objects, setup_hidden_names, hidden_names_by_frame, directions, turntable):
    topologies = mesh_topology.capture_topologies(objects)
    setup_snapshots = mesh_topology.capture_snapshots(objects, topologies)
    face_layouts = resolve_face_layouts_by_name(objects, setup_snapshots)
    rigid_layouts = spine_rigid.resolve_rigid_layouts(objects, setup_snapshots)
    skinning = spine_skinned.build_skinning(objects, setup_snapshots)
    images = spine_material.collect_material_images(objects)
    image_names = spine_material.resolve_image_names(images)
    shading_settings = spine_shading.resolve_shading_settings(bpy.context.scene)
    return ExportContext(rig, objects, setup_snapshots, face_layouts, rigid_layouts, skinning, setup_hidden_names, hidden_names_by_frame, image_names, shading_settings, directions, turntable)

#endregion

#region Frames

def capture_frame_snapshot(context, geometry):
    topology = context.setup_snapshots[geometry.name].topology
    return mesh_topology.capture_snapshot(geometry, topology)

def capture_frame_snapshots(context):
    topologies = { name: snapshot.topology for name, snapshot in context.setup_snapshots.items() }
    return mesh_topology.capture_snapshots(context.objects, topologies)

def resolve_hidden_names(context, frame):
    return context.hidden_names_by_frame.get(frame, frozenset())

#endregion
