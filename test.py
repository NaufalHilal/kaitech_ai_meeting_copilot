import pyaudio


def list_audio_devices():
    p = pyaudio.PyAudio()
    try:
        for i in range(p.get_device_count()):
            name = p.get_device_info_by_index(i)["name"]
            safe_name = name.encode("cp1252", errors="replace").decode("cp1252")
            print(i, safe_name)
    finally:
        p.terminate()


if __name__ == "__main__":
    list_audio_devices()
