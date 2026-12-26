import importlib
from . import spine_bone
from . import spine_image
from . import spine_material
from . import spine_mesh
from . import spine_rigid
from . import spine_utilities

importlib.reload(spine_bone)
importlib.reload(spine_image)
importlib.reload(spine_mesh)
importlib.reload(spine_utilities)

#region Constants

DEFAULT_ATTACHMENT_NAME = "plane"

#endregion

def export_spine_attachments(context, bones_by_name):
    attachments = {}
    for geometry in context.objects:
        if spine_utilities.is_exportable_single_mesh(geometry):
            export_spine_attachments_as_single_mesh(geometry, attachments, bones_by_name, context)
        elif spine_utilities.is_exportable_separate_meshes(geometry):
            export_spine_attachments_as_separate_meshes(geometry, attachments, bones_by_name, context)
        elif spine_utilities.is_exportable_separate_images(geometry):
            export_spine_attachments_as_separate_images(geometry, attachments, context)
    return attachments

def export_spine_attachments_as_single_mesh(geometry, attachments, bones_by_name, context):
    snapshot = context.setup_snapshots[geometry.name]
    name = spine_utilities.resolve_spine_mesh_name(geometry, None)
    vertices, uvs, triangles, hull = spine_mesh.export_spine_mesh_from_mesh(geometry, snapshot, context, bones_by_name)
    attachment_point = spine_bone.resolve_spine_bone_name(geometry, 0)
    material = spine_material.resolve_object_material(geometry, snapshot.topology.polygons)
    image_path = spine_material.resolve_material_image_path(material, context.image_names)
    update_spine_mesh_attachment(name, vertices, uvs, triangles, hull, attachments, attachment_point, image_path, geometry)

def export_spine_attachments_as_separate_meshes(geometry, attachments, bones_by_name, context):
    snapshot = context.setup_snapshots[geometry.name]
    for polygon in snapshot.topology.polygons:
        name = spine_utilities.resolve_spine_mesh_name(geometry, polygon.index)
        attachment_point = spine_bone.resolve_spine_bone_name(geometry, polygon.index)
        vertices, uvs, triangles, hull = spine_mesh.export_spine_mesh_from_polygon(geometry, polygon, snapshot, context, bones_by_name)
        material = spine_material.resolve_polygon_material(geometry, polygon)
        image_path = spine_material.resolve_material_image_path(material, context.image_names)
        update_spine_mesh_attachment(name, vertices, uvs, triangles, hull, attachments, attachment_point, image_path, geometry)

def export_spine_attachments_as_separate_images(geometry, attachments, context):
    snapshot = context.setup_snapshots[geometry.name]
    layouts = context.face_layouts[geometry.name]
    for polygon, layout in zip(snapshot.topology.polygons, layouts):
        name = spine_utilities.resolve_spine_image_name(geometry, polygon.index)
        attachment_point = spine_bone.resolve_spine_bone_name(geometry, polygon.index)
        material = spine_material.resolve_polygon_material(geometry, polygon)
        image_path = spine_material.resolve_material_image_path(material, context.image_names)
        attachment = build_face_attachment(polygon, layout, attachment_point)
        attachments[name] = { DEFAULT_ATTACHMENT_NAME: add_image_path(attachment, image_path) }

def build_face_attachment(polygon, layout, attachment_point):
    pixel_width, pixel_height = spine_image.resolve_face_pixel_size(layout)
    if layout.is_region:
        attachment = build_spine_image_attachment_data(pixel_width, pixel_height, attachment_point)
    else:
        vertices, uvs, triangles, hull = spine_mesh.export_spine_mesh_from_face_layout(polygon, layout, (pixel_width, pixel_height))
        mesh_attachment = build_spine_mesh_attachment_data(vertices, uvs, triangles, hull, attachment_point)
        attachment = dict(mesh_attachment, bone_name=attachment_point)
    return attachment

def add_image_path(attachment, image_path):
    has_own_image = image_path is not None and image_path != DEFAULT_ATTACHMENT_NAME
    attachment_with_path = dict(attachment, path=image_path) if has_own_image else attachment
    return attachment_with_path

def resolve_slot_bone_name(geometry):
    if spine_utilities.uses_rigid_bones(geometry):
        slot_bone_name = spine_rigid.resolve_axes_bone_name(geometry)
    elif spine_utilities.uses_deform(geometry) or spine_utilities.uses_skinned_bones(geometry):
        slot_bone_name = spine_bone.resolve_bone_parent(geometry)
    else:
        slot_bone_name = None
    return slot_bone_name

def add_slot_bone(attachment, geometry):
    slot_bone_name = resolve_slot_bone_name(geometry)
    return dict(attachment, bone_name=slot_bone_name) if slot_bone_name is not None else attachment

def update_spine_mesh_attachment(name, vertices, uvs, triangles, hull, attachments, attachment_point, image_path, geometry):
    attachment = build_spine_mesh_attachment_data(vertices, uvs, triangles, hull, attachment_point)
    attachment_with_bone = add_slot_bone(attachment, geometry)
    attachments[name] = { DEFAULT_ATTACHMENT_NAME: add_image_path(attachment_with_bone, image_path) }

def build_spine_mesh_attachment_data(vertices, uvs, triangles, hull, attachment_point):
    return {
        "type": "mesh",
        "vertices": vertices,
        "uvs": uvs,
        "triangles": triangles,
        "hull": hull,
        "attachment_point": attachment_point,
    }

def build_spine_image_attachment_data(width, height, attachment_point):
    return {
        "width": width,
        "height": height,
        "bone_name": attachment_point,
        "attachment_point": attachment_point
    }
