bl_info = {
    "name": "Blender to Spine Exporter Addon",
    "blender": (4, 0, 0),
    "category": "Tool",
}

import bpy

from .spine_exporter import BlenderSpineExporter
from .mesh_exporter import BlenderMeshExporter

class BlenderSpineExporterPanel(bpy.types.Panel):
    bl_label = "Blender to Spine Exporter"
    bl_idname = "OBJECT_PT_blender_spine_exporter"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Tool"

    def draw(self, context):
        layout = self.layout
        layout.operator("object.blender_spine_exporter")
        layout.operator("object.blender_mesh_exporter")

def register():
    bpy.utils.register_class(BlenderSpineExporterPanel)
    bpy.utils.register_class(BlenderSpineExporter)
    bpy.utils.register_class(BlenderMeshExporter)

def unregister():
    bpy.utils.register_class(BlenderSpineExporterPanel)
    bpy.utils.unregister_class(BlenderSpineExporter)
    bpy.utils.unregister_class(BlenderMeshExporter)

if __name__ == "__main__":
    register()