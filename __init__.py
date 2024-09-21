bl_info = {
    "name": "Blender to Spine Exporter Addon",
    "blender": (4, 0, 0),
    "category": "Tool",
}

import bpy
import bpy_extras
import json

def project_vertex_to_camera(vertex, obj, scene, cam, aspect_ratio):
    # Convert the world coordinates to camera view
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
        
        # Append the bone to the bones array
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

    # Define the keyframes array
    keyframes = [{}]
    
    # Loop through the frames and extract the 2D vertex data
    for frame in range(start_frame, end_frame + 1):
        # Set the frame
        bpy.context.scene.frame_set(frame)
        
        # Get the vertex data
        vertex = obj.data.vertices[bone_index]
        vertex_2d = project_vertex_to_camera(vertex, obj, scene, cam, aspect_ratio)

        # Define the keyframe structure
        keyframe = {
            "time": frame / bpy.context.scene.render.fps,
            "x": vertex_2d[0] * 100,
            "y": vertex_2d[1] * 100
        }

        # Append the keyframe to the keyframes array
        keyframes.append(keyframe)
    
    return keyframes

def export_animations(obj, bones):
    # Define the animations structure
    animations = {
        "animation": {
            "bones": {}
        }
    }
    
    # Check if the object has an animation data
    if obj and obj.animation_data:
        # Get the action data
        action = obj.animation_data.action

        # Check if the action data is not empty
        if action:
            # Get the start and end frames of the action
            start_frame = int(action.frame_range[0])
            end_frame = int(action.frame_range[1])

            # Loop through the bones and extract the keyframes
            for i, bone in enumerate(bones):
                if (i > 0):
                    # Add the bone name to the animation structure
                    animations["animation"]["bones"][bone["name"]] = {
                        "translate": export_bone_translate_keyframes(obj, i - 1, start_frame, end_frame)
                    }
    
    return animations

def export_mesh_uvs(obj):
    if obj.data.uv_layers:
        # Get the first UV layer
        uv_layer = obj.data.uv_layers.active.data

        # Define the UV data array
        uv_data = []
        
        # Loop through the UV layer and extract the UVs
        for _, uv in enumerate(uv_layer):
            # Append the UVs to the UV data array
            uv_data.append(uv.uv.x)
            uv_data.append(uv.uv.y)

        return uv_data

def export_mesh_vertices(obj):
    # Project the vertices of the selected mesh to camera
    vertices_2d = project_vertices_to_camera(obj)

    # Define the vertices array
    vertices = []

    # Loop over the 2D vertices and append them to the vertices array
    for i, (x, y) in enumerate(vertices_2d):
        vertices.append(x * 100)
        vertices.append(y * 100)
    
    return vertices

def export_mesh_triangles(obj):
    # Ensure the mesh is updated to handle modifications in edit mode
    obj.data.calc_loop_triangles()

    # Define the triangle data array
    triangle_data = []
    
    # Loop over the triangulated mesh
    for tri in obj.data.loop_triangles:
        # Indices of the triangle vertices
        vertices = tri.vertices

        # Append the triangle vertices to the triangle data array
        triangle_data.append(vertices[0])
        triangle_data.append(vertices[1])
        triangle_data.append(vertices[2])

    return triangle_data

def export_mesh_hull(obj):
    return 4

def export_attachments(obj):
    # Extract the object name that will be used as the attachment name
    name = obj.name

    # Extract mesh UVs
    uvs = export_mesh_uvs(obj)

    # Extract mesh vertices
    vertices = export_mesh_vertices(obj)

    # Extract mesh triangles
    triangles = export_mesh_triangles(obj)

    # Extract mesh hull
    hull = export_mesh_hull(obj)

    # Define the attachment structure
    attachment ={
        "type": "mesh",
        "uvs": uvs,
        "vertices": vertices,
        "triangles": triangles,
        "hull": hull
    }

    # Define the attachments structure
    attachments = {}
    attachments[name] = {}
    attachments[name][name] = attachment

    return attachments

# Operator
class BlenderSpineBoneExporter(bpy.types.Operator):
    bl_idname = "object.blender_spine_bone_exporter"
    bl_label = "Blender to Spine Bone Exporter"
    
    def execute(self, context):
        obj = bpy.context.object

        if obj and obj.type == 'MESH':
            # Define the skeleton structure
            skeleton = {
                "spine": "4.2"
            }

            # Export bones
            bones = export_bones(obj)

            # Export animations
            animations = export_animations(obj, bones)

            # Define the bone data structure
            bone_data = {
                "skeleton": skeleton,
                "bones": bones,
                "animations": animations
            }

            # Define the output file path (relative to the Blender file path)
            output_filepath = bpy.path.abspath("//bone_export.json")

            bpy.context.window_manager.clipboard = json.dumps(bone_data, indent=2)

            # Export the 2D vertex data to a JSON file
            with open(output_filepath, 'w') as f:
                json.dump(bone_data, f, indent=2)

            print(f"2D vertex data exported to: {output_filepath}")
        else:
            print("Selected object is not a mesh!")
            
            return {'CANCELLED'}
        
        return {'FINISHED'}
    
# Operator
class BlenderSpineMeshExporter(bpy.types.Operator):
    bl_idname = "object.blender_spine_mesh_exporter"
    bl_label = "Blender to Spine Mesh Exporter"
    
    def execute(self, context):
        obj = bpy.context.object

        if obj and obj.type == 'MESH':
            # Define the skeleton structure
            skeleton = {
                "spine": "4.2"
            }

            # Define the bones array
            bones = [
                {"name": "root", "x": 0, "y": 0}
            ]

            # Define the slots array
            slots = [
                { "name": "plane", "bone": "root", "attachment": "plane" }
            ]

            # Define the skins array
            skins = [
                {
                    "name": "default",
                    "attachments": export_attachments(obj),
                }
            ]

            # Define the mesh data structure
            mesh_data = {
                "skeleton": skeleton,
                "bones": bones,
                "slots": slots,
                "skins": skins,
            }

            # Define the output file path (relative to the Blender file path)
            output_filepath = bpy.path.abspath("//mesh_export.json")

            # Copy the JSON data to the clipboard
            bpy.context.window_manager.clipboard = json.dumps(mesh_data, indent=2)

            # Export the mesh data to a JSON file
            with open(output_filepath, 'w') as f:
                json.dump(mesh_data, f, indent=2)

            print(f"Mesh data exported to: {output_filepath}")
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
        layout.operator("object.blender_spine_mesh_exporter")

# Register
def register():
    bpy.utils.register_class(BlenderSpineBoneExporter)
    bpy.utils.register_class(BlenderSpineMeshExporter)
    bpy.utils.register_class(BlenderSpineExporter)

def unregister():
    bpy.utils.unregister_class(BlenderSpineBoneExporter)
    bpy.utils.unregister_class(BlenderSpineMeshExporter)
    bpy.utils.unregister_class(BlenderSpineExporter)

if __name__ == "__main__":
    register()