import sounddevice as sd
import numpy as np
import logging
import time

logger = logging.getLogger("Nextlun.NoiseKiller")

class NearFieldNoiseFilter:
    def __init__(self, rate=44100, chunk=1024, threshold_db=-35.0):
        self.rate = rate
        self.chunk = chunk
        self.threshold = 10 ** (threshold_db / 20.0) # dB to amplitude threshold
        
        self.stream = None
        self.is_calibrated = False
        
        # Spectral subtraction states
        self.noise_magnitude_spectrum = None
        self.oversubtraction_factor = 2.0  # Aggressiveness of subtraction
        self.spectral_floor = 0.05          # Reduces "musical noise" artifacts
        
        # Calibration capture buffer
        self._calibration_buffer = []
        self._is_calibrating = False

    def start_calibration(self) -> None:
        """
        Triggers a 1-second calibration sequence to sample and model the noise floor.
        """
        logger.info("Starting 1-second noise calibration. Please remain silent...")
        self._calibration_buffer = []
        self._is_calibrating = True
        self.is_calibrated = False

    def audio_callback(self, indata, outdata, frames, time_info, status):
        if status:
            logger.warning("Audio status warning: %s", status)

        # Flatten input to mono
        in_frame = indata[:, 0]
        
        # 1. Handle Active Calibration Mode
        if self._is_calibrating:
            self._calibration_buffer.append(in_frame.copy())
            # 1 second = (rate / chunk) frames. At 44100 rate and 1024 chunk, it is ~43 frames.
            if len(self._calibration_buffer) >= int(self.rate / self.chunk):
                self._calculate_noise_profile()
            # Pass-through during calibration
            outdata[:, 0] = in_frame
            return

        # 2. Apply Spectral Subtraction if calibrated
        if self.is_calibrated and self.noise_magnitude_spectrum is not None:
            # Perform Real FFT
            fft_data = np.fft.rfft(in_frame)
            magnitude = np.abs(fft_data)
            phase = np.angle(fft_data)
            
            # Subtract noise spectrum
            subtracted_magnitude = magnitude - (self.oversubtraction_factor * self.noise_magnitude_spectrum)
            
            # Bound below by spectral floor to prevent artifacts
            floor = self.spectral_floor * magnitude
            subtracted_magnitude = np.maximum(subtracted_magnitude, floor)
            
            # Reconstruct complex FFT and perform Inverse Real FFT
            reconstructed_fft = subtracted_magnitude * np.exp(1j * phase)
            cleaned_frame = np.fft.irfft(reconstructed_fft, n=self.chunk)
        else:
            cleaned_frame = in_frame

        # 3. Near-Field Noise Gate
        rms = np.sqrt(np.mean(cleaned_frame**2))
        if rms < self.threshold:
            # Suppress/Silence far-field and ambient leakage
            cleaned_frame = np.zeros_like(cleaned_frame)

        # Output cleaned frame
        outdata[:, 0] = cleaned_frame

    def _calculate_noise_profile(self):
        """
        Processes calibration buffer to extract mean background noise frequency spectrum.
        """
        try:
            magnitudes = []
            for frame in self._calibration_buffer:
                fft_frame = np.fft.rfft(frame)
                magnitudes.append(np.abs(fft_frame))
            
            # Mean magnitude across all noise samples
            self.noise_magnitude_spectrum = np.mean(magnitudes, axis=0)
            self._is_calibrating = False
            self.is_calibrated = True
            logger.info("Noise profile successfully calibrated. Active noise suppression enabled.")
        except Exception as e:
            logger.error("Error during noise profile calculation: %s", e)
            self._is_calibrating = False

    def start(self) -> None:
        self.stream = sd.Stream(
            samplerate=self.rate,
            blocksize=self.chunk,
            channels=1,
            callback=self.audio_callback
        )
        self.stream.start()
        logger.info("Noise filter audio stream started.")

    def stop(self) -> None:
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
            logger.info("Noise filter audio stream stopped.")

if __name__ == "__main__":
    filter_sys = NearFieldNoiseFilter()
    filter_sys.start()
    filter_sys.start_calibration()
    
    print("Nextlun Spectral Noise Suppression running. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        filter_sys.stop()
        print("\nStopped.")
