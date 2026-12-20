"""Entrada e saída de voz locais usando Whisper.cpp e Piper CLI.

Nenhum áudio é enviado pela rede. Os executáveis e modelos são instalados pelo usuário.
"""

from __future__ import annotations

from array import array
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import wave

from lz_ai.voice import AdaptiveVoiceGate


class VoiceAudioError(RuntimeError):
    """Erro de configuração ou dispositivo de áudio local."""


def voice_config_path() -> Path:
    """Retorna o local do arquivo de configuração de voz do usuário."""
    local_app_data = os.getenv("LOCALAPPDATA")
    if os.name == "nt" and local_app_data:
        return Path(local_app_data) / "LZ-AI" / "voice.json"
    try:
        home = Path.home()
    except RuntimeError:
        home = Path.cwd()
    return home / ".config" / "lz-ai" / "voice.json"


def load_voice_config() -> dict[str, str]:
    """Lê somente os caminhos locais da configuração; nunca contém chaves ou áudio."""
    path = voice_config_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VoiceAudioError(
            f"Configuração de voz inválida em {path}. Corrija ou renomeie o arquivo."
        ) from exc
    if not isinstance(data, dict) or any(
        key not in {"LZ_AI_WHISPER_CPP", "LZ_AI_WHISPER_MODEL", "LZ_AI_PIPER", "LZ_AI_PIPER_MODEL"}
        or not isinstance(value, str)
        for key, value in data.items()
    ):
        raise VoiceAudioError(f"Formato inesperado na configuração de voz: {path}")
    return data


def save_voice_config(settings: dict[str, str]) -> Path:
    """Grava configuração de caminhos de forma atômica, sem executar os arquivos."""
    allowed = {
        "LZ_AI_WHISPER_CPP", "LZ_AI_WHISPER_MODEL",
        "LZ_AI_PIPER", "LZ_AI_PIPER_MODEL",
    }
    if set(settings) != allowed or any(not isinstance(value, str) or not value for value in settings.values()):
        raise VoiceAudioError("Configuração incompleta ou inválida.")
    path = voice_config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(settings, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)
    except OSError as exc:
        raise VoiceAudioError(f"Não foi possível salvar a configuração de voz: {exc}") from exc
    return path


