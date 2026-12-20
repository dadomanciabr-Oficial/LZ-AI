"""Primitivos independentes de hardware para conversação por voz."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
import re


class VoiceState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    TRANSCRIBING = "transcribing"
    THINKING = "thinking"
    SPEAKING = "speaking"
    INTERRUPTED = "interrupted"
    ERROR = "error"


_ALLOWED_TRANSITIONS: dict[VoiceState, set[VoiceState]] = {
    VoiceState.IDLE: {VoiceState.LISTENING},
    VoiceState.LISTENING: {
        VoiceState.TRANSCRIBING, VoiceState.THINKING,
        VoiceState.INTERRUPTED, VoiceState.ERROR,
    },
    VoiceState.TRANSCRIBING: {
        VoiceState.THINKING, VoiceState.LISTENING, VoiceState.INTERRUPTED,
        VoiceState.ERROR,
    },
    VoiceState.THINKING: {
        VoiceState.SPEAKING, VoiceState.LISTENING, VoiceState.INTERRUPTED,
        VoiceState.ERROR,
    },
    VoiceState.SPEAKING: {
        VoiceState.THINKING, VoiceState.LISTENING,
        VoiceState.INTERRUPTED, VoiceState.ERROR,
    },
    VoiceState.INTERRUPTED: {VoiceState.LISTENING, VoiceState.THINKING, VoiceState.IDLE},
    VoiceState.ERROR: {VoiceState.IDLE},
}


class VoiceStateError(RuntimeError):
    """Transição inválida no ciclo de voz."""


@dataclass(slots=True)
class VoiceStateMachine:
    """Valida transições explícitas para impedir estados incoerentes."""

    state: VoiceState = VoiceState.IDLE

    def transition(self, target: VoiceState) -> VoiceState:
        if target == self.state:
            return self.state
        if target == VoiceState.IDLE and self.state in {
            VoiceState.LISTENING, VoiceState.TRANSCRIBING,
            VoiceState.THINKING, VoiceState.SPEAKING,
        }:
            self.state = target
            return self.state
        if target not in _ALLOWED_TRANSITIONS[self.state]:
            raise VoiceStateError(
                f"Transição de voz inválida: {self.state.value} -> {target.value}."
            )
        self.state = target
        return self.state


@dataclass(frozen=True, slots=True)
class VoiceConfig:
    """Configuração segura e validada para uma sessão local de voz."""

    sample_rate: int = 16_000
    silence_seconds: float = 0.8
    max_utterance_seconds: float = 20.0
    speech_rate: float = 1.0
    max_speech_chunk_chars: int = 220

    def __post_init__(self) -> None:
        if self.sample_rate not in {16_000, 22_050, 44_100, 48_000}:
            raise ValueError("Taxa de amostragem de áudio não suportada.")
        if not 0.2 <= self.silence_seconds <= 3.0:
            raise ValueError("silence_seconds precisa ficar entre 0.2 e 3.0.")
        if not 1.0 <= self.max_utterance_seconds <= 120.0:
            raise ValueError("max_utterance_seconds precisa ficar entre 1 e 120.")
        if not 0.5 <= self.speech_rate <= 2.0:
            raise ValueError("speech_rate precisa ficar entre 0.5 e 2.0.")
        if not 40 <= self.max_speech_chunk_chars <= 1000:
            raise ValueError("max_speech_chunk_chars precisa ficar entre 40 e 1000.")


_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")


def split_speech_chunks(text: str, max_chars: int = 220) -> list[str]:
    """Divide texto em segmentos faláveis, sem cortar palavras."""
    if max_chars < 1:
        raise ValueError("max_chars precisa ser maior que zero.")
    normalized = " ".join(text.split())
    if not normalized:
        return []

    sentences = _SENTENCE_BOUNDARY.split(normalized)
    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        words = sentence.split()
        for word in words:
            if len(word) > max_chars:
                if current:
                    chunks.append(current)
                    current = ""
                for start in range(0, len(word), max_chars):
                    chunks.append(word[start:start + max_chars])
                continue

            candidate = f"{current} {word}".strip()
            if current and len(candidate) > max_chars:
                chunks.append(current)
                current = word
            else:
                current = candidate
        if current and sentence.endswith((".", "!", "?")):
            chunks.append(current)
            current = ""

    if current:
        chunks.append(current)
    return chunks


def take_ready_speech_chunks(text: str, max_chars: int = 220) -> tuple[list[str], str]:
    """Retira frases completas (ou blocos longos) e preserva o fragmento incompleto."""
    if max_chars < 1:
        raise ValueError("max_chars precisa ser maior que zero.")
    remainder = " ".join(text.split())
    ready: list[str] = []

    while remainder:
        boundary = _SENTENCE_BOUNDARY.search(remainder)
        if boundary:
            sentence = remainder[:boundary.start()].strip()
            if sentence:
                ready.extend(split_speech_chunks(sentence, max_chars))
            remainder = remainder[boundary.end():].lstrip()
            continue

        if len(remainder) > max_chars:
            cut = remainder.rfind(" ", 0, max_chars + 1)
            if cut > 0:
                ready.append(remainder[:cut].strip())
                remainder = remainder[cut + 1:].lstrip()
                continue
        break

    return ready, remainder


@dataclass(slots=True)
class AdaptiveVoiceGate:
    """Detector RMS com piso adaptativo para acompanhar ruído ambiente lentamente.

    O piso só aprende enquanto não há fala. A histerese evita alternar entre
    fala e silêncio quando o volume fica perto do limiar.
    """

    base_threshold: int = 500
    noise_multiplier: float = 2.0
    smoothing: float = 0.05
    noise_floor: float = 0.0
    active: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.base_threshold, int) or not 100 <= self.base_threshold <= 10_000:
            raise ValueError("base_threshold precisa ficar entre 100 e 10000.")
        if not 1.2 <= self.noise_multiplier <= 5.0:
            raise ValueError("noise_multiplier precisa ficar entre 1.2 e 5.0.")
        if not 0.01 <= self.smoothing <= 0.5:
            raise ValueError("smoothing precisa ficar entre 0.01 e 0.5.")

    @property
    def start_threshold(self) -> float:
        return min(10_000.0, max(float(self.base_threshold), self.noise_floor * self.noise_multiplier))

    @property
    def stop_threshold(self) -> float:
        return max(float(self.base_threshold) * 0.6, self.start_threshold * 0.65)

    def is_speech(self, level: float) -> bool:
        """Atualiza o piso de ruído e informa se o bloco pertence à fala."""
        if not isinstance(level, (int, float)) or not math.isfinite(level) or level < 0:
            raise ValueError("O nível RMS precisa ser um número finito não negativo.")

        if self.active:
            if level < self.stop_threshold:
                self.active = False
                self._learn_noise(level)
                return False
            return True

        threshold = self.start_threshold
        if level >= threshold:
            self.active = True
            return True

        self._learn_noise(level)
        return False

    def _learn_noise(self, level: float) -> None:
        if self.noise_floor == 0:
            self.noise_floor = float(level)
        else:
            self.noise_floor += self.smoothing * (float(level) - self.noise_floor)
