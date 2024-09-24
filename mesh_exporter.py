import bpy
import json

from .utilities import *

def export_mesh_uvs(obj):
    if obj.data.uv_layers:
        uv_layer = obj.data.uv_layers.active.data
        uv_data = []
        
        for _, uv in enumerate(uv_layer):
            uv_data.append(uv.uv.x)
            uv_data.append(uv.uv.y)

        return uv_data

def export_mesh_vertices(obj):
    vertices_2d = project_vertices_to_camera(obj)
    vertices = []
    for i, (x, y) in enumerate(vertices_2d):
        vertices.append(x * 100)
        vertices.append(y * 100)
    
    return vertices

def export_mesh_triangles(obj):
    obj.data.calc_loop_triangles()
    triangle_data = []
    for tri in obj.data.loop_triangles:
        vertices = tri.vertices
        triangle_data.append(vertices[0])
        triangle_data.append(vertices[1])
        triangle_data.append(vertices[2])

    return triangle_data

def export_mesh_hull(obj):
    return 4

def export_attachments(obj):
    name = obj.name
    uvs = export_mesh_uvs(obj)
    vertices = export_mesh_vertices(obj)
    triangles = export_mesh_triangles(obj)
    hull = export_mesh_hull(obj)
    attachment ={
        "type": "mesh",
        "uvs": uvs,
        "vertices": vertices,
        "triangles": triangles,
        "hull": hull
    }

    attachments = {}
    attachments[name] = {}
    attachments[name][name] = attachment

    return attachments

class BlenderMeshExporter(bpy.types.Operator):
    bl_idname = "object.blender_spine_mesh_exporter"
    bl_label = "Blender to Spine Mesh Exporter"
    
    def execute(self, context):
        obj = bpy.context.object

        if obj and obj.type == 'MESH':
            skeleton = {
                "spine": "4.2"
            }
            bones = [
                {"name": "root", "x": 0, "y": 0}
            ]
            slots = [
                { "name": "plane", "bone": "root", "attachment": "plane" }
            ]
            skins = [
                {
                    "name": "default",
                    "attachments": export_attachments(obj),
                }
            ]
            data = {
                "skeleton": skeleton,
                "bones": bones,
                "slots": slots,
                "skins": skins,
            }

            output_filepath = bpy.path.abspath("//mesh_export.json")

            bpy.context.window_manager.clipboard = json.dumps(data, indent=2)

            with open(output_filepath, 'w') as f:
                json.dump(data, f, indent=2)

            print(f"Mesh data exported to: {output_filepath}")

            return {'FINISHED'}

        print("Selected object is not a mesh!")

        return {'CANCELLED'}