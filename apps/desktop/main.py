import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog
import os
import sys
import logging
import time
import asyncio
import websockets
import json
import threading
from teleprompter import TeleprompterManager
from recorder import FFmpegRecorder
from avatar import AvatarTracker
from overlays import OverlayController
from latex_renderer import LaTeXRenderer
from carbon_generator import CarbonGenerator

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("Nextlun.Main")

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

class WebSocketServerThread(threading.Thread):
    def __init__(self, app):
        super().__init__(daemon=True)
        self.app = app
        self.loop = None
        self.server = None

    def run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        
        async def handler(websocket, path=None):
            async for message in websocket:
                try:
                    data = json.loads(message)
                    action = data.get("action")
                    if action == "sync_slide":
                        slide_num = int(data.get("slide", 1))
                        self.app.after(0, self.app.prompter.jump_to_slide, slide_num)
                    elif action == "toggle_record":
                        self.app.after(0, self.app.toggle_rec)
                except Exception as e:
                    logger.error("Error processing websocket message: %s", e)

        async def start_server():
            self.server = await websockets.serve(handler, "127.0.0.1", 8765)
            logger.info("WebSocket Server active on ws://127.0.0.1:8765")
            await asyncio.Future()  # run forever

        self.loop.run_until_complete(start_server())

