import importlib
from . import spine_attachment

importlib.reload(spine_attachment)

def export_spine_skins(context, bones_by_name):
    skins = []
    skin = export_spine_skin(context, "default", bones_by_name)
    skins.append(skin)
    return skins

def export_spine_skin(context, skin, bones_by_name):
    attachments = spine_attachment.export_spine_attachments(context, bones_by_name)
    return {
        "name": skin,
        "attachments": attachments
    }
