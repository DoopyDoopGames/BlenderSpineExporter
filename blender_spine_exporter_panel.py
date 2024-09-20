import bpy

# Panel (A custom panel in the 3D View > Toolshelf)
class BlenderSpineExporter(bpy.types.Panel):
    bl_label = "Blender to Spine Exporter"
    bl_idname = "OBJECT_PT_blender_spine_exporter"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Tool"

    def draw(self, context):
        layout = self.layout
        layout.operator("object.blender_spine_bone_exporter")