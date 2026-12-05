DEFAULT_ATTACHMENT_NAME = "plane"

def export_spine_slots(draw_order, slots_by_attachment_point, skins, visibility_by_attachment_point, colors_by_attachment_point):
    slots = []
    for attachment_point in draw_order:
        slot_name = slots_by_attachment_point.get(attachment_point)
        if slot_name:
            bone_name = None
            attachments = skins[0]["attachments"]
            for _, attachment in attachments.items():
                for _, attachment_data in attachment.items():
                    if attachment_data.get("attachment_point") == attachment_point:
                        bone_name = attachment_data.get("bone_name")
            is_visible = visibility_by_attachment_point.get(attachment_point, True)
            color = colors_by_attachment_point.get(attachment_point)
            slot = build_spine_slot_data(slot_name, bone_name, is_visible, color)
            slots.append(slot)
    return slots

def build_spine_slot_data(name, bone_name, is_visible, color):
    slot = {
        "name": name,
        "bone": bone_name if bone_name is not None else "root",
    }
    if color is not None:
        slot["color"] = color
    if is_visible:
        slot["attachment"] = DEFAULT_ATTACHMENT_NAME
    return slot
