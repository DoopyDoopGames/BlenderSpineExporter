import os
import bpy
from . import image_files

#region Constants

BASE_COLOR_SOCKET = "Base Color"
PLACEHOLDER_PALETTE = ("e8575aff", "f2a541ff", "f4d35eff", "4fb286ff", "3a86ffff", "9b5de5ff")
WHITE = (1.0, 1.0, 1.0, 1.0)

#endregion

#region Materials

def resolve_polygon_material(geometry, polygon):
    material_slots = geometry.material_slots
    has_slot = polygon.material_index < len(material_slots)
    return material_slots[polygon.material_index].material if has_slot else None

def resolve_object_material(geometry, polygons):
    return resolve_polygon_material(geometry, polygons[0]) if len(polygons) > 0 else None

def is_backface_culled(material):
    return material is not None and material.use_backface_culling

def is_any_material_backface_culled(geometry):
    return any(is_backface_culled(material_slot.material) for material_slot in geometry.material_slots)

#endregion

#region Images

def find_base_color_image_node(nodes):
    image_nodes = []
    for node in nodes:
        base_color = node.inputs.get(BASE_COLOR_SOCKET)
        links = base_color.links if base_color is not None else []
        image_nodes.extend(link.from_node for link in links if link.from_node.type == 'TEX_IMAGE' and link.from_node.image)
    return image_nodes[0] if image_nodes else None

def find_any_image_node(nodes):
    image_nodes = [node for node in nodes if node.type == 'TEX_IMAGE' and node.image]
    return image_nodes[0] if image_nodes else None

def find_material_image(material):
    nodes = material.node_tree.nodes if material is not None and material.node_tree is not None else []
    base_color_node = find_base_color_image_node(nodes)
    image_node = base_color_node if base_color_node is not None else find_any_image_node(nodes)
    return image_node.image if image_node is not None else None

def resolve_image_stem(image):
    file_name = os.path.basename(image.filepath.replace("\\", "/")) if image.filepath else image.name
    image_path, _ = os.path.splitext(file_name)
    return image_path

def resolve_material_image_path(material, image_names):
    image = find_material_image(material)
    return image_names[image] if image is not None else None

def resolve_image_source(image):
    source_path = bpy.path.abspath(image.filepath, library=image.library) if image.filepath else ""
    has_file = bool(source_path) and os.path.isfile(source_path)
    packed_content = image.packed_file.data if image.packed_file is not None else None
    return (source_path, None) if has_file else (None, packed_content)

def resolve_image_file_name(image, source_path, image_names):
    _, source_extension = os.path.splitext(source_path) if source_path else ("", ".png")
    return image_names[image] + (source_extension or ".png")

def describe_image(image):
    source_path, _ = resolve_image_source(image)
    folder_path = os.path.dirname(image.filepath.replace("\\", "/").rstrip("/"))
    folder_name = os.path.basename(folder_path)
    source_key = os.path.normcase(os.path.realpath(source_path)) if source_path is not None else image.name_full
    stem = resolve_image_stem(image)
    return image_files.ImageDescription(source_key, stem, folder_name)

def resolve_image_names(images):
    descriptions = { image: describe_image(image) for image in images }
    names_by_source = image_files.assign_unique_names(descriptions.values())
    return { image: names_by_source[description.source_key] for image, description in descriptions.items() }

def collect_used_materials(geometries):
    materials = []
    for geometry in geometries:
        for material_slot in getattr(geometry, "material_slots", []):
            if material_slot.material is not None and material_slot.material not in materials:
                materials.append(material_slot.material)
    return materials

def collect_material_images(geometries):
    materials = collect_used_materials(geometries)
    images = []
    for material in materials:
        image = find_material_image(material)
        if image is not None and image not in images:
            images.append(image)
    return images

#endregion

#region Placeholder Colors

def format_color(color):
    channels = [max(0, min(255, round(channel * 255))) for channel in color]
    return "".join(f"{channel:02x}" for channel in channels)

def resolve_placeholder_color(geometry, face_index):
    object_color = tuple(geometry.color)
    has_object_color = any(abs(channel - white) > 1e-6 for channel, white in zip(object_color, WHITE))
    palette_color = PLACEHOLDER_PALETTE[face_index % len(PLACEHOLDER_PALETTE)]
    return format_color(object_color) if has_object_color else palette_color

#endregion
