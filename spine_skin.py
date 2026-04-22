import importlib
from . import spine_attachment

importlib.reload(spine_attachment)

def export_spine_skins(objects, bones, bones_by_name):
    skins = []
    skin = export_spine_skin(objects, bones, "default", bones_by_name)
    skins.append(skin)
    return skins

def export_spine_skin(objects, bones, skin, bones_by_name):
    attachments = spine_attachment.export_spine_attachments(objects, bones, bones_by_name)
    return {
        "name": skin,
        "attachments": attachments
    }
