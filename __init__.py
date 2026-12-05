bl_info = {
    "name": "Blender to Spine Exporter Addon",
    "blender": (4, 2, 0),
    "category": "Import-Export",
}

import bpy
import importlib
from bpy_extras.io_utils import ExportHelper
from . import spine_settings
from . import spine_export
from . import spine_utilities
from . import utilities

importlib.reload(spine_settings)
importlib.reload(spine_export)

#region Constants

PANEL_CATEGORY = "Spine"

#endregion

#region Handlers

def report_export_result(operator, report_level, report_message):
    operator.report({report_level}, report_message)
    print(report_message)
    return {'FINISHED'} if report_level == 'INFO' else {'CANCELLED'}

def on_export_requested(operator, context):
    report_level, report_message = spine_export.export_with_scene_settings()
    return report_export_result(operator, report_level, report_message)

def resolve_stored_output_path(filepath):
    try:
        stored_path = bpy.path.relpath(filepath) if bpy.data.filepath else filepath
    except ValueError:
        stored_path = filepath
    return stored_path

def on_export_as_requested(operator, context):
    context.scene.spine_output_path = resolve_stored_output_path(operator.filepath)
    return on_export_requested(operator, context)

def resolve_export_as_start_path(scene):
    raw_path = utilities.resolve_raw_output_path(scene)
    can_resolve = bool(bpy.data.filepath) or not raw_path.startswith("//")
    return utilities.resolve_output_filepath(scene) if can_resolve else (scene.skeleton_name or "skeleton") + ".json"

def apply_suffix_conversion(geometry):
    converted_mode, converted_name, converted_face_texture = spine_utilities.resolve_suffix_conversion(geometry)
    geometry.spine_export.export_mode = converted_mode
    geometry.spine_export.spine_name = converted_name
    geometry.spine_export.face_texture = converted_face_texture

def on_convert_name_suffixes_requested(operator, context):
    scene = context.scene
    rig = spine_utilities.resolve_rig()
    objects_to_convert = spine_utilities.find_objects_using_name_suffix(rig)
    for geometry in objects_to_convert:
        apply_suffix_conversion(geometry)
    if rig is not None and scene.spine_rig is None:
        scene.spine_rig = rig
    operator.report({'INFO'}, f"Converted {len(objects_to_convert)} objects to explicit Spine settings")
    return {'FINISHED'}

#endregion

#region Operators

class SPINE_OT_export(bpy.types.Operator):
    """Export to Spine with the settings of the Spine Export panel"""
    bl_idname = "spine.export"
    bl_label = "Export"
    def execute(self, context):
        return on_export_requested(self, context)

class SPINE_OT_export_as(bpy.types.Operator, ExportHelper):
    """Export the rig, its children and its actions to a Spine JSON file"""
    bl_idname = "export_scene.spine_json"
    bl_label = "Export Spine JSON"
    filename_ext = ".json"
    filter_glob: bpy.props.StringProperty(default="*.json", options={'HIDDEN'})
    def invoke(self, context, event):
        self.filepath = resolve_export_as_start_path(context.scene)
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}
    def draw(self, context):
        draw_export_settings(self.layout, context.scene)
        draw_advanced_settings(self.layout, context.scene)
    def execute(self, context):
        return on_export_as_requested(self, context)

class SPINE_OT_convert_name_suffixes(bpy.types.Operator):
    """Turn the legacy name suffixes (_rig, _mesh, _meshes, _images, _extra, _transforms) into explicit Spine settings. Object names are left as they are and the export does not change"""
    bl_idname = "spine.convert_name_suffixes"
    bl_label = "Convert Name Suffixes"
    bl_options = {'REGISTER', 'UNDO'}
    def execute(self, context):
        return on_convert_name_suffixes_requested(self, context)

#endregion

#region Drawing

def draw_export_settings(layout, scene):
    layout.use_property_split = True
    layout.use_property_decorate = False
    legacy_rig = spine_utilities.resolve_legacy_rig() if scene.spine_rig is None else None
    rig_placeholder = f"{legacy_rig.name} (from name suffix)" if legacy_rig is not None else "None: whole scene, frame range as one animation"
    layout.prop(scene, "spine_rig", placeholder=rig_placeholder)
    layout.prop(scene, "spine_include")

def draw_advanced_settings(layout, scene):
    layout.use_property_split = True
    layout.use_property_decorate = False
    layout.prop(scene, "scaling_factor")
    layout.prop(scene, "sampling_interval")
    layout.prop(scene, "spine_depth_tolerance")

def draw_output_settings(layout, scene):
    layout.use_property_split = True
    layout.use_property_decorate = False
    default_output = "//" + (scene.skeleton_name or "skeleton") + ".json"
    layout.prop(scene, "spine_output_path", placeholder=default_output)
    if not scene.spine_output_path:
        layout.prop(scene, "skeleton_name")

