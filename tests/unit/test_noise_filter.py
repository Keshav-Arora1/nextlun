import pytest
import numpy as np
from apps.audio.noise_killer import NearFieldNoiseFilter

def test_noise_filter_init():
    """Verify NearFieldNoiseFilter initialization and threshold conversions."""
    # Threshold -35dB -> 10 ** (-35/20) = 0.01778
    filter_obj = NearFieldNoiseFilter(rate=16000, chunk=512, threshold_db=-35.0)
    assert filter_obj.rate == 16000
    assert filter_obj.chunk == 512
    assert pytest.approx(filter_obj.threshold, abs=1e-4) == 0.01778
    assert filter_obj.is_calibrated is False
    assert filter_obj._is_calibrating is False

def test_noise_filter_calibration():
    """Verify calibration buffer accumulation and profile generation."""
    filter_obj = NearFieldNoiseFilter(rate=8000, chunk=1000, threshold_db=-40.0)
    
    # 8000 rate / 1000 chunk = 8 frames required for 1 second calibration
    filter_obj.start_calibration()
    assert filter_obj._is_calibrating is True
    assert filter_obj.is_calibrated is False
    assert len(filter_obj._calibration_buffer) == 0
    
    # Feed 7 frames -> should stay in calibration mode
    for _ in range(7):
        indata = np.ones((1000, 1)) * 0.1
        outdata = np.zeros((1000, 1))
        filter_obj.audio_callback(indata, outdata, 1000, None, None)
        assert np.array_equal(outdata[:, 0], indata[:, 0]) # Passthrough
        
    assert filter_obj._is_calibrating is True
    assert filter_obj.is_calibrated is False
    
    # 8th frame -> triggers profile calculation
    indata = np.ones((1000, 1)) * 0.1
    outdata = np.zeros((1000, 1))
    filter_obj.audio_callback(indata, outdata, 1000, None, None)
    
    assert filter_obj._is_calibrating is False
    assert filter_obj.is_calibrated is True
    assert filter_obj.noise_magnitude_spectrum is not None
    # Real FFT output size for N=1000 is N//2 + 1 = 501
    assert filter_obj.noise_magnitude_spectrum.shape == (501,)

def test_noise_filter_gate_and_subtraction():
    """Verify noise gate suppression and spectral subtraction."""
    filter_obj = NearFieldNoiseFilter(rate=8000, chunk=1000, threshold_db=-20.0)
    # threshold = 10**(-20/20) = 0.1
    
    # 1. Noise gate test (Not calibrated, input below threshold)
    # Input RMS = 0.05 < 0.1 -> should be fully silenced (zeros)
    indata = np.ones((1000, 1)) * 0.05
    outdata = np.zeros((1000, 1))
    filter_obj.audio_callback(indata, outdata, 1000, None, None)
    assert np.all(outdata == 0)
    
    # 2. Gate test (Input above threshold)
    # Input RMS = 0.5 > 0.1 -> should pass through unchanged (since not calibrated)
    indata = np.ones((1000, 1)) * 0.5
    outdata = np.zeros((1000, 1))
    filter_obj.audio_callback(indata, outdata, 1000, None, None)
    assert np.all(outdata == 0.5)
    
    # 3. Calibrate filter with static noise (sine wave)
    filter_obj.start_calibration()
    t = np.linspace(0, 1, 1000)
    noise_frame = np.sin(2 * np.pi * 100 * t).reshape(-1, 1) * 0.05
    
    # Feed 8 identical noise frames to finish calibration
    for _ in range(8):
        outdata = np.zeros((1000, 1))
        filter_obj.audio_callback(noise_frame, outdata, 1000, None, None)
        
    assert filter_obj.is_calibrated is True
    
    # 4. Input with noise + signal above threshold
    # The noise should be subtracted
    signal_frame = np.sin(2 * np.pi * 300 * t).reshape(-1, 1) * 0.8
    mixed_frame = signal_frame + noise_frame
    
    outdata = np.zeros((1000, 1))
    filter_obj.audio_callback(mixed_frame, outdata, 1000, None, None)
    
    # Assert that output is not zero and is different from mixed input
    assert not np.all(outdata == 0)
    assert not np.array_equal(outdata, mixed_frame)
