import importlib
from . import spine_bone
from . import spine_image
from . import spine_material
from . import spine_mesh
from . import spine_utilities

importlib.reload(spine_bone)
importlib.reload(spine_image)
importlib.reload(spine_mesh)
importlib.reload(spine_utilities)

#region Constants

DEFAULT_ATTACHMENT_NAME = "plane"

#endregion

def export_spine_attachments(geometries, bones, bones_by_name):
    attachments = {}
    for geometry in geometries:
        if spine_utilities.is_exportable_single_mesh(geometry):
            export_spine_attachments_as_single_mesh(geometry, attachments, bones, bones_by_name)
        elif spine_utilities.is_exportable_separate_meshes(geometry):
            export_spine_attachments_as_separate_meshes(geometry, attachments, bones, bones_by_name)
        elif spine_utilities.is_exportable_separate_images(geometry):
            export_spine_attachments_as_separate_images(geometry, attachments, bones, bones_by_name)
    return attachments

def export_spine_attachments_as_single_mesh(geometry, attachments, bones, bones_by_name):
    name = spine_utilities.resolve_spine_mesh_name(geometry, None)
    vertices, uvs, triangles, hull = spine_mesh.export_spine_mesh_from_mesh(geometry, bones, bones_by_name)
    attachment_point = spine_bone.resolve_spine_bone_name(geometry, 0)
    material = spine_material.resolve_object_material(geometry)
    image_path = spine_material.resolve_material_image_path(material)
    update_spine_mesh_attachment(name, vertices, uvs, triangles, hull, attachments, attachment_point, image_path, geometry)

def export_spine_attachments_as_separate_meshes(geometry, attachments, bones, bones_by_name):
    if getattr(geometry, "data", None) and getattr(geometry.data, "polygons", None):
        loop_triangles_by_polygon = spine_mesh.group_loop_triangles_by_polygon(geometry.data)
        for polygon in geometry.data.polygons:
            name = spine_utilities.resolve_spine_mesh_name(geometry, polygon.index)
            attachment_point = spine_bone.resolve_spine_bone_name(geometry, polygon.index)
            loop_triangles = loop_triangles_by_polygon.get(polygon.index, [])
            vertices, uvs, triangles, hull = spine_mesh.export_spine_mesh_from_polygon(geometry, polygon, bones, bones_by_name, loop_triangles)
            material = spine_material.resolve_polygon_material(geometry, polygon)
            image_path = spine_material.resolve_material_image_path(material)
            update_spine_mesh_attachment(name, vertices, uvs, triangles, hull, attachments, attachment_point, image_path, geometry)

def export_spine_attachments_as_separate_images(geometry, attachments, bones, bones_by_name):
    if getattr(geometry, "data", None) and getattr(geometry.data, "polygons", None):
        for polygon in geometry.data.polygons:
            name = spine_utilities.resolve_spine_image_name(geometry, polygon.index)
            width, height = spine_image.export_spine_image_from_polygon(geometry, polygon)
            attachment_point = spine_bone.resolve_spine_bone_name(geometry, polygon.index)
            material = spine_material.resolve_polygon_material(geometry, polygon)
            image_path = spine_material.resolve_material_image_path(material)
            update_spine_image_attachment(name, width, height, attachments, attachment_point, image_path)

def add_image_path(attachment, image_path):
    has_own_image = image_path is not None and image_path != DEFAULT_ATTACHMENT_NAME
    attachment_with_path = dict(attachment, path=image_path) if has_own_image else attachment
    return attachment_with_path

def add_slot_bone(attachment, geometry):
    is_deformed = spine_utilities.uses_deform(geometry)
    slot_bone_name = spine_bone.resolve_bone_parent(geometry) if is_deformed else None
    return dict(attachment, bone_name=slot_bone_name) if is_deformed else attachment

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

def update_spine_image_attachment(name, width, height, attachments, attachment_point, image_path):
    attachment = build_spine_image_attachment_data(width, height, attachment_point)
    attachments[name] = { DEFAULT_ATTACHMENT_NAME: add_image_path(attachment, image_path) }

def build_spine_image_attachment_data(width, height, attachment_point):
    return {
        "width": width,
        "height": height,
        "bone_name": attachment_point,
        "attachment_point": attachment_point
    }
