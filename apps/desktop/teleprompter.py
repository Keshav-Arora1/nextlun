import customtkinter as ctk
import tkinter as tk
import logging
from config import Config
from win_api import WinAPIWrapper

logger = logging.getLogger("Nextlun.Teleprompter")

class TeleprompterOverlay(ctk.CTkToplevel):
    def __init__(self, parent, text: str):
        super().__init__(parent)
        self.title("Nextlun Teleprompter")
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.geometry("600x150+400+80")
        
        # Transparent overlay configuration
        self.config(bg="black")
        self.attributes("-alpha", 0.8) # 80% opacity
        
        self.text_widget = tk.Text(
            self,
            font=(Config.FONT_FAMILY, Config.FONT_SIZE, "bold"),
            fg=Config.OVERLAY_COLOR,
            bg="black",
            insertbackground="black",
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            wrap="word"
        )
        self.text_widget.pack(fill="both", expand=True, pady=10, padx=10)
        
        self.set_text(text)
        self.apply_attributes()

    def set_text(self, text: str):
        self.text_widget.config(state="normal")
        self.text_widget.delete("1.0", tk.END)
        self.text_widget.insert("1.0", text)
        self.text_widget.config(state="disabled")

    def jump_to_slide(self, slide_num: int):
        self.text_widget.config(state="normal")
        markers = [f"[Slide {slide_num}]", f"Slide {slide_num}", f"--- Slide {slide_num} ---"]
        found = None
        for marker in markers:
            idx = self.text_widget.search(marker, "1.0", nocase=True)
            if idx:
                found = idx
                break
        
        if found:
            self.text_widget.see(found)
            logger.info("Teleprompter scrolled to slide %d at line index %s", slide_num, found)
        else:
            logger.warning("Slide marker for slide %d not found in script", slide_num)
        self.text_widget.config(state="disabled")

    def apply_attributes(self):
        self.update_idletasks()
        hwnd = self.winfo_id()
        WinAPIWrapper.apply_transparency_and_exclusion(hwnd)


class TeleprompterManager:
    def __init__(self, parent):
        self.parent = parent
        self.overlay = None
        self.current_text = "Welcome to Nextlun Video Studio. Use slide markers like [Slide 1] for sync."

    def set_script(self, text: str) -> None:
        self.current_text = text
        if self.overlay:
            self.overlay.set_text(text)

    def start(self) -> None:
        if self.overlay:
            return
        self.overlay = TeleprompterOverlay(self.parent, self.current_text)

    def stop(self) -> None:
        if self.overlay:
            try:
                self.overlay.destroy()
            except Exception as e:
                logger.debug("Error closing overlay window: %s", e)
            self.overlay = None

    def jump_to_slide(self, slide_num: int) -> None:
        if self.overlay:
            self.overlay.jump_to_slide(slide_num)

    def is_running(self) -> bool:
        return self.overlay is not None
