bl_info = {
    "name": "Blender to Spine Exporter Addon",
    "blender": (4, 0, 0),
    "category": "Export",
}

import bpy

from blender_spine_bone_exporter import BlenderSpineBoneExporter
from blender_spine_exporter_panel import BlenderSpineExporter

# Register
def register():
    bpy.utils.register_class(BlenderSpineBoneExporter)
    bpy.utils.register_class(BlenderSpineExporter)

def unregister():
    bpy.utils.unregister_class(BlenderSpineBoneExporter)
    bpy.utils.unregister_class(BlenderSpineExporter)

if __name__ == "__main__":
    register()