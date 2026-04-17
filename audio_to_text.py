import asyncio
import audioop
import copy
import json
import logging
import os
import re
import threading
import time
import wave
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pyaudio
from deepgram import (
    DeepgramClient,
    DeepgramClientOptions,
    LiveOptions,
    LiveTranscriptionEvents,
)
from openai import AsyncOpenAI

from gui import bridge

logger = logging.getLogger(__name__)

try:
    from keys import DEEPGRAM_API_KEY, OPENAI_API_KEY
except ImportError:
    DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY", "")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

openai_client = AsyncOpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

FORMAT = pyaudio.paInt16
CHANNELS = 1
RATE = 44100
CHUNK = 1024

SYSTEM_PROMPT = """
Anda adalah asisten interview rahasia untuk kandidat System Engineer.
Tugas Anda menganalisis transkrip audio dari pewawancara.
Jika transkrip tersebut adalah sebuah pertanyaan atau pernyataan yang butuh tanggapan:
1. Berikan kerangka jawaban teknis yang solid (maksimal 3 poin singkat).
2. Berikan 1 saran (suggestion) pertanyaan balik yang kritis.
Gunakan bahasa Indonesia yang profesional.
"""
QUESTION_KEYWORDS = [
    "bagaimana",
    "apa",
    "jelaskan",
    "mengapa",
    "kapan",
    "apa itu",
    "siapa",
    "dimana",
    "darimana",
    "bisakah",
    "bolehkah",
    "apakah",
    "how",
    "what",
    "explain",
    "why",
    "who",
    "where",
    "can",
    "could",
    "should",
    "seberapa",
    "ceritakan",
]
QUESTION_MIN_WORDS = 3
DEFAULT_CONFIG = {
    "global": {
        "openai": {
            "assist_system_prompt": SYSTEM_PROMPT.strip(),
            "meeting_context": {
                "company": "",
                "location": "",
                "topic": "",
                "speakers": "",
            },
        },
        "deepgram": {
            "speaker_aliases": {},
            "keywords": "",
        },
    }
}


class BehaviorConfigManager:
    def __init__(self, config_path: Path):
        self.config_path = config_path
        self._lock = threading.Lock()
        self._global_config = copy.deepcopy(DEFAULT_CONFIG["global"])
        self._session_config = copy.deepcopy(DEFAULT_CONFIG["global"])
        self._load_or_create()

    def _load_or_create(self):
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.config_path.exists():
            self._write_config_file()
            return

        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            global_data = data.get("global", {})
            self._global_config = self._merge_with_defaults(global_data)
            self._session_config = copy.deepcopy(self._global_config)
            self._write_config_file()
        except Exception:
            self._global_config = copy.deepcopy(DEFAULT_CONFIG["global"])
            self._session_config = copy.deepcopy(DEFAULT_CONFIG["global"])
            self._write_config_file()

    def _merge_with_defaults(self, loaded_global: dict) -> dict:
        merged = copy.deepcopy(DEFAULT_CONFIG["global"])
        if not isinstance(loaded_global, dict):
            return merged

        openai_cfg = loaded_global.get("openai", {})
        if isinstance(openai_cfg, dict):
            merged["openai"]["assist_system_prompt"] = str(
                openai_cfg.get(
                    "assist_system_prompt", merged["openai"]["assist_system_prompt"]
                )
            )
            mc = openai_cfg.get("meeting_context", merged["openai"]["meeting_context"])
            if isinstance(mc, dict):
                merged["openai"]["meeting_context"] = dict(mc)
            else:
                merged["openai"]["meeting_context"] = str(mc)

        deepgram_cfg = loaded_global.get("deepgram", {})
        if isinstance(deepgram_cfg, dict):
            raw_aliases = deepgram_cfg.get(
                "speaker_aliases", merged["deepgram"]["speaker_aliases"]
            )
            if isinstance(raw_aliases, dict):
                merged["deepgram"]["speaker_aliases"] = {
                    str(k): str(v) for k, v in raw_aliases.items() if str(v).strip()
                }
            merged["deepgram"]["keywords"] = str(deepgram_cfg.get("keywords", ""))
        return merged

    def _write_config_file(self):
        payload = {"global": self._global_config}
        self.config_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def get_scope(self, scope: str) -> dict:
        with self._lock:
            if scope == "session":
                return copy.deepcopy(self._session_config)
            return copy.deepcopy(self._global_config)

    def set_scope(self, scope: str, value: dict):
        merged = self._merge_with_defaults(value or {})
        with self._lock:
            if scope == "session":
                self._session_config = merged
            else:
                self._global_config = merged

    def save_global(self, value: dict):
        merged = self._merge_with_defaults(value or {})
        with self._lock:
            self._global_config = merged
            self._write_config_file()

    def reload_global(self) -> dict:
        with self._lock:
            self._load_or_create()
            return copy.deepcopy(self._global_config)

    def apply_global_to_session(self):
        with self._lock:
            self._session_config = copy.deepcopy(self._global_config)

    def reset_session(self):
        self.apply_global_to_session()

    def get_openai(self, scope: str = "session") -> dict:
        return self.get_scope(scope).get("openai", {})

    def get_deepgram(self, scope: str = "session") -> dict:
        return self.get_scope(scope).get("deepgram", {})


class BaseProvider:
    def __init__(self, on_final_text):
        self.on_final_text = on_final_text

    async def start(self):
        raise NotImplementedError

    async def send_audio(self, data):
        raise NotImplementedError

    async def stop(self):
        raise NotImplementedError


class DeepgramProvider(BaseProvider):
    def __init__(self, on_final_text):
        super().__init__(on_final_text)
        self.message_queue = asyncio.Queue()
        self.process_task = None
        self.full_sentence = ""
        self.last_sentence = ""
        self.current_speaker_id = None
        self.dg_connection = None

    async def start(self):
        if not DEEPGRAM_API_KEY:
            raise RuntimeError("DEEPGRAM_API_KEY belum diisi")

        config = DeepgramClientOptions(options={"keepalive": "true"})
        deepgram = DeepgramClient(DEEPGRAM_API_KEY, config)
        self.dg_connection = deepgram.listen.asyncwebsocket.v("1")

        async def on_message(_, result, **kwargs):
            await self.message_queue.put(result)

        async def on_error(_, error, **kwargs):
            bridge.assist_status_signal.emit(f"Assist: Error ({error})")

        self.dg_connection.on(LiveTranscriptionEvents.Transcript, on_message)
        self.dg_connection.on(LiveTranscriptionEvents.Error, on_error)

        deepgram_cfg = behavior_config.get_deepgram("session")
        raw_keywords = deepgram_cfg.get("keywords", "")
        keywords_list = [k.strip() for k in raw_keywords.split(",") if k.strip()]

        options = LiveOptions(
            model="nova-2",
            language="id",
            smart_format=True,
            diarize=True,
            encoding="linear16",
            channels=CHANNELS,
            sample_rate=RATE,
            endpointing=800,
            interim_results=True,
            keywords=keywords_list if keywords_list else None,
        )
        if not await self.dg_connection.start(options):
            raise RuntimeError("Gagal terhubung ke Deepgram")

        self.process_task = asyncio.create_task(self._process_messages())

    async def _process_messages(self):
        try:
            while True:
                result = await self.message_queue.get()
                transcript = _extract_deepgram_transcript(result)
                if not transcript and not getattr(result, "speech_final", False):
                    continue

                if result.is_final and transcript:
                    if self.current_speaker_id is None:
                        self.current_speaker_id = _extract_deepgram_speaker_id(result)
                    self.full_sentence += " " + transcript

                if result.speech_final:
                    final_text = self.full_sentence.strip()
                    clean_for_check = re.sub(r"<[^>]*>", "", final_text)
                    if clean_for_check and final_text != self.last_sentence and len(clean_for_check) > 5:
                        if self.current_speaker_id is not None:
                            speaker_name = _resolve_deepgram_speaker_name(
                                self.current_speaker_id
                            )
                            final_text = f"{speaker_name}: {final_text}"
                        self.last_sentence = final_text
                        await self.on_final_text(final_text)
                    self.full_sentence = ""
                    self.current_speaker_id = None
        except asyncio.CancelledError:
            return

    async def send_audio(self, data):
        if self.dg_connection:
            await self.dg_connection.send(data)

    async def stop(self):
        if self.process_task:
            self.process_task.cancel()
            try:
                await self.process_task
            except asyncio.CancelledError:
                pass
        if self.dg_connection:
            await self.dg_connection.finish()


def build_artifact_paths(base_dir: Path, session_id: str, company: str = "", topic: str = ""):
    clean_company = re.sub(r"[^a-zA-Z0-9_-]", "_", company or "").strip()
    clean_topic = re.sub(r"[^a-zA-Z0-9_-]", "_", topic or "").strip()
    
    parts = []
    if clean_company:
        parts.append(clean_company)
    if clean_topic:
        parts.append(clean_topic)
    parts.append(session_id)
    
    filename_prefix = "-".join(parts)
    return {
        "audio": base_dir / "recordings" / f"{filename_prefix}-meeting.wav",
    }


def ensure_artifact_dirs(paths: dict):
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)


class MeetingController:
    def __init__(self, base_dir="."):
        self.base_dir = Path(base_dir)
        self.is_recording = False
        self.session_id = None
        self.paths = None
        self.wave_file = None

    async def start_meeting(self, company: str = "", topic: str = ""):
        self.session_id = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.paths = build_artifact_paths(self.base_dir, self.session_id, company=company, topic=topic)
        ensure_artifact_dirs(self.paths)
        self.wave_file = wave.open(str(self.paths["audio"]), "wb")
        self.wave_file.setnchannels(CHANNELS)
        self.wave_file.setsampwidth(2)
        self.wave_file.setframerate(RATE)
        self.is_recording = True
        bridge.meeting_status_signal.emit("Meeting: Recording")

    def ingest_audio_chunk(self, chunk: bytes):
        if self.is_recording and self.wave_file:
            self.wave_file.writeframes(chunk)

    async def stop_meeting(self):
        if not self.is_recording or not self.paths:
            return False, ""

        bridge.meeting_status_signal.emit("Meeting: Processing")
        if self.wave_file:
            try:
                self.wave_file.close()
            except Exception:
                pass
            self.wave_file = None
        self.is_recording = False

        try:
            bridge.meeting_status_signal.emit("Meeting: Done")
            return True, ""
        except Exception as exc:
            err = f"Meeting: Error ({exc})"
            bridge.meeting_status_signal.emit(err)
            return False, ""


class AssistTranscriptRecorder:
    def __init__(self):
        self._lock = threading.Lock()
        self._lines: list[str] = []

    def add_line(self, text: str):
        raw_text = (text or "").strip()
        if not raw_text:
            return
        # Strip HTML tags for plain text storage
        clean_text = re.sub(r"<[^>]*>", "", raw_text)
        timestamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{timestamp}] {clean_text}"
        with self._lock:
            self._lines.append(line)

    def flush(self, base_dir: Path, company: str = "", topic: str = "") -> Path | None:
        with self._lock:
            if not self._lines:
                return None
            lines = self._lines[:]
            self._lines.clear()

        output_dir = Path(base_dir) / "transcripts"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        session_id = datetime.now().strftime('%Y%m%d-%H%M%S')
        clean_company = re.sub(r"[^a-zA-Z0-9_-]", "_", company or "").strip()
        clean_topic = re.sub(r"[^a-zA-Z0-9_-]", "_", topic or "").strip()
        
        parts = []
        if clean_company: parts.append(clean_company)
        if clean_topic: parts.append(clean_topic)
        parts.append(session_id)
        
        filename = f"{'-'.join(parts)}-assist.txt"
        output_path = output_dir / filename
        output_path.write_text("\n".join(lines), encoding="utf-8")
        return output_path


class AssistAudioRecorder:
    def __init__(self):
        self._wave_file = None
        self._lock = threading.Lock()
        self._is_recording = False

    def start(self, base_dir: Path, company: str = "", topic: str = "") -> Path:
        with self._lock:
            output_dir = Path(base_dir) / "recordings"
            output_dir.mkdir(parents=True, exist_ok=True)
            
            session_id = datetime.now().strftime('%Y%m%d-%H%M%S')
            clean_company = re.sub(r"[^a-zA-Z0-9_-]", "_", company or "").strip()
            clean_topic = re.sub(r"[^a-zA-Z0-9_-]", "_", topic or "").strip()
            
            parts = []
            if clean_company: parts.append(clean_company)
            if clean_topic: parts.append(clean_topic)
            parts.append(session_id)
            
            filename = f"{'-'.join(parts)}-assist.wav"
            output_path = output_dir / filename
            self._wave_file = wave.open(str(output_path), "wb")
            self._wave_file.setnchannels(CHANNELS)
            self._wave_file.setsampwidth(2)
            self._wave_file.setframerate(RATE)
            self._is_recording = True
            
            if not output_path.exists():
                logging.error(f"Failed to create file: {output_path}")
            return output_path

    def add_chunk(self, chunk: bytes):
        if not chunk:
            return
        with self._lock:
            if self._is_recording and self._wave_file:
                try:
                    self._wave_file.writeframes(chunk)
                except Exception as exc:
                    logging.error(f"Error writing frame: {exc}")

    def stop(self) -> bool:
        with self._lock:
            if not self._is_recording or not self._wave_file:
                return False
            # Ensure all data is flushed to disk before closing
            try:
                self._wave_file.close()
                # Tiny sleep to let OS release the lock
                time.sleep(0.3)
            except Exception as exc:
                logging.error(f"Error closing wave file: {exc}")
            
            self._wave_file = None
            self._is_recording = False
            return True


@dataclass
class RuntimeState:
    meeting_running: bool = False
    assist_running: bool = False
    meeting_stop_requested: bool = False


runtime_state = RuntimeState()
behavior_config = BehaviorConfigManager(Path("config") / "ai_behavior.json")
behavior_config.apply_global_to_session()
assist_transcript_recorder = AssistTranscriptRecorder()
assist_audio_recorder = AssistAudioRecorder()


@dataclass
class RuntimeConfig:
    meeting_input_index: int | None = None
    assist_input_index: int | None = None
    assist_use_meeting_input: bool = True


runtime_config = RuntimeConfig()
state_lock = threading.Lock()
runtime_thread = None
active_artifact_lock = threading.Lock()
alias_reapply_lock = threading.Lock()
alias_reapply_thread = None
active_artifact_paths = {
    "transcript": None,
    "mom": None,
    "summary": None,
}
UNSET = object()
TRANSCRIPT_LINE_RE = re.compile(r"^(?P<prefix>\[(?P<time>\d{2}:\d{2}:\d{2})\]\s+)?(?P<body>.*)$")
SPEAKER_BODY_RE = re.compile(r"^(?P<label>[^:]+):\s*(?P<utterance>.*)$")
CANONICAL_SPEAKER_RE = re.compile(r"^Speaker\s+(?P<speaker_id>.+)$", re.IGNORECASE)


def _extract_deepgram_transcript(result) -> str:
    channel = getattr(result, "channel", None)
    alternatives = getattr(channel, "alternatives", None)
    if not alternatives:
        return ""
    first_alt = alternatives[0]
    
    # Try to get word-level confidence for coloring
    words = getattr(first_alt, "words", [])
    if words:
        parts = []
        for w in words:
            word_text = getattr(w, "punctuated_word", None) or getattr(w, "word", "")
            confidence = getattr(w, "confidence", 1.0)
            if confidence < 0.5:
                parts.append(f'<span style="color: red;">{word_text}</span>')
            else:
                parts.append(word_text)
        return " ".join(parts)

    return (getattr(first_alt, "transcript", "") or "").strip()


def _extract_deepgram_speaker_id(result) -> str | None:
    channel = getattr(result, "channel", None)
    alternatives = getattr(channel, "alternatives", None)
    if not alternatives:
        return None
    first_alt = alternatives[0]
    words = getattr(first_alt, "words", None)
    if not words:
        return None
    first_word = words[0]
    speaker = getattr(first_word, "speaker", None)
    if speaker is None:
        return None
    return str(speaker)


def _speaker_display_name_from_aliases(speaker_id: str, aliases: dict) -> str:
    clean_id = str(speaker_id).strip()
    if not clean_id:
        return "Speaker Unknown"
    if isinstance(aliases, dict):
        mapped = aliases.get(clean_id)
        if isinstance(mapped, str) and mapped.strip():
            return mapped.strip()
    return f"Speaker {clean_id}"


def _speaker_label_to_id(label: str, reverse_aliases: dict | None = None) -> str | None:
    clean_label = str(label or "").strip()
    if not clean_label:
        return None
    match = CANONICAL_SPEAKER_RE.match(clean_label)
    if match:
        speaker_id = str(match.group("speaker_id") or "").strip()
        return speaker_id or None
    if isinstance(reverse_aliases, dict):
        return reverse_aliases.get(clean_label.casefold())
    return None


def _build_reverse_speaker_aliases(aliases: dict | None) -> dict[str, str]:
    if not isinstance(aliases, dict):
        return {}
    reverse_aliases: dict[str, str] = {}
    for speaker_id, alias in aliases.items():
        clean_id = str(speaker_id).strip()
        clean_alias = str(alias).strip()
        if clean_id and clean_alias:
            reverse_aliases[clean_alias.casefold()] = clean_id
    return reverse_aliases


def _canonical_speaker_label(speaker_id: str) -> str:
    clean_id = str(speaker_id or "").strip()
    return f"Speaker {clean_id}" if clean_id else "Speaker Unknown"


def _canonicalize_transcript_line(line: str, reverse_aliases: dict | None = None) -> str:
    clean_line = str(line or "").strip()
    if not clean_line:
        return ""
    match = TRANSCRIPT_LINE_RE.match(clean_line)
    if not match:
        return clean_line
    prefix = match.group("prefix") or ""
    body = str(match.group("body") or "").strip()
    speaker_match = SPEAKER_BODY_RE.match(body)
    if not speaker_match:
        return clean_line
    label = str(speaker_match.group("label") or "").strip()
    utterance = str(speaker_match.group("utterance") or "").strip()
    speaker_id = _speaker_label_to_id(label, reverse_aliases)
    if speaker_id is None:
        return f"{prefix}{_canonical_speaker_label('Unknown')}: {utterance}".strip()
    return f"{prefix}{_canonical_speaker_label(speaker_id)}: {utterance}".strip()


def _display_transcript_line_with_alias(line: str, aliases: dict | None = None) -> str:
    clean_line = str(line or "").strip()
    if not clean_line:
        return ""
    match = TRANSCRIPT_LINE_RE.match(clean_line)
    if not match:
        return clean_line
    prefix = match.group("prefix") or ""
    body = str(match.group("body") or "").strip()
    speaker_match = SPEAKER_BODY_RE.match(body)
    if not speaker_match:
        return clean_line
    label = str(speaker_match.group("label") or "").strip()
    utterance = str(speaker_match.group("utterance") or "").strip()
    speaker_id = _speaker_label_to_id(label)
    if speaker_id is None:
        return f"{prefix}{label}: {utterance}".strip()
    display_name = _speaker_display_name_from_aliases(speaker_id, aliases or {})
    return f"{prefix}{display_name}: {utterance}".strip()


def _canonicalize_transcript_text(transcript_text: str, aliases: dict | None = None) -> str:
    reverse_aliases = _build_reverse_speaker_aliases(aliases)
    rows = [
        _canonicalize_transcript_line(line, reverse_aliases)
        for line in (transcript_text or "").splitlines()
    ]
    return "\n".join(line for line in rows if line.strip()).strip()


def _render_transcript_text_with_aliases(transcript_text: str, aliases: dict | None = None) -> str:
    rows = [
        _display_transcript_line_with_alias(line, aliases)
        for line in (transcript_text or "").splitlines()
    ]
    return "\n".join(line for line in rows if line.strip()).strip()


def update_active_artifact_paths(
    transcript_path=UNSET,
    mom_path=UNSET,
    summary_path=UNSET,
):
    with active_artifact_lock:
        if transcript_path is not UNSET:
            active_artifact_paths["transcript"] = (
                Path(transcript_path) if transcript_path is not None else None
            )
        if mom_path is not UNSET:
            active_artifact_paths["mom"] = Path(mom_path) if mom_path is not None else None
        if summary_path is not UNSET:
            active_artifact_paths["summary"] = (
                Path(summary_path) if summary_path is not None else None
            )


def get_active_artifact_paths() -> dict[str, Path | None]:
    with active_artifact_lock:
        return {
            "transcript": active_artifact_paths["transcript"],
            "mom": active_artifact_paths["mom"],
            "summary": active_artifact_paths["summary"],
        }


def _resolve_deepgram_speaker_name(speaker_id: str) -> str:
    deepgram_cfg = behavior_config.get_deepgram("session")
    aliases = deepgram_cfg.get("speaker_aliases", {})
    return _speaker_display_name_from_aliases(speaker_id, aliases)


def _pick_input_device_index(devices):
    for i, dev in enumerate(devices):
        name = str(dev.get("name", "")).lower()
        if "microphone" in name:
            return i
    for i, dev in enumerate(devices):
        name = str(dev.get("name", "")).lower()
        if "cable output" in name:
            return i
    return None


def _find_secondary_microphone_index(p, primary_index: int | None) -> int | None:
    """Finds a microphone device that is NOT the primary_index."""
    # First, check if the default input device is a good candidate and NOT the primary
    try:
        default_info = p.get_default_input_device_info()
        default_index = default_info.get("index")
        if default_index != primary_index:
            name = str(default_info.get("name", "")).lower()
            if ("microphone" in name or "internal mic" in name) and default_info.get("maxInputChannels", 0) > 0:
                return default_index
    except Exception:
        pass

    # Fallback to searching all devices
    for i in range(p.get_device_count()):
        if i == primary_index:
            continue
        info = p.get_device_info_by_index(i)
        name = str(info.get("name", "")).lower()
        if ("microphone" in name or "internal mic" in name) and info.get("maxInputChannels", 0) > 0:
            return i
    return None


def _parse_device_value(device_value) -> int | None:
    if device_value in {None, "", "default"}:
        return None
    try:
        return int(device_value)
    except (TypeError, ValueError):
        return None


def _format_mmss(total_seconds: int | float | str | None) -> str:
    safe = 0
    if total_seconds is not None:
        try:
            safe = max(0, int(float(total_seconds)))
        except (TypeError, ValueError):
            safe = 0
    minutes, seconds = divmod(safe, 60)
    return f"{minutes:02d}:{seconds:02d}"


def _parse_timestamped_transcript_lines(transcript_text: str) -> list[dict]:
    rows: list[dict] = []
    for line in (transcript_text or "").splitlines():
        clean_line = line.strip()
        if not clean_line.startswith("["):
            continue
        end_idx = clean_line.find("]")
        if end_idx == -1:
            continue
        timestamp = clean_line[1:end_idx]
        parts = timestamp.split(":")
        if len(parts) != 3:
            continue
        try:
            hours, minutes, seconds = (int(p) for p in parts)
        except (TypeError, ValueError):
            continue
        if hours < 0 or not (0 <= minutes < 60) or not (0 <= seconds < 60):
            continue
        content = re.sub(r"\[[^\]]+\]", "", clean_line[end_idx + 1 :]).strip()
        rows.append(
            {
                "second_of_day": hours * 3600 + minutes * 60 + seconds,
                "content": content,
            }
        )
    return _rows_with_offset_seconds(rows)


def _rows_with_offset_seconds(rows: list[dict]) -> list[dict]:
    if not rows:
        return []
    base_second = _coerce_seconds(rows[0].get("second_of_day"), 0)
    normalized: list[dict] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        second_of_day = _coerce_seconds(row.get("second_of_day"), base_second)
        normalized.append(
            {
                "second_of_day": second_of_day,
                "offset_sec": max(0, second_of_day - base_second),
                "content": str(row.get("content", "")).strip(),
            }
        )
    return normalized


def compose_mom_document(actions: list[str], decisions: list[str], details: list[dict]) -> str:
    actions = list(actions or [])
    decisions = list(decisions or [])
    details = list(details or [])

    lines: list[str] = []
    lines.append("Daftar Aksi")
    if actions:
        lines.extend(f"- {item}" for item in actions)
    else:
        lines.append("- @[Belum teridentifikasi] - Belum ada aksi eksplisit")
    lines.append("")

    lines.append("Keputusan Kunci")
    if decisions:
        lines.extend(f"- {item}" for item in decisions)
    else:
        lines.append("- Belum disebutkan eksplisit")
    lines.append("")

    lines.append("Rincian Notulen")
    for topic in details:
        if not isinstance(topic, dict):
            continue
        start_sec = topic.get("start_sec", 0)
        end_sec = topic.get("end_sec", 0)
        title = topic.get("topic_title", "Topik tanpa judul")
        header = f"[{_format_mmss(start_sec)}-{_format_mmss(end_sec)}] {title}"
        lines.append(header)
        bullets = topic.get("bullets")
        if not isinstance(bullets, list):
            bullets = []
        for bullet in bullets:
            lines.append(f"- {bullet}")
        lines.append("")

    return "\n".join(lines).strip() + "\n"


def save_mom_file(base_dir: Path, mom_text: str) -> Path:
    root = Path(base_dir)
    out_dir = root / "mom"
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out_path = out_dir / f"{timestamp}-mom.md"
    out_path.write_text(mom_text or "", encoding="utf-8")
    return out_path


def save_summary_file(base_dir: Path, summary_text: str) -> Path:
    root = Path(base_dir)
    out_dir = root / "summaries"
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out_path = out_dir / f"{timestamp}-summary.md"
    out_path.write_text(summary_text or "", encoding="utf-8")
    return out_path


def _strip_markdown_fences(raw_text: str) -> str:
    clean = (raw_text or "").strip()
    if not clean:
        return ""
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", clean, re.IGNORECASE | re.DOTALL)
    if fence_match:
        return (fence_match.group(1) or "").strip()
    return clean


def _parse_json_list_from_openai(raw_text: str) -> list[dict]:
    candidates: list[str] = []
    clean = (raw_text or "").strip()
    if clean:
        candidates.append(clean)
        stripped = _strip_markdown_fences(clean)
        if stripped and stripped != clean:
            candidates.append(stripped)
        # Fallback for outputs such as: "Berikut hasilnya:\n[ ... ]"
        bracket_start = clean.find("[")
        bracket_end = clean.rfind("]")
        if bracket_start != -1 and bracket_end > bracket_start:
            list_slice = clean[bracket_start : bracket_end + 1].strip()
            if list_slice and list_slice not in candidates:
                candidates.append(list_slice)

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, list):
            return [item for item in parsed if isinstance(item, dict)]
        if isinstance(parsed, dict):
            for key in ("topics", "items", "results", "data"):
                value = parsed.get(key)
                if isinstance(value, list):
                    return [item for item in value if isinstance(item, dict)]
    return []


def _coerce_seconds(value, default: int = 0) -> int:
    try:
        safe = int(float(value))
    except (TypeError, ValueError):
        safe = default
    return max(0, safe)


def _to_relative_topic_seconds(topics: list[dict], base_second_of_day: int) -> list[dict]:
    base = _coerce_seconds(base_second_of_day, 0)
    relative_topics: list[dict] = []
    for idx, topic in enumerate(topics or []):
        if not isinstance(topic, dict):
            continue
        start_raw = _coerce_seconds(topic.get("start_sec"), idx * 60)
        end_raw = _coerce_seconds(topic.get("end_sec"), start_raw)
        # If pass output is still absolute second-of-day, convert to relative.
        # If it is already relative, keep as-is.
        is_absolute = start_raw >= base or end_raw >= base
        if is_absolute:
            start_sec = max(0, start_raw - base)
            end_sec = max(0, end_raw - base)
        else:
            start_sec = start_raw
            end_sec = end_raw
        if end_sec < start_sec:
            end_sec = start_sec
        relative_topic = dict(topic)
        relative_topic["start_sec"] = start_sec
        relative_topic["end_sec"] = end_sec
        relative_topics.append(relative_topic)
    return relative_topics


def _normalize_mapped_topics(topics: list[dict]) -> list[dict]:
    normalized: list[dict] = []
    for idx, topic in enumerate(topics or []):
        if not isinstance(topic, dict):
            continue
        start_sec = _coerce_seconds(topic.get("start_sec"), idx * 60)
        end_sec = _coerce_seconds(topic.get("end_sec"), start_sec)
        if end_sec < start_sec:
            end_sec = start_sec
        title = str(topic.get("topic_title", "")).strip() or "Topik tanpa judul"
        summary = str(topic.get("topic_summary", "")).strip()
        raw_actions = topic.get("action_items")
        if not isinstance(raw_actions, list):
            raw_actions = []
        action_items = [str(item).strip() for item in raw_actions if str(item).strip()]
        raw_decisions = topic.get("key_decisions")
        if not isinstance(raw_decisions, list):
            raw_decisions = []
        key_decisions = [str(item).strip() for item in raw_decisions if str(item).strip()]
        normalized.append(
            {
                "start_sec": start_sec,
                "end_sec": end_sec,
                "topic_title": title,
                "topic_summary": summary,
                "action_items": action_items,
                "key_decisions": key_decisions,
            }
        )
    return normalized


def _normalize_expanded_topics(topics: list[dict]) -> list[dict]:
    normalized: list[dict] = []
    for idx, topic in enumerate(topics or []):
        if not isinstance(topic, dict):
            continue
        start_sec = _coerce_seconds(topic.get("start_sec"), idx * 60)
        end_sec = _coerce_seconds(topic.get("end_sec"), start_sec)
        if end_sec < start_sec:
            end_sec = start_sec
        title = str(topic.get("topic_title", "")).strip() or "Topik tanpa judul"
        raw_bullets = topic.get("bullets")
        bullets: list[str] = []
        if isinstance(raw_bullets, list):
            bullets = [str(item).strip() for item in raw_bullets if str(item).strip()]
        elif isinstance(raw_bullets, str) and raw_bullets.strip():
            bullets = [raw_bullets.strip()]
        normalized.append(
            {
                "start_sec": start_sec,
                "end_sec": end_sec,
                "topic_title": title,
                "bullets": bullets,
            }
        )
    return normalized


def _fallback_topics_from_rows(rows: list[dict]) -> list[dict]:
    if not rows:
        return []
    start_sec = _coerce_seconds(rows[0].get("second_of_day"), 0)
    end_sec = _coerce_seconds(rows[-1].get("second_of_day"), start_sec)
    if end_sec < start_sec:
        end_sec = start_sec
    summary_parts: list[str] = []
    for row in rows[:3]:
        content = str(row.get("content", "")).strip()
        if content:
            summary_parts.append(content)
    summary = " | ".join(summary_parts).strip()
    return [
        {
            "start_sec": start_sec,
            "end_sec": end_sec,
            "topic_title": "Ringkasan Diskusi",
            "topic_summary": summary or "Belum ada ringkasan topik",
        }
    ]


def _fallback_expanded_topics_from_rows(rows: list[dict], topics: list[dict]) -> list[dict]:
    if not topics:
        return []

    output: list[dict] = []
    for topic in topics:
        start_sec = _coerce_seconds(topic.get("start_sec"), 0)
        end_sec = _coerce_seconds(topic.get("end_sec"), start_sec)
        if end_sec < start_sec:
            end_sec = start_sec

        bullets: list[str] = []
        seen = set()
        for row in rows:
            sec = _coerce_seconds(row.get("second_of_day"), 0)
            if sec < start_sec or sec > end_sec:
                continue
            content = str(row.get("content", "")).strip()
            if content and content not in seen:
                seen.add(content)
                bullets.append(content)
            if len(bullets) >= 8:
                break

        if not bullets:
            summary = str(topic.get("topic_summary", "")).strip()
            if summary:
                bullets = [summary]
            else:
                bullets = ["Belum ada detail topik"]

        output.append(
            {
                "start_sec": start_sec,
                "end_sec": end_sec,
                "topic_title": str(topic.get("topic_title", "Topik tanpa judul")).strip()
                or "Topik tanpa judul",
                "bullets": bullets,
            }
        )
    return output


async def _openai_map_topics(transcript_text: str) -> list[dict]:
    clean_transcript = (transcript_text or "").strip()
    rows = _parse_timestamped_transcript_lines(clean_transcript)
    if not clean_transcript:
        return []
    if not openai_client:
        return _fallback_topics_from_rows(rows)

    context_block = _meeting_context_prompt_block()
    prompt = (
        "Analisis SELURUH transcript meeting lalu petakan menjadi daftar topik berurutan.\n"
        "Kembalikan JSON array saja (tanpa teks lain) dengan schema:\n"
        "[{\"start_sec\": int, \"end_sec\": int, \"topic_title\": str, \"topic_summary\": str,"
        " \"action_items\": [str], \"key_decisions\": [str]}]\n"
        "Aturan wajib:\n"
        "- action_items harus spesifik per penanggung jawab dengan format: \"@Nama - aksi yang harus dilakukan\".\n"
        "- key_decisions berisi keputusan kunci final, bukan opini umum.\n"
        "- gunakan semua konteks percakapan, jangan hanya kalimat pertama.\n"
        "- start_sec/end_sec gunakan detik timestamp transcript (second of day).\n"
        "- PRIORITASKAN nama perusahaan/entitas dari konteks tambahan jika ada.\n\n"
        f"{context_block}"
        f"Transcript:\n{clean_transcript}"
    )
    try:
        response = await openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.choices[0].message.content or "[]"
        parsed = _parse_json_list_from_openai(raw)
        normalized = _normalize_mapped_topics(parsed)
        if normalized:
            return normalized
    except Exception:
        pass
    return _fallback_topics_from_rows(rows)


