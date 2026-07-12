import sys
import time
import logging
import queue
import threading
import gc  # noqa: F401
import ctypes
import tkinter as tk
from PIL import Image, ImageDraw, ImageFont, ImageChops
import numpy as np

logger = logging.getLogger("Nextlun.Overlays")

# Global variables for special keys mapping
SPECIAL_KEYS = {
    0x08: "[Backspace]",
    0x09: "[Tab]",
    0x0D: "[Enter]",
    0x1B: "[Esc]",
    0x20: " ",
    0x25: "[Left]",
    0x26: "[Up]",
    0x27: "[Right]",
    0x28: "[Down]",
    0x2E: "[Delete]",
    # Function keys
    0x70: "[F1]", 0x71: "[F2]", 0x72: "[F3]", 0x73: "[F4]",
    0x74: "[F5]", 0x75: "[F6]", 0x76: "[F7]", 0x77: "[F8]",
    0x78: "[F9]", 0x79: "[F10]", 0x7A: "[F11]", 0x7B: "[F12]",
}

# Cross-platform mouse and keyboard event constants
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_LBUTTONDOWN = 0x0201
WM_RBUTTONDOWN = 0x0204
WM_MBUTTONDOWN = 0x0207

# Resolve win32 APIs
if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes, POINTER, Structure, sizeof, byref
    
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    
    # Constants
    WH_KEYBOARD_LL = 13
    WH_MOUSE_LL = 14
    
    # Struct definitions
    class POINT(Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]
        
    class SIZE(Structure):
        _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]
        
    class RECT(Structure):
        _fields_ = [
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG)
        ]
        
    class BLENDFUNCTION(Structure):
        _fields_ = [
            ("BlendOp", ctypes.c_byte),
            ("BlendFlags", ctypes.c_byte),
            ("SourceConstantAlpha", ctypes.c_byte),
            ("AlphaFormat", ctypes.c_byte)
        ]
        
    class BITMAPINFOHEADER(Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD)
        ]
        
    class BITMAPINFO(Structure):
        _fields_ = [
            ("bmiHeader", BITMAPINFOHEADER),
            ("bmiColors", wintypes.DWORD * 3)
        ]
        
    class KBDLLHOOKSTRUCT(Structure):
        _fields_ = [
            ("vkCode", wintypes.DWORD),
            ("scanCode", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", POINTER(wintypes.ULONG))
        ]
        
    class MSLLHOOKSTRUCT(Structure):
        _fields_ = [
            ("pt", POINT),
            ("mouseData", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", POINTER(wintypes.ULONG))
        ]
        
    class WINDOWPLACEMENT(Structure):
        _fields_ = [
            ("length", wintypes.UINT),
            ("flags", wintypes.UINT),
            ("showCmd", wintypes.UINT),
            ("ptMinPosition", POINT),
            ("ptMaxPosition", POINT),
            ("rcNormalPosition", RECT)
        ]
        
    HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def find_desktop_icons_window():
    """Locates the SHELLDLL_DefView window representing desktop icons."""
    if sys.platform != "win32":
        return None
        
    hwnd_defview = [None]
    
    def enum_child_proc(hwnd, lParam):
        class_name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, class_name, 256)
        if class_name.value == "SHELLDLL_DefView":
            hwnd_defview[0] = hwnd
            return False  # stop enumerating children
        return True
        
    enum_child_callback = WNDENUMPROC(enum_child_proc)
    
    def enum_top_proc(hwnd, lParam):
        user32.EnumChildWindows(hwnd, enum_child_callback, 0)
        if hwnd_defview[0]:
            return False  # stop enumerating top-level windows
        return True
        
    enum_top_callback = WNDENUMPROC(enum_top_proc)
    user32.EnumWindows(enum_top_callback, 0)
    return hwnd_defview[0]


class Win32HookListener(threading.Thread):
    """Background thread running low-level keyboard and mouse hooks with a Win32 message loop."""
    def __init__(self, key_callback, mouse_callback):
        super().__init__(daemon=True)
        self.key_callback = key_callback
        self.mouse_callback = mouse_callback
        self.kbd_hook = None
        self.mouse_hook = None
        self.thread_id = None
        self._stop_event = threading.Event()
        
    def run(self):
        if sys.platform != "win32":
            return
            
        self.thread_id = user32.GetCurrentThreadId()
        
        # Keyboard Hook Proc
        def kbd_proc(nCode, wParam, lParam):
            if nCode >= 0:
                try:
                    kbd = ctypes.cast(lParam, POINTER(KBDLLHOOKSTRUCT)).contents
                    self.key_callback(kbd.vkCode, wParam)
                except Exception as e:
                    logger.error("Error in keyboard hook procedure: %s", e)
            return user32.CallNextHookEx(self.kbd_hook, nCode, wParam, lParam)
            
        # Mouse Hook Proc
        def mouse_proc(nCode, wParam, lParam):
            if nCode >= 0:
                try:
                    ms = ctypes.cast(lParam, POINTER(MSLLHOOKSTRUCT)).contents
                    self.mouse_callback(ms.pt.x, ms.pt.y, wParam)
                except Exception as e:
                    logger.error("Error in mouse hook procedure: %s", e)
            return user32.CallNextHookEx(self.mouse_hook, nCode, wParam, lParam)
            
        self.kbd_proc_ptr = HOOKPROC(kbd_proc)
        self.mouse_proc_ptr = HOOKPROC(mouse_proc)
        
        h_mod = gdi32.GetModuleHandleW(None)
        
        # Set Hooks
        self.kbd_hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self.kbd_proc_ptr, h_mod, 0)
        self.mouse_hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self.mouse_proc_ptr, h_mod, 0)
        
        if not self.kbd_hook:
            logger.error("Failed to install raw keyboard WH_KEYBOARD_LL hook.")
        if not self.mouse_hook:
            logger.error("Failed to install raw mouse WH_MOUSE_LL hook.")
            
        msg = wintypes.MSG()
        while not self._stop_event.is_set():
            res = user32.GetMessageW(byref(msg), 0, 0, 0)
            if res <= 0:
                break
            user32.TranslateMessage(byref(msg))
            user32.DispatchMessageW(byref(msg))
            
        # Clean Up
        if self.kbd_hook:
            user32.UnhookWindowsHookEx(self.kbd_hook)
            self.kbd_hook = None
        if self.mouse_hook:
            user32.UnhookWindowsHookEx(self.mouse_hook)
            self.mouse_hook = None
            
        logger.info("Win32 hook listener thread finished cleanly.")

    def stop(self):
        self._stop_event.set()
        if self.thread_id:
            user32.PostThreadMessageW(self.thread_id, 0x0000, 0, 0)  # Post WM_NULL to unblock GetMessage


