import bpy
import gpu
from gpu_extras.batch import batch_for_shader
from bpy.types import Panel, UIList
from bpy.props import BoolProperty, FloatProperty, FloatVectorProperty, EnumProperty

_handler = None

_shader_flat = gpu.shader.from_builtin('UNIFORM_COLOR')
_shader_point = gpu.shader.from_builtin('POINT_UNIFORM_COLOR')

_cache = {
    "obj": None,
    "key": None,
    "value": None,
    "mode": None,
    "points": [],
    "lines": [],
    "tris": [],
}

_EPS = 1e-6


def interp(obj, basis, key, i):
    b = basis.data[i].co
    k = key.data[i].co
    return obj.matrix_world @ (b + (k - b) * key.value)


def rebuild_cache(context):
    obj = context.object
    scene = context.scene
    mesh = obj.data

    key = obj.active_shape_key
    basis = mesh.shape_keys.key_blocks[0]

    affected = {
        i for i, v in enumerate(key.data)
        if (v.co - basis.data[i].co).length > _EPS
    }

    points = []
    lines = set()
    tris = []

    for poly in mesh.polygons:
        if not any(v in affected for v in poly.vertices):
            continue

        loops = poly.loop_indices
        v0 = mesh.loops[loops[0]].vertex_index

        for i in range(1, len(loops) - 1):
            v1 = mesh.loops[loops[i]].vertex_index
            v2 = mesh.loops[loops[i + 1]].vertex_index
            tris.extend([
                interp(obj, basis, key, v0),
                interp(obj, basis, key, v1),
                interp(obj, basis, key, v2),
            ])

        for e in poly.edge_keys:
            lines.add(tuple(sorted(e)))

    for i in affected:
        points.append(interp(obj, basis, key, i))

    _cache.update(
        obj=obj,
        key=key,
        value=key.value,
        mode=scene.bso_overlay_mode,
        points=points,
        lines=[interp(obj, basis, key, v) for e in lines for v in e],
        tris=tris,
    )


def cache_invalid(context):
    key = context.object.active_shape_key
    return (
        _cache["obj"] != context.object or
        _cache["key"] != key or
        _cache["value"] != key.value or
        _cache["mode"] != context.scene.bso_overlay_mode
    )


def draw_overlay():
    ctx = bpy.context
    scene = ctx.scene
    obj = ctx.object

    if not obj or obj.type != 'MESH':
        return

    if not scene.bso_show_overlay or ctx.mode != 'OBJECT':
        return

    if cache_invalid(ctx):
        rebuild_cache(ctx)

    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('LESS_EQUAL')
    gpu.state.face_culling_set('NONE')

    if scene.bso_overlay_mode in {'FILL', 'FILL_OUTLINE'} and _cache["tris"]:
        if scene.bso_ignore_depth:
            gpu.state.depth_test_set('NONE')
        else:
            gpu.state.depth_test_set('LESS_EQUAL')

        gpu.state.face_culling_set('NONE')

        batch = batch_for_shader(
            _shader_flat, 'TRIS', {"pos": _cache["tris"]}
        )
        _shader_flat.bind()
        _shader_flat.uniform_float("color", scene.bso_overlay_color)
        batch.draw(_shader_flat)

        gpu.state.face_culling_set('BACK')
        gpu.state.depth_test_set('LESS_EQUAL')

    if scene.bso_overlay_mode in {'OUTLINE', 'FILL_OUTLINE'} and _cache["lines"]:
        if scene.bso_ignore_depth:
            gpu.state.depth_test_set('NONE')
        else:
            gpu.state.depth_test_set('LESS_EQUAL')

        batch = batch_for_shader(
            _shader_flat, 'LINES', {"pos": _cache["lines"]}
        )
        gpu.state.line_width_set(scene.bso_size)
        _shader_flat.bind()
        _shader_flat.uniform_float(
            "color",
            scene.bso_outline_color
            if scene.bso_overlay_mode == 'FILL_OUTLINE'
            else scene.bso_overlay_color
        )
        batch.draw(_shader_flat)

        gpu.state.depth_test_set('LESS_EQUAL')

    if scene.bso_overlay_mode == 'POINTS' and _cache["points"]:
        if scene.bso_ignore_depth:
            gpu.state.depth_test_set('NONE')
        else:
            gpu.state.depth_test_set('LESS_EQUAL')

        batch = batch_for_shader(
            _shader_point, 'POINTS', {"pos": _cache["points"]}
        )
        gpu.state.point_size_set(scene.bso_size)
        _shader_point.bind()
        _shader_point.uniform_float("color", scene.bso_overlay_color)
        batch.draw(_shader_point)

        gpu.state.depth_test_set('LESS_EQUAL')


