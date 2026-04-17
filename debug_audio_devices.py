import pyaudio

def list_devices():
    p = pyaudio.PyAudio()
    print(f"Default Input Device Info: {p.get_default_input_device_info()}")
    print("-" * 30)
    for i in range(p.get_device_count()):
        info = p.get_device_info_by_index(i)
        print(f"Index {i}: {info.get('name')} | Input Channels: {info.get('maxInputChannels')}")
    p.terminate()

if __name__ == "__main__":
    list_devices()
