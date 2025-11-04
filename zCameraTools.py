bl_info = {
    "name": "zCamera Tools",
    "author": "zamods",
    "version": (1, 0, 0),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar > Camera Tools | View3D > Header > View Menu",
    "description": "Create camera from current viewport, navigate in camera view, and tilt camera",
    "category": "Camera",
}

import bpy
import math
from mathutils import Vector, Matrix


class CameraTiltSettings(bpy.types.PropertyGroup):
    """Settings for camera tilt"""
    sensitivity: bpy.props.FloatProperty(
        name="Tilt Sensitivity",
        description="How fast camera tilts with mouse movement",
        default=0.2,
        min=0.1,
        max=3.0,
        step=0.1
    )
    
    axis_lock_enabled: bpy.props.BoolProperty(
        name="Axis Lock",
        description="Enable axis locking - first mouse movement locks to that axis",
        default=False
    )


class CAMERA_OT_create_from_view(bpy.types.Operator):
    """Create a new camera from the current viewport view"""
    bl_idname = "zcamera.create_from_view"
    bl_label = "Camera from View"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        # Get current 3D view region
        region_3d = context.space_data.region_3d
        
        # Create new camera
        bpy.ops.object.camera_add()
        new_camera = context.object
        new_camera.name = "zCamera"
        
        # Match camera to current viewport using view matrix
        view_matrix = region_3d.view_matrix.inverted()
        new_camera.matrix_world = view_matrix
        
        # Handle orthographic vs perspective
        if region_3d.view_perspective == 'ORTHO':
            new_camera.data.type = 'ORTHO'
            new_camera.data.ortho_scale = region_3d.view_distance * 2
        else:
            new_camera.data.type = 'PERSP'
        
        # Set as active camera
        context.scene.camera = new_camera
        
        # Switch to camera view
        context.space_data.region_3d.view_perspective = 'CAMERA'
        
        self.report({'INFO'}, f"Camera '{new_camera.name}' created from viewport")
        return {'FINISHED'}


class CAMERA_OT_toggle_navigation(bpy.types.Operator):
    """Toggle camera navigation mode (move viewport to move camera)"""
    bl_idname = "zcamera.toggle_navigation"
    bl_label = "Toggle Camera Navigation"
    bl_options = {'REGISTER'}
    
    def execute(self, context):
        # Toggle lock camera to view
        context.space_data.lock_camera = not context.space_data.lock_camera
        
        if context.space_data.lock_camera:
            self.report({'INFO'}, "Camera navigation ENABLED - Move viewport to move camera")
        else:
            self.report({'INFO'}, "Camera navigation DISABLED")
        
        # Force UI update
        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
        
        return {'FINISHED'}


class CAMERA_OT_align_camera_to_view(bpy.types.Operator):
    """Align active camera to current viewport (without creating new camera)"""
    bl_idname = "zcamera.align_to_view"
    bl_label = "Align Camera to View"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        if context.scene.camera is None:
            self.report({'WARNING'}, "No active camera in scene")
            return {'CANCELLED'}
        
        # Get current viewport settings
        region_3d = context.space_data.region_3d
        
        # Get active camera
        camera = context.scene.camera
        
        # Align camera to viewport
        view_matrix = region_3d.view_matrix.inverted()
        camera.matrix_world = view_matrix
        
        self.report({'INFO'}, f"Camera '{camera.name}' aligned to viewport")
        return {'FINISHED'}


class CAMERA_OT_quick_camera_switch(bpy.types.Operator):
    """Quickly create camera or switch to camera view"""
    bl_idname = "zcamera.quick_switch"
    bl_label = "Quick Camera Switch"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        region_3d = context.space_data.region_3d
        
        # If already in camera view, exit to viewport
        if region_3d.view_perspective == 'CAMERA':
            region_3d.view_perspective = 'PERSP'
            self.report({'INFO'}, "Switched to viewport view")
        else:
            # If no camera exists, create one
            if context.scene.camera is None:
                bpy.ops.camera.create_from_view()
            else:
                # Just switch to camera view
                region_3d.view_perspective = 'CAMERA'
                self.report({'INFO'}, "Switched to camera view")
        
        return {'FINISHED'}