class LayeredOverlayWindow(tk.Toplevel):
    """
    A transparent, fullscreen popup window designed for low-overhead GDI custom painting.
    Utilizes Windows extended window styles (WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST).
    """
    def __init__(self, parent):
        super().__init__(parent)
        self.overrideredirect(True)
        self.withdraw()
        
        # Virtual Screen Metrics Setup
        if sys.platform == "win32":
            self.screen_x = user32.GetSystemMetrics(76)      # SM_XVIRTUALSCREEN
            self.screen_y = user32.GetSystemMetrics(77)      # SM_YVIRTUALSCREEN
            self.screen_width = user32.GetSystemMetrics(78)  # SM_CXVIRTUALSCREEN
            self.screen_height = user32.GetSystemMetrics(79) # SM_CYVIRTUALSCREEN
        else:
            self.screen_x = 0
            self.screen_y = 0
            self.screen_width = self.winfo_screenwidth()
            self.screen_height = self.winfo_screenheight()
            
        self.geometry(f"{self.screen_width}x{self.screen_height}+{self.screen_x}+{self.screen_y}")
        self.attributes("-topmost", True)
        
        self.hwnd = None
        self.hdc_mem = None
        self.hbitmap = None
        self.old_bitmap = None
        self.pixel_ptr = ctypes.c_void_p()
        
        if sys.platform == "win32":
            hwnd_tk = self.winfo_id()
            top_hwnd = user32.GetAncestor(hwnd_tk, 2)  # GA_ROOT
            self.hwnd = top_hwnd if top_hwnd else hwnd_tk
            
            # Apply styles: WS_EX_LAYERED (0x00080000) | WS_EX_TRANSPARENT (0x00000020) | WS_EX_TOPMOST (0x00000008)
            GWL_EXSTYLE = -20
            style = user32.GetWindowLongW(self.hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(self.hwnd, GWL_EXSTYLE, style | 0x00080000 | 0x00000020 | 0x00000008)
            
            # Initialize double buffered DC & 32-bit DIB Bitmap once to prevent leaks
            self.dpi_scale = 1.0
            self.hdc_screen = None
            try:
                self.hdc_screen = user32.GetDC(0)
                if self.hdc_screen:
                    dpi_x = gdi32.GetDeviceCaps(self.hdc_screen, 88)
                    self.dpi_scale = dpi_x / 96.0
                self.hdc_mem = gdi32.CreateCompatibleDC(self.hdc_screen)
            finally:
                if self.hdc_screen:
                    user32.ReleaseDC(0, self.hdc_screen)
                    self.hdc_screen = None
            
            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = self.screen_width
            bmi.bmiHeader.biHeight = -self.screen_height  # Top-down DIB Section (negative height)
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0              # BI_RGB
            
            self.hbitmap = gdi32.CreateDIBSection(
                self.hdc_mem,
                byref(bmi),
                0,
                byref(self.pixel_ptr),
                None,
                0
            )
            
            self.old_bitmap = gdi32.SelectObject(self.hdc_mem, self.hbitmap)

    def update_layered(self, bgra_bytes):
        """Draws the BGRA frame buffer to the screen using UpdateLayeredWindow."""
        if sys.platform != "win32" or not self.hwnd or not self.hdc_mem or not self.pixel_ptr:
            return
            
        # Bulk copy pixels directly into the GDI DIB section pointer
        ctypes.memmove(self.pixel_ptr, bgra_bytes, len(bgra_bytes))
        
        dst_pos = POINT(self.screen_x, self.screen_y)
        src_pos = POINT(0, 0)
        win_size = SIZE(self.screen_width, self.screen_height)
        
        # SourceConstantAlpha = 255, AlphaFormat = AC_SRC_ALPHA (1)
        blend = BLENDFUNCTION(0, 0, 255, 1)
        
        user32.UpdateLayeredWindow(
            self.hwnd,
            None,
            byref(dst_pos),
            byref(win_size),
            self.hdc_mem,
            byref(src_pos),
            0,
            byref(blend),
            2  # ULW_ALPHA
        )
        
    def destroy(self):
        """Releases and deletes all GDI objects cleanly to prevent system memory leaks."""
        if sys.platform == "win32":
            if self.hdc_mem:
                if self.old_bitmap:
                    gdi32.SelectObject(self.hdc_mem, self.old_bitmap)
                    self.old_bitmap = None
                gdi32.DeleteDC(self.hdc_mem)
                self.hdc_mem = None
            if self.hbitmap:
                gdi32.DeleteObject(self.hbitmap)
                self.hbitmap = None
        super().destroy()


class SpotlightRenderer:
    """Renders a semi-transparent black screen overlay with a transparent spotlight cursor cutout."""
    def __init__(self, controller):
        self.controller = controller
        self.mask_size = 500
        self.inner_radius = 220
        self.outer_radius = 250
        
        # Precompute the radial gradient spotlight cutout mask once at startup
        center = self.mask_size // 2
        y, x = np.ogrid[:self.mask_size, :self.mask_size]
        dist = np.sqrt((x - center)**2 + (y - center)**2)
        
        # Compute mask values:
        # dist < 220px -> 0 (fully transparent)
        # dist > 250px -> 102 (backdrop opacity level: 40% of 255)
        # 220px <= dist <= 250px -> linear gradient transition
        mask_arr = np.clip(
            (dist - self.inner_radius) / (self.outer_radius - self.inner_radius) * 102,
            0, 102
        ).astype(np.uint8)
        self.spotlight_mask_img = Image.fromarray(mask_arr, mode="L")
        
    def render(self, draw_img, screen_mask, cx, cy, screen_x, screen_y):
        """Pastes the precomputed cutout mask onto the screen-wide mask at local cursor coordinates."""
        lx = cx - screen_x
        ly = cy - screen_y
        
        # Position mask center exactly at local cursor
        paste_x = int(lx - self.mask_size // 2)
        paste_y = int(ly - self.mask_size // 2)
        screen_mask.paste(self.spotlight_mask_img, (paste_x, paste_y))


class KeystrokeVisualizer:
    """Decodes raw VK codes, checks for teleprompter focus exclusions, and paints fading keystroke display panels."""
    def __init__(self, controller):
        self.controller = controller
        self.buffer = []
        self.last_key_time = 0
        self.fade_duration = 3.0  # Duration (seconds) keystrokes remain on screen
        self.max_buffer_size = 28
        
        self.shift_pressed = False
        self.ctrl_pressed = False
        self.alt_pressed = False
        
    def add_key(self, vk_code, is_down):
        """Decodes raw keyboard events, tracking modifier states and skipping private window logging."""
        # 1. Capture modifier key transitions
        if vk_code in (0x10, 0xA0, 0xA1):  # VK_SHIFT, VK_LSHIFT, VK_RSHIFT
            self.shift_pressed = is_down
            return
        elif vk_code in (0x11, 0xA2, 0xA3):  # VK_CONTROL, VK_LCONTROL, VK_RCONTROL
            self.ctrl_pressed = is_down
            return
        elif vk_code in (0x12, 0xA4, 0xA5):  # VK_MENU, VK_LMENU, VK_RMENU
            self.alt_pressed = is_down
            return
            
        if not is_down:
            return
            
        # 2. Private Window Focus Check
        if sys.platform == "win32":
            fg_hwnd = user32.GetForegroundWindow()
            tele_hwnd = self.controller.get_teleprompter_hwnd()
            is_private = False
            
            if tele_hwnd and fg_hwnd == tele_hwnd:
                is_private = True
            else:
                length = user32.GetWindowTextLengthW(fg_hwnd)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(fg_hwnd, buff, length + 1)
                    if "Nextlun Teleprompter" in buff.value:
                        is_private = True
                        
            if is_private:
                # Silently drop the keystroke when private typing window/teleprompter has focus
                return
                
        # 3. Decode characters
        key_str = self.decode_vk(vk_code)
        if not key_str:
            return
            
        self.last_key_time = time.time()
        
        if key_str == "[Backspace]":
            if self.buffer:
                self.buffer.pop()
            return
        elif key_str in ("[Esc]", "[Enter]"):
            self.buffer.clear()
            return
            
        # Format compound combination strings
        if self.ctrl_pressed or self.alt_pressed:
            mods = []
            if self.ctrl_pressed:
                mods.append("Ctrl")
            if self.shift_pressed:
                mods.append("Shift")
            if self.alt_pressed:
                mods.append("Alt")
            mods.append(key_str.replace("[", "").replace("]", ""))
            combo = f"[{'+'.join(mods)}]"
            self.buffer.append(combo)
        else:
            self.buffer.append(key_str)
            
        if len(self.buffer) > self.max_buffer_size:
            self.buffer.pop(0)

    def decode_vk(self, vk_code):
        """Translates virtual key code to a readable character string."""
        if vk_code in SPECIAL_KEYS:
            return SPECIAL_KEYS[vk_code]
            
        # Alphabet
        if 0x41 <= vk_code <= 0x5A:
            char = chr(vk_code)
            return char if self.shift_pressed else char.lower()
            
        # Numeric keys
        if 0x30 <= vk_code <= 0x39:
            num = chr(vk_code)
            if self.shift_pressed:
                shift_map = {
                    "1": "!", "2": "@", "3": "#", "4": "$", "5": "%",
                    "6": "^", "7": "&", "8": "*", "9": "(", "0": ")"
                }
                return shift_map.get(num, num)
            return num
            
        # Common OEM character symbols
        oem_map = {
            0xBA: (";", ":"),
            0xBB: ("=", "+"),
            0xBC: (",", "<"),
            0xBD: ("-", "_"),
            0xBE: (".", ">"),
            0xBF: ("/", "?"),
            0xC0: ("`", "~"),
            0xDB: ("[", "{"),
            0xDC: ("\\", "|"),
            0xDD: ("]", "}"),
            0xDE: ("'", '"'),
            0x20: (" ", " "),
        }
        if vk_code in oem_map:
            normal, shifted = oem_map[vk_code]
            return shifted if self.shift_pressed else normal
            
        return None

    def render(self, draw_img):
        """Paints the decoded keys inside a beautiful rounded dashboard box."""
        if not self.buffer:
            return
            
        now = time.time()
        time_since_last = now - self.last_key_time
        if time_since_last >= self.fade_duration:
            self.buffer.clear()
            return
            
        fade_factor = 1.0
        if time_since_last > self.fade_duration - 1.0:
            # Fade out smoothly over the final second
            fade_factor = 1.0 - (time_since_last - (self.fade_duration - 1.0))
            
        text = "".join(self.buffer)
        
        try:
            font = ImageFont.truetype("arial.ttf", 22)
        except Exception:
            font = ImageFont.load_default()
            
        # Fetch text bounding metrics
        try:
            bbox = font.getbbox(text)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]
        except AttributeError:
            text_width, text_height = font.getsize(text)
            
        padding_x = 22
        padding_y = 12
        panel_width = max(text_width + padding_x * 2, 220)
        panel_height = text_height + padding_y * 2
        
        screen_width, screen_height = draw_img.size
        center_x = screen_width // 2
        panel_x1 = center_x - panel_width // 2
        panel_y1 = screen_height - 140
        panel_x2 = center_x + panel_width // 2
        panel_y2 = panel_y1 + panel_height
        
        draw = ImageDraw.Draw(draw_img)
        
        bg_alpha = int(200 * fade_factor)
        border_alpha = int(160 * fade_factor)
        text_alpha = int(255 * fade_factor)
        
        # Rounded semi-transparent container panel
        draw.rounded_rectangle(
            [panel_x1, panel_y1, panel_x2, panel_y2],
            radius=10,
            fill=(15, 15, 15, bg_alpha),
            outline=(46, 204, 113, border_alpha),  # Emerald green outline border
            width=2
        )
        
        # Center-positioned keystroke text
        draw.text(
            (panel_x1 + padding_x, panel_y1 + padding_y),
            text,
            font=font,
            fill=(255, 255, 255, text_alpha)
        )


class DesktopHider:
    """Manages hiding/revealing Windows taskbars, desktop icons, and saving/restoring running application window layouts."""
    def __init__(self, controller):
        self.controller = controller
        self.saved_placements = []
        self.hidden_shell_hwnds = []
        self.is_hidden = False
        
    def hide_desktop(self):
        """Hides shell taskbars, icons, and minimizes active program windows."""
        if sys.platform != "win32":
            logger.warning("Desktop hiding capabilities are only supported on Windows systems.")
            return
            
        if self.is_hidden:
            return
            
        self.saved_placements.clear()
        self.hidden_shell_hwnds.clear()
        
        # 1. Hide primary and secondary taskbars
        for class_name in ["Shell_TrayWnd", "Shell_SecondaryTrayWnd"]:
            hwnd = user32.FindWindowW(class_name, None)
            if hwnd and user32.IsWindowVisible(hwnd):
                user32.ShowWindow(hwnd, 0)  # SW_HIDE = 0
                self.hidden_shell_hwnds.append(hwnd)
                
        # 2. Hide desktop icons (SHELLDLL_DefView)
        hwnd_icons = find_desktop_icons_window()
        if hwnd_icons and user32.IsWindowVisible(hwnd_icons):
            user32.ShowWindow(hwnd_icons, 0)  # SW_HIDE = 0
            self.hidden_shell_hwnds.append(hwnd_icons)
            
        # 3. Minimize running application windows, capturing their layouts for recovery
        exclude_hwnds = self.controller.get_app_hwnds()
        
        def enum_windows_proc(hwnd, lParam):
            if hwnd in exclude_hwnds:
                return True
                
            if not user32.IsWindowVisible(hwnd):
                return True
                
            class_name = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, class_name, 256)
            if class_name.value in ["Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"]:
                return True
                
            length = user32.GetWindowTextLengthW(hwnd)
            if length == 0:
                return True
                
            # Filter children / non-topmost application windows
            if user32.GetWindow(hwnd, 4) != 0:  # GW_OWNER = 4
                return True
                
            # Get placement and minimize
            wp = WINDOWPLACEMENT()
            wp.length = sizeof(WINDOWPLACEMENT)
            if user32.GetWindowPlacement(hwnd, byref(wp)):
                if wp.showCmd != 2:  # SW_SHOWMINIMIZED = 2
                    self.saved_placements.append((hwnd, wp))
                    user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE = 6
                    
            return True
            
        enum_windows_callback = WNDENUMPROC(enum_windows_proc)
        user32.EnumWindows(enum_windows_callback, 0)
        self.is_hidden = True
        logger.info("Desktop cleaned: Shell elements hidden and active applications minimized.")

    def restore_desktop(self):
        """Restores taskbars, desktop icons, and returns minimized windows to original layouts."""
        if sys.platform != "win32" or not self.is_hidden:
            return
            
        # 1. Restore taskbars and desktop icons
        for hwnd in self.hidden_shell_hwnds:
            if user32.IsWindow(hwnd):
                user32.ShowWindow(hwnd, 5)  # SW_SHOW = 5
        self.hidden_shell_hwnds.clear()
        
        # 2. Restore exact window placements
        for hwnd, wp in self.saved_placements:
            if user32.IsWindow(hwnd):
                user32.SetWindowPlacement(hwnd, byref(wp))
        self.saved_placements.clear()
        
        self.is_hidden = False
        logger.info("Desktop and window arrangements fully restored.")


class MatrixGridOverlay:
    """Renders 3x3 or 4x4 grid lines on transparent canvas and translates coordinates."""
    def __init__(self, controller):
        self.controller = controller
        self.grid_size = 3  # Default 3x3
        self.active = False

    def render(self, draw_img):
        if not self.active:
            return

        width, height = draw_img.size
        draw = ImageDraw.Draw(draw_img)

        # Grid lines color: semi-transparent emerald green
        grid_color = (46, 204, 113, 180)
        font_color = (255, 255, 255, 220)

        # Load font
        try:
            font = ImageFont.truetype("arial.ttf", 16)
        except Exception:
            font = ImageFont.load_default()

        # Draw vertical lines
        for i in range(1, self.grid_size):
            x = int(width * (i / self.grid_size))
            draw.line([(x, 0), (x, height)], fill=grid_color, width=2)

        # Draw horizontal lines
        for i in range(1, self.grid_size):
            y = int(height * (i / self.grid_size))
            draw.line([(0, y), (width, y)], fill=grid_color, width=2)

        # Draw cell labels (row, col) at the center of each cell
        for r in range(self.grid_size):
            for c in range(self.grid_size):
                cell_x1 = int(width * (c / self.grid_size))
                cell_y1 = int(height * (r / self.grid_size))
                cell_x2 = int(width * ((c + 1) / self.grid_size))
                cell_y2 = int(height * ((r + 1) / self.grid_size))

                center_x = (cell_x1 + cell_x2) // 2
                center_y = (cell_y1 + cell_y2) // 2

                label = f"({r},{c})"
                try:
                    bbox = font.getbbox(label)
                    tw = bbox[2] - bbox[0]
                    th = bbox[3] - bbox[1]
                except AttributeError:
                    tw, th = font.getsize(label)

                draw.rectangle(
                    [center_x - tw//2 - 4, center_y - th//2 - 4, center_x + tw//2 + 4, center_y + th//2 + 4],
                    fill=(15, 15, 15, 120),
                    outline=grid_color,
                    width=1
                )
                draw.text((center_x - tw//2, center_y - th//2 - 2), label, font=font, fill=font_color)

    def get_cell_from_coords(self, px, py):
        """Translates physical coordinates into grid row/col indices."""
        if not self.controller.overlay_window:
            return None

        screen_x = self.controller.overlay_window.screen_x
        screen_y = self.controller.overlay_window.screen_y
        logical_width = self.controller.overlay_window.screen_width
        logical_height = self.controller.overlay_window.screen_height

        # Calculate DPI scale on Windows (reading cached window property)
        dpi_scale = 1.0
        if self.controller.overlay_window:
            dpi_scale = getattr(self.controller.overlay_window, "dpi_scale", 1.0)

        physical_width = logical_width * dpi_scale
        physical_height = logical_height * dpi_scale

        # Subtract physical screen offset
        lx = px - screen_x
        ly = py - screen_y

        if physical_width > 0 and physical_height > 0:
            if 0 <= lx <= physical_width and 0 <= ly <= physical_height:
                col = int(lx / physical_width * self.grid_size)
                row = int(ly / physical_height * self.grid_size)
                col = max(0, min(self.grid_size - 1, col))
                row = max(0, min(self.grid_size - 1, row))
                return row, col
        return None


class JupyterIsolator:
    """Detects active Jupyter cell boundaries and renders blurred/dimmed background filter outside it."""
    def __init__(self, controller):
        self.controller = controller
        self.active = False
        self.thread = None
        self.stop_event = threading.Event()
        self.lock = threading.Lock()

        # Active cell coordinates (logical pixels)
        self.active_cell_rect = None  # (x, y, w, h)
        self.blurred_screen_img = None  # PIL Image

    def start(self):
        self.active = True
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.active = False
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=1.0)
            self.thread = None
        with self.lock:
            self.active_cell_rect = None
            self.blurred_screen_img = None

    def _run_loop(self):
        # Lazy-load mss and cv2
        try:
            import mss
            import cv2
        except ImportError as e:
            logger.error("Failed to lazy-load mss or cv2: %s", e)
            return

        while not self.stop_event.is_set():
            try:
                self._update_isolation(mss, cv2)
            except Exception as e:
                logger.error("Error in JupyterIsolator update: %s", e)
            time.sleep(0.1)  # 10 FPS

    def _update_isolation(self, mss_lib, cv2_lib):
        if not self.controller.overlay_window:
            return

        screen_x = self.controller.overlay_window.screen_x
        screen_y = self.controller.overlay_window.screen_y
        logical_width = self.controller.overlay_window.screen_width
        logical_height = self.controller.overlay_window.screen_height

        # DPI scale detection (cache-optimized)
        dpi_scale = 1.0
        if self.controller.overlay_window:
            dpi_scale = getattr(self.controller.overlay_window, "dpi_scale", 1.0)

        physical_width = int(logical_width * dpi_scale)
        physical_height = int(logical_height * dpi_scale)

        # Capture screen region
        with mss_lib.mss() as sct:
            monitor = {
                "top": int(screen_y),
                "left": int(screen_x),
                "width": physical_width,
                "height": physical_height
            }
            screenshot = sct.grab(monitor)

        np_img = np.array(screenshot)

        # Detect mouse cursor physical position
        if sys.platform == "win32":
            pt = POINT()
            user32.GetCursorPos(byref(pt))
            mx, my = pt.x, pt.y
        else:
            mx, my = self.controller.overlay_window.winfo_pointerxy()

        # Scale down for massive performance improvements in computer vision & blur loops
        cv_scale = 0.25
        small_width = int(physical_width * cv_scale)
        small_height = int(physical_height * cv_scale)
        small_np = cv2_lib.resize(np_img, (small_width, small_height), interpolation=cv2_lib.INTER_AREA)

        lmx = mx - screen_x
        lmy = my - screen_y

        # Convert to grayscale
        gray = cv2_lib.cvtColor(small_np, cv2_lib.COLOR_BGRA2GRAY)

        # Find contours using adaptive thresholding on downsampled image
        thresh = cv2_lib.adaptiveThreshold(
            gray, 255, cv2_lib.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2_lib.THRESH_BINARY_INV, 11, 2
        )

        contours, _ = cv2_lib.findContours(thresh, cv2_lib.RETR_EXTERNAL, cv2_lib.CHAIN_APPROX_SIMPLE)

        active_cell = None
        for contour in contours:
            peri = cv2_lib.arcLength(contour, True)
            approx = cv2_lib.approxPolyDP(contour, 0.02 * peri, True)

            if len(approx) == 4:
                x, y, w, h = cv2_lib.boundingRect(approx)
                if w > (100 * cv_scale) and h > (30 * cv_scale) and w < (small_width - 10 * cv_scale) and h < (small_height - 10 * cv_scale):
                    if x <= (lmx * cv_scale) <= x + w and y <= (lmy * cv_scale) <= y + h:
                        if active_cell is None or (w * h < active_cell[2] * active_cell[3]):
                            active_cell = (x, y, w, h)

        # Update values thread-safely
        with self.lock:
            if active_cell:
                # Convert back from downsampled space and physical space to logical pixels
                self.active_cell_rect = (
                    (active_cell[0] / cv_scale) / dpi_scale,
                    (active_cell[1] / cv_scale) / dpi_scale,
                    (active_cell[2] / cv_scale) / dpi_scale,
                    (active_cell[3] / cv_scale) / dpi_scale
                )
            else:
                self.active_cell_rect = None

            # Apply Gaussian blur on downsampled captured screen (highly optimized) and dim
            # Kernel (13, 13) on 0.25x image approximates (51, 51) on 1x image
            blurred_small = cv2_lib.GaussianBlur(small_np, (13, 13), 0)
            blurred_small_rgba = cv2_lib.cvtColor(blurred_small, cv2_lib.COLOR_BGRA2RGBA)
            
            # Upscale RGBA blurred image back to physical size
            blurred_rgba = cv2_lib.resize(blurred_small_rgba, (physical_width, physical_height), interpolation=cv2_lib.INTER_LINEAR)
            pil_blurred = Image.fromarray(blurred_rgba, mode="RGBA")

            dim_overlay = Image.new("RGBA", pil_blurred.size, (0, 0, 0, 100))
            self.blurred_screen_img = Image.alpha_composite(pil_blurred, dim_overlay)


class OverlayController:
    """Orchestrates all overlay window states, raw thread inputs, and coordinate visual renderings."""
    def __init__(self, main_app):
        self.main_app = main_app
        self.overlay_window = None
        
        # Toggle configurations
        self.is_spotlight_active = False
        self.is_keystroke_active = False
        self.is_trail_active = False
        
        # Dynamic overlays state
        self.trail_points = []
        self.last_trail_pos = None
        self.ripples = []
        
        # Thread-safe queue for background listener actions
        self.event_queue = queue.Queue()
        self.listener_thread = None
        
        # Renderer / Hider Components
        self.spotlight = SpotlightRenderer(self)
        self.keystrokes = KeystrokeVisualizer(self)
        self.desktop_hider = DesktopHider(self)
        self.matrix_grid = MatrixGridOverlay(self)
        self.jupyter_isolator = JupyterIsolator(self)
        
        self.start_overlay_window()
        if sys.platform == "win32":
            self.start_listener()

    def start_overlay_window(self):
        """Spawns the layered overlay window."""
        if self.overlay_window is None:
            self.overlay_window = LayeredOverlayWindow(self.main_app)

    def start_listener(self):
        """Spawns the background Win32 keyboard/mouse hooks thread."""
        if sys.platform != "win32":
            return
            
        def key_callback(vk_code, wParam):
            is_down = wParam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            self.event_queue.put(("key", (vk_code, is_down)))
            
        def mouse_callback(x, y, wParam):
            if wParam in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN):
                self.event_queue.put(("click", (x, y, wParam)))
                
        self.listener_thread = Win32HookListener(key_callback, mouse_callback)
        self.listener_thread.start()

    def stop_overlays(self):
        """Terminates listener thread and cleans up all active overlay window objects."""
        if self.listener_thread:
            self.listener_thread.stop()
            self.listener_thread.join(timeout=1.0)
            self.listener_thread = None
            
        if self.desktop_hider:
            self.desktop_hider.restore_desktop()

        if self.jupyter_isolator:
            self.jupyter_isolator.stop()
            
        if self.overlay_window:
            try:
                self.overlay_window.destroy()
            except Exception:
                pass
            self.overlay_window = None

    def toggle_spotlight(self):
        self.is_spotlight_active = not self.is_spotlight_active
        self.update_visibility()
        return self.is_spotlight_active

    def toggle_keystroke_visualizer(self):
        self.is_keystroke_active = not self.is_keystroke_active
        self.update_visibility()
        return self.is_keystroke_active

    def toggle_cursor_trails(self):
        self.is_trail_active = not self.is_trail_active
        self.update_visibility()
        return self.is_trail_active

    def toggle_hide_desktop(self):
        if self.desktop_hider.is_hidden:
            self.desktop_hider.restore_desktop()
        else:
            self.desktop_hider.hide_desktop()
        return self.desktop_hider.is_hidden

    def toggle_matrix_grid(self):
        self.matrix_grid.active = not self.matrix_grid.active
        self.update_visibility()
        return self.matrix_grid.active

    def toggle_jupyter_isolator(self):
        if self.jupyter_isolator.active:
            self.jupyter_isolator.stop()
        else:
            self.jupyter_isolator.start()
        self.update_visibility()
        return self.jupyter_isolator.active

    def reset_scene(self):
        """Disables all active visuals, clears buffers, and restores desktop structures."""
        self.is_spotlight_active = False
        self.is_keystroke_active = False
        self.is_trail_active = False
        self.trail_points.clear()
        self.ripples.clear()
        self.keystrokes.buffer.clear()
        self.matrix_grid.active = False
        self.jupyter_isolator.stop()
        
        self.desktop_hider.restore_desktop()
        self.update_visibility()

    def update_visibility(self):
        """Hides or reveals the topmost overlay window depending on whether any overlays are active."""
        if not self.overlay_window:
            return
            
        any_active = (self.is_spotlight_active or self.is_trail_active or 
                      self.is_keystroke_active or self.matrix_grid.active or 
                      self.jupyter_isolator.active)
        if any_active:
            if not self.overlay_window.winfo_viewable():
                self.overlay_window.deiconify()
                if sys.platform == "win32":
                    user32.SetWindowPos(self.overlay_window.hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)  # HWND_TOPMOST
        else:
            if self.overlay_window.winfo_viewable():
                self.overlay_window.withdraw()

    def get_app_hwnds(self):
        """Gathers HWND handles of Nextlun's own windows (dashboard, teleprompter, overlay) to avoid modifying them."""
        hwnds = set()
        try:
            main_id = self.main_app.winfo_id()
            if sys.platform == "win32":
                main_hwnd = user32.GetAncestor(main_id, 2)
                hwnds.add(main_hwnd if main_hwnd else main_id)
            else:
                hwnds.add(main_id)
        except Exception:
            pass
            
        try:
            prompter = self.main_app.prompter
            if prompter and prompter.overlay:
                tele_id = prompter.overlay.winfo_id()
                if sys.platform == "win32":
                    tele_hwnd = user32.GetAncestor(tele_id, 2)
                    hwnds.add(tele_hwnd if tele_hwnd else tele_id)
                else:
                    hwnds.add(tele_id)
        except Exception:
            pass
            
        try:
            if self.overlay_window:
                hwnds.add(self.overlay_window.hwnd)
        except Exception:
            pass
            
        return hwnds

    def get_teleprompter_hwnd(self):
        """Resolves the Window handle of the Teleprompter window overlay."""
        try:
            prompter = self.main_app.prompter
            if prompter and prompter.overlay:
                tele_id = prompter.overlay.winfo_id()
                if sys.platform == "win32":
                    top_hwnd = user32.GetAncestor(tele_id, 2)
                    return top_hwnd if top_hwnd else tele_id
                return tele_id
        except Exception:
            pass
        return None

    def process_queue_events(self):
        """Empties queue updates received from background hooks thread."""
        while True:
            try:
                evt_type, data = self.event_queue.get_nowait()
                if evt_type == "key":
                    vk_code, is_down = data
                    self.keystrokes.add_key(vk_code, is_down)
                elif evt_type == "click":
                    x, y, wParam = data
                    # Assign customized ripple outline colors: left = green, right = orange, middle = blue
                    if wParam == WM_LBUTTONDOWN:
                        color = (46, 204, 113)
                    elif wParam == WM_RBUTTONDOWN:
                        color = (230, 126, 34)
                    else:
                        color = (41, 128, 185)
                    self.ripples.append({
                        "pos": (x, y),
                        "time": time.time(),
                        "color": color
                    })
                    
                    if self.matrix_grid.active:
                        cell = self.matrix_grid.get_cell_from_coords(x, y)
                        if cell:
                            row, col = cell
                            logger.info("Matrix Grid clicked: row=%d, col=%d (physical coords: x=%d, y=%d)", row, col, x, y)
                            if hasattr(self.main_app, "status_lbl"):
                                self.main_app.after(0, lambda r=row, c=col: self.main_app.status_lbl.configure(
                                    text=f"Matrix Grid Clicked: Cell ({r}, {c})", text_color="#2ecc71"
                                ))
            except queue.Empty:
                break

    def render_overlay_frame(self):
        """Draws current overlay configurations on a PIL buffer and pushes them to the Layered window."""
        if not self.overlay_window or not self.overlay_window.winfo_viewable():
            return
            
        width = self.overlay_window.screen_width
        height = self.overlay_window.screen_height
        screen_x = self.overlay_window.screen_x
        screen_y = self.overlay_window.screen_y
        
        # Fetch current absolute mouse pointer coordinates
        if sys.platform == "win32":
            pt = POINT()
            user32.GetCursorPos(byref(pt))
            cx, cy = pt.x, pt.y
        else:
            cx, cy = self.overlay_window.winfo_pointerxy()
            
        # 1. Base Opacity Mask Setup (including Jupyter Isolator)
        if self.jupyter_isolator.active:
            with self.jupyter_isolator.lock:
                blurred_img = self.jupyter_isolator.blurred_screen_img
                cell_rect = self.jupyter_isolator.active_cell_rect
            
            if blurred_img:
                if blurred_img.size != (width, height):
                    blurred_img = blurred_img.resize((width, height), Image.Resampling.LANCZOS)
                draw_img = blurred_img.copy()
            else:
                draw_img = Image.new("RGBA", (width, height), (0, 0, 0, 102))
        elif self.is_spotlight_active:
            draw_img = Image.new("RGBA", (width, height), (0, 0, 0, 102))
        else:
            draw_img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            
        # 2. Compute Cutout Masks
        mask = Image.new("L", (width, height), 255)
        
        if self.jupyter_isolator.active and cell_rect:
            mask_draw = ImageDraw.Draw(mask)
            cx_c, cy_c, cw_c, ch_c = cell_rect
            mask_draw.rectangle([cx_c, cy_c, cx_c + cw_c, cy_c + ch_c], fill=0)
            
        if self.is_spotlight_active:
            spotlight_mask = Image.new("L", (width, height), 102)
            self.spotlight.render(draw_img, spotlight_mask, cx, cy, screen_x, screen_y)
            mask = ImageChops.multiply(mask, spotlight_mask)
            
        # Apply mask to draw_img alpha channel
        if self.jupyter_isolator.active or self.is_spotlight_active:
            r_ch, g_ch, b_ch, a_ch = draw_img.split()
            new_a = ImageChops.multiply(a_ch, mask)
            draw_img = Image.merge("RGBA", (r_ch, g_ch, b_ch, new_a))
            
        draw = ImageDraw.Draw(draw_img)
        now = time.time()
        
        # 3. Linear Interpolated Cursor Trails
        if self.is_trail_active:
            if self.last_trail_pos:
                dx = cx - self.last_trail_pos[0]
                dy = cy - self.last_trail_pos[1]
                dist = (dx**2 + dy**2)**0.5
                if dist > 5:
                    steps = int(dist / 5)
                    for i in range(1, steps + 1):
                        t = i / steps
                        ix = self.last_trail_pos[0] + dx * t
                        iy = self.last_trail_pos[1] + dy * t
                        self.trail_points.append({"pos": (ix, iy), "time": now})
                else:
                    self.trail_points.append({"pos": (cx, cy), "time": now})
            else:
                self.trail_points.append({"pos": (cx, cy), "time": now})
                
            self.last_trail_pos = (cx, cy)
            
            trail_dur = 0.4
            self.trail_points = [p for p in self.trail_points if now - p["time"] < trail_dur]
            for p in self.trail_points:
                age = now - p["time"]
                u = age / trail_dur
                alpha = int(180 * (1 - u))
                r = int(8 * (1 - u))
                if r < 1:
                    r = 1
                lx = p["pos"][0] - screen_x
                ly = p["pos"][1] - screen_y
                draw.ellipse([lx - r, ly - r, lx + r, ly + r], fill=(46, 204, 113, alpha))
        else:
            self.last_trail_pos = None
            self.trail_points.clear()
            
        # 4. Quadratic Ripple Animation Rendering
        ripple_dur = 0.4
        max_ripple_radius = 40
        self.ripples = [r for r in self.ripples if now - r["time"] < ripple_dur]
        for r in self.ripples:
            age = now - r["time"]
            u = age / ripple_dur
            radius = max_ripple_radius * (u * (2 - u))
            alpha = int(255 * (1 - u)**2)
            
            lx = r["pos"][0] - screen_x
            ly = r["pos"][1] - screen_y
            
            draw.ellipse(
                [lx - radius, ly - radius, lx + radius, ly + radius],
                outline=(*r["color"], alpha),
                width=3
            )
            
        # 5. Render Keystroke box overlays
        if self.is_keystroke_active:
            self.keystrokes.render(draw_img)
            
        # 6. Render Matrix Grid lines
        if self.matrix_grid.active:
            self.matrix_grid.render(draw_img)
            
        # 7. Format conversion to BGRA for GDI transmission
        bgra_bytes = draw_img.tobytes("raw", "BGRA")
        
        self.overlay_window.update_layered(bgra_bytes)