async def _openai_expand_topics(rows: list[dict], topics: list[dict]) -> list[dict]:
    safe_rows = [row for row in (rows or []) if isinstance(row, dict)]
    safe_topics = _normalize_mapped_topics(topics or [])
    if not safe_topics:
        return []
    if not openai_client:
        return _fallback_expanded_topics_from_rows(safe_rows, safe_topics)

    context_block = _meeting_context_prompt_block()
    prompt = (
        "Berdasarkan transcript rows dan daftar topik, buat rincian notulen per topik.\n"
        "Kembalikan JSON array saja (tanpa teks lain) dengan schema:\n"
        "[{\"start_sec\": int, \"end_sec\": int, \"topic_title\": str, \"bullets\": [str, ...]}]\n\n"
        "Aturan wajib:\n"
        "- Kelompokkan pembahasan berdasarkan rentang menit percakapan (contoh 00:00-01:41).\n"
        "- Setiap topic_title harus menyatakan inti pembahasan topik.\n"
        "- bullets harus detail, menjelaskan poin-poin penting hasil analisis keseluruhan transcript.\n"
        "- Gunakan seluruh konteks transcript, jangan hanya mengambil kalimat awal.\n"
        "- PRIORITASKAN nama perusahaan/entitas dari konteks tambahan jika tersedia.\n\n"
        f"{context_block}"
        f"Rows:\n{json.dumps(safe_rows, ensure_ascii=False)}\n\n"
        f"Topics:\n{json.dumps(safe_topics, ensure_ascii=False)}"
    )
    try:
        response = await openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.choices[0].message.content or "[]"
        parsed = _parse_json_list_from_openai(raw)
        normalized = _normalize_expanded_topics(parsed)
        if normalized:
            return normalized
    except Exception:
        pass

    return _fallback_expanded_topics_from_rows(safe_rows, safe_topics)


def _derive_actions_from_topics(topics: list[dict]) -> list[str]:
    actions: list[str] = []
    for topic in topics or []:
        if not isinstance(topic, dict):
            continue
        action_lists = []
        for key in ("actions", "action_items", "next_actions"):
            value = topic.get(key)
            if isinstance(value, list):
                action_lists.append(value)
        for action_list in action_lists:
            for item in action_list:
                clean = str(item).strip()
                if clean:
                    actions.append(clean)
    if actions:
        return actions
    return ["@[Belum teridentifikasi] - Tinjau hasil diskusi dan tetapkan owner aksi"]


def _derive_decisions_from_topics(topics: list[dict]) -> list[str]:
    decisions: list[str] = []
    for topic in topics or []:
        if not isinstance(topic, dict):
            continue
        decision_lists = []
        for key in ("decisions", "key_decisions"):
            value = topic.get(key)
            if isinstance(value, list):
                decision_lists.append(value)
        for decision_list in decision_lists:
            for item in decision_list:
                clean = str(item).strip()
                if clean:
                    decisions.append(clean)
        summary = str(topic.get("topic_summary", "")).strip()
        if summary:
            decisions.append(summary)

    unique: list[str] = []
    seen = set()
    for decision in decisions:
        if decision not in seen:
            seen.add(decision)
            unique.append(decision)
    if unique:
        return unique
    return ["Belum disebutkan eksplisit"]


def _extract_meeting_datetime(transcript_text: str, transcript_path: Path | None) -> datetime:
    file_name = str(getattr(transcript_path, "name", "") or "")
    file_match = re.match(r"(\d{8})-(\d{6})-assist", file_name)
    if file_match:
        date_part = file_match.group(1)
        time_part = file_match.group(2)
        try:
            return datetime.strptime(f"{date_part}{time_part}", "%Y%m%d%H%M%S")
        except ValueError:
            pass

    rows = _parse_timestamped_transcript_lines(transcript_text)
    if rows:
        first_sec = _coerce_seconds(rows[0].get("second_of_day"), 0)
        hh = first_sec // 3600
        mm = (first_sec % 3600) // 60
        ss = first_sec % 60
        now = datetime.now()
        return now.replace(hour=hh, minute=mm, second=ss, microsecond=0)

    return datetime.now().replace(microsecond=0)


def _extract_participants_from_aliases() -> list[str]:
    deepgram_cfg = behavior_config.get_deepgram("session")
    aliases = deepgram_cfg.get("speaker_aliases", {})
    if not isinstance(aliases, dict):
        return []
    participants: list[str] = []
    seen = set()
    for _label, value in aliases.items():
        name = str(value).strip()
        if not name or name in seen:
            continue
        seen.add(name)
        participants.append(name)
    return participants


def _meeting_context_prompt_block() -> str:
    openai_cfg = behavior_config.get_openai("session")
    context = openai_cfg.get("meeting_context")
    if not context:
        return ""

    if isinstance(context, dict):
        lines = []
        if context.get("company"):
            lines.append(f"- Perusahaan: {context['company']}")
        if context.get("location"):
            lines.append(f"- Tempat meeting: {context['location']}")
        if context.get("topic"):
            lines.append(f"- Topik meeting: {context['topic']}")
        if context.get("speakers"):
            lines.append(f"- Speaker name with role: {context['speakers']}")
        if not lines:
            return ""
        context_text = "\n".join(lines)
    else:
        context_text = str(context).strip()
        if not context_text:
            return ""

    return (
        "=== INFORMASI KONTEKS MEETING (WAJIB DIPATUHI) ===\n"
        "Gunakan informasi di bawah ini sebagai fakta utama. Jika ada perbedaan antara informasi ini dengan transkrip (misal: penulisan nama perusahaan), gunakan informasi dari konteks ini:\n"
        f"{context_text}\n"
        "==================================================\n\n"
    )


def _current_session_aliases() -> dict:
    deepgram_cfg = behavior_config.get_deepgram("session")
    aliases = deepgram_cfg.get("speaker_aliases", {})
    return aliases if isinstance(aliases, dict) else {}


def _build_pdf_export_path(source_path: Path) -> Path:
    safe_source = Path(source_path)
    return safe_source.with_name(f"{safe_source.stem}-edited.pdf")


def _get_active_artifact_path(kind: str) -> Path | None:
    return get_active_artifact_paths().get(kind)


def _write_active_artifact_text(kind: str, text: str) -> tuple[bool, str]:
    target_path = _get_active_artifact_path(kind)
    if not target_path:
        return False, f"No active {kind} file"
    normalized_text = str(text or "")
    if kind == "transcript":
        normalized_text = _canonicalize_transcript_text(normalized_text, _current_session_aliases())
    try:
        Path(target_path).write_text(normalized_text, encoding="utf-8")
    except Exception as exc:
        return False, f"Failed to save {kind}: {exc}"
    return True, str(target_path)


def save_active_transcript_edit(text: str) -> tuple[bool, str]:
    ok, message = _write_active_artifact_text("transcript", text)
    if not ok:
        return ok, message
    display_text = _render_transcript_text_with_aliases(
        Path(message).read_text(encoding="utf-8"),
        _current_session_aliases(),
    )
    if hasattr(bridge, "transcript_replace_signal"):
        bridge.transcript_replace_signal.emit(display_text)
    return True, f"Transcript saved: {Path(message).name}"


def save_active_mom_edit(text: str) -> tuple[bool, str]:
    ok, message = _write_active_artifact_text("mom", text)
    if ok and hasattr(bridge, "mom_signal"):
        bridge.mom_signal.emit(str(text or ""))
        return True, f"MOM saved: {Path(message).name}"
    return ok, message


def save_active_summary_edit(text: str) -> tuple[bool, str]:
    ok, message = _write_active_artifact_text("summary", text)
    if ok and hasattr(bridge, "summary_signal"):
        bridge.summary_signal.emit(str(text or ""))
        return True, f"Summary saved: {Path(message).name}"
    return ok, message


def prepare_active_transcript_pdf_export(_text: str) -> tuple[bool, Path | None, str]:
    target_path = _get_active_artifact_path("transcript")
    if not target_path:
        return False, None, "No active transcript file"
    return True, _build_pdf_export_path(target_path), ""


def prepare_active_mom_pdf_export(_text: str) -> tuple[bool, Path | None, str]:
    target_path = _get_active_artifact_path("mom")
    if not target_path:
        return False, None, "No active MOM file"
    return True, _build_pdf_export_path(target_path), ""


def prepare_active_summary_pdf_export(_text: str) -> tuple[bool, Path | None, str]:
    target_path = _get_active_artifact_path("summary")
    if not target_path:
        return False, None, "No active Summary file"
    return True, _build_pdf_export_path(target_path), ""


def _fallback_summary_notes(transcript_text: str) -> str:
    rows = _parse_timestamped_transcript_lines(transcript_text)
    bullets: list[str] = []
    for row in rows[:8]:
        content = str(row.get("content", "")).strip()
        if content:
            bullets.append(f"- {content}")
    if not bullets:
        bullets = ["- Belum ada isi transcript yang bisa dirangkum."]
    return "\n".join(bullets)


def compose_summary_document(
    meeting_datetime: datetime,
    participants: list[str],
    notes_markdown: str,
    location: str = "[Sisipkan Lokasi]",
) -> str:
    date_text = meeting_datetime.strftime("%Y-%m-%d %H:%M:%S")
    participants_text = ", ".join(participants) if participants else "-"
    clean_notes = (notes_markdown or "").strip() or "- Belum ada ringkasan."
    display_location = location if location.strip() else "[Sisipkan Lokasi]"
    lines = [
        "### Informasi Rapat",
        f"**Tanggal:** {date_text}",
        f"**Lokasi:** {display_location}",
        f"**Peserta:** {participants_text}",
        "",
        "### Catatan Rapat",
        clean_notes,
    ]
    return "\n\n".join(lines).strip() + "\n"


