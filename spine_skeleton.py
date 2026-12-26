import bpy

def export_spine_skeleton():
    return {
        "spine": bpy.context.scene.spine_version
    }
