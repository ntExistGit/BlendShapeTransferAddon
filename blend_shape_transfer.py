import bpy

class BST_ShapeItem(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty()
    enabled: bpy.props.BoolProperty(default=True)

def bst_auto_refresh(self, context):
    try:
        bpy.ops.bst.refresh_shapes()
    except RuntimeError:
        pass

def bst_scene_properties():
    bpy.types.Scene.bst_source_object = bpy.props.PointerProperty(
        name="Source",
        description="Source mesh with shape keys",
        type=bpy.types.Object,
        update=bst_auto_refresh
    )

    bpy.types.Scene.bst_target_object = bpy.props.PointerProperty(
        name="Target",
        description="Target mesh",
        type=bpy.types.Object
    )

    bpy.types.Scene.bst_shape_items = bpy.props.CollectionProperty(
        type=BST_ShapeItem
    )

    bpy.types.Scene.bst_shape_index = bpy.props.IntProperty(default=0)

    bpy.types.Scene.bst_skip_existing = bpy.props.BoolProperty(
        name="Skip Existing",
        default=True
    )

    bpy.types.Scene.bst_overwrite_existing = bpy.props.BoolProperty(
        name="Overwrite Existing",
        default=False
    )

    bpy.types.Scene.bst_add_prefix = bpy.props.BoolProperty()
    bpy.types.Scene.bst_add_suffix = bpy.props.BoolProperty()
    bpy.types.Scene.bst_remove_prefix = bpy.props.BoolProperty()
    bpy.types.Scene.bst_remove_suffix = bpy.props.BoolProperty()

    bpy.types.Scene.bst_prefix_value = bpy.props.StringProperty()
    bpy.types.Scene.bst_suffix_value = bpy.props.StringProperty()
    bpy.types.Scene.bst_remove_prefix_value = bpy.props.StringProperty()
    bpy.types.Scene.bst_remove_suffix_value = bpy.props.StringProperty()

def bst_clear_scene_properties():
    for prop in (
        "bst_source_object", "bst_target_object",
        "bst_shape_items", "bst_shape_index",
        "bst_skip_existing", "bst_overwrite_existing",
        "bst_add_prefix", "bst_add_suffix",
        "bst_remove_prefix", "bst_remove_suffix",
        "bst_prefix_value", "bst_suffix_value",
        "bst_remove_prefix_value", "bst_remove_suffix_value",
    ):
        delattr(bpy.types.Scene, prop)

def bst_validate(source, target, op):
    if not source or not target:
        op.report({'ERROR'}, "Source or Target not set")
        return False
    if source == target:
        op.report({'ERROR'}, "Source and Target must be different")
        return False
    if source.type != 'MESH' or target.type != 'MESH':
        op.report({'ERROR'}, "Objects must be meshes")
        return False
    if not source.data.shape_keys:
        op.report({'ERROR'}, "Source has no shape keys")
        return False
    if len(source.data.vertices) != len(target.data.vertices):
        op.report({'ERROR'}, "Vertex count mismatch")
        return False
    return True

def bst_ensure_basis(obj):
    if not obj.data.shape_keys:
        obj.shape_key_add(name="Basis", from_mix=False)

def bst_process_name(scene, name):
    if scene.bst_remove_prefix and scene.bst_remove_prefix_value:
        if name.startswith(scene.bst_remove_prefix_value):
            name = name[len(scene.bst_remove_prefix_value):]

    if scene.bst_remove_suffix and scene.bst_remove_suffix_value:
        if name.endswith(scene.bst_remove_suffix_value):
            name = name[:-len(scene.bst_remove_suffix_value)]

    if scene.bst_add_prefix and scene.bst_prefix_value:
        name = scene.bst_prefix_value + name

    if scene.bst_add_suffix and scene.bst_suffix_value:
        name = name + scene.bst_suffix_value

    return name

class BST_OT_refresh_shapes(bpy.types.Operator):
    bl_idname = "bst.refresh_shapes"
    bl_label = "Refresh List"
    bl_description = "Refresh the list of shape keys"

    def execute(self, context):
        scene = context.scene
        source = scene.bst_source_object
        scene.bst_shape_items.clear()

        if not source or not source.data.shape_keys:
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
    bl_label = "Select / Deselect All"
    value: bpy.props.BoolProperty()

    def execute(self, context):
        for item in context.scene.bst_shape_items:
            item.enabled = self.value
        return {'FINISHED'}

class BST_OT_transfer_shapes(bpy.types.Operator):
    bl_idname = "object.bst_transfer_shapes"
    bl_label = "Transfer Shape Keys"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        s = context.scene
        src = s.bst_source_object
        trg = s.bst_target_object

        if not bst_validate(src, trg, self):
            return {'CANCELLED'}

        bst_ensure_basis(trg)

        src_keys = src.data.shape_keys.key_blocks
        trg_keys = trg.data.shape_keys.key_blocks

        count = 0

        for item in s.bst_shape_items:
            if not item.enabled:
                continue

            src_key = src_keys.get(item.name)
            if not src_key:
                continue

            final_name = bst_process_name(s, item.name)

            if final_name in trg_keys:
                if s.bst_skip_existing and not s.bst_overwrite_existing:
                    continue
                trg_key = trg_keys[final_name]
            else:
                trg_key = trg.shape_key_add(name=final_name, from_mix=False)

            coords = [0.0] * (len(src_key.data) * 3)
            src_key.data.foreach_get("co", coords)
            trg_key.data.foreach_set("co", coords)

            trg_key.value = 0.0

            count += 1

        self.report({'INFO'}, f"Transferred {count} shape keys")
        return {'FINISHED'}

class BST_UL_shape_list(bpy.types.UIList):
    def draw_item(
        self, context, layout, data, item, icon,
        active_data, active_propname, index
    ):
        row = layout.row(align=True)
        row.prop(item, "enabled", text="")
        row.label(text=item.name)

class BST_PT_shape_transfer_panel(bpy.types.Panel):
    bl_label = "Blend Shape Transfer"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'BST'

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (
            obj is not None and
            obj.type == 'MESH'
        )

    def draw(self, context):
        s = context.scene
        l = self.layout
        obj = context.object

        if not obj or obj.type != 'MESH':
            l.label(text="Select a mesh object")
            return

        box = l.box()
        box.prop(s, "bst_source_object")
        box.prop(s, "bst_target_object")

        row = l.row(align=True)
        row.operator("bst.refresh_shapes", text="", icon='FILE_REFRESH')
        row.operator("bst.select_all_shapes", text="All").value = True
        row.operator("bst.select_all_shapes", text="None").value = False

        l.template_list(
            "BST_UL_shape_list", "",
            s, "bst_shape_items",
            s, "bst_shape_index",
            rows=5
        )

        box = l.box()
        box.prop(s, "bst_skip_existing")
        box.prop(s, "bst_overwrite_existing")

        box.separator()

        row = box.row(align=True)
        row.prop(s, "bst_add_prefix", toggle=True, text="Add Prefix")
        row.prop(s, "bst_add_suffix", toggle=True, text="Add Suffix")

        row = box.row(align=True)
        row.prop(s, "bst_remove_prefix", toggle=True, text="Remove Prefix")
        row.prop(s, "bst_remove_suffix", toggle=True, text="Remove Suffix")

        if s.bst_add_prefix:
            box.prop(s, "bst_prefix_value", text="Add Prefix")
        if s.bst_add_suffix:
            box.prop(s, "bst_suffix_value", text="Add Suffix")
        if s.bst_remove_prefix:
            box.prop(s, "bst_remove_prefix_value", text="Remove Prefix")
        if s.bst_remove_suffix:
            box.prop(s, "bst_remove_suffix_value", text="Remove Suffix")

        l.operator("object.bst_transfer_shapes", icon='SHAPEKEY_DATA')

classes = (
    BST_ShapeItem,
    BST_OT_refresh_shapes,
    BST_OT_select_all_shapes,
    BST_OT_transfer_shapes,
    BST_UL_shape_list,
    BST_PT_shape_transfer_panel,
)

def register():
    for c in classes:
        bpy.utils.register_class(c)
    bst_scene_properties()

def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
    bst_clear_scene_properties()

if __name__ == "__main__":
    register()