class CAMERA_OT_tilt_camera(bpy.types.Operator):
    """Tilt/Roll camera - hold Shift for axis lock"""
    bl_idname = "zcamera.tilt_camera"
    bl_label = "Tilt Camera"
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}
    
    initial_mouse_x: int = 0
    initial_mouse_y: int = 0
    initial_rotation = None
    camera = None
    axis_locked: str = None  # 'HORIZONTAL', 'VERTICAL', or None
    lock_threshold: int = 10  # Pixels to move before locking axis
    axis_lock_active: bool = False  # Whether user is holding shift
    
    def modal(self, context, event):
        settings = context.scene.camera_tilt_settings
        
        # Check if Shift is being held for axis lock
        if event.shift:
            if not self.axis_lock_active:
                self.axis_lock_active = True
                self.axis_locked = None  # Reset lock when shift is first pressed
                self.report({'INFO'}, "🔒 AXIS LOCK: Move mouse to lock axis")
        else:
            if self.axis_lock_active:
                self.axis_lock_active = False
                self.axis_locked = None
                self.report({'INFO'}, "FREE TILT: Move mouse freely")
        
        if event.type == 'MOUSEMOVE':
            # Calculate mouse movement in pixels
            delta_x = event.mouse_x - self.initial_mouse_x
            delta_y = event.mouse_y - self.initial_mouse_y
            
            # If axis lock is active, determine which axis to lock
            if self.axis_lock_active and self.axis_locked is None:
                abs_delta_x = abs(delta_x)
                abs_delta_y = abs(delta_y)
                
                # Check if movement exceeds threshold
                if abs_delta_x > self.lock_threshold or abs_delta_y > self.lock_threshold:
                    # Lock to the axis with greater movement
                    if abs_delta_x > abs_delta_y:
                        self.axis_locked = 'HORIZONTAL'
                        self.report({'INFO'}, "🔒 Locked to HORIZONTAL (Roll only)")
                    else:
                        self.axis_locked = 'VERTICAL'
                        self.report({'INFO'}, "🔒 Locked to VERTICAL (Pitch only)")
            
            # Apply sensitivity (convert to radians)
            sensitivity_factor = settings.sensitivity * 0.001
            
            # Reset to initial rotation
            self.camera.rotation_euler = self.initial_rotation.copy()
            
            # Apply movement based on mode
            if self.axis_lock_active and self.axis_locked == 'HORIZONTAL':
                # Only horizontal movement (roll)
                roll_amount = delta_x * sensitivity_factor
                
                mat = self.camera.matrix_world.to_3x3()
                forward = mat @ Vector((0, 0, -1))
                roll_matrix = Matrix.Rotation(roll_amount, 3, forward)
                new_mat = roll_matrix @ mat
                self.camera.rotation_euler = new_mat.to_euler()
                
            elif self.axis_lock_active and self.axis_locked == 'VERTICAL':
                # Only vertical movement (pitch)
                pitch_amount = -delta_y * (sensitivity_factor * 2)
                self.camera.rotation_euler.x += pitch_amount
                
            else:
                # Free movement (both axes)
                roll_amount = delta_x * sensitivity_factor
                pitch_amount = -delta_y * (sensitivity_factor * 2)
                
                # Apply roll
                mat = self.camera.matrix_world.to_3x3()
                forward = mat @ Vector((0, 0, -1))
                roll_matrix = Matrix.Rotation(roll_amount, 3, forward)
                new_mat = roll_matrix @ mat
                self.camera.rotation_euler = new_mat.to_euler()
                
                # Apply pitch
                self.camera.rotation_euler.x += pitch_amount
            
            # Update viewport
            context.area.tag_redraw()
            
        elif event.type in {'LEFTMOUSE', 'RIGHTMOUSE', 'ESC'}:
            self.report({'INFO'}, "Camera tilt applied")
            return {'FINISHED'}
        
        elif event.type == 'R' and event.value == 'RELEASE':
            self.report({'INFO'}, "Camera tilt applied")
            return {'FINISHED'}
        
        return {'RUNNING_MODAL'}
    
    def invoke(self, context, event):
        if context.space_data.region_3d.view_perspective != 'CAMERA':
            self.report({'WARNING'}, "Must be in camera view to tilt camera")
            return {'CANCELLED'}
        
        if context.scene.camera is None:
            self.report({'WARNING'}, "No active camera in scene")
            return {'CANCELLED'}
        
        # Store initial state
        self.camera = context.scene.camera
        self.initial_mouse_x = event.mouse_x
        self.initial_mouse_y = event.mouse_y
        self.axis_locked = None
        self.axis_lock_active = event.shift  # Check if shift is held at start
        
        # Ensure we're using euler rotation
        if self.camera.rotation_mode != 'XYZ':
            self.camera.rotation_mode = 'XYZ'
        
        self.initial_rotation = self.camera.rotation_euler.copy()
        
        # Add modal handler
        context.window_manager.modal_handler_add(self)
        
        if self.axis_lock_active:
            self.report({'INFO'}, "TILT: Hold Shift + Move mouse for axis lock")
        else:
            self.report({'INFO'}, "TILT: Move freely (Hold Shift for axis lock)")
        
        return {'RUNNING_MODAL'}


