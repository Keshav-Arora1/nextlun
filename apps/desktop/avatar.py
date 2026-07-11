import threading
import cv2
import socket
import logging
import time
import numpy as np

logger = logging.getLogger("Nextlun.Avatar")

class AvatarTracker:
    def __init__(self, host="127.0.0.1", port=8888):
        self.host = host
        self.port = port
        self._is_active = False
        self._is_mask_enabled = True
        self._thread = None
        self._server_socket = None

    @property
    def is_active(self) -> bool:
        return self._is_active

    def toggle_mask(self, enabled: bool) -> None:
        self._is_mask_enabled = enabled
        logger.info("Face mask toggle set to: %s", enabled)

    def start(self) -> None:
        if self._is_active:
            return
        self._is_active = True
        
        # Start TCP server socket
        try:
            self._server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._server_socket.bind((self.host, self.port))
            self._server_socket.listen(1)
            self._server_socket.settimeout(1.0)
            logger.info("Avatar TCP Server listening on %s:%d", self.host, self.port)
        except Exception as e:
            logger.error("Failed to start Avatar TCP Server: %s", e)
            self._is_active = False
            return

        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._is_active = False
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None
        if self._server_socket:
            try:
                self._server_socket.close()
            except Exception as e:
                logger.debug("Error closing socket: %s", e)
            self._server_socket = None

    def _generate_fallback_frame(self) -> np.ndarray:
        # Generates a professional standby graphic when the camera is not feeding
        frame = np.zeros((240, 320, 3), dtype=np.uint8)
        # Draw background grids
        for i in range(0, 320, 40):
            cv2.line(frame, (i, 0), (i, 240), (25, 25, 25), 1)
        for i in range(0, 240, 40):
            cv2.line(frame, (0, i), (320, i), (25, 25, 25), 1)
        # Draw text
        cv2.putText(frame, "NEXTLUN STUDIO", (55, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 240, 0), 2)
        cv2.putText(frame, "[CAMERA STANDBY]", (75, 140), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 0, 255), 1)
        return frame

    def _draw_cyber_mask(self, frame, landmarks):
        h, w, _ = frame.shape
        
        # Helper to convert landmark to pixel coordinate tuple
        def pt(idx):
            lm = landmarks.landmark[idx]
            return (int(lm.x * w), int(lm.y * h))

        try:
            # 1. Sleek Cyber Visor (Eyes area)
            visor_indices = [127, 21, 10, 251, 356, 323, 2, 93]
            visor_pts = np.array([pt(i) for i in visor_indices], dtype=np.int32)
            
            # Semi-transparent filled overlay
            overlay = frame.copy()
            cv2.fillPoly(overlay, [visor_pts], (255, 255, 0)) # Cyan
            cv2.addWeighted(overlay, 0.4, frame, 0.6, 0, frame)
            
            # Visor Outer neon border
            cv2.polylines(frame, [visor_pts], True, (255, 0, 255), 2) # Magenta
            
            # 2. Lower Face Shield (Respirator mask)
            shield_indices = [2, 116, 152, 345]
            shield_pts = np.array([pt(i) for i in shield_indices], dtype=np.int32)
            
            overlay_shield = frame.copy()
            cv2.fillPoly(overlay_shield, [shield_pts], (40, 40, 40)) # Dark Grey
            cv2.addWeighted(overlay_shield, 0.7, frame, 0.3, 0, frame)
            
            cv2.polylines(frame, [shield_pts], True, (255, 240, 0), 2) # Cyan border
            
            # Highlight breathing center
            cv2.circle(frame, pt(164), 6, (255, 0, 255), -1) # Magenta dot
            
        except Exception as e:
            logger.debug("Error drawing cyber mask polygon: %s", e)

    def _run_loop(self):
        # Establish client connection
        client_conn = None
        while self._is_active and not client_conn:
            try:
                client_conn, addr = self._server_socket.accept()
                logger.info("FFmpeg connected to Avatar TCP server from: %s", addr)
            except socket.timeout:
                continue
            except Exception as e:
                logger.error("Error accepting TCP connection: %s", e)
                self._is_active = False
                return

        # Setup camera
        cap = cv2.VideoCapture(0)
        
        # Setup MediaPipe Face Mesh
        mp_face_mesh = None
        face_mesh = None
        try:
            import mediapipe as mp
            mp_face_mesh = mp.solutions.face_mesh
            face_mesh = mp_face_mesh.FaceMesh(
                max_num_faces=1, 
                refine_landmarks=True,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5
            )
            logger.info("MediaPipe Face Mesh initialized successfully.")
        except ImportError:
            logger.warning("MediaPipe is not installed. Webcam will output raw/standby stream.")

        frame_delay = 1.0 / 30.0  # 30 FPS target

        while self._is_active:
            start_time = time.time()
            frame = None
            
            if cap.isOpened():
                ret, raw_frame = cap.read()
                if ret:
                    # Resize to 320x240 for low overhead PIP streaming
                    frame = cv2.resize(raw_frame, (320, 240))
                    
                    # Apply Face Mask if enabled
                    if self._is_mask_enabled and face_mesh:
                        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        results = face_mesh.process(rgb_frame)
                        
                        if results.multi_face_landmarks:
                            for landmarks in results.multi_face_landmarks:
                                self._draw_cyber_mask(frame, landmarks)
                else:
                    logger.debug("Failed to read frame from webcam.")
            
            if frame is None:
                frame = self._generate_fallback_frame()

            # Stream raw frame bytes to connection
            try:
                client_conn.sendall(frame.tobytes())
            except Exception as e:
                logger.error("TCP transmission error: %s. Closing avatar loop.", e)
                break

            # Frame rate limiter
            elapsed = time.time() - start_time
            sleep_time = frame_delay - elapsed
            if sleep_time > 0:
                time.sleep(sleep_time)

        if cap.isOpened():
            cap.release()
        if client_conn:
            try:
                client_conn.close()
            except Exception:
                pass
        self._is_active = False
        logger.info("Avatar tracker loop terminated.")
