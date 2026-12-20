"""Testes dos primitivos de conversa por voz."""

import unittest

from lz_ai.voice import (
    VoiceConfig,
    VoiceState,
    VoiceStateError,
    VoiceStateMachine,
    split_speech_chunks,
    take_ready_speech_chunks,
)


class VoiceStateMachineTests(unittest.TestCase):
    def test_accepts_normal_conversation_cycle(self):
        machine = VoiceStateMachine()
        for state in (
            VoiceState.LISTENING,
            VoiceState.TRANSCRIBING,
            VoiceState.THINKING,
            VoiceState.SPEAKING,
            VoiceState.LISTENING,
            VoiceState.INTERRUPTED,
            VoiceState.LISTENING,
        ):
            self.assertEqual(machine.transition(state), state)

    def test_streamed_speech_can_return_to_thinking(self):
        machine = VoiceStateMachine()
        machine.transition(VoiceState.LISTENING)
        machine.transition(VoiceState.THINKING)
        machine.transition(VoiceState.SPEAKING)
        self.assertEqual(machine.transition(VoiceState.THINKING), VoiceState.THINKING)

    def test_interruption_can_return_to_thinking(self):
        machine = VoiceStateMachine()
        machine.transition(VoiceState.LISTENING)
        machine.transition(VoiceState.THINKING)
        machine.transition(VoiceState.SPEAKING)
        machine.transition(VoiceState.INTERRUPTED)
        self.assertEqual(machine.transition(VoiceState.THINKING), VoiceState.THINKING)

    def test_rejects_skipping_required_state(self):
        machine = VoiceStateMachine()
        with self.assertRaises(VoiceStateError):
            machine.transition(VoiceState.SPEAKING)

    def test_error_requires_explicit_reset(self):
        machine = VoiceStateMachine()
        machine.transition(VoiceState.LISTENING)
        machine.transition(VoiceState.ERROR)
        with self.assertRaises(VoiceStateError):
            machine.transition(VoiceState.LISTENING)
        machine.transition(VoiceState.IDLE)
        machine.transition(VoiceState.LISTENING)

    def test_can_stop_from_active_state(self):
        machine = VoiceStateMachine()
        machine.transition(VoiceState.LISTENING)
        self.assertEqual(machine.transition(VoiceState.IDLE), VoiceState.IDLE)


class VoiceConfigTests(unittest.TestCase):
    def test_defaults_are_local_audio_friendly(self):
        config = VoiceConfig()
        self.assertEqual(config.sample_rate, 16_000)
        self.assertEqual(config.silence_seconds, 0.8)

    def test_rejects_unreasonable_silence_timeout(self):
        with self.assertRaises(ValueError):
            VoiceConfig(silence_seconds=0.05)


class SpeechChunkTests(unittest.TestCase):
    def test_preserves_sentence_boundaries(self):
        self.assertEqual(
            split_speech_chunks("Olá. Como vai? Estou bem!"),
            ["Olá.", "Como vai?", "Estou bem!"],
        )

    def test_splits_long_sentences_without_cutting_words(self):
        chunks = split_speech_chunks("um dois tres quatro cinco seis", max_chars=10)
        self.assertEqual(chunks, ["um dois", "tres", "quatro", "cinco seis"])
        self.assertTrue(all(len(chunk) <= 10 for chunk in chunks))

    def test_streaming_extractor_returns_only_complete_sentences(self):
        from lz_ai.voice import take_ready_speech_chunks

        chunks, remainder = take_ready_speech_chunks("Olá. Como vai")
        self.assertEqual(chunks, ["Olá."])
        self.assertEqual(remainder, "Como vai")

    def test_streaming_extractor_splits_long_unpunctuated_text(self):
        from lz_ai.voice import take_ready_speech_chunks

        chunks, remainder = take_ready_speech_chunks(
            "um dois tres quatro cinco seis sete", max_chars=10
        )
        self.assertEqual(chunks, ["um dois", "tres", "quatro", "cinco seis"])
        self.assertEqual(remainder, "sete")

    def test_empty_text_returns_no_chunks(self):
        self.assertEqual(split_speech_chunks("  \n "), [])


if __name__ == "__main__":
    unittest.main()