class CAMERA_OT_reset_tilt(bpy.types.Operator):
    """Reset camera tilt (roll) to zero while preserving aim direction"""
    bl_idname = "zcamera.reset_tilt"
    bl_label = "Reset Camera Tilt"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        if context.scene.camera is None:
            self.report({'WARNING'}, "No active camera in scene")
            return {'CANCELLED'}
        
        camera = context.scene.camera
        
        # Ensure euler rotation mode
        if camera.rotation_mode != 'XYZ':
            camera.rotation_mode = 'XYZ'
        
        mat = camera.matrix_world.to_3x3()
        
        # Get forward direction (negative Z in camera space)
        forward = mat @ Vector((0, 0, -1))
        
        # Get world up
        world_up = Vector((0, 0, 1))
        
        # Calculate right vector
        right = forward.cross(world_up).normalized()
        
        # Recalculate up vector (orthogonal to forward and right)
        up = right.cross(forward).normalized()
        
        # Build new rotation matrix with no roll
        new_mat = Matrix((
            right,
            up,
            -forward
        )).transposed()
        
        # Apply new rotation
        camera.rotation_euler = new_mat.to_euler()
        
        self.report({'INFO'}, "Camera roll reset to zero")
        return {'FINISHED'}

class CAMERA_PT_tools_panel(bpy.types.Panel):
    """Camera Tools Panel in 3D Viewport Sidebar"""
    bl_label = "zCamera Tools"
    bl_idname = "zCAMERA_PT_tools_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'zCamera Tools'
    
    def draw(self, context):
        layout = self.layout
        settings = context.scene.camera_tilt_settings
        
         # Active camera info
        if context.scene.camera:
            box = layout.box()
            row = box.row()
            row.label(text="Active Camera", icon='CAMERA_DATA')
            row = box.row()
            row.label(text=f"  {context.scene.camera.name}")
        
        # Current view info
        region_3d = context.space_data.region_3d
        view_type = region_3d.view_perspective
        
        box = layout.box()
        box.label(text="Current View", icon='VIEWZOOM')
        row = box.row()
        if view_type == 'CAMERA':
            row.label(text="📷 Camera View", icon='CAMERA_DATA')
        elif view_type == 'PERSP':
            row.label(text="👁️ Perspective View", icon='VIEW_PERSPECTIVE')
        else:
            row.label(text="📐 Orthographic View", icon='VIEW_ORTHO')
        
        # Camera Menu
        layout.separator()
        box = layout.box()
        box.label(text="Camera Options", icon='ADD')
        
        # Create camera button
        box.operator("zcamera.create_from_view", 
                    text="Create from Current View",
                    icon='CAMERA_DATA')
        
        # Camera alignment
        if context.scene.camera:
            box.operator("zcamera.align_to_view",
                    text=f"Align '{context.scene.camera.name}' to View",
                    icon='TRANSFORM_ORIGINS')
        else:
            row = box.row()
            row.enabled = False
            row.label(text="No active camera", icon='INFO')
        
        # Navigation section
        # Check if lock camera is enabled
        is_locked = context.space_data.lock_camera if hasattr(context.space_data, 'lock_camera') else False
        
        row = box.row(align=True)
        row.scale_y = 1.5
        
        if is_locked:
            row.operator("zcamera.toggle_navigation",
                        text="🔒 Navigation ON",
                        icon='LOCKED',
                        depress=True)
        else:
            row.operator("zcamera.toggle_navigation",
                        text="🔓 Navigation OFF",
                        icon='UNLOCKED')
        
        if is_locked:
            box.label(text="Move viewport = Move camera", icon='INFO')
        
        if view_type == 'CAMERA' and context.scene.camera:
            # Camera Tilt section
            box = layout.box()
            box.label(text="Camera Tilt/Roll", icon='DRIVER_ROTATIONAL_DIFFERENCE')
        
            # Sensitivity slider
            col = box.column(align=True)
            col.label(text="Sensitivity")
            col.prop(settings, "sensitivity", text="", slider=True)
            layout.separator()
            
            # Tilt button
            col = box.column(align=True)
            col.scale_y = 1.5
            col.operator("zcamera.tilt_camera",
                        text="Tilt/Roll Camera (R + Mouse)",
                        icon='ORIENTATION_GIMBAL')
            
            # Reset button
            col = box.column(align=True)
            col.operator("zcamera.reset_tilt",
                        text="Reset Tilt/Roll",
                        icon='LOOP_FORWARDS')
            
            # Info text
            box.separator()
            box.label(text="💡 Hold Shift while tilting for axis lock", icon='INFO')
            box.label(text="   First movement locks to that axis", icon='BLANK1')
        else:
            row = box.row()
            row.enabled = False
            if view_type != 'CAMERA':
                row.label(text="Switch to camera view first", icon='INFO')
            else:
                row.label(text="No active camera", icon='INFO')


