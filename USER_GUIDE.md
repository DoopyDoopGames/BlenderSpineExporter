# User Guide

This guide explains every setting of the Blender to Spine Exporter. To install the add-on, see the [README](README.md).

## Contents

- [How it works](#how-it-works)
- [Your first export](#your-first-export)
- [Where the settings are](#where-the-settings-are)
- [Export settings](#export-settings)
- [Actions](#actions)
- [Baked Shading](#baked-shading)
- [Directions](#directions)
- [Turntable](#turntable)
- [Turn and Axis](#turn-and-axis)
- [Output settings](#output-settings)
- [Object settings](#object-settings)
- [Advanced settings](#advanced-settings)
- [Textures](#textures)
- [Hiding objects during an animation](#hiding-objects-during-an-animation)
- [Name suffixes](#name-suffixes)
- [Recipes](#recipes)
- [Messages and what to do](#messages-and-what-to-do)
- [Troubleshooting](#troubleshooting)

## How it works

The add-on looks at your scene through the active camera, like a render. For each frame it works out where every piece lands in the picture, and it writes that as Spine bones and keys.

- **The camera matters.** Move it, and the export changes.
- **You choose what is exported.** An object is exported only when you give it an **Export As** mode.
- **The world origin is Spine's origin.** Whatever stands at (0, 0, 0) in Blender ends up at the skeleton's root.

## Your first export

1. Save the `.blend` file. The JSON file is written next to it.
2. Check that the scene has a camera and that the model is in its view.
3. In the 3D viewport, press **N** and open the **Spine** tab.
4. Select a mesh. Under **Active Object**, set **Export As** to **Mesh per Face**. Do this for each object you want.
5. If an armature animates the scene, pick it in **Rig**. Otherwise leave **Rig** empty.
6. Press **Export**.
7. In Spine, choose **Import Data** and pick the JSON file.

## Where the settings are

| Place | What you find there |
|---|---|
| 3D viewport, **N**, **Spine** tab | Everything |
| **Active Object**, inside the Spine tab | Settings of the selected object |
| **Actions**, inside the Spine tab | Which actions are exported. Shown when there is a rig |
| **Advanced**, inside the Spine tab | Setup pose, scale, sampling and file layout |
| **Object Properties > Spine Export** | The same object settings again |
| **File > Export > Spine (.json)** | Export with a file browser |

Scene settings and object settings are saved in the `.blend` file.

**Object settings apply to one object at a time.** To give several objects the same settings, use [Apply to Selected](#apply-to-selected).

---

## Export settings

### Rig

The armature that animates your scene. Default: empty.

| Rig | What is exported | Animations |
|---|---|---|
| An armature | Its children, their children and so on | One for each action ticked in [Actions](#actions) |
| Empty | Every object with an export mode | One, from the scene's start frame to its end frame, named after the scene |

With a rig, each animation is as long as its action and has the action's name. Objects that aren't children of the rig are left out.

If **Rig** is empty and an armature's name ends in `_rig`, that armature is used. The field shows its name.

### Include

What goes into the file. Default: **Everything**.

| Choice | Contents | Use it for |
|---|---|---|
| Everything | Bones, slots, skins, animations and textures | The first export, and whenever the model changes |
| Bones and Animations | No slots or skins | Updating bones without touching the artwork |
| Animations Only | Only animations | Adding or updating animations in an existing Spine skeleton |

**Animations Only** has to match the skeleton you already have. Export both with the same objects, camera, scale and [Setup Pose](#setup-pose).

### Spine Version

The version of Spine that will open the file: **4.2** or **4.3**. Default: **4.2**.

Choose 4.3 if you use it, or if you want the [Turntable](#turntable)'s control bone.

### Events

Turns named markers into Spine events, which your game can react to: footsteps, hits, sounds. Default: on.

| Rig | Which markers are used |
|---|---|
| An armature | The markers of each action, also called pose markers |
| Empty | The markers of the timeline, between the start and end frames |

**To add a marker to an action**

1. Open the **Dope Sheet** and switch it to **Action Editor**.
2. In the **Marker** menu, tick **Show Pose Markers**.
3. Go to the frame, then choose **Marker > Add Marker**.
4. Choose **Marker > Rename Marker** and type the event's name, for example `footstep`.

Markers with the same name become the same event, so `footstep` can be used many times.

These markers are left out: ones that still have the name Blender gave them (`F_12`), ones that switch the camera, and ones outside the animation.

---

## Actions

Shown when there is a rig. It lists the rig's actions, and only the ticked ones are exported. Default: all ticked.

Untick tests and old versions to keep them out of Spine. **All** and **None** tick or untick the whole list.

With [Directions](#directions) on, every ticked action becomes as many animations as there are directions.

---

## Baked Shading

Makes faces lighter or darker as they turn, by adding color keys to their Spine slots. Default: off.

It works best with **Mesh per Face** and **Image per Face**. A **Single Mesh** object gets one shade for the whole mesh, because Spine colors a slot as a whole.

Objects don't cast shadows on each other.

Use textures with flat colors. If light is already painted into a texture, it gets shaded twice.

### Light

The lamp that lights the model. Default: empty.

Leave it empty and the add-on uses the first of these that it finds:

1. The scene's first sun
2. Any other visible lamp
3. Light from the upper left of the picture

The lamp's direction and color count. Its strength doesn't. The lamp can move during the animation.

### Shadow Color

The color of faces that get no light. Default: dark gray.

- A lighter color gives softer shading.
- A slightly blue color often looks more natural than gray.
- White turns shadows off.

Faces in full light keep the texture's own color, tinted by the color of the lamp.

To leave one object out, see [Baked Shading on an object](#baked-shading-on-an-object).

---

## Directions

Exports each animation once for every direction the model can face. This is for isometric and top-down games. Default: off.

The angle is added to the animation's name: `walk_000`, `walk_045`, `walk_090`. `000` is the way the model faces in Blender. Seen from above, the angles go counterclockwise.

All directions are in one file and share the same bones, slots and textures. The light stays in place while the model turns, so baked shading is right from every side.

In your game, pick the animation whose angle is closest to the character's direction.

### Count

How many directions make a full turn. Default: **8**. Range: 2 to 32.

File size and export time grow with the number of directions.

---

## Turntable

Adds an animation called `turntable`, in which the model turns once all the way around. Default: off.

| Spine Version | What you get |
|---|---|
| 4.2 | The `turntable` animation |
| 4.3 | An orange bone called `turntable_control`, below the model, and the `turntable_spin` animation, which plays the full turn |

In Spine 4.3, rotate `turntable_control` and the model turns with it, degree for degree. You can key this bone in your own animations. It uses a slider, so your Spine license has to include sliders. Spine Essential doesn't.

- **To play the full turn in Spine 4.3,** use `turntable_spin`. The file also has a `turntable` animation, but don't play or delete that one: the control bone needs it, and the model stands still while it plays.
- **To move the model in Spine,** move the root bone. While the turntable is on, it overrides keys on the model's own bones.
- **Your Blender animations aren't affected.** The turntable is switched off inside them.
- **It turns a still pose,** the one from [Setup Pose](#setup-pose). For a moving model seen from several sides, use [Directions](#directions).

### Steps

How many angles are recorded in the full turn. Default: **72**, which is one every 5 degrees. Range: 8 to 720.

Raise it if the turn looks uneven on a large model. Lower it for a smaller file.

---

## Turn and Axis

These two settings appear when **Directions** or **Turntable** is on. Both features share them.

### Turn

The object that turns, together with its children. Default: empty.

Empty turns the rig. Without a rig, everything that is exported turns.

Pick an object to turn only part of the scene, for example a car but not the road. It turns around its own origin point. If nothing is picked and several separate objects turn together, they turn around the world origin.

### Axis

The world axis to turn around: **X**, **Y** or **Z**. Default: **Z**, which is vertical.

---

## Output settings

### Output

Where the JSON file goes. Default: empty, which writes it next to the `.blend` file.

- You can leave out `.json`.
- A path that ends in `/` or `\` is a folder. The file name then comes from **Skeleton Name**.
- A path that starts with `//` begins at the `.blend` file's folder.

### Skeleton Name

The file name, used when **Output** is empty or is a folder. Default: `skeleton`. The panel shows this field only while **Output** is empty.

### Export

Writes the file. If a file with that name exists, it is replaced.

The folder button beside it opens a file browser first. The path you choose there is kept in **Output**.

---

## Object settings

Select an object to see its settings under **Active Object**.

### Export As

How the object becomes part of the Spine skeleton. Default: **From Name Suffix**, which exports nothing unless the name has a [suffix](#name-suffixes).

**For meshes**

| Choice | Result in Spine | Good for |
|---|---|---|
| Don't Export | Nothing | Helpers and scenery |
| Single Mesh | One mesh in one slot | Flat or cloth-like shapes, such as flags, curtains and ground |
| Mesh per Face | One mesh and one slot for every face | Solid 3D objects |
| Image per Face | One image for every face, each on its own bone | Cards and signs that you want to edit in Spine as images |

Spine draws a slot as a whole. In a Single Mesh, faces can't be sorted in front of each other and back faces can't be hidden one by one. That's why solid objects need Mesh per Face.

**For empties**

| Choice | Result in Spine | Good for |
|---|---|---|
| Position Bone | One bone that follows the empty's position | Grouping objects, attaching effects |
| Plane Bone | Three bones that follow the empty's position, tilt and spin | Attaching artwork that has to lie flat on a 3D surface, such as a shadow or a selection ring |

Exported children of a Position Bone empty are attached to its bone. The Plane Bone to attach your artwork to is the one with the empty's own name. The bones ending in `_frame` and `_axes` support it.

Modifiers are included, as you see them in the viewport.

### Spine Name

The name used for this object's bones, slots and attachments. Default: empty, which uses the object's name. Two exported objects can't have the same name.

### Face Texture

For **Mesh per Face** and **Image per Face**. Default: **From UV Map**.

| Choice | Each face shows |
|---|---|
| From UV Map | The part of the image that the UV map gives it |
| Whole Image | The complete image, like a playing card. Four-sided faces only |

With **Image per Face**, the UV map also decides which way up the image is.

### Vertex Motion

How the vertices move in Spine. For **Single Mesh** and **Mesh per Face**. Default: **Bones**.

| Choice | How it works | Bones | Accuracy |
|---|---|---|---|
| Bones | A bone for every vertex | One per vertex | Exact with any camera |
| Deform | Keys that move the vertices directly | None | Exact with any camera |
| Rigid (Two Bones) | One bone for width and height, one for depth | Two per object, or one if it's flat | Exact with an orthographic camera |
| Skinned (Two Bones per Bone) | The same two bones for every Blender bone | Two per Blender bone | Exact with an orthographic camera |

**How to choose**

- **Bones** is simple and good for small meshes, or when you want to attach things to a vertex.
- **Deform** keeps the skeleton clean. Its files can be large, because each key stores all the vertices that moved.
- **Rigid** is for things that move, turn and scale but don't bend.
- **Skinned** is for meshes with an Armature modifier.

**More about Skinned**

- Meshes on the same armature share its bones. A bone called `arm.L` becomes `arm.L_axes` and `arm.L_depth`.
- The armature's name is added in front only if a bone's name is taken, or if you export several armatures.
- The bones aren't chained in Spine. Moving the upper arm doesn't carry the forearm, so do your animating in Blender.
- Preserve Volume, or a Subdivision modifier placed after the Armature modifier, makes it approximate.

**With a perspective camera,** Rigid and Skinned are approximate. The export names every object that is off by more than one pixel. The error is largest for big objects close to the camera. If it shows, switch those objects to Deform.

### Back Faces

What happens to faces that turn away from the camera. Default: **Auto**.

| Choice | Result |
|---|---|
| Auto | Hides them on closed meshes, and when a material has Backface Culling on. Otherwise they stay visible |
| Hide | Always hides them |
| Show | Never hides them |

The line below the setting tells you what happens to this object and why.

If an open shape, such as a cup or a sleeve, loses its inside, choose **Show**.

### Baked Shading on an object

Shown when the scene's [Baked Shading](#baked-shading) is on. Default: on.

Untick it for things that shouldn't get darker, such as fire, smoke, lamps and sky.

### Apply to Selected

Copies the active object's settings to the other selected objects. The button appears when more than one object of the same type is selected, and it shows how many objects will change.

1. Select all the objects, and select the one with the right settings last.
2. Press **Apply to Selected**.

It copies everything except **Spine Name**. Meshes only change meshes, and empties only change empties.

---

## Advanced settings

### Setup Pose

The pose the skeleton has in Spine's setup mode. All animation keys are relative to it. Default: **Rest Pose**.

| Choice | Pose | Good to know |
|---|---|---|
| Rest Pose | The rig at rest, everything else at the scene's start frame | The same on every export, so **Animations Only** always fits |
| Current Frame | What the viewport shows now | Stay on the same frame and pose when you export **Animations Only** later |

If the model is off screen at the start frame, use **Current Frame** on a frame where you can see it.

Keyed custom properties on the rig, such as an IK/FK switch, aren't reset by **Rest Pose**. Set them the same way before each export.

### Scale

How large the export is. Default: **250**.

The number is the pixels in half the height of the camera's view, so 250 makes the whole view 500 pixels tall. For a 1080 pixel tall view, use 540.

Changing it changes every bone and key, so export **Everything** again afterwards.

### Sample Every

How often the animation is recorded, in frames. Default: **1**.

| Value | What happens |
|---|---|
| 1 | Every frame is checked, and keys that aren't needed are left out. Best in most cases |
| 2 or more | One key on every second frame, every third frame and so on, plus the last one. No keys are left out |

A higher number exports faster but can miss quick movements.

### Depth Tolerance

How much closer to the camera a piece has to get before it moves in front of another. Default: **0.01 m**.

- Raise it if pieces at nearly the same depth flicker in front of each other.
- Lower it if thin layers appear in the wrong order.

### Readable File

Writes the JSON with line breaks and indents. Default: off.

Turn it on if you want to read the file or compare two versions of it. Spine doesn't need it, and it makes the file more than twice as large.

---

## Textures

The add-on takes the image connected to the material's **Base Color**. If there isn't one, it takes any image in the material.

- **Images are copied** into an `images` folder next to the JSON file. Images packed into the `.blend` file work too.
- **An image is copied again only if the original is newer.** A packed image isn't replaced once it's there. If you change one, delete the old copy in `images`.
- **Two images with the same file name** get their folder's name in front, for example `wood_diffuse` and `stone_diffuse`.
- **Without an image,** faces get a plain placeholder in the object's viewport color, or in a set of bright colors.

Materials without an image, such as procedural ones, have to be baked to a texture first.

## Hiding objects during an animation

Key **Disable in Viewports** or **Disable in Renders** on an object. The object then appears and disappears in Spine at the same frames.

An object that is hidden in the viewport and has no such keys isn't exported.

## Name suffixes

Older files chose the export mode with the object's name. This still works while **Export As** is **From Name Suffix**.

| Name ends in | Same as |
|---|---|
| `_mesh` | Single Mesh |
| `_meshes` | Mesh per Face |
| `_images` | Image per Face |
| `_extra` | Position Bone |
| `_transforms` | Plane Bone |
| `_rig`, on an armature | Picked in **Rig** |

While a suffix is used, **Spine Name**, **Face Texture** and **Vertex Motion** can't be changed.

### Convert Name Suffixes

This button appears when children of the rig still use suffixes. It turns them into normal settings. The objects keep their names and the export stays the same.

Children without a suffix are set to **Don't Export**.

---

## Recipes

### A vehicle or prop

1. Set one part to **Mesh per Face** and **Rigid**, then use **Apply to Selected** for the rest.
2. Use an orthographic camera if you can.
3. Turn on **Baked Shading**.

### An animated character for an isometric game

1. Pick the armature in **Rig**.
2. Set one mesh to **Mesh per Face** and **Skinned**, then use **Apply to Selected** for the rest.
3. Use an orthographic camera that looks down at the angle of your game.
4. Turn on **Directions** with a **Count** of 8.
5. Turn on **Baked Shading**.
6. In **Actions**, untick what the game doesn't need.
7. Add markers for footsteps.

See `demo/walker_directions.blend`.

### A model to turn by hand in Spine

1. Set **Spine Version** to **4.3**.
2. Turn on **Turntable**.
3. In Spine, rotate `turntable_control`.

See `demo/biplane_turntable.blend`.

### Cloth

1. Set the mesh to **Single Mesh** and **Deform**.
2. Bake the simulation in Blender before you export.

See `demo/flag.blend`.

### New animations for an existing skeleton

1. Keep **Setup Pose** on **Rest Pose** for every export.
2. Set **Include** to **Animations Only**.
3. Export, then import the file into the existing skeleton in Spine.

---

## Messages and what to do

| Message | What to do |
|---|---|
| Nothing to export | Set **Export As** on your objects. With a rig, check that they are its children and aren't hidden |
| The scene has no active camera | Add a camera, or pick one in **Scene Properties > Camera** |
| Save the .blend file or choose an absolute output path | Save the file, or set **Output** to a full path |
| Leave NLA tweak mode before exporting | Press **Tab** in the NLA editor |
| Objects share a Spine name | Give one of them another **Spine Name** |
| ... has a different number of vertices or faces | Turn off the modifier that adds or removes geometry over time, such as Build, or don't export the object |
| Two-bone motion is not exact for ... | The file was written. If the error shows, switch those objects to **Deform** |
| ... is set to Skinned, but it has no Armature modifier | Add the modifier, or choose another **Vertex Motion** |
| The camera would turn too | Pick an object in **Turn** that the camera isn't a child of |
| Nothing that is exported belongs to ... | Pick an object in **Turn** that is exported or has exported children |
| ... can't be turned, because a constraint or a driver holds it | Parent it to an empty and pick the empty in **Turn** |

## Troubleshooting

**A new feature is missing after an update.** Blender still runs the old copy. Install the new package and restart Blender.

**The model stands still when `turntable` plays.** In Spine 4.3, play `turntable_spin` instead.

**The turntable bone is missing.** Check that **Spine Version** is 4.3 and that **Turntable** is on.

**There are too many bones.** Vertex Motion is set per object, and the default makes a bone for every vertex. Switch the objects to Rigid, Skinned or Deform. **Apply to Selected** does many at once.

**An event is missing.** With a rig, only markers inside the action count, not the ones on the timeline. The marker also needs a name of its own.

**The file is too big.** Try these in order:

1. Untick actions you don't need.
2. Switch objects from Bones or Deform to Rigid or Skinned.
3. Use fewer faces. Each face is a slot, and each slot adds draw order keys.
4. Use fewer directions.
5. Check that **Readable File** is off.

**Faces appear in the wrong order.** Pieces are sorted by the middle of each face, so very long faces and objects that pass through each other cause mistakes. Cut long faces into shorter ones, or split the objects.

**The texture looks bent in perspective.** Spine stretches textures without perspective. Divide large faces into smaller ones.

**New animations don't line up with the old skeleton.** The two exports used different setup poses. Export **Everything** once, then use **Rest Pose**.

**The whole model looks too dark.** Make **Shadow Color** lighter, move the lamp toward the camera's side, or check that the texture has no light painted into it.
