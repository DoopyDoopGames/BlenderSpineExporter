# Blender to Spine Exporter

A Blender add-on that turns 3D scenes into [Spine](https://esotericsoftware.com) skeletons. It looks at your model through the scene camera and writes a Spine JSON file that moves the same way in 2D.

You model and animate in Blender. In Spine, or in your game, you get ordinary bones, meshes and animations.

![A walking character exported in eight directions](docs/images/directions_preview.png)

## What it does

- **Exports meshes, image cards and empties** as Spine meshes, regions and bones.
- **Follows the camera**, orthographic or perspective, including draw order and hidden back faces.
- **Exports the actions you choose** as separate Spine animations.
- **Turns markers into Spine events,** for footsteps, hits and sounds.
- **Keeps skeletons small.** A rigid object needs two Spine bones, however detailed it is. A character needs two per Blender bone.
- **Bakes shading**, so faces get darker as they turn away from the light.
- **Exports in 8 directions** for isometric and top-down games.
- **Makes a turntable.** In Spine 4.3, one control bone turns the whole model by hand.
- **Drops keys it doesn't need** and copies the textures next to the JSON file.

## Requirements

- Blender 4.2 or newer
- Spine 4.2 or 4.3

The turntable's control bone needs Spine 4.3 and a license that includes sliders. Spine Essential doesn't.

## Install

1. Build the add-on package. Run this in the project folder:

   ```
   blender --command extension build
   ```

   It creates `blender_to_spine_exporter-0.0.1.zip`. If `blender` isn't found, use the full path to the Blender program.
2. In Blender, open **Edit > Preferences > Get Extensions**.
3. Open the menu in the top right corner, choose **Install from Disk** and pick the zip file.

**To update,** build and install again, then restart Blender. Blender uses its own copy of the add-on, so changing files in the project folder isn't enough.

## Quick start

1. Save your `.blend` file and check that the scene has a camera.
2. In the 3D viewport, press **N** and open the **Spine** tab.
3. Select a mesh and set **Export As** to **Mesh per Face**.
4. If an armature animates your scene, pick it in **Rig**.
5. Press **Export**. The JSON file appears next to your `.blend` file, with the textures in an `images` folder.
6. In Spine, choose **Import Data** and pick the JSON file.

The [User Guide](USER_GUIDE.md) explains every setting.

## Which settings should I use?

| You have | Export As | Vertex Motion |
|---|---|---|
| A vehicle, prop or building that doesn't bend | Mesh per Face | Rigid |
| A character or creature with an armature | Mesh per Face | Skinned |
| Cloth, flags or shape keys | Single Mesh or Mesh per Face | Deform |
| A large object close to a perspective camera | Mesh per Face | Deform |
| Cards, signs or sprites in 3D | Image per Face | |
| A point to attach things to | Position Bone, on an empty | |

## Examples

**Baked shading.** Top: light painted into the texture. Bottom: shading that follows the plane as it turns.

![A biplane before and after baked shading](docs/images/baked_shading_comparison.png)

**Turntable.** One bone in Spine turns the model.

![A biplane posed at six angles with one control bone](docs/images/turntable_preview.png)

### Demo files

All of these are in the `demo` folder.

| File | Shows |
|---|---|
| `walker_directions.blend` | Skinned character, 8 directions, baked shading |
| `biplane_turntable.blend` | Turntable with a control bone (Spine 4.3) |
| `biplane_shaded.blend` | Baked shading |
| `biplane_bones.blend`, `biplane_deform.blend`, `biplane_rigid.blend` | The same flight with three kinds of Vertex Motion |
| `biplane.blend` | The original biplane scene |
| `windmill.blend` | A rig with one action, and still scenery around it |
| `curtain.blend`, `flag.blend` | Cloth |
| `flythrough.blend` | Many cubes seen by a perspective camera |
| `cube_images.blend`, `plane_images.blend` | Image per Face |
| `cube_meshes.blend`, `cube_meshes_perspective.blend`, `plane_meshes.blend` | Mesh per Face |
| `cube_empty.blend`, `cube_transforms.blend` | Position Bone and Plane Bone |

## Limits

- **Intersecting objects can't be sorted exactly.** Spine draws whole pieces in order, so split objects that pass through each other.
- **Two-bone motion is approximate in perspective.** The export tells you which objects are off, and by how many pixels.
- **A mesh can't gain or lose vertices while it's animated.**
- **Only textures are exported from materials.** Procedural materials, reflections and cast shadows aren't.
- **Only meshes and empties are exported.** Convert curves and text to meshes first.

## Project structure

The core logic is written as small pure functions. Reading the scene, changing it and writing files happen at the edges.

| Files | Role |
|---|---|
| `__init__.py`, `spine_settings.py` | Panels, operators and settings |
| `spine_export.py`, `export_context.py` | The export from start to finish |
| `mesh_topology.py`, `projection.py`, `calculation.py` | Reading meshes, projecting to the camera, math |
| `spine_bone.py`, `spine_slot.py`, `spine_skin.py`, `spine_attachment.py`, `spine_mesh.py`, `spine_image.py`, `spine_skeleton.py` | The parts of a Spine skeleton |
| `spine_animation.py`, `spine_event.py` | Keys, sampling, draw order over time and events |
| `spine_rigid.py`, `spine_skinned.py` | Two-bone motion for objects and characters |
| `spine_shading.py` | Baked shading |
| `spine_turning.py`, `spine_turntable.py` | Directions and turntable |
| `spine_material.py`, `image_files.py` | Textures |
| `spine_utilities.py`, `utilities.py` | Shared helpers |

## License

GPL-3.0-or-later. This project isn't made or endorsed by Esoteric Software, the makers of Spine.
