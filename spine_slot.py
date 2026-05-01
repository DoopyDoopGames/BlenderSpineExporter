def export_spine_slots(draw_order, slots_by_bone):
    slots = []
    for bone_name in draw_order:
        slot_name = slots_by_bone.get(bone_name)
        if slot_name:
            slot = build_spine_slot_data(slot_name, bone_name)
            slots.append(slot)
    return slots

def build_spine_slot_data(name, bone_name):
    return {
        "name": name,
        "bone": bone_name if bone_name is not None else "root",
        "attachment": "plane"
    }
