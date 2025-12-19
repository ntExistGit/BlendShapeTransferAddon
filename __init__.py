bl_info = {
    "name": "Blend Shape Transfer",
    "author": "ntExist",
    "version": (0, 3, 0),
    "blender": (5, 0, 0),
    "location": "View3D > N Panel > BST",
    "description": "Transfer selected shape keys between meshes with identical vertex order",
    "wiki_url": "https://github.com/ntExistGit/BlendShapeTransferAddon.git",
    "category": "Object",
}

import bpy

class BST_ShapeItem(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty()
    enabled: bpy.props.BoolProperty(default=True)

def bst_scene_properties():
    bpy.types.Scene.bst_source_object = bpy.props.PointerProperty(
        name="Source",
        description="Mesh with shape keys to copy from",
        type=bpy.types.Object
    )

    bpy.types.Scene.bst_target_object = bpy.props.PointerProperty(
        name="Target",
        description="Mesh to receive shape keys",
        type=bpy.types.Object
    )

    bpy.types.Scene.bst_shape_items = bpy.props.CollectionProperty(
        type=BST_ShapeItem
    )

    bpy.types.Scene.bst_shape_index = bpy.props.IntProperty(default=0)


def bst_clear_scene_properties():
    del bpy.types.Scene.bst_source_object
    del bpy.types.Scene.bst_target_object
    del bpy.types.Scene.bst_shape_items
    del bpy.types.Scene.bst_shape_index

def bst_validate_objects(source, target, operator):
    if not source:
        operator.report({'ERROR'}, "Source object is not set")
        return False

    if not target:
        operator.report({'ERROR'}, "Target object is not set")
        return False

    if source == target:
        operator.report({'ERROR'}, "Source and Target must be different objects")
        return False

    if source.type != 'MESH' or target.type != 'MESH':
        operator.report({'ERROR'}, "Both objects must be meshes")
        return False

    if not source.data.shape_keys:
        operator.report({'ERROR'}, "Source mesh has no shape keys")
        return False

    if len(source.data.vertices) != len(target.data.vertices):
        operator.report({'ERROR'}, "Vertex count does not match")
        return False

    return True

def bst_ensure_basis(target):
    if not target.data.shape_keys:
        target.shape_key_add(name="Basis", from_mix=False)


def bst_get_or_create_shape_key(target, name):
    keys = target.data.shape_keys.key_blocks
    if name in keys:
        return keys[name]
    return target.shape_key_add(name=name, from_mix=False)


def bst_copy_shape_vertices(source_key, target_key):
    for i in range(len(source_key.data)):
        target_key.data[i].co = source_key.data[i].co

class BST_OT_refresh_shapes(bpy.types.Operator):
    bl_idname = "bst.refresh_shapes"
    bl_label = "Refresh List"
    bl_description = "Refresh the list of shape keys"

    def execute(self, context):
        scene = context.scene
        source = scene.bst_source_object

        scene.bst_shape_items.clear()

        if not source or source.type != 'MESH':
            return {'FINISHED'}

        if not source.data.shape_keys:
            return {'FINISHED'}

        for key in source.data.shape_keys.key_blocks:
            if key.name == "Basis":
                continue

            item = scene.bst_shape_items.add()
            item.name = key.name
            item.enabled = True

        return {'FINISHED'}


class BST_OT_select_all_shapes(bpy.types.Operator):
    bl_idname = "bst.select_all_shapes"
    bl_label = "Select / Deselect All Shapes"

    value: bpy.props.BoolProperty(default=True)

    def execute(self, context):
        for item in context.scene.bst_shape_items:
            item.enabled = self.value
        return {'FINISHED'}


class BST_OT_transfer_shapes(bpy.types.Operator):
    bl_idname = "object.bst_transfer_shapes"
    bl_label = "Transfer Shape Keys"
    bl_description = "Transfer selected shape keys from Source to Target"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        source = scene.bst_source_object
        target = scene.bst_target_object

        if not bst_validate_objects(source, target, self):
            return {'CANCELLED'}

        bst_ensure_basis(target)

        source_keys = source.data.shape_keys.key_blocks
        transferred = 0

        for item in scene.bst_shape_items:
            if not item.enabled:
                continue

            if item.name not in source_keys:
                continue

            source_key = source_keys[item.name]
            target_key = bst_get_or_create_shape_key(target, item.name)

            bst_copy_shape_vertices(source_key, target_key)
            transferred += 1

        self.report({'INFO'}, f"BST: Transferred {transferred} shape keys")
        return {'FINISHED'}

class BST_UL_shape_list(bpy.types.UIList):
    def draw_item(
        self, context, layout, data, item, icon,
        active_data, active_propname, index
    ):
        row = layout.row(align=True)
        row.prop(item, "enabled", text="")
        row.label(text=item.name)

class BST_PT_main_panel(bpy.types.Panel):
    bl_label = "Blend Shape Transfer"
    bl_idname = "BST_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'BST'

    def draw(self, context):
        layout = self.layout
        scene = context.scene

        layout.label(text="Objects")
        layout.prop(scene, "bst_source_object")
        layout.prop(scene, "bst_target_object")

        layout.separator()

        row = layout.row(align=True)
        row.operator("bst.refresh_shapes", text="", icon='FILE_REFRESH')
        row.operator("bst.select_all_shapes", text="Select All").value = True
        row.operator("bst.select_all_shapes", text="Deselect All").value = False

        layout.template_list(
            "BST_UL_shape_list",
            "",
            scene,
            "bst_shape_items",
            scene,
            "bst_shape_index",
            rows=6
        )

        layout.separator()
        layout.operator("object.bst_transfer_shapes", icon='SHAPEKEY_DATA')

classes = (
    BST_ShapeItem,
    BST_OT_refresh_shapes,
    BST_OT_select_all_shapes,
    BST_OT_transfer_shapes,
    BST_UL_shape_list,
    BST_PT_main_panel,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bst_scene_properties()


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    bst_clear_scene_properties()
