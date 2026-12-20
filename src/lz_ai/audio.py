"""Entrada e saída de voz locais usando Whisper.cpp e Piper CLI.

Nenhum áudio é enviado pela rede. Os executáveis e modelos são instalados pelo usuário.
"""

from __future__ import annotations

from array import array
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import wave


class VoiceAudioError(RuntimeError):
    """Erro de configuração ou dispositivo de áudio local."""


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
        if not 100 <= threshold <= 10_000:
            raise VoiceAudioError("Limiar de áudio inválido.")
        self.sample_rate = sample_rate
        self.threshold = threshold
        self.silence_seconds = silence_seconds
        self.max_utterance_seconds = max_utterance_seconds
        self.listen_timeout_seconds = listen_timeout_seconds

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
        required = {
            "LZ_AI_WHISPER_CPP": os.getenv("LZ_AI_WHISPER_CPP"),
            "LZ_AI_WHISPER_MODEL": os.getenv("LZ_AI_WHISPER_MODEL"),
            "LZ_AI_PIPER": os.getenv("LZ_AI_PIPER"),
            "LZ_AI_PIPER_MODEL": os.getenv("LZ_AI_PIPER_MODEL"),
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
        )

    @staticmethod
    def _rms(audio_bytes: bytes) -> float:
        samples = array("h")
        samples.frombytes(audio_bytes[: len(audio_bytes) - (len(audio_bytes) % 2)])
        if not samples:
            return 0.0
        return math.sqrt(sum(sample * sample for sample in samples) / len(samples))

    def listen_and_transcribe(self) -> str:
        """Escuta um turno até silêncio; retorna texto vazio se houver timeout."""
        try:
            import sounddevice as sd
        except ImportError as exc:
            raise VoiceAudioError(
                "Biblioteca de áudio ausente. Instale os extras: pip install 'lz-ai[voice]'."
            ) from exc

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

        print("Escutando... fale normalmente. (Ctrl+C para sair)")
        try:
            with sd.RawInputStream(
                samplerate=self.sample_rate,
                blocksize=block_frames,
                channels=1,
                dtype="int16",
            ) as stream:
                while time.monotonic() - started_at < self.listen_timeout_seconds:
                    data, overflowed = stream.read(block_frames)
                    if overflowed:
                        print("Aviso: alguns dados do microfone foram perdidos.")
                    chunk = bytes(data)
                    level = self._rms(chunk)
                    if not speaking:
                        pre_roll.append(chunk)
                        if len(pre_roll) > 4:
                            pre_roll.pop(0)
                        if level >= self.threshold:
                            speaking = True
                            speech_started_at = time.monotonic()
                            captured.extend(pre_roll)
                            pre_roll.clear()
                    else:
                        captured.append(chunk)
                        if level < self.threshold:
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

    def speak(self, text: str) -> None:
        """Sintetiza uma resposta localmente e reproduz o WAV gerado pelo Piper."""
        if not text.strip():
            return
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
                    frames = wav_file.readframes(wav_file.getnframes())
                if sample_width != 2 or channels not in {1, 2}:
                    raise VoiceAudioError("Piper gerou WAV em formato não suportado.")
                with sd.RawOutputStream(
                    samplerate=sample_rate,
                    channels=channels,
                    dtype="int16",
                ) as output:
                    output.write(frames)
            except VoiceAudioError:
                raise
            except Exception as exc:
                raise VoiceAudioError(f"Falha ao reproduzir a voz: {exc}") from exc
