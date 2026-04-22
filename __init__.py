bl_info = {
    "name": "Blender to Spine Exporter Addon!",
    "blender": (4, 2, 0),
    "category": "Tool",
}

import bpy
import importlib
from . import spine_export

importlib.reload(spine_export)

#region Operators

class BlenderToSpineExporter(bpy.types.Operator):
    bl_idname = "object.blender_to_spine_exporter"
    bl_label = "Export Bones, Meshes and Animations"
    def execute(self, context):
        return spine_export.export_pipeline(spine_export.export_everything, "Everything was exported")

class BlenderToSpineAnimationsExporter(bpy.types.Operator):
    bl_idname = "object.blender_to_spine_animations_exporter"
    bl_label = "Export Animations"
    def execute(self, context):
        return spine_export.export_pipeline(spine_export.export_animations, "Animations were exported")

class BlenderToSpineBonesAndAnimationsExporter(bpy.types.Operator):
    bl_idname = "object.blender_to_spine_bones_and_animations_exporter"
    bl_label = "Export Bones and Animations"
    def execute(self, context):
        return spine_export.export_pipeline(spine_export.export_bones_and_animations, "Bones and Animations were exported")

#endregion

#region Panel

class BlenderToSpineExporterPanel(bpy.types.Panel):
    bl_label = "Blender to Spine Exporter"
    bl_idname = "BLENDER_TO_SPINE_EXPORTER_PT_Panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Tool"
    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.prop(scene, "skeleton_name")
        layout.prop(scene, "scaling_factor")
        layout.prop(scene, "sampling_interval")
        layout.operator("object.blender_to_spine_exporter")
        layout.operator("object.blender_to_spine_animations_exporter")
        layout.operator("object.blender_to_spine_bones_and_animations_exporter")

#endregion

#region Properties

def register_properties():
    bpy.types.Scene.skeleton_name = bpy.props.StringProperty(
        name="Skeleton Name",
        description="Spine Skeleton name",
        default="skeleton"
    )
    bpy.types.Scene.scaling_factor = bpy.props.FloatProperty(
        name="Scaling Factor",
        description="Spine coordinates scaling factor",
        default=250.0
    )
    bpy.types.Scene.sampling_interval = bpy.props.IntProperty(
        name="Frame Sampling Interval",
        description="Capture animations every #-th frame",
        default=1,
        min=1
    )

def unregister_properties():
    del bpy.types.Scene.skeleton_name
    del bpy.types.Scene.scaling_factor
    del bpy.types.Scene.sampling_interval

#endregion

#region Bootstrap

def register():
    register_properties()
    bpy.utils.register_class(BlenderToSpineExporterPanel)
    bpy.utils.register_class(BlenderToSpineExporter)
    bpy.utils.register_class(BlenderToSpineAnimationsExporter)
    bpy.utils.register_class(BlenderToSpineBonesAndAnimationsExporter)

def unregister():
    unregister_properties()
    bpy.utils.unregister_class(BlenderToSpineExporterPanel)
    bpy.utils.unregister_class(BlenderToSpineExporter)
    bpy.utils.unregister_class(BlenderToSpineAnimationsExporter)
    bpy.utils.unregister_class(BlenderToSpineBonesAndAnimationsExporter)

if __name__ == "__main__":
    register()

#endregion
