def export_spine_slots(skins):
    slots = []
    attachments = skins[0]["attachments"]
    for _, (attachment_name, attachment) in enumerate(attachments.items()):
        _, attachment_data = next(iter(attachment.items()))
        bone_name = attachment_data["bone_name"]
        slot = build_spine_slot_data(attachment_name, bone_name)
        slots.append(slot)
    return slots

def build_spine_slot_data(name, bone_name):
    return {
        "name": name,
        "bone": bone_name if bone_name is not None else "root",
        "attachment": "plane"
    }