async def _openai_generate_summary_notes(transcript_text: str) -> str:
    clean_transcript = (transcript_text or "").strip()
    if not clean_transcript:
        return "- Belum ada transcript."
    if not openai_client:
        return _fallback_summary_notes(clean_transcript)

    context_block = _meeting_context_prompt_block()
    prompt = (
        "Analisis SELURUH transcript meeting berikut lalu buat ringkasan rapat.\n"
        "Kembalikan markdown bullet points SAJA (tanpa pembuka/penutup lain).\n"
        "Aturan wajib:\n"
        "- Fokus pada poin penting percakapan dan keputusan/aksi jika ada.\n"
        "- Susun dalam kelompok topik dengan bullet yang jelas.\n"
        "- Gunakan bahasa Indonesia profesional.\n"
        "- Jangan mengulang kalimat transcript mentah secara verbatim panjang.\n"
        "- Gunakan nama perusahaan/entitas dari konteks tambahan jika tersedia.\n\n"
        f"{context_block}"
        f"Transcript:\n{clean_transcript}"
    )
    try:
        response = await openai_client.responses.create(
            model="gpt-4o-mini",
            input=prompt,
        )
        output_text = (getattr(response, "output_text", "") or "").strip()
        if output_text:
            return output_text
    except Exception:
        pass
    return _fallback_summary_notes(clean_transcript)


async def generate_summary_from_transcript_text(
    transcript_text: str, transcript_path: Path | None
) -> str:
    meeting_datetime = _extract_meeting_datetime(transcript_text, transcript_path)
    participants = _extract_participants_from_aliases()

    openai_cfg = behavior_config.get_openai("session")
    context = openai_cfg.get("meeting_context", {})
    location = "[Sisipkan Lokasi]"
    if isinstance(context, dict):
        location = context.get("location") or "[Sisipkan Lokasi]"

    notes = await _openai_generate_summary_notes(transcript_text)
    return compose_summary_document(meeting_datetime, participants, notes, location=location)


async def generate_mom_from_transcript_text(transcript_text: str) -> str:
    rows = _parse_timestamped_transcript_lines(transcript_text)
    base_second = _coerce_seconds(rows[0].get("second_of_day"), 0) if rows else 0

    topics = await _openai_map_topics(transcript_text)
    topics = _to_relative_topic_seconds(topics, base_second)

    expanded_topics = await _openai_expand_topics(rows, topics)
    expanded_topics = _to_relative_topic_seconds(expanded_topics, base_second)
    actions = _derive_actions_from_topics(topics)
    decisions = _derive_decisions_from_topics(topics)
    return compose_mom_document(actions, decisions, expanded_topics)


async def finalize_assist_artifacts(base_dir: Path, transcript_path: Path) -> Path | None:
    if not transcript_path or not Path(transcript_path).exists():
        return None
    try:
        transcript_text = Path(transcript_path).read_text(encoding="utf-8")
    except Exception:
        return None
    if not transcript_text.strip():
        return None

    aliases = _current_session_aliases()
    display_transcript_text = _render_transcript_text_with_aliases(transcript_text, aliases)
    if hasattr(bridge, "transcript_replace_signal"):
        bridge.transcript_replace_signal.emit(display_transcript_text)

    mom_path: Path | None = None
    summary_path: Path | None = None
    mom_ok = False
    summary_ok = False
    summary_error = ""
    mom_error = ""

    try:
        mom_text = await generate_mom_from_transcript_text(display_transcript_text)
        mom_path = save_mom_file(base_dir, mom_text)
        if hasattr(bridge, "mom_signal"):
            bridge.mom_signal.emit(mom_text)
        mom_ok = True
    except Exception as exc:
        mom_error = str(exc)
        if hasattr(bridge, "mom_signal"):
            bridge.mom_signal.emit(f"Gagal membuat MOM: {exc}")

    try:
        summary_text = await generate_summary_from_transcript_text(
            display_transcript_text, transcript_path
        )
        summary_path = save_summary_file(base_dir, summary_text)
        if hasattr(bridge, "summary_signal"):
            bridge.summary_signal.emit(summary_text)
        summary_ok = True
    except Exception as exc:
        summary_error = str(exc)
        if hasattr(bridge, "summary_signal"):
            bridge.summary_signal.emit(f"Gagal membuat Summary: {exc}")

    if mom_ok and summary_ok:
        bridge.assist_status_signal.emit("Assist: MOM & Summary Ready")
    elif mom_ok and not summary_ok:
        bridge.assist_status_signal.emit(f"Assist: MOM Ready (Summary Error: {summary_error})")
    elif summary_ok and not mom_ok:
        bridge.assist_status_signal.emit(f"Assist: Summary Ready (MOM Error: {mom_error})")
    else:
        bridge.assist_status_signal.emit(
            f"Assist: MOM & Summary Error (MOM: {mom_error or '-'}, Summary: {summary_error or '-'})"
        )
    update_active_artifact_paths(
        transcript_path=transcript_path,
        mom_path=mom_path,
        summary_path=summary_path,
    )
    return mom_path


async def _reapply_speaker_aliases_to_active_session_async() -> tuple[bool, str]:
    transcript_path = _get_active_artifact_path("transcript")
    if not transcript_path:
        return False, "Assist: No active transcript file"
    safe_transcript_path = Path(transcript_path)
    if not safe_transcript_path.exists():
        return False, "Assist: No active transcript file"
    try:
        canonical_transcript = safe_transcript_path.read_text(encoding="utf-8")
    except Exception as exc:
        return False, f"Assist: Failed to read transcript ({exc})"
    aliases = _current_session_aliases()
    display_transcript = _render_transcript_text_with_aliases(canonical_transcript, aliases)
    mom_text = await generate_mom_from_transcript_text(display_transcript)
    summary_text = await generate_summary_from_transcript_text(
        display_transcript, safe_transcript_path
    )

    mom_path = _get_active_artifact_path("mom")
    summary_path = _get_active_artifact_path("summary")
    if mom_path:
        Path(mom_path).write_text(mom_text, encoding="utf-8")
    if summary_path:
        Path(summary_path).write_text(summary_text, encoding="utf-8")
    safe_transcript_path.write_text(canonical_transcript, encoding="utf-8")

    if hasattr(bridge, "transcript_replace_signal"):
        bridge.transcript_replace_signal.emit(display_transcript)
    if hasattr(bridge, "mom_signal"):
        bridge.mom_signal.emit(mom_text)
    if hasattr(bridge, "summary_signal"):
        bridge.summary_signal.emit(summary_text)
    update_active_artifact_paths(
        transcript_path=safe_transcript_path,
        mom_path=mom_path,
        summary_path=summary_path,
    )
    return True, "Assist: Speaker aliases reapplied"


def reapply_speaker_aliases_to_active_session() -> tuple[bool, str]:
    try:
        ok, message = asyncio.run(_reapply_speaker_aliases_to_active_session_async())
    except Exception as exc:
        ok, message = False, f"Assist: Failed to reapply aliases ({exc})"
    if hasattr(bridge, "assist_status_signal"):
        bridge.assist_status_signal.emit(message)
    return ok, message


def request_reapply_speaker_aliases_to_active_session() -> tuple[bool, str]:
    global alias_reapply_thread
    with alias_reapply_lock:
        if alias_reapply_thread and alias_reapply_thread.is_alive():
            return False, "Assist: Alias reapply already in progress"

        def _runner():
            global alias_reapply_thread
            try:
                reapply_speaker_aliases_to_active_session()
            finally:
                with alias_reapply_lock:
                    alias_reapply_thread = None

        alias_reapply_thread = threading.Thread(
            target=_runner,
            name="alias-reapply-worker",
            daemon=True,
        )
        alias_reapply_thread.start()
    return True, "Assist: Alias reapply started"


def list_input_devices():
    p = pyaudio.PyAudio()
    devices = [{"value": "default", "label": "Default System Input"}]
    try:
        for i in range(p.get_device_count()):
            info = p.get_device_info_by_index(i)
            if int(info.get("maxInputChannels", 0)) <= 0:
                continue
            name = str(info.get("name", f"Input {i}"))
            devices.append({"value": str(i), "label": f"{name} (index {i})"})
    finally:
        p.terminate()
    return devices


def request_meeting_input_device(device_value):
    with state_lock:
        runtime_config.meeting_input_index = _parse_device_value(device_value)


