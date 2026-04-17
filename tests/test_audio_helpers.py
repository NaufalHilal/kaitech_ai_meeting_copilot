from unittest.mock import MagicMock
from audio_to_text import _find_secondary_microphone_index

def test_find_secondary_microphone_index_finds_second():
    p = MagicMock()
    p.get_device_count.return_value = 3
    p.get_device_info_by_index.side_effect = [
        {"name": "Microphone 1", "maxInputChannels": 1},
        {"name": "Microphone 2", "maxInputChannels": 1},
        {"name": "Speaker", "maxInputChannels": 0},
    ]
    
    # primary_index is 0, should find 1
    assert _find_secondary_microphone_index(p, 0) == 1

def test_find_secondary_microphone_index_returns_none_if_none_found():
    p = MagicMock()
    p.get_device_count.return_value = 1
    p.get_device_info_by_index.return_value = {"name": "Microphone 1", "maxInputChannels": 1}
    
    # primary_index is 0, no other mic
    assert _find_secondary_microphone_index(p, 0) is None

def test_find_secondary_microphone_index_finds_first_if_not_primary():
    p = MagicMock()
    p.get_device_count.return_value = 2
    p.get_device_info_by_index.side_effect = [
        {"name": "Microphone 1", "maxInputChannels": 1},
        {"name": "Microphone 2", "maxInputChannels": 1},
    ]
    
    # primary_index is 1, should find 0
    assert _find_secondary_microphone_index(p, 1) == 0
