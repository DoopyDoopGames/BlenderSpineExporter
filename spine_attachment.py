import importlib
from . import spine_bone
from . import spine_image
from . import spine_mesh
from . import spine_utilities

importlib.reload(spine_bone)
importlib.reload(spine_image)
importlib.reload(spine_mesh)
importlib.reload(spine_utilities)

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
    update_spine_mesh_attachment(name, vertices, uvs, triangles, hull, attachments, attachment_point)

def export_spine_attachments_as_separate_meshes(geometry, attachments, bones, bones_by_name):
    if getattr(geometry, "data", None) and getattr(geometry.data, "polygons", None):
        for polygon in geometry.data.polygons:
            name = spine_utilities.resolve_spine_mesh_name(geometry, polygon.index)
            attachment_point = spine_bone.resolve_spine_bone_name(geometry, polygon.index)
            vertices, uvs, triangles, hull = spine_mesh.export_spine_mesh_from_polygon(geometry, polygon, bones, bones_by_name)
            update_spine_mesh_attachment(name, vertices, uvs, triangles, hull, attachments, attachment_point)

def export_spine_attachments_as_separate_images(geometry, attachments, bones, bones_by_name):
    if getattr(geometry, "data", None) and getattr(geometry.data, "polygons", None):
        for polygon in geometry.data.polygons:
            name = spine_utilities.resolve_spine_image_name(geometry, polygon.index)
            width, height = spine_image.export_spine_image_from_polygon(geometry, polygon)
            attachment_point = spine_bone.resolve_spine_bone_name(geometry, polygon.index)
            update_spine_image_attachment(name, width, height, attachments, attachment_point)

def update_spine_mesh_attachment(name, vertices, uvs, triangles, hull, attachments, attachment_point):
    attachment = build_spine_mesh_attachment_data(vertices, uvs, triangles, hull, attachment_point)
    attachments[name] = { "plane": attachment }

def build_spine_mesh_attachment_data(vertices, uvs, triangles, hull, attachment_point):
    return {
        "type": "mesh",
        "vertices": vertices,
        "uvs": uvs,
        "triangles": triangles,
        "hull": hull,
        "attachment_point": attachment_point,
    }

def update_spine_image_attachment(name, width, height, attachments, attachment_point):
    attachment = build_spine_image_attachment_data(width, height, attachment_point)
    attachments[name] = { "plane": attachment }

def build_spine_image_attachment_data(width, height, attachment_point):
    return {
        "width": width,
        "height": height,
        "bone_name": attachment_point,
        "attachment_point": attachment_point
    }