# Keyboard shortcut handler
addon_keymaps = []


def register_keybindings():
    """Register keyboard shortcuts for addon"""
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    
    if kc:
        km = kc.keymaps.new(name='3D View', space_type='VIEW_3D')
        
        # Ctrl + Alt + C = Create camera from view
        kmi = km.keymap_items.new(
            'zcamera.create_from_view',
            type='C',
            value='PRESS',
            ctrl=True,
            alt=True
        )
        addon_keymaps.append((km, kmi))
        
        # Ctrl + Alt + V = Toggle camera navigation
        kmi = km.keymap_items.new(
            'zcamera.toggle_navigation',
            type='V',
            value='PRESS',
            ctrl=True,
            alt=True
        )
        addon_keymaps.append((km, kmi))
        
        # Ctrl + Alt + A = Align camera to view
        kmi = km.keymap_items.new(
            'zcamera.align_to_view',
            type='A',
            value='PRESS',
            ctrl=True,
            alt=True
        )
        addon_keymaps.append((km, kmi))
        
        # R = Tilt camera
        kmi = km.keymap_items.new(
            'zcamera.tilt_camera',
            type='R',
            value='PRESS'
        )
        addon_keymaps.append((km, kmi))
        
        # Ctrl + Alt + R = Reset tilt
        kmi = km.keymap_items.new(
            'zcamera.reset_tilt',
            type='R',
            value='PRESS',
            ctrl=True,
            alt=True
        )
        addon_keymaps.append((km, kmi))


def unregister_keybindings():
    """Remove keyboard shortcuts"""
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()


# Registration
classes = (
    CameraTiltSettings,
    CAMERA_OT_create_from_view,
    CAMERA_OT_toggle_navigation,
    CAMERA_OT_align_camera_to_view,
    CAMERA_OT_quick_camera_switch,
    CAMERA_OT_tilt_camera,
    CAMERA_OT_reset_tilt,
    CAMERA_PT_tools_panel,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    
    # Register tilt settings
    bpy.types.Scene.camera_tilt_settings = bpy.props.PointerProperty(type=CameraTiltSettings)
    
    register_keybindings()
    
    # Add menu to View3D header
    
    print("✓ zCamera Tools addon registered")
    print("\n=== SHORTCUTS ===")
    print("  Ctrl+Alt+C: Create camera from view")
    print("  Ctrl+Alt+V: Toggle camera navigation")
    print("  Ctrl+Alt+A: Align camera to view")
    print("  R (hold): Tilt camera")
    print("  R + Shift (hold): Tilt with axis lock")
    print("  Ctrl+Alt+R: Reset camera tilt/roll")
    print("\n=== MENU ACCESS ===")
    print("  Sidebar (N) > Camera Tools tab")
    print("\n=== TILT MODES ===")
    print("  Without Shift: Free movement (roll + pitch)")
    print("  With Shift: Axis lock (first movement locks axis)")


def unregister():
    # Remove key bindings
    unregister_keybindings()
    
    # Unregister settings
    del bpy.types.Scene.camera_tilt_settings
    
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    
    print("zCamera Tools addon unregistered")


if __name__ == "__main__":
    register()