import os
import shutil
import struct
import zlib
from collections import namedtuple

#region Types

ImageFile = namedtuple("ImageFile", [
    "file_name",
    "source_path",
    "content"
])

ImageDescription = namedtuple("ImageDescription", [""
    "source_key",
    "stem",
    "folder_name"
])

#endregion

#region Constants

IMAGES_FOLDER = "images"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

PLACEHOLDER_SIZE = 64
PLACEHOLDER_BORDER = 3
PLACEHOLDER_FILL = (255, 255, 255, 255)
PLACEHOLDER_EDGE = (190, 190, 190, 255)

#endregion

#region Names

def find_free_name(name, used_names):
    free_name = name
    suffix = 2
    while free_name.lower() in used_names:
        free_name = f"{name}_{suffix}"
        suffix += 1
    return free_name

def count_stems(descriptions):
    stem_counts = {}
    for description in descriptions:
        stem = description.stem.lower()
        stem_counts[stem] = stem_counts.get(stem, 0) + 1
    return stem_counts

def assign_unique_names(descriptions):
    descriptions_by_source = { description.source_key: description for description in descriptions }
    unique_descriptions = sorted(descriptions_by_source.values(), key=lambda description: description.source_key)
    stem_counts = count_stems(unique_descriptions)
    distinct = [description for description in unique_descriptions if stem_counts[description.stem.lower()] == 1]
    colliding = [description for description in unique_descriptions if stem_counts[description.stem.lower()] > 1]
    names_by_source = { description.source_key: description.stem for description in distinct }
    used_names = { name.lower() for name in names_by_source.values() }
    for description in colliding:
        prefixed_name = f"{description.folder_name}_{description.stem}" if description.folder_name else description.stem
        name = find_free_name(prefixed_name, used_names)
        names_by_source[description.source_key] = name
        used_names.add(name.lower())
    return names_by_source

#endregion

#region Placeholder

def build_placeholder_row(row_index):
    is_edge_row = row_index < PLACEHOLDER_BORDER or row_index >= PLACEHOLDER_SIZE - PLACEHOLDER_BORDER
    pixels = []
    for column_index in range(PLACEHOLDER_SIZE):
        is_edge_column = column_index < PLACEHOLDER_BORDER or column_index >= PLACEHOLDER_SIZE - PLACEHOLDER_BORDER
        pixel = PLACEHOLDER_EDGE if is_edge_row or is_edge_column else PLACEHOLDER_FILL
        pixels.extend(pixel)
    return bytes(pixels)

def build_png_chunk(tag, data):
    length = struct.pack(">I", len(data))
    checksum = zlib.crc32(tag + data) & 0xFFFFFFFF
    packed_checksum = struct.pack(">I", checksum)
    return length + tag + data + packed_checksum

def encode_png(width, height, rows):
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    raw_data = b"".join(b"\x00" + row for row in rows)
    compressed_data = zlib.compress(raw_data)
    header_chunk = build_png_chunk(b"IHDR", header)
    data_chunk = build_png_chunk(b"IDAT", compressed_data)
    end_chunk = build_png_chunk(b"IEND", b"")
    return PNG_SIGNATURE + header_chunk + data_chunk + end_chunk

def build_placeholder_png():
    rows = [build_placeholder_row(row_index) for row_index in range(PLACEHOLDER_SIZE)]
    return encode_png(PLACEHOLDER_SIZE, PLACEHOLDER_SIZE, rows)

#endregion

#region Writing

def is_copy_needed(source_path, destination_path):
    destination_exists = os.path.exists(destination_path)
    is_source_newer = destination_exists and os.path.getmtime(source_path) > os.path.getmtime(destination_path)
    return not destination_exists or is_source_newer

def write_image_file(images_directory, image_file):
    destination_path = os.path.join(images_directory, image_file.file_name)
    if image_file.source_path is not None and is_copy_needed(image_file.source_path, destination_path):
        shutil.copyfile(image_file.source_path, destination_path)
    elif image_file.content is not None and not os.path.exists(destination_path):
        with open(destination_path, "wb") as file:
            file.write(image_file.content)

def write_image_files(output_filepath, image_files):
    output_directory = os.path.dirname(output_filepath)
    images_directory = os.path.join(output_directory, IMAGES_FOLDER)
    if image_files:
        os.makedirs(images_directory, exist_ok=True)
    for image_file in image_files:
        write_image_file(images_directory, image_file)

#endregion
