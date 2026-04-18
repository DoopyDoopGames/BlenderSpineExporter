def export_spine_slots(skins):
    slots = []
    meshes = skins[0]["attachments"]
    for mesh_name in meshes.keys():
        slot = build_spine_slot_data(mesh_name)
        slots.append(slot)
    return slots

def build_spine_slot_data(name):
    return {
        "name": name,
        "bone": "root",
        "attachment": "plane"
    }