def draw_object_settings(layout, geometry):
    settings = geometry.spine_export
    layout.use_property_split = True
    layout.use_property_decorate = False
    layout.prop(settings, "export_mode")
    is_using_name_suffix = spine_utilities.is_using_name_suffix(geometry)
    mode = spine_utilities.resolve_export_mode(geometry)
    is_exported = mode != spine_settings.MODE_NONE
    name_row = layout.row()
    name_row.enabled = is_exported and not is_using_name_suffix
    name_row.prop(settings, "spine_name", placeholder=spine_utilities.resolve_name_base(geometry))
    if mode == spine_settings.MODE_MESH_PER_FACE:
        texture_row = layout.row()
        texture_row.enabled = not is_using_name_suffix
        texture_row.prop(settings, "face_texture")
    if mode in (spine_settings.MODE_SINGLE_MESH, spine_settings.MODE_MESH_PER_FACE):
        motion_row = layout.row()
        motion_row.enabled = not is_using_name_suffix
        motion_row.prop(settings, "vertex_motion")
    if is_using_name_suffix:
        mode_names = { item[0]: item[1] for item in spine_settings.MESH_MODE_ITEMS + spine_settings.EMPTY_MODE_ITEMS }
        layout.label(text=f"Name suffix gives: {mode_names[mode]}", icon='INFO')
    if mode in spine_utilities.MESH_MODES:
        layout.prop(settings, "back_faces")
        draw_back_faces_hint(layout, geometry)

def draw_back_faces_hint(layout, geometry):
    is_hidden, reason = spine_utilities.explain_back_faces(geometry)
    hint = f"Faces turned away are hidden ({reason})" if is_hidden else f"Faces turned away stay visible ({reason})"
    layout.label(text=hint, icon='HIDE_ON' if is_hidden else 'HIDE_OFF')

def draw_conversion_hint(layout, rig):
    objects_using_suffix = spine_utilities.find_objects_using_name_suffix(rig)
    if objects_using_suffix:
        box = layout.box()
        box.label(text=f"{len(objects_using_suffix)} objects use name suffixes", icon='INFO')
        box.operator(SPINE_OT_convert_name_suffixes.bl_idname, icon='SORTALPHA')

#endregion

#region Panels

class SPINE_PT_export(bpy.types.Panel):
    bl_label = "Spine Export"
    bl_idname = "SPINE_PT_export"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = PANEL_CATEGORY
    def draw(self, context):
        scene = context.scene
        layout = self.layout
        draw_export_settings(layout.column(), scene)
        draw_output_settings(layout.column(), scene)
        row = layout.row(align=True)
        row.scale_y = 1.4
        row.operator(SPINE_OT_export.bl_idname, icon='EXPORT')
        row.operator(SPINE_OT_export_as.bl_idname, text="", icon='FILEBROWSER')
        rig = spine_utilities.resolve_rig()
        draw_conversion_hint(layout, rig)

class SPINE_PT_active_object(bpy.types.Panel):
    bl_label = "Active Object"
    bl_idname = "SPINE_PT_active_object"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = PANEL_CATEGORY
    bl_parent_id = SPINE_PT_export.bl_idname
    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.type != 'ARMATURE'
    def draw(self, context):
        self.layout.label(text=context.object.name, icon='OBJECT_DATA')
        draw_object_settings(self.layout.column(), context.object)

class SPINE_PT_advanced(bpy.types.Panel):
    bl_label = "Advanced"
    bl_idname = "SPINE_PT_advanced"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = PANEL_CATEGORY
    bl_parent_id = SPINE_PT_export.bl_idname
    bl_options = {'DEFAULT_CLOSED'}
    def draw(self, context):
        draw_advanced_settings(self.layout.column(), context.scene)

class SPINE_PT_object_properties(bpy.types.Panel):
    bl_label = "Spine Export"
    bl_idname = "SPINE_PT_object_properties"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "object"
    bl_options = {'DEFAULT_CLOSED'}
    @classmethod
    def poll(cls, context):
        return context.object is not None and context.object.type != 'ARMATURE'
    def draw(self, context):
        draw_object_settings(self.layout.column(), context.object)

def draw_export_menu_entry(menu, context):
    menu.layout.operator(SPINE_OT_export_as.bl_idname, text="Spine (.json)")

#endregion

#region Bootstrap

CLASSES = (
    SPINE_OT_export,
    SPINE_OT_export_as,
    SPINE_OT_convert_name_suffixes,
    SPINE_PT_export,
    SPINE_PT_active_object,
    SPINE_PT_advanced,
    SPINE_PT_object_properties,
)

def register():
    spine_settings.register_properties()
    for registered_class in CLASSES:
        bpy.utils.register_class(registered_class)
    bpy.types.TOPBAR_MT_file_export.append(draw_export_menu_entry)

def unregister():
    bpy.types.TOPBAR_MT_file_export.remove(draw_export_menu_entry)
    for registered_class in reversed(CLASSES):
        bpy.utils.unregister_class(registered_class)
    spine_settings.unregister_properties()

if __name__ == "__main__":
    register()

#endregion
