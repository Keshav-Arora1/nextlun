import sys
import logging

logger = logging.getLogger("Nextlun.WinAPI")

class WinAPIWrapper:
    @staticmethod
    def apply_transparency_and_exclusion(hwnd: int) -> bool:
        """
        Applies input translucency (click-through) and DWM screen capture exclusion.
        Returns True if successful, False if skipped or failed.
        """
        if sys.platform != "win32":
            logger.warning("Platform is not Windows. Skipping Win32 API configurations.")
            return False
        
        try:
            import ctypes
            
            user32 = ctypes.windll.user32
            
            # Resolve top-level parent window HWND (GA_ROOT = 2)
            GA_ROOT = 2
            top_hwnd = user32.GetAncestor(hwnd, GA_ROOT)
            if top_hwnd:
                hwnd = top_hwnd
            
            # 1. Set Click-Through Styles (WS_EX_LAYERED | WS_EX_TRANSPARENT)
            GWL_EXSTYLE = -20
            WS_EX_LAYERED = 0x00080000
            WS_EX_TRANSPARENT = 0x00000020
            
            current_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            new_style = current_style | WS_EX_LAYERED | WS_EX_TRANSPARENT
            
            # Clear previous win32 error cache
            ctypes.set_last_error(0)
            result = user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
            if result == 0 and ctypes.get_last_error() != 0:
                logger.error("Failed to apply WS_EX_TRANSPARENT style to window handle.")
                return False
                
            # 2. Exclude window from composition captures (WDA_EXCLUDEFROMCAPTURE = 0x00000011)
            WDA_EXCLUDEFROMCAPTURE = 0x00000011
            if not user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE):
                logger.warning("SetWindowDisplayAffinity failed. Fallback: window remains visible in screen recordings.")
                return False
                
            logger.info("Successfully applied click-through and capture exclusion to HWND: %d", hwnd)
            return True
            
        except Exception as e:
            logger.error("Error applying Windows API styles: %s", str(e))
            return False