def request_assist_input_device(device_value):
    with state_lock:
        if device_value == "same_as_meeting":
            runtime_config.assist_use_meeting_input = True
            return
        runtime_config.assist_use_meeting_input = False
        runtime_config.assist_input_index = _parse_device_value(device_value)


def get_behavior_config(scope: str = "session"):
    return behavior_config.get_scope("session" if scope == "session" else "global")


def apply_behavior_config(scope: str, config_data: dict):
    target_scope = "session" if scope == "session" else "global"
    behavior_config.set_scope(target_scope, config_data or {})


def save_global_behavior_config(config_data: dict):
    behavior_config.save_global(config_data or {})


def reload_global_behavior_config():
    return behavior_config.reload_global()


def apply_global_to_session_behavior():
    behavior_config.apply_global_to_session()


def reset_session_behavior():
    behavior_config.reset_session()


def request_meeting_state(start: bool, auto_start_runtime: bool = True):
    with state_lock:
        if start:
            runtime_state.meeting_running = True
            runtime_state.meeting_stop_requested = False
            bridge.meeting_status_signal.emit("Meeting: Recording")
        else:
            if runtime_state.meeting_running:
                runtime_state.meeting_stop_requested = True
            runtime_state.meeting_running = False
    if auto_start_runtime:
        _ensure_runtime_thread()


def request_assist_state(start: bool, auto_start_runtime: bool = True):
    with state_lock:
        runtime_state.assist_running = bool(start)
    bridge.assist_status_signal.emit("Assist: Listening" if start else "Assist: Idle")
    if auto_start_runtime:
        _ensure_runtime_thread()


def get_runtime_state():
    with state_lock:
        return {
            "meeting_running": runtime_state.meeting_running,
            "assist_running": runtime_state.assist_running,
            "meeting_stop_requested": runtime_state.meeting_stop_requested,
            "meeting_input_index": runtime_config.meeting_input_index,
            "assist_input_index": runtime_config.assist_input_index,
            "assist_use_meeting_input": runtime_config.assist_use_meeting_input,
        }


def _ensure_runtime_thread():
    global runtime_thread
    if runtime_thread and runtime_thread.is_alive():
        return
    runtime_thread = threading.Thread(target=start_async_loop, daemon=False)
    runtime_thread.start()


def wait_runtime_thread(timeout_sec: float = 5.0):
    global runtime_thread
    thread = runtime_thread
    if thread and thread.is_alive():
        thread.join(timeout=timeout_sec)


async def generate_ai_suggestion(transcript):
    bridge.ai_signal.emit("\n\n--- SARAN AI ---\n")
    if not openai_client:
        bridge.ai_signal.emit("\n[Error LLM]: OPENAI_API_KEY belum diisi")
        return

    try:
        context_block = _meeting_context_prompt_block()
        assist_system_prompt = (
            behavior_config.get_openai("session").get("assist_system_prompt")
            or SYSTEM_PROMPT
        )
        if context_block:
            assist_system_prompt = f"{assist_system_prompt}\n\n{context_block}".strip()

        response = await openai_client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": assist_system_prompt},
                {"role": "user", "content": f"Transkrip: {transcript}"},
            ],
            stream=True,
        )
        async for chunk in response:
            content = None
            if chunk.choices and chunk.choices[0].delta:
                content = chunk.choices[0].delta.content
            if content:
                bridge.ai_signal.emit(content)
    except Exception as exc:
        bridge.ai_signal.emit(f"\n[Error LLM]: {exc}")


def should_send_to_openai_assist(
    text: str,
    min_words: int = QUESTION_MIN_WORDS,
    keywords: list[str] | None = None,
) -> bool:
    clean_text = str(text or "").strip()
    if not clean_text:
        return False

    word_count = len(clean_text.split())
    if word_count < max(1, int(min_words or 1)):
        return False

    lower_text = clean_text.lower()
    active_keywords = keywords if keywords is not None else QUESTION_KEYWORDS
    has_keyword = False
    for word in active_keywords:
        clean_word = str(word).strip().lower()
        if not clean_word:
            continue
        if re.search(rf"\b{re.escape(clean_word)}\b", lower_text):
            has_keyword = True
            break
    has_question_mark = clean_text.endswith("?")
    return has_keyword or has_question_mark


async def _handle_final_text(final_text):
    # Basic repetition filter to catch common STT hallucinations (e.g., "treat treat treat")
    clean_text = str(final_text or "").strip()
    words = clean_text.split()
    if len(words) > 5:
        # If the same word makes up more than 60% of a long sentence, it's likely a hallucination
        from collections import Counter
        counts = Counter(w.lower() for w in words)
        most_common_word, count = counts.most_common(1)[0]
        if count / len(words) > 0.6:
            logger.warning(f"Mixing Debug: Suppressing suspected hallucination: {clean_text[:50]}...")
            return

    canonical_text = _canonicalize_transcript_text(final_text, _current_session_aliases())
    assist_transcript_recorder.add_line(canonical_text or final_text)
    bridge.transcript_signal.emit(final_text)
    if should_send_to_openai_assist(final_text):
        asyncio.create_task(generate_ai_suggestion(final_text))


def _apply_noise_gate(data: bytes, threshold: int = 300) -> bytes:
    """Zero out very quiet audio to prevent AI hallucinations during silence."""
    try:
        rms = audioop.rms(data, 2)
        if rms < threshold:
            return b"\x00" * len(data)
    except Exception:
        pass
    return data


