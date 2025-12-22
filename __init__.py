bl_info = {
    "name": "Blend Shape Tools",
    "author": "ntExist",
    "version": (0, 3, 0),
    "blender": (5, 0, 0),
    "location": "View3D > N Panel > BST",
    "description": "Blend Shape Tools",
    "wiki_url": "https://github.com/ntExistGit/BlendShapeTools.git",
    "category": "Object",
}

from . import blend_shape_transfer
from . import blend_shape_overlay

def register():
    blend_shape_transfer.register()
    blend_shape_overlay.register()

def unregister():
    blend_shape_transfer.unregister()
    blend_shape_overlay.unregister()
