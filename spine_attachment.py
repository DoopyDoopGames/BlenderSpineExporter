from .spine_mesh import export_spine_mesh_from_mesh, export_spine_mesh_from_polygon
from .spine_utilities import resolve_spine_mesh_name, is_exportable_single_mesh, is_exportable_separate_mesh

def export_spine_attachments(objects, bones, bones_by_name):
    attachments = {}
    for object in objects:
        if is_exportable_single_mesh(object):
            export_spine_attachments_as_single_mesh(object, attachments, bones, bones_by_name)
        elif is_exportable_separate_mesh(object):
            export_spine_attachments_as_separate_meshes(object, attachments, bones, bones_by_name)
    return attachments

def export_spine_attachments_as_single_mesh(object, attachments, bones, bones_by_name):
    name = resolve_spine_mesh_name(object, None)
    vertices, uvs, triangles, hull = export_spine_mesh_from_mesh(object, bones, bones_by_name)
    update_spine_attachment(name, vertices, uvs, triangles, hull, attachments)

def export_spine_attachments_as_separate_meshes(object, attachments, bones, bones_by_name):
    if getattr(object, "data", None) and getattr(object.data, "polygons", None):
        for polygon in object.data.polygons:
            name = resolve_spine_mesh_name(object, polygon.index)
            vertices, uvs, triangles, hull = export_spine_mesh_from_polygon(object, polygon, bones, bones_by_name)
            update_spine_attachment(name, vertices, uvs, triangles, hull, attachments)

def update_spine_attachment(name, vertices, uvs, triangles, hull, attachments):
    attachment = build_spine_attachment_data(vertices, uvs, triangles, hull)
    attachments[name] = { "plane": attachment }

def build_spine_attachment_data(vertices, uvs, triangles, hull):
    return {
        "type": "mesh",
        "vertices": vertices,
        "uvs": uvs,
        "triangles": triangles,
        "hull": hull
    }