async def _runtime_loop():
    meeting_controller = MeetingController(base_dir=Path("."))
    assist_provider = None
    assist_started = False
    assist_audio_path = None

    p = None
    meeting_stream = None
    assist_stream = None
    secondary_stream = None
    secondary_index = None
    pending_mom_tasks: set[asyncio.Task] = set()

    def _open_input_stream(device_index: int | None):
        kwargs = {
            "format": FORMAT,
            "channels": CHANNELS,
            "rate": RATE,
            "input": True,
            "frames_per_buffer": CHUNK,
        }
        if device_index is not None:
            kwargs["input_device_index"] = device_index
        return p.open(**kwargs)
    try:
        p = pyaudio.PyAudio()
        loop = asyncio.get_event_loop()

        while True:
            with state_lock:
                meeting_running = runtime_state.meeting_running
                assist_running = runtime_state.assist_running
                meeting_stop_requested = runtime_state.meeting_stop_requested
                meeting_input_index = runtime_config.meeting_input_index
                assist_use_meeting_input = runtime_config.assist_use_meeting_input
                assist_input_index = runtime_config.assist_input_index

            if not meeting_running and not assist_running and not meeting_controller.is_recording and not assist_started:
                break

            resolved_assist_input_index = (
                meeting_input_index if assist_use_meeting_input else assist_input_index
            )

            # 1. Detect if mixing is needed (Only when input config might have changed)
            meeting_is_cable = False
            primary_dev_name = "Unknown"
            if meeting_running or assist_running:
                try:
                    # Get info for the active primary device
                    active_idx = meeting_input_index if meeting_running else resolved_assist_input_index
                    if active_idx is not None:
                        info = p.get_device_info_by_index(active_idx)
                    else:
                        info = p.get_default_input_device_info()

                    primary_dev_name = str(info.get("name", "")).strip()
                    low_name = primary_dev_name.lower()
                    # More inclusive cable detection
                    if any(x in low_name for x in ["cable", "virtual", "vac", "output"]):
                        # But ignore if it's explicitly a microphone (some virtual mics exist)
                        if "microphone" not in low_name:
                            meeting_is_cable = True
                except Exception as exc:
                    logger.error(f"Mixing Debug: Error detecting cable: {exc}")

            if meeting_running and not meeting_controller.is_recording:
                openai_cfg = behavior_config.get_openai("session")
                context = openai_cfg.get("meeting_context", {})
                company = context.get("company", "") if isinstance(context, dict) else ""
                topic = context.get("topic", "") if isinstance(context, dict) else ""
                await meeting_controller.start_meeting(company=company, topic=topic)
                # Emit device info once at start
                bridge.meeting_status_signal.emit(f"Meeting: Device is {primary_dev_name}")

            if assist_running and not assist_started:
                openai_cfg = behavior_config.get_openai("session")
                context = openai_cfg.get("meeting_context", {})
                company = context.get("company", "") if isinstance(context, dict) else ""
                topic = context.get("topic", "") if isinstance(context, dict) else ""

                # Start local recorder first (works offline)
                assist_audio_path = assist_audio_recorder.start(Path("."), company=company, topic=topic)
                assist_started = True
                bridge.assist_status_signal.emit("Assist: Recording (Offline)")

                # Try to start cloud provider
                try:
                    assist_provider = DeepgramProvider(_handle_final_text)
                    await assist_provider.start()
                    bridge.assist_status_signal.emit("Assist: Listening")
                except Exception as exc:
                    bridge.assist_status_signal.emit(f"Assist: Recording (Offline - Error: {exc})")
                    assist_provider = None

            if not assist_running and assist_started:
                openai_cfg = behavior_config.get_openai("session")
                context = openai_cfg.get("meeting_context", {})
                company = context.get("company", "") if isinstance(context, dict) else ""
                topic = context.get("topic", "") if isinstance(context, dict) else ""

                if assist_provider:
                    await assist_provider.stop()
                assist_audio_recorder.stop()
                if assist_audio_path:
                    # Give OS a moment to sync file state
                    time.sleep(0.2)
                    bridge.assist_recording_ready_signal.emit(str(assist_audio_path))
                transcript_path = assist_transcript_recorder.flush(Path("."), company=company, topic=topic)
                if transcript_path:
                    bridge.assist_status_signal.emit("Assist: Generating MOM & Summary...")
                    task = asyncio.create_task(
                        finalize_assist_artifacts(Path("."), transcript_path)
                    )
                    pending_mom_tasks.add(task)
                    task.add_done_callback(pending_mom_tasks.discard)

                assist_provider = None
                assist_started = False
                assist_audio_path = None
                if not transcript_path:
                    bridge.assist_status_signal.emit("Assist: Idle")

            # 2. Manage primary streams
            if meeting_running and meeting_stream is None:
                meeting_stream = _open_input_stream(meeting_input_index)

            if (
                assist_running
                and assist_stream is None
                and not (meeting_running and resolved_assist_input_index == meeting_input_index)
            ):
                assist_stream = _open_input_stream(resolved_assist_input_index)

            if (
                assist_running
                and meeting_running
                and resolved_assist_input_index == meeting_input_index
            ):
                if assist_stream is not meeting_stream:
                    # Cleanup old assist stream if it was separate
                    if assist_stream:
                        assist_stream.stop_stream()
                        assist_stream.close()
                    assist_stream = meeting_stream

            # 3. Manage secondary stream for mixing
            if meeting_is_cable and (meeting_stream or assist_stream) and secondary_stream is None:
                primary_idx = meeting_input_index if meeting_running else resolved_assist_input_index
                secondary_index = _find_secondary_microphone_index(p, primary_idx)
                if secondary_index is not None:
                    try:
                        secondary_stream = _open_input_stream(secondary_index)
                        msg = f"Meeting: Mixing Mic({secondary_index}) + Cable"
                        logger.info(msg)
                        bridge.meeting_status_signal.emit(msg)
                    except Exception as exc:
                        err_msg = f"Meeting: Failed to open Mic ({exc})"
                        logger.error(err_msg)
                        bridge.meeting_status_signal.emit(err_msg)
                        secondary_stream = None
                else:
                    warn_msg = "Meeting: No Mic Found for Mixing"
                    logger.warning(warn_msg)
                    bridge.meeting_status_signal.emit(warn_msg)

            if not meeting_is_cable and secondary_stream:
                secondary_stream.stop_stream()
                secondary_stream.close()
                secondary_stream = None
                secondary_index = None

            # 4. Cleanup streams
            if not meeting_running and meeting_stream:
                if meeting_stream is not assist_stream:
                    meeting_stream.stop_stream()
                    meeting_stream.close()
                meeting_stream = None
                if secondary_stream:
                    secondary_stream.stop_stream()
                    secondary_stream.close()
                    secondary_stream = None
                    secondary_index = None

            if not assist_running and assist_stream:
                if assist_stream is not meeting_stream:
                    assist_stream.stop_stream()
                    assist_stream.close()
                assist_stream = None

            # 5. Data Processing with Mixing
            # Path A: Meeting and Assist are shared (Most common)
            if meeting_running and assist_running and meeting_stream and assist_stream is meeting_stream:
                if secondary_stream:
                    try:
                        data1, data2 = await asyncio.gather(
                            loop.run_in_executor(None, meeting_stream.read, CHUNK, False),
                            loop.run_in_executor(None, secondary_stream.read, CHUNK, False)
                        )
                        if len(data1) == len(data2):
                            shared_data = audioop.add(data1, data2, 2)
                        else:
                            shared_data = data1
                    except Exception:
                        shared_data = await loop.run_in_executor(None, meeting_stream.read, CHUNK, False)
                else:
                    shared_data = await loop.run_in_executor(None, meeting_stream.read, CHUNK, False)

                # Apply noise gate
                shared_data = _apply_noise_gate(shared_data)

                meeting_controller.ingest_audio_chunk(shared_data)
                if assist_started:
                    assist_audio_recorder.add_chunk(shared_data)
                    if assist_provider:
                        await assist_provider.send_audio(shared_data)

            # Path B: Independent streams or single mode
            else:
                if meeting_running and meeting_stream:
                    if secondary_stream:
                        try:
                            data1, data2 = await asyncio.gather(
                                loop.run_in_executor(None, meeting_stream.read, CHUNK, False),
                                loop.run_in_executor(None, secondary_stream.read, CHUNK, False)
                            )
                            if len(data1) == len(data2):
                                meeting_data = audioop.add(data1, data2, 2)
                            else:
                                meeting_data = data1
                        except Exception:
                            meeting_data = await loop.run_in_executor(None, meeting_stream.read, CHUNK, False)
                    else:
                        meeting_data = await loop.run_in_executor(None, meeting_stream.read, CHUNK, False)

                    # Apply noise gate
                    meeting_data = _apply_noise_gate(meeting_data)
                    meeting_controller.ingest_audio_chunk(meeting_data)

                if assist_running and assist_stream and assist_started:
                    # Also apply mixing to independent Assist stream if it's a cable
                    if meeting_is_cable and secondary_stream:
                        try:
                            data1, data2 = await asyncio.gather(
                                loop.run_in_executor(None, assist_stream.read, CHUNK, False),
                                loop.run_in_executor(None, secondary_stream.read, CHUNK, False)
                            )
                            if len(data1) == len(data2):
                                assist_data = audioop.add(data1, data2, 2)
                            else:
                                assist_data = data1
                        except Exception:
                            assist_data = await loop.run_in_executor(None, assist_stream.read, CHUNK, False)
                    else:
                        assist_data = await loop.run_in_executor(None, assist_stream.read, CHUNK, False)

                    # Apply noise gate
                    assist_data = _apply_noise_gate(assist_data)
                    assist_audio_recorder.add_chunk(assist_data)
                    if assist_provider:
                        await assist_provider.send_audio(assist_data)

            if meeting_stop_requested and meeting_controller.is_recording:
                with state_lock:
                    runtime_state.meeting_stop_requested = False
                ok, _ = await meeting_controller.stop_meeting()
                if ok:
                    bridge.meeting_status_signal.emit("Meeting: Idle")
    except Exception as exc:
        with state_lock:
            runtime_state.meeting_running = False
            runtime_state.assist_running = False
            runtime_state.meeting_stop_requested = False
        bridge.meeting_status_signal.emit(f"Meeting: Error ({exc})")
        bridge.assist_status_signal.emit(f"Assist: Error ({exc})")
    finally:
        if assist_started:
            if assist_provider:
                try:
                    await assist_provider.stop()
                except Exception:
                    pass
            
            assist_audio_recorder.stop()
            if assist_audio_path:
                time.sleep(0.2)
                bridge.assist_recording_ready_signal.emit(str(assist_audio_path))
            
            # Flush transcript if any
            openai_cfg = behavior_config.get_openai("session")
            context = openai_cfg.get("meeting_context", {})
            company = context.get("company", "") if isinstance(context, dict) else ""
            topic = context.get("topic", "") if isinstance(context, dict) else ""
            
            transcript_path = assist_transcript_recorder.flush(Path("."), company=company, topic=topic)
            if transcript_path:
                task = asyncio.create_task(
                    finalize_assist_artifacts(Path("."), transcript_path)
                )
                pending_mom_tasks.add(task)
                task.add_done_callback(pending_mom_tasks.discard)
            
            assist_provider = None
            assist_started = False
            assist_audio_path = None

        if meeting_controller.is_recording:
            await meeting_controller.stop_meeting()
        if pending_mom_tasks:
            await asyncio.gather(*pending_mom_tasks, return_exceptions=True)
        if assist_stream and assist_stream is not meeting_stream:
            assist_stream.stop_stream()
            assist_stream.close()
        if meeting_stream:
            meeting_stream.stop_stream()
            meeting_stream.close()
        if secondary_stream:
            secondary_stream.stop_stream()
            secondary_stream.close()
        if p:
            p.terminate()


def start_async_loop():
    asyncio.run(_runtime_loop())


def stop_async_loop():
    request_assist_state(False)
    request_meeting_state(False)
