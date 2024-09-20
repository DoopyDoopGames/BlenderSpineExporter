bl_info = {
    "name": "Blender to Spine Exporter Addon",
    "blender": (4, 0, 0),
    "category": "Tool",
}

import bpy
import bpy_extras
import json

def project_vertex_to_camera(vertex, obj, scene, cam, aspect_ratio):
    # Convert the world coordinates to camera view (2D)
    coord_world = obj.matrix_world @ vertex.co
    coord_2d = bpy_extras.object_utils.world_to_camera_view(scene, cam, coord_world)

    # Convert the 2D coordinates to camera space (normalized between -1 and 1)
    x = (coord_2d.x - 0.5) * 2 * aspect_ratio
    y = (coord_2d.y - 0.5) * 2

    return [x, y]

def project_vertices_to_camera(obj):
    # Current scene
    scene = bpy.context.scene

    # Active camera in the scene
    cam = scene.camera

    # Ensure there is an active camera
    if not cam:
        raise RuntimeError("No active camera in the scene")

    # Get the render dimensions, and calculate the aspect ratio
    render = scene.render
    aspect_ratio = render.resolution_x / render.resolution_y

    # List to store the projected 2D vertices
    vertices_2d = []

    # Project each 3D vertex into 2D screen space
    for vertex in obj.data.vertices:
        # Project the vertex to camera space
        vertex_2d = project_vertex_to_camera(vertex, obj, scene, cam, aspect_ratio)

        # Store the x, y 2D screen coordinates (normalized between -1 and 1)
        vertices_2d.append(vertex_2d)

    return vertices_2d

def export_bones(obj):

    # Define the bones array
    bones = []

    # Add the root bone
    bones.append({"name": "root", "x": 0, "y": 0})

    # Project the vertices of the selected mesh
    vertices_2d = project_vertices_to_camera(obj)

    # Add other bones based on the provided 2D coordinates
    for i, (x, y) in enumerate(vertices_2d):
        # Generate a unique bone name
        bone_name = "bone" if i == 0 else f"bone{i + 1}"
        
        # Example: Assuming the root is the parent of all other bones
        bones.append({
            "name": bone_name,
            "parent": "root",  # All bones are children of "root"
            "x": x * 100,  # Scale if necessary
            "y": y * 100   # Scale if necessary
        })

    return bones

def export_bone_translate_keyframes(obj, bone_index, start_frame, end_frame):
    # Current scene
    scene = bpy.context.scene

    # Active camera in the scene
    cam = scene.camera

    # Ensure there is an active camera
    if not cam:
        raise RuntimeError("No active camera in the scene")

    # Get the render dimensions, and calculate the aspect ratio
    render = scene.render
    aspect_ratio = render.resolution_x / render.resolution_y

    keyframes = [{}]
    
    for frame in range(start_frame, end_frame + 1):
        # Set the frame
        bpy.context.scene.frame_set(frame)
        
        vertex = obj.data.vertices[bone_index]
        vertex_2d = project_vertex_to_camera(vertex, obj, scene, cam, aspect_ratio)

        keyframe = {
            "time": frame / bpy.context.scene.render.fps,
            "x": vertex_2d[0] * 100,
            "y": vertex_2d[1] * 100
        }

        keyframes.append(keyframe)
    
    return keyframes

def export_animations(obj, bones):
    animations = {
        "animation": {
            "bones": {}
        }
    }
    
    if obj and obj.animation_data:
        action = obj.animation_data.action

        if action:
            # Get the start and end frames of the action
            start_frame = int(action.frame_range[0])
            end_frame = int(action.frame_range[1])

            for i, bone in enumerate(bones):
                if (i > 0):
                    # Add the bone name to the animation structure
                    animations["animation"]["bones"][bone["name"]] = {
                        "translate": export_bone_translate_keyframes(obj, i - 1, start_frame, end_frame)
                    }
    
    return animations

# Operator
class BlenderSpineBoneExporter(bpy.types.Operator):
    bl_idname = "object.blender_spine_bone_exporter"
    bl_label = "Blender to Spine Bone Exporter"
    
    def execute(self, context):
        obj = bpy.context.object

        if obj and obj.type == 'MESH':
            # Export bones
            bones = export_bones(obj)

            # Define the skeleton structure
            skeleton = {
                "spine": "4.2"
            }

            # Export animations
            animations = export_animations(obj, bones)

            structured_data = {
                "skeleton": skeleton,
                "bones": bones,
                "animations": animations
            }

            # Define the output file path (relative to the Blender file path)
            output_filepath = bpy.path.abspath("//vertices_export.json")

            # Export the 2D vertex data to a JSON file
            with open(output_filepath, 'w') as f:
                json.dump(structured_data, f, indent=2)

            print(f"2D vertex data exported to: {output_filepath}")
        else:
            print("Selected object is not a mesh!")
            
            return {'CANCELLED'}
        
        return {'FINISHED'}

# Panel
class BlenderSpineExporter(bpy.types.Panel):
    bl_label = "Blender to Spine Exporter"
    bl_idname = "OBJECT_PT_blender_spine_exporter"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Tool"

    def draw(self, context):
        layout = self.layout
        layout.operator("object.blender_spine_bone_exporter")

# Register
def register():
    bpy.utils.register_class(BlenderSpineBoneExporter)
    bpy.utils.register_class(BlenderSpineExporter)

def unregister():
    bpy.utils.unregister_class(BlenderSpineBoneExporter)
    bpy.utils.unregister_class(BlenderSpineExporter)

if __name__ == "__main__":
    register()