from . import calculation

#region Constants

INTERNAL_ATTACHMENT_KEYS = ("attachment_point", "bone_name")

ANGLE_PRECISION = 4
SCALE_PRECISION = 6

KEY_DEFAULTS_BY_TIMELINE = {
    "translate": { "x": 0, "y": 0 },
    "rotate": { "value": 0 },
    "shear": { "x": 0, "y": 0 },
    "scale": { "x": 1, "y": 1 },
}

KEY_PRECISION_BY_TIMELINE = {
    "translate": calculation.PIXEL_PRECISION,
    "rotate": ANGLE_PRECISION,
    "shear": ANGLE_PRECISION,
    "scale": SCALE_PRECISION,
}

BONE_PRECISIONS = {
    "rotation": ANGLE_PRECISION,
    "shearX": ANGLE_PRECISION,
    "shearY": ANGLE_PRECISION,
    "scaleX": SCALE_PRECISION,
    "scaleY": SCALE_PRECISION,
}

#endregion

#region Bones

def round_bone(bone):
    return { key: round(value, BONE_PRECISIONS[key]) if key in BONE_PRECISIONS else value for key, value in bone.items() }

#endregion

#region Keys

def compact_key(key, defaults, precision):
    compacted_key = {}
    for channel, value in key.items():
        is_time = channel == "time"
        rounded_value = value if is_time else round(value, precision)
        if is_time or rounded_value != defaults[channel]:
            compacted_key[channel] = rounded_value
    return compacted_key

def compact_timeline(timeline_name, keys):
    defaults = KEY_DEFAULTS_BY_TIMELINE[timeline_name]
    precision = KEY_PRECISION_BY_TIMELINE[timeline_name]
    return [compact_key(key, defaults, precision) for key in keys]

def compact_bone_animation(bone_animation):
    return { timeline_name: compact_timeline(timeline_name, keys) for timeline_name, keys in bone_animation.items() }

def compact_animation(animation):
    bones = { bone_name: compact_bone_animation(bone_animation) for bone_name, bone_animation in animation["bones"].items() }
    return dict(animation, bones=bones)

def compact_animations(animations):
    return { name: compact_animation(animation) for name, animation in animations.items() }

#endregion

#region Skins

def compact_attachment(attachment):
    return { key: value for key, value in attachment.items() if key not in INTERNAL_ATTACHMENT_KEYS }

def compact_skin(skin):
    attachments = { slot_name: { name: compact_attachment(attachment) for name, attachment in slot_attachments.items() } for slot_name, slot_attachments in skin["attachments"].items() }
    return dict(skin, attachments=attachments)

def compact_skins(skins):
    return [compact_skin(skin) for skin in skins]

#endregion