class StudioDashboard(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Nextlun Video Production Studio")
        self.geometry("750x880")
        self.resizable(False, False)

        # Initialize engines
        self.recorder = FFmpegRecorder()
        self.prompter = TeleprompterManager(self)
        self.avatar = AvatarTracker()
        self.overlay_controller = OverlayController(self)

        # Start WebSocket server
        self.ws_thread = WebSocketServerThread(self)
        self.ws_thread.start()

        # Initialize active noise suppression helper if sounddevice/numpy is operational
        try:
            from noise_killer import NearFieldNoiseFilter
            self.noise_filter = NearFieldNoiseFilter()
            self.noise_filter.start()
        except Exception as e:
            logger.warning("Could not initialize standalone noise filter: %s", e)
            self.noise_filter = None

        # Build UI Elements
        self.setup_ui()
        
        # Load Global Keyboard Shortcuts
        self.setup_hotkeys()

        # Start Overlay Polling Loop
        self.after(16, self.poll_overlay_events)

    def setup_ui(self):
        # Header Banner
        header = ctk.CTkLabel(self, text="Nextlun Local-First Studio", font=("Outfit", 24, "bold"))
        header.pack(pady=15)

        # Main Grid Layout (Left Controls / Right Scripting)
        main_frame = ctk.CTkFrame(self)
        main_frame.pack(pady=5, padx=15, fill="both", expand=True)
        main_frame.columnconfigure(0, weight=4)
        main_frame.columnconfigure(1, weight=6)
        main_frame.rowconfigure(0, weight=1)

        # --- LEFT PANEL: CONTROL BOARD ---
        left_panel = ctk.CTkFrame(main_frame, fg_color="transparent")
        left_panel.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")

        self.rec_btn = ctk.CTkButton(
            left_panel, text="[F9] Start Recording", font=("Outfit", 14, "bold"),
            fg_color="#2ecc71", hover_color="#27ae60", height=45,
            command=self.toggle_rec
        )
        self.rec_btn.pack(fill="x", pady=10)

        self.prompt_btn = ctk.CTkButton(
            left_panel, text="[Ctrl+Shift+T] Open Teleprompter", font=("Outfit", 13),
            fg_color="#9b59b6", hover_color="#8e44ad", height=38,
            command=self.toggle_prompt
        )
        self.prompt_btn.pack(fill="x", pady=8)

        self.avatar_btn = ctk.CTkButton(
            left_panel, text="[Ctrl+Shift+M] Enable Face Mask", font=("Outfit", 13),
            fg_color="#e67e22", hover_color="#d35400", height=38,
            command=self.toggle_avatar
        )
        self.avatar_btn.pack(fill="x", pady=8)

        # Mic Noise Calibration Button
        self.calib_btn = ctk.CTkButton(
            left_panel, text="[Ctrl+Shift+N] Calibrate Mic Noise (1s)", font=("Outfit", 13),
            fg_color="#2980b9", hover_color="#3498db", height=38,
            command=self.calibrate_noise
        )
        self.calib_btn.pack(fill="x", pady=8)

        # Spotlight Overlay Button
        self.spotlight_btn = ctk.CTkButton(
            left_panel, text="[F10] Enable Spotlight", font=("Outfit", 13),
            fg_color="#34495e", hover_color="#2c3e50", height=38,
            command=self.toggle_spotlight
        )
        self.spotlight_btn.pack(fill="x", pady=8)

        # Keystroke Visualizer Button
        self.keystroke_btn = ctk.CTkButton(
            left_panel, text="[F11] Enable Keystroke Log", font=("Outfit", 13),
            fg_color="#34495e", hover_color="#2c3e50", height=38,
            command=self.toggle_keystroke
        )
        self.keystroke_btn.pack(fill="x", pady=8)

        # Cursor Trails Button
        self.trail_btn = ctk.CTkButton(
            left_panel, text="[Ctrl+Shift+K] Enable Trails", font=("Outfit", 13),
            fg_color="#34495e", hover_color="#2c3e50", height=38,
            command=self.toggle_trails
        )
        self.trail_btn.pack(fill="x", pady=8)

        # Hide Desktop Button
        self.hidedesktop_btn = ctk.CTkButton(
            left_panel, text="[Ctrl+Shift+D] Clean Desktop", font=("Outfit", 13),
            fg_color="#34495e", hover_color="#2c3e50", height=38,
            command=self.toggle_hide_desktop
        )
        self.hidedesktop_btn.pack(fill="x", pady=8)

        # Matrix Grid Button
        self.grid_btn = ctk.CTkButton(
            left_panel, text="[Ctrl+Shift+G] Enable Grid", font=("Outfit", 13),
            fg_color="#34495e", hover_color="#2c3e50", height=38,
            command=self.toggle_matrix_grid
        )
        self.grid_btn.pack(fill="x", pady=8)

        # Jupyter Isolator Button
        self.jupyter_btn = ctk.CTkButton(
            left_panel, text="[Ctrl+Shift+J] Enable Jupyter Isolator", font=("Outfit", 13),
            fg_color="#34495e", hover_color="#2c3e50", height=38,
            command=self.toggle_jupyter_isolation
        )
        self.jupyter_btn.pack(fill="x", pady=8)

        # LaTeX Dialog Editor Button
        self.latex_btn = ctk.CTkButton(
            left_panel, text="[Ctrl+Shift+F5] LaTeX Editor", font=("Outfit", 13),
            fg_color="#9b59b6", hover_color="#8e44ad", height=38,
            command=self.open_latex_renderer
        )
        self.latex_btn.pack(fill="x", pady=8)

        # Export clipboard using Carbon Button
        self.carbon_btn = ctk.CTkButton(
            left_panel, text="[Ctrl+Shift+F8] Export Code (Carbon)", font=("Outfit", 13),
            fg_color="#3498db", hover_color="#2980b9", height=38,
            command=self.export_carbon
        )
        self.carbon_btn.pack(fill="x", pady=8)

        # PIP Overlay Checkbox Options
        self.use_pip_var = tk.BooleanVar(value=True)
        self.pip_chk = ctk.CTkCheckBox(
            left_panel, text="Include Webcam PIP in Video",
            variable=self.use_pip_var, font=("Outfit", 12)
        )
        self.pip_chk.pack(pady=12, anchor="w")

        # --- RIGHT PANEL: SCRIPT LOADER ---
        right_panel = ctk.CTkFrame(main_frame)
        right_panel.grid(row=0, column=1, padx=10, pady=10, sticky="nsew")
        
        script_label = ctk.CTkLabel(right_panel, text="Teleprompter Script Manager", font=("Outfit", 13, "bold"))
        script_label.pack(pady=5)

        self.script_textbox = ctk.CTkTextbox(right_panel, font=("Consolas", 12), height=250)
        self.script_textbox.pack(fill="both", expand=True, padx=10, pady=5)
        # Default placeholder instruction
        self.script_textbox.insert("1.0", "[Slide 1]\nWrite script for slide 1 here...\n\n[Slide 2]\nWrite script for slide 2 here...")

        script_actions_frame = ctk.CTkFrame(right_panel, fg_color="transparent")
        script_actions_frame.pack(fill="x", pady=10, padx=10)

        load_btn = ctk.CTkButton(
            script_actions_frame, text="Load Script (.txt)", font=("Outfit", 12),
            command=self.load_script_file
        )
        load_btn.pack(side="left", padx=5)

        apply_btn = ctk.CTkButton(
            script_actions_frame, text="Apply Text", font=("Outfit", 12),
            fg_color="#34495e", hover_color="#2c3e50",
            command=self.apply_script_text
        )
        apply_btn.pack(side="right", padx=5)

        # Bottom Status Bar
        self.status_lbl = ctk.CTkLabel(
            self, text="System Status: Ready", font=("Outfit", 13), text_color="#7f8c8d"
        )
        self.status_lbl.pack(pady=10)

    def setup_hotkeys(self):
        """
        Binds global system hotkeys for background hands-free controls.
        Thread-safe: wraps calls in self.after() to run on the main Tkinter GUI thread.
        """
        if sys.platform != "win32":
            logger.warning("Global hotkeys are supported primarily on Windows. Falling back to in-app buttons.")
            return

        try:
            import keyboard
            keyboard.add_hotkey("F9", lambda: self.after(0, self.toggle_rec))
            keyboard.add_hotkey("ctrl+shift+t", lambda: self.after(0, self.toggle_prompt))
            keyboard.add_hotkey("ctrl+shift+m", lambda: self.after(0, self.toggle_avatar))
            keyboard.add_hotkey("ctrl+shift+n", lambda: self.after(0, self.calibrate_noise))
            
            # Overlay controls hotkeys
            keyboard.add_hotkey("F10", lambda: self.after(0, self.toggle_spotlight))
            keyboard.add_hotkey("F11", lambda: self.after(0, self.toggle_keystroke))
            keyboard.add_hotkey("ctrl+shift+k", lambda: self.after(0, self.toggle_trails))
            keyboard.add_hotkey("ctrl+shift+d", lambda: self.after(0, self.toggle_hide_desktop))
            keyboard.add_hotkey("ctrl+shift+g", lambda: self.after(0, self.toggle_matrix_grid))
            keyboard.add_hotkey("ctrl+shift+j", lambda: self.after(0, self.toggle_jupyter_isolation))
            keyboard.add_hotkey("ctrl+shift+f5", lambda: self.after(0, self.open_latex_renderer))
            keyboard.add_hotkey("ctrl+shift+f8", lambda: self.after(0, self.export_carbon))
            keyboard.add_hotkey("esc", lambda: self.after(0, self.reset_all_overlays))
            
            logger.info("Global hotkeys F9, Ctrl+Shift+T, Ctrl+Shift+M, Ctrl+Shift+N, F10, F11, Ctrl+Shift+K, Ctrl+Shift+D, Ctrl+Shift+G, Ctrl+Shift+J, Ctrl+Shift+F5, Ctrl+Shift+F8, Esc bound successfully.")
        except Exception as e:
            logger.error("Failed to bind global hotkeys: %s", e)

    def load_script_file(self):
        file_path = filedialog.askopenfilename(filetypes=[("Text Files", "*.txt")])
        if file_path:
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()
                self.script_textbox.delete("1.0", tk.END)
                self.script_textbox.insert("1.0", content)
                self.apply_script_text()
                self.status_lbl.configure(text=f"Loaded: {os.path.basename(file_path)}", text_color="#2ecc71")
            except Exception as e:
                self.status_lbl.configure(text=f"Error reading file: {e}", text_color="#e74c3c")

    def apply_script_text(self):
        text = self.script_textbox.get("1.0", tk.END).strip()
        self.prompter.set_script(text)
        self.status_lbl.configure(text="Script text synchronized to teleprompter.", text_color="#2ecc71")

    def toggle_rec(self):
        try:
            if not self.recorder.is_recording:
                # Ensure the avatar stream server is online if video includes PIP
                if self.use_pip_var.get() and not self.avatar.is_active:
                    self.avatar.start()
                    # Sleep briefly to ensure socket binds
                    time.sleep(0.3)
                    self.avatar_btn.configure(text="[Ctrl+Shift+M] Disable Face Mask", fg_color="#7f8c8d", hover_color="#95a5a6")

                # Sync current script text to teleprompter before recording
                self.apply_script_text()

                self.recorder.start(use_pip=self.use_pip_var.get())
                self.rec_btn.configure(text="[F9] Stop Recording", fg_color="#e74c3c", hover_color="#c0392b")
                self.status_lbl.configure(text="Recording Active. Teleprompter invisible to captures.", text_color="#2ecc71")
            else:
                self.recorder.stop()
                self.rec_btn.configure(text="[F9] Start Recording", fg_color="#2ecc71", hover_color="#27ae60")
                self.status_lbl.configure(text=f"Saved: {os.path.basename(self.recorder.last_output_file)}", text_color="#7f8c8d")
        except Exception as e:
            logger.error("Error toggling recorder: %s", e)
            self.status_lbl.configure(text=f"Error: {e}", text_color="#e74c3c")

    def toggle_prompt(self):
        try:
            if not self.prompter.is_running():
                self.apply_script_text()
                self.prompter.start()
                self.prompt_btn.configure(text="[Ctrl+Shift+T] Close Teleprompter", fg_color="#7f8c8d", hover_color="#95a5a6")
            else:
                self.prompter.stop()
                self.prompt_btn.configure(text="[Ctrl+Shift+T] Open Teleprompter", fg_color="#9b59b6", hover_color="#8e44ad")
        except Exception as e:
            logger.error("Error toggling prompter: %s", e)

    def toggle_avatar(self):
        try:
            if not self.avatar.is_active:
                self.avatar.start()
                self.avatar_btn.configure(text="[Ctrl+Shift+M] Disable Face Mask", fg_color="#7f8c8d", hover_color="#95a5a6")
                self.status_lbl.configure(text="Webcam Cyber Visor and TCP Stream Server started.", text_color="#2ecc71")
            else:
                self.avatar.stop()
                self.avatar_btn.configure(text="[Ctrl+Shift+M] Enable Face Mask", fg_color="#e67e22", hover_color="#d35400")
                self.status_lbl.configure(text="Webcam stream stopped.", text_color="#7f8c8d")
        except Exception as e:
            logger.error("Error toggling avatar: %s", e)

    def calibrate_noise(self):
        if self.noise_filter:
            self.noise_filter.start_calibration()
            self.status_lbl.configure(text="Calibrating mic background noise level... stay silent.", text_color="#3498db")
            # Return status text update after 1.2 seconds
            def done():
                self.status_lbl.configure(text="Mic calibrated. Extreme noise suppression active.", text_color="#2ecc71")
            self.after(1200, done)
        else:
            self.status_lbl.configure(text="Error: Noise suppression filter not loaded.", text_color="#e74c3c")

    def poll_overlay_events(self):
        """Thread-safe polling and frame rendering callback for overlays."""
        try:
            self.overlay_controller.process_queue_events()
            self.overlay_controller.render_overlay_frame()
        except Exception as e:
            logger.error("Error in overlay event loop: %s", e)
        self.after(16, self.poll_overlay_events)

    def toggle_spotlight(self):
        active = self.overlay_controller.toggle_spotlight()
        if active:
            self.spotlight_btn.configure(text="[F10] Disable Spotlight", fg_color="#e74c3c", hover_color="#c0392b")
        else:
            self.spotlight_btn.configure(text="[F10] Enable Spotlight", fg_color="#34495e", hover_color="#2c3e50")

    def toggle_keystroke(self):
        active = self.overlay_controller.toggle_keystroke_visualizer()
        if active:
            self.keystroke_btn.configure(text="[F11] Disable Keystroke Log", fg_color="#e74c3c", hover_color="#c0392b")
        else:
            self.keystroke_btn.configure(text="[F11] Enable Keystroke Log", fg_color="#34495e", hover_color="#2c3e50")

    def toggle_trails(self):
        active = self.overlay_controller.toggle_cursor_trails()
        if active:
            self.trail_btn.configure(text="[Ctrl+Shift+K] Disable Trails", fg_color="#e74c3c", hover_color="#c0392b")
        else:
            self.trail_btn.configure(text="[Ctrl+Shift+K] Enable Trails", fg_color="#34495e", hover_color="#2c3e50")

    def toggle_hide_desktop(self):
        hidden = self.overlay_controller.toggle_hide_desktop()
        if hidden:
            self.hidedesktop_btn.configure(text="[Ctrl+Shift+D] Restore Desktop", fg_color="#e67e22", hover_color="#d35400")
        else:
            self.hidedesktop_btn.configure(text="[Ctrl+Shift+D] Clean Desktop", fg_color="#34495e", hover_color="#2c3e50")

    def toggle_matrix_grid(self):
        active = self.overlay_controller.toggle_matrix_grid()
        if active:
            self.grid_btn.configure(text="[Ctrl+Shift+G] Disable Grid", fg_color="#e74c3c", hover_color="#c0392b")
        else:
            self.grid_btn.configure(text="[Ctrl+Shift+G] Enable Grid", fg_color="#34495e", hover_color="#2c3e50")

    def toggle_jupyter_isolation(self):
        active = self.overlay_controller.toggle_jupyter_isolator()
        if active:
            self.jupyter_btn.configure(text="[Ctrl+Shift+J] Disable Jupyter Isolator", fg_color="#e74c3c", hover_color="#c0392b")
        else:
            self.jupyter_btn.configure(text="[Ctrl+Shift+J] Enable Jupyter Isolator", fg_color="#34495e", hover_color="#2c3e50")

    def open_latex_renderer(self):
        LaTeXRenderer(self)

    def export_carbon(self):
        file_path = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG Image", "*.png")],
            title="Save Carbon Code Image"
        )
        if file_path:
            self.status_lbl.configure(text="Generating Carbon image...", text_color="#f1c40f")
            def on_success(path):
                self.status_lbl.configure(text=f"Carbon image saved to {os.path.basename(path)}", text_color="#2ecc71")
            def on_error(err):
                self.status_lbl.configure(text=f"Carbon error: {err}", text_color="#e74c3c")
            CarbonGenerator.export_clipboard_to_file(
                file_path, parent=self, on_success=on_success, on_error=on_error
            )

    def reset_all_overlays(self):
        self.overlay_controller.reset_scene()
        self.spotlight_btn.configure(text="[F10] Enable Spotlight", fg_color="#34495e", hover_color="#2c3e50")
        self.keystroke_btn.configure(text="[F11] Enable Keystroke Log", fg_color="#34495e", hover_color="#2c3e50")
        self.trail_btn.configure(text="[Ctrl+Shift+K] Enable Trails", fg_color="#34495e", hover_color="#2c3e50")
        self.hidedesktop_btn.configure(text="[Ctrl+Shift+D] Clean Desktop", fg_color="#34495e", hover_color="#2c3e50")
        self.grid_btn.configure(text="[Ctrl+Shift+G] Enable Grid", fg_color="#34495e", hover_color="#2c3e50")
        self.jupyter_btn.configure(text="[Ctrl+Shift+J] Enable Jupyter Isolator", fg_color="#34495e", hover_color="#2c3e50")

    def destroy(self):
        # Stop background subsystems safely upon window exit
        try:
            self.recorder.stop()
            self.prompter.stop()
            self.avatar.stop()
            if self.noise_filter:
                self.noise_filter.stop()
            # Clean up overlays and raw hooks listener
            self.overlay_controller.stop_overlays()
        except Exception as e:
            logger.warning("Cleanup exception during shutdown: %s", e)
        super().destroy()

if __name__ == "__main__":
    app = StudioDashboard()
    app.mainloop()
