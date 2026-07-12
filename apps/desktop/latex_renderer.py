import sys
import ctypes
import customtkinter as ctk
from PIL import Image, ImageTk
import numpy as np
import threading
import logging
import io
import subprocess
import shutil

logger = logging.getLogger("Nextlun.LaTeXRenderer")

class LaTeXRenderer(ctk.CTkToplevel):
    _matplotlib_loaded = False
    _MathTextParser = None
    _parser = None
    _loading_error = None

    @classmethod
    def start_loading(cls):
        """Starts background thread to import matplotlib and initialize parser."""
        def load():
            try:
                # Dynamic import inside the thread
                from matplotlib.mathtext import MathTextParser
                cls._MathTextParser = MathTextParser
                cls._parser = MathTextParser("agg")
                cls._matplotlib_loaded = True
                logger.info("Matplotlib MathTextParser loaded successfully in background.")
            except Exception as e:
                cls._loading_error = str(e)
                logger.error("Failed to load matplotlib: %s", e)

        thread = threading.Thread(target=load, daemon=True)
        thread.start()

    def __init__(self, parent):
        super().__init__(parent)
        self.title("LaTeX Equation Editor")
        self.geometry("600x450")
        self.resizable(True, True)

        # Keep window on top
        self.attributes("-topmost", True)

        self.parent = parent
        self.current_image = None
        self._render_timer = None

        # Build UI layout
        self.setup_ui()

        # If not loaded yet, check loading status periodically
        self.check_loading_status()

    def setup_ui(self):
        # Title Label
        title_lbl = ctk.CTkLabel(self, text="LaTeX Equation Editor", font=("Outfit", 16, "bold"))
        title_lbl.pack(pady=10)

        # Text area for equation input
        self.input_frame = ctk.CTkFrame(self)
        self.input_frame.pack(fill="x", padx=20, pady=5)

        input_lbl = ctk.CTkLabel(self.input_frame, text="Enter TeX equation (e.g., \\alpha = \\beta^2):", font=("Outfit", 12))
        input_lbl.pack(anchor="w", padx=10, pady=2)

        # Textbox for equation
        self.text_entry = ctk.CTkTextbox(self.input_frame, height=80, font=("Consolas", 12))
        self.text_entry.pack(fill="x", padx=10, pady=5)
        self.text_entry.insert("1.0", r"\alpha = \beta^2 + \gamma_i")

        # Bind key release to automatic preview rendering
        self.text_entry.bind("<KeyRelease>", self.on_key_release)

        # Preview Area
        self.preview_frame = ctk.CTkFrame(self)
        self.preview_frame.pack(fill="both", expand=True, padx=20, pady=10)

        preview_title = ctk.CTkLabel(self.preview_frame, text="Preview:", font=("Outfit", 12, "bold"))
        preview_title.pack(anchor="w", padx=10, pady=2)

        # Canvas/Label for PIL Image display
        self.preview_label = ctk.CTkLabel(self.preview_frame, text="Loading Matplotlib...", fg_color="transparent")
        self.preview_label.pack(fill="both", expand=True, padx=10, pady=5)

        # Button controls
        self.buttons_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.buttons_frame.pack(fill="x", padx=20, pady=10)

        self.render_btn = ctk.CTkButton(
            self.buttons_frame, text="Render Preview", font=("Outfit", 12),
            command=self.render_equation
        )
        self.render_btn.pack(side="left", padx=5)

        self.copy_btn = ctk.CTkButton(
            self.buttons_frame, text="Copy to Clipboard", font=("Outfit", 12),
            fg_color="#2ecc71", hover_color="#27ae60",
            command=self.copy_to_clipboard
        )
        self.copy_btn.pack(side="right", padx=5)

        # Status Label
        self.status_lbl = ctk.CTkLabel(self, text="", font=("Outfit", 11), text_color="#7f8c8d")
        self.status_lbl.pack(pady=5)

    def check_loading_status(self):
        if LaTeXRenderer._matplotlib_loaded:
            self.status_lbl.configure(text="Matplotlib loaded. Ready to render.", text_color="#2ecc71")
            self.preview_label.configure(text="Enter equation and press Render.")
            self.render_equation()
        elif LaTeXRenderer._loading_error:
            self.status_lbl.configure(text=f"Error loading Matplotlib: {LaTeXRenderer._loading_error}", text_color="#e74c3c")
            self.preview_label.configure(text="Failed to load renderer.")
        else:
            self.status_lbl.configure(text="Loading renderer in background...", text_color="#f1c40f")
            self.after(200, self.check_loading_status)

    def render_equation(self):
        if not LaTeXRenderer._matplotlib_loaded:
            self.status_lbl.configure(text="Renderer is not loaded yet.", text_color="#f1c40f")
            return

        tex_string = self.text_entry.get("1.0", "end-1c").strip()
        if not tex_string:
            self.preview_label.configure(image=None, text="Empty equation.")
            self.current_image = None
            return

        if not tex_string.startswith("$"):
            tex_string = f"${tex_string}$"

        try:
            res = LaTeXRenderer._parser.parse(tex_string, dpi=120)
            arr = np.asarray(res.image)

            if arr.size == 0 or arr.max() == 0:
                self.status_lbl.configure(text="Rendered empty image.", text_color="#e74c3c")
                return

            # Crop to bounds (bounding box of non-zero elements)
            non_zero = np.argwhere(arr > 0)
            if non_zero.size > 0:
                y_min, x_min = non_zero.min(axis=0)
                y_max, x_max = non_zero.max(axis=0)
                padding = 2
                y_min = max(0, y_min - padding)
                x_min = max(0, x_min - padding)
                y_max = min(arr.shape[0] - 1, y_max + padding)
                x_max = min(arr.shape[1] - 1, x_max + padding)
                arr = arr[y_min:y_max+1, x_min:x_max+1]

            alpha_img = Image.fromarray(arr, mode="L")
            pil_img = Image.new("RGBA", alpha_img.size, (255, 255, 255, 0))
            pil_img.putalpha(alpha_img)
            self.current_image = pil_img

            img_tk = ImageTk.PhotoImage(pil_img)
            self.preview_label.configure(image=img_tk, text="")
            self.preview_label._image_ref = img_tk

            self.status_lbl.configure(text="Render successful.", text_color="#2ecc71")
        except Exception as e:
            self.status_lbl.configure(text=f"Render error: {e}", text_color="#e74c3c")

    def on_key_release(self, event):
        if self._render_timer:
            self.after_cancel(self._render_timer)
        self._render_timer = self.after(300, self.render_equation)

    def get_clipboard_image(self):
        if self.current_image is None:
            return None

        arr = np.array(self.current_image)[..., 3]
        h, w = arr.shape
        rgb_arr = np.ones((h, w, 3), dtype=np.uint8) * 255
        rgb_arr[..., 0] = 255 - arr
        rgb_arr[..., 1] = 255 - arr
        rgb_arr[..., 2] = 255 - arr

        return Image.fromarray(rgb_arr, mode="RGB")

    def copy_to_clipboard(self):
        if self.current_image is None:
            self.status_lbl.configure(text="No image to copy.", text_color="#e74c3c")
            return

        try:
            clipboard_img = self.get_clipboard_image()
            if clipboard_img is None:
                return

            if sys.platform == "win32":
                output = io.BytesIO()
                clipboard_img.save(output, format="BMP")
                bmp_data = output.getvalue()
                output.close()

                dib_data = bmp_data[14:]

                GMEM_MOVEABLE = 0x0002
                CF_DIB = 8

                h_global = ctypes.windll.kernel32.GlobalAlloc(GMEM_MOVEABLE, len(dib_data))
                if not h_global:
                    raise ctypes.WinError()

                try:
                    p_data = ctypes.windll.kernel32.GlobalLock(h_global)
                    if not p_data:
                        raise ctypes.WinError()

                    try:
                        ctypes.memmove(p_data, dib_data, len(dib_data))
                    finally:
                        ctypes.windll.kernel32.GlobalUnlock(h_global)

                    if not ctypes.windll.user32.OpenClipboard(None):
                        raise ctypes.WinError()

                    try:
                        ctypes.windll.user32.EmptyClipboard()
                        res = ctypes.windll.user32.SetClipboardData(CF_DIB, h_global)
                        if not res:
                            raise ctypes.WinError()
                        h_global = None
                    finally:
                        ctypes.windll.user32.CloseClipboard()
                finally:
                    if h_global:
                        ctypes.windll.kernel32.GlobalFree(h_global)

                self.status_lbl.configure(text="Copied to Windows clipboard (CF_DIB).", text_color="#2ecc71")

            else:
                output = io.BytesIO()
                clipboard_img.save(output, format="PNG")
                png_data = output.getvalue()
                output.close()

                copied = False
                if shutil.which("wl-copy"):
                    try:
                        subprocess.run(["wl-copy", "--type", "image/png"], input=png_data, check=True)
                        copied = True
                    except Exception as e:
                        logger.error("wl-copy failed: %s", e)

                if not copied and shutil.which("xclip"):
                    try:
                        subprocess.run(["xclip", "-selection", "clipboard", "-t", "image/png"], input=png_data, check=True)
                        copied = True
                    except Exception as e:
                        logger.error("xclip failed: %s", e)

                if copied:
                    self.status_lbl.configure(text="Copied to Linux clipboard.", text_color="#2ecc71")
                else:
                    self.status_lbl.configure(text="Failed: Install xclip or wl-copy.", text_color="#e74c3c")

        except Exception as e:
            self.status_lbl.configure(text=f"Clipboard copy error: {e}", text_color="#e74c3c")

# Start background loading thread automatically on module import
LaTeXRenderer.start_loading()