class LocalVoiceIO:
    def __init__(
        self,
        whisper_executable: str,
        whisper_model: Path,
        piper_executable: str,
        piper_model: Path,
        *,
        sample_rate: int = 16_000,
        threshold: int = 500,
        barge_in_threshold: int = 1200,
        silence_seconds: float = 0.8,
        max_utterance_seconds: float = 20.0,
        listen_timeout_seconds: float = 30.0,
    ) -> None:
        self.whisper_executable = self._resolve_executable(whisper_executable)
        self.piper_executable = self._resolve_executable(piper_executable)
        self.whisper_model = Path(whisper_model).expanduser()
        self.piper_model = Path(piper_model).expanduser()
        if not self.whisper_model.is_file():
            raise VoiceAudioError(f"Modelo Whisper não encontrado: {self.whisper_model}")
        if not self.piper_model.is_file():
            raise VoiceAudioError(f"Modelo de voz Piper não encontrado: {self.piper_model}")
        if sample_rate not in {16_000, 22_050, 44_100, 48_000}:
            raise VoiceAudioError("Taxa de amostragem não suportada.")
        if not 100 <= threshold <= 10_000 or not 100 <= barge_in_threshold <= 10_000:
            raise VoiceAudioError("Limiar de áudio inválido.")
        timing = {
            "silence_seconds": silence_seconds,
            "max_utterance_seconds": max_utterance_seconds,
            "listen_timeout_seconds": listen_timeout_seconds,
        }
        if any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in timing.values()):
            raise VoiceAudioError("Tempos de áudio precisam ser números finitos.")
        if not 0.2 <= silence_seconds <= 3.0:
            raise VoiceAudioError("silence_seconds precisa ficar entre 0.2 e 3.0.")
        if not 1.0 <= max_utterance_seconds <= 120.0:
            raise VoiceAudioError("max_utterance_seconds precisa ficar entre 1 e 120.")
        if not 0.5 <= listen_timeout_seconds <= 300.0:
            raise VoiceAudioError("listen_timeout_seconds precisa ficar entre 0.5 e 300.")

        self.sample_rate = sample_rate
        self.threshold = threshold
        self.barge_in_threshold = barge_in_threshold
        self.silence_seconds = float(silence_seconds)
        self.max_utterance_seconds = float(max_utterance_seconds)
        self.listen_timeout_seconds = float(listen_timeout_seconds)

    @staticmethod
    def _resolve_executable(value: str) -> str:
        candidate = Path(value).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        found = shutil.which(value)
        if found:
            return found
        raise VoiceAudioError(
            f"Executável '{value}' não encontrado. Confira a instalação e o PATH."
        )

    @classmethod
    def from_env(cls) -> "LocalVoiceIO":
        configured = load_voice_config()
        required = {
            name: os.getenv(name) or configured.get(name)
            for name in (
                "LZ_AI_WHISPER_CPP", "LZ_AI_WHISPER_MODEL",
                "LZ_AI_PIPER", "LZ_AI_PIPER_MODEL",
            )
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise VoiceAudioError(
                "Configure estas variáveis para ativar a voz local: "
                + ", ".join(missing)
            )
        return cls(
            required["LZ_AI_WHISPER_CPP"] or "",
            Path(required["LZ_AI_WHISPER_MODEL"] or ""),
            required["LZ_AI_PIPER"] or "",
            Path(required["LZ_AI_PIPER_MODEL"] or ""),
            threshold=int(os.getenv("LZ_AI_VOICE_THRESHOLD", "500")),
            barge_in_threshold=int(os.getenv("LZ_AI_BARGE_IN_THRESHOLD", "1200")),
        )

    @staticmethod
    def _rms(audio_bytes: bytes) -> float:
        samples = array("h")
        samples.frombytes(audio_bytes[: len(audio_bytes) - (len(audio_bytes) % 2)])
        if not samples:
            return 0.0
        return math.sqrt(sum(sample * sample for sample in samples) / len(samples))

    def listen_and_transcribe(
        self, *, timeout_seconds: float | None = None, announce: bool = True
    ) -> str:
        """Escuta um turno até silêncio; timeout limita a espera inicial por fala."""
        try:
            import sounddevice as sd
        except ImportError as exc:
            raise VoiceAudioError(
                "Biblioteca de áudio ausente. Instale os extras: pip install 'lz-ai[voice]'."
            ) from exc

        wait_timeout = self.listen_timeout_seconds if timeout_seconds is None else timeout_seconds
        if (
            not isinstance(wait_timeout, (int, float))
            or not math.isfinite(wait_timeout)
            or not 0.1 <= wait_timeout <= 300.0
        ):
            raise ValueError("timeout_seconds precisa ficar entre 0.1 e 300 segundos.")

        block_frames = 1024
        silence_blocks_required = max(
            1, math.ceil(self.silence_seconds * self.sample_rate / block_frames)
        )
        pre_roll: list[bytes] = []
        captured: list[bytes] = []
        speaking = False
        silent_blocks = 0
        started_at = time.monotonic()
        speech_started_at: float | None = None
        voice_gate = AdaptiveVoiceGate(self.threshold)

        if announce:
            print("Escutando... fale normalmente. (Ctrl+C para sair)")
        try:
            with sd.RawInputStream(
                samplerate=self.sample_rate,
                blocksize=block_frames,
                channels=1,
                dtype="int16",
            ) as stream:
                while True:
                    if not speaking and time.monotonic() - started_at >= wait_timeout:
                        break
                    data, overflowed = stream.read(block_frames)
                    if overflowed:
                        print("Aviso: alguns dados do microfone foram perdidos.")
                    chunk = bytes(data)
                    level = self._rms(chunk)
                    detected_speech = voice_gate.is_speech(level)
                    if not speaking:
                        pre_roll.append(chunk)
                        if len(pre_roll) > 4:
                            pre_roll.pop(0)
                        if detected_speech:
                            speaking = True
                            speech_started_at = time.monotonic()
                            captured.extend(pre_roll)
                            pre_roll.clear()
                    else:
                        captured.append(chunk)
                        if not detected_speech:
                            silent_blocks += 1
                        else:
                            silent_blocks = 0
                        elapsed = time.monotonic() - (speech_started_at or started_at)
                        if (
                            silent_blocks >= silence_blocks_required
                            or elapsed >= self.max_utterance_seconds
                        ):
                            break
        except Exception as exc:
            if isinstance(exc, KeyboardInterrupt):
                raise
            raise VoiceAudioError(f"Falha ao capturar o microfone: {exc}") from exc

        if not captured:
            return ""

        with tempfile.TemporaryDirectory(prefix="lz-ai-voice-") as temp_dir:
            wav_path = Path(temp_dir) / "utterance.wav"
            with wave.open(str(wav_path), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(self.sample_rate)
                wav_file.writeframes(b"".join(captured))
            try:
                result = subprocess.run(
                    [
                        self.whisper_executable,
                        "-m", str(self.whisper_model),
                        "-f", str(wav_path),
                        "-nt",
                        "-l", "pt",
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=90,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise VoiceAudioError(f"Whisper.cpp não conseguiu transcrever: {exc}") from exc
        return result.stdout.strip()

    def speak(self, text: str) -> str | None:
        """Fala pelo Piper e interrompe a reprodução se detectar a voz do usuário.

        Retorna a transcrição local da interrupção, ou None se a fala terminar normalmente.
        Requer dispositivo duplex (microfone e saída simultâneos).
        """
        if not text.strip():
            return None
        try:
            import sounddevice as sd
        except ImportError as exc:
            raise VoiceAudioError(
                "Biblioteca de áudio ausente. Instale os extras: pip install 'lz-ai[voice]'."
            ) from exc

        with tempfile.TemporaryDirectory(prefix="lz-ai-voice-") as temp_dir:
            wav_path = Path(temp_dir) / "response.wav"
            try:
                subprocess.run(
                    [
                        self.piper_executable,
                        "--model", str(self.piper_model),
                        "--output_file", str(wav_path),
                    ],
                    input=text,
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=120,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise VoiceAudioError(f"Piper não conseguiu sintetizar a fala: {exc}") from exc

            try:
                with wave.open(str(wav_path), "rb") as wav_file:
                    channels = wav_file.getnchannels()
                    sample_width = wav_file.getsampwidth()
                    sample_rate = wav_file.getframerate()
                    playback = wav_file.readframes(wav_file.getnframes())
                if sample_width != 2 or channels != 1:
                    raise VoiceAudioError(
                        "A voz Piper precisa gerar WAV PCM mono de 16 bits para interrupção."
                    )
                if not playback:
                    return None
            except VoiceAudioError:
                raise
            except Exception as exc:
                raise VoiceAudioError(f"Não foi possível ler o áudio do Piper: {exc}") from exc

            block_frames = 1024
            silence_blocks_required = max(
                1, math.ceil(self.silence_seconds * sample_rate / block_frames)
            )
            pre_roll: list[bytes] = []
            captured: list[bytes] = []
            playback_offset = 0
            speech_started = False
            silent_blocks = 0
            speech_started_at: float | None = None
            voice_gate = AdaptiveVoiceGate(self.barge_in_threshold)

            def callback(indata, outdata, frames, time_info, status):
                nonlocal playback_offset, speech_started, silent_blocks, speech_started_at
                if status:
                    pass
                incoming = bytes(indata)
                level = self._rms(incoming)
                detected_speech = voice_gate.is_speech(level)
                if not speech_started:
                    pre_roll.append(incoming)
                    if len(pre_roll) > 4:
                        pre_roll.pop(0)
                    if detected_speech:
                        speech_started = True
                        speech_started_at = time.monotonic()
                        captured.extend(pre_roll)
                        pre_roll.clear()
                else:
                    captured.append(incoming)
                    if not detected_speech:
                        silent_blocks += 1
                    else:
                        silent_blocks = 0

                if speech_started:
                    outdata[:] = bytes(len(outdata))
                    elapsed = time.monotonic() - (speech_started_at or time.monotonic())
                    if (
                        silent_blocks >= silence_blocks_required
                        or elapsed >= self.max_utterance_seconds
                    ):
                        raise sd.CallbackStop
                    return

                remaining = len(playback) - playback_offset
                amount = min(len(outdata), max(0, remaining))
                if amount:
                    outdata[:amount] = playback[playback_offset:playback_offset + amount]
                    playback_offset += amount
                if amount < len(outdata):
                    outdata[amount:] = bytes(len(outdata) - amount)
                if playback_offset >= len(playback):
                    raise sd.CallbackStop

            try:
                print("Falando... você pode me interromper.")
                with sd.RawStream(
                    samplerate=sample_rate,
                    blocksize=block_frames,
                    channels=(1, 1),
                    dtype="int16",
                    callback=callback,
                ) as stream:
                    while stream.active:
                        sd.sleep(30)
            except Exception as exc:
                if isinstance(exc, KeyboardInterrupt):
                    raise
                raise VoiceAudioError(
                    f"Falha na reprodução duplex (microfone + alto-falante): {exc}"
                ) from exc

            if not speech_started or not captured:
                return None

            interrupt_wav = Path(temp_dir) / "interruption.wav"
            with wave.open(str(interrupt_wav), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(b"".join(captured))
            try:
                result = subprocess.run(
                    [
                        self.whisper_executable,
                        "-m", str(self.whisper_model),
                        "-f", str(interrupt_wav),
                        "-nt",
                        "-l", "pt",
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=90,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise VoiceAudioError(
                    f"Whisper.cpp não conseguiu transcrever a interrupção: {exc}"
                ) from exc
            transcript = result.stdout.strip()
            return transcript or None