class BSO_UL_shape_keys(bpy.types.UIList):
    def draw_item(
        self, context, layout, data, item, icon,
        active_data, active_propname, index
    ):
        key = item

        if self.layout_type in {'DEFAULT', 'COMPACT'}:
            row = layout.row(align=True)

            row.label(text=key.name, icon='SHAPEKEY_DATA')

            if index != 0:
                val = row.row(align=True)
                val.ui_units_x = 3.5
                val.alignment = 'RIGHT'
                val.label(text=f"{key.value:.3f}")
            else:
                row.label(text="")

        elif self.layout_type == 'GRID':
            layout.alignment = 'CENTER'
            layout.label(text="")


class BSO_PT_panel(Panel):
    bl_label = "Blend Shape Overlay"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "BST"

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (
            obj is not None and
            obj.type == 'MESH'
        )

    def draw(self, context):
        layout = self.layout
        obj = context.object
        scene = context.scene

        if not obj or obj.type != 'MESH':
            layout.label(text="Select a mesh object")
            return

        sk = obj.data.shape_keys

        if not sk:
            layout.operator("object.shape_key_add", icon='ADD')
            return

        layout.template_list(
            "BSO_UL_shape_keys", "",
            sk, "key_blocks",
            obj, "active_shape_key_index",
            rows=5
        )

        if obj.active_shape_key_index > 0:
            key = obj.active_shape_key
            box = layout.box()

            box.prop(key, "value", slider=True)
            box.prop(key, "slider_min", text="Range Min")
            box.prop(key, "slider_max", text="Range Max")
            box.prop(key, "vertex_group")
            box.prop(key, "relative_key")

            if context.mode == 'OBJECT':
                box = layout.box()
                box.prop(scene, "bso_show_overlay")
                box.prop(scene, "bso_ignore_depth")
                box.prop(scene, "bso_overlay_mode")

                row = box.row(align=True)
                row.label(text="Overlay Color")
                row.prop(scene, "bso_overlay_color", text="")

                if scene.bso_overlay_mode == 'FILL_OUTLINE':
                    row = box.row(align=True)
                    row.label(text="Outline Color")
                    row.prop(scene, "bso_outline_color", text="")
                if not scene.bso_overlay_mode == 'FILL':
                    box.prop(scene, "bso_size", text="Size / Line Width")


def register():
    bpy.types.Scene.bso_show_overlay = BoolProperty(
        name="Show Overlay",
        description="Display shape key overlay",
        default=False
    )
    bpy.types.Scene.bso_ignore_depth = bpy.props.BoolProperty(
        name="Ignore Depth",
        description="Draw overlay on top of geometry",
        default=False
    )
    bpy.types.Scene.bso_overlay_mode = EnumProperty(
        name="Overlay Mode",
        description="Overlay display mode",
        items=[
            ('POINTS', "Points", ""),
            ('FILL', "Fill", ""),
            ('OUTLINE', "Outline", ""),
            ('FILL_OUTLINE', "Fill + Outline", ""),
        ],
        default='POINTS'
    )
    bpy.types.Scene.bso_overlay_color = FloatVectorProperty(
        subtype='COLOR', size=4, min=0, max=1, default=(1, 0, 0, 0.35)
    )
    bpy.types.Scene.bso_outline_color = FloatVectorProperty(
        subtype='COLOR', size=4, min=0, max=1, default=(0, 0, 0, 1)
    )
    bpy.types.Scene.bso_size = FloatProperty(default=6, min=1, max=20)

    bpy.utils.register_class(BSO_UL_shape_keys)
    bpy.utils.register_class(BSO_PT_panel)

    global _handler
    _handler = bpy.types.SpaceView3D.draw_handler_add(
        draw_overlay, (), 'WINDOW', 'POST_VIEW'
    )


def unregister():
    global _handler
    if _handler:
        bpy.types.SpaceView3D.draw_handler_remove(_handler, 'WINDOW')

    bpy.utils.unregister_class(BSO_PT_panel)
    bpy.utils.unregister_class(BSO_UL_shape_keys)

    del bpy.types.Scene.bso_show_overlay
    del bpy.types.Scene.bso_ignore_depth
    del bpy.types.Scene.bso_overlay_mode
    del bpy.types.Scene.bso_overlay_color
    del bpy.types.Scene.bso_outline_color
    del bpy.types.Scene.bso_size


if __name__ == "__main__":
    register()
