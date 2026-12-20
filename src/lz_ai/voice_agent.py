"""Coordenação de voz local com tarefas seriais do agente."""

from __future__ import annotations

import queue
import threading
import time
import unicodedata
import uuid
from typing import Any

from lz_ai.agent import WorkspaceAgent
from lz_ai.agent_session import AgentSession
from lz_ai.approval import ForegroundApprovalBroker
from lz_ai.audio import LocalVoiceIO
from lz_ai.model import ModelError
from lz_ai.task_queue import TaskEventKind
from lz_ai.voice import VoiceState, VoiceStateMachine, split_speech_chunks


def _safe_text(value: str) -> str:
    return "".join(
        char for char in value
        if char in "\n\t" or unicodedata.category(char) not in {"Cc", "Cf", "Cs"}
    )


def _read_lines(incoming: queue.Queue[str | None]) -> None:
    while True:
        try:
            line = input("\nVocê (texto/comandos): ")
        except (EOFError, KeyboardInterrupt):
            incoming.put(None)
            return
        incoming.put(line)


def _approval_command(value: str) -> tuple[str, str] | None:
    parts = value.strip().split()
    if len(parts) != 2 or parts[0].casefold() not in {"/aprovar", "/negar"}:
        return None
    return ("approve" if parts[0].casefold() == "/aprovar" else "deny", parts[1])


class _VoiceAudioWorker:
    """Único proprietário dos dispositivos; captura e TTS nunca abrem streams em paralelo."""

    def __init__(self, voice_io: LocalVoiceIO) -> None:
        self.voice_io = voice_io
        self.commands: queue.Queue[tuple[str, str] | None] = queue.Queue()
        self.events: queue.Queue[tuple[str, str | None]] = queue.Queue()
        self.stop_event = threading.Event()
        self.thread = threading.Thread(
            target=self._run, name="lz-ai-audio-worker", daemon=True
        )

    def start(self) -> None:
        self.thread.start()

    def speak(self, text: str) -> None:
        self.commands.put(("speak", text))

    def _run(self) -> None:
        while not self.stop_event.is_set():
            try:
                command = self.commands.get(timeout=0.05)
            except queue.Empty:
                command = ("listen", "")

            if command is None or self.stop_event.is_set():
                return

            kind, payload = command
            try:
                if kind == "speak":
                    interruption = None
                    for chunk in split_speech_chunks(payload):
                        interruption = self.voice_io.speak(chunk)
                        if interruption:
                            break
                    self.events.put(("spoken", interruption))
                else:
                    transcript = self.voice_io.listen_and_transcribe(
                        timeout_seconds=0.5, announce=False
                    ).strip()
                    if transcript:
                        self.events.put(("transcript", transcript))
            except Exception as exc:
                self.events.put(("error", str(exc)))
                return

    def close(self) -> None:
        self.stop_event.set()
        self.commands.put(None)
        self.thread.join(timeout=0.5)


def run_voice_agent_session(
    agent: WorkspaceAgent,
    initial_messages: list[dict[str, Any]],
    broker: ForegroundApprovalBroker,
    voice_io: LocalVoiceIO,
    *,
    max_pending: int = 3,
) -> int:
    """Aceita voz/texto enquanto tarefas seriais do agente trabalham."""
    session = AgentSession(agent, initial_messages, max_pending=max_pending)
    incoming: queue.Queue[str | None] = queue.Queue(maxsize=8)
    pending: dict[str, Any] = {}
    reader = threading.Thread(
        target=_read_lines, args=(incoming,),
        name="lz-ai-voice-terminal-input", daemon=True,
    )
    reader.start()
    audio = _VoiceAudioWorker(voice_io)
    audio.start()
    agent.set_progress_callback(audio.speak)
    state = VoiceStateMachine()
    state.transition(VoiceState.LISTENING)
    pending_speech = 0
    print("Voz local + agente ativados. Pode falar enquanto trabalho.")
    print("Aprovações de edição: /aprovar ID ou /negar ID no terminal.")
    print("Diga 'sair' ou digite /sair para encerrar.")
    try:
        stopping = False
        while not stopping:
            while True:
                try:
                    request = broker.next_request(timeout=0)
                except queue.Empty:
                    break
                pending[request.request_id] = request
                audio.speak("Preciso da sua autorização no terminal para continuar.")
                print("\n" + "=" * 72)
                print("AUTORIZAÇÃO NECESSÁRIA — nenhuma alteração foi aplicada ainda.")
                print(f"ID: {request.request_id}")
                print(f"Tipo: {_safe_text(request.kind)}")
                print(f"Resumo: {_safe_text(request.summary)}")
                print("-" * 72)
                print(_safe_text(request.details))
                print(f"Use /aprovar {request.request_id} ou /negar {request.request_id}.")

            while True:
                try:
                    event = session.get_event(timeout=0)
                except queue.Empty:
                    break
                if event.kind == TaskEventKind.STARTED:
                    print(f"\n[Trabalhando] tarefa {event.task_id[:8]}")
                    audio.speak("Estou analisando sua solicitação.")
                elif event.kind == TaskEventKind.SUCCEEDED:
                    answer = str(event.result or "")
                    print(f"\nLZ AI: {_safe_text(answer)}")
                    if answer:
                        if pending_speech == 0:
                            if state.state == VoiceState.LISTENING:
                                state.transition(VoiceState.THINKING)
                            elif state.state == VoiceState.INTERRUPTED:
                                state.transition(VoiceState.THINKING)
                            if state.state == VoiceState.THINKING:
                                state.transition(VoiceState.SPEAKING)
                        pending_speech += 1
                        audio.speak(answer)
                elif event.kind == TaskEventKind.FAILED:
                    print(f"\n[Erro na tarefa {event.task_id[:8]}] {_safe_text(event.error or 'erro desconhecido')}")
                elif event.kind == TaskEventKind.CANCELLED:
                    print(f"\n[Tarefa {event.task_id[:8]} cancelada]")

            while True:
                try:
                    audio_kind, audio_payload = audio.events.get_nowait()
                except queue.Empty:
                    break
                if audio_kind == "transcript" and audio_payload:
                    transcript = audio_payload
                    print(f"\nVocê: {_safe_text(transcript)}")
                    if transcript.casefold().strip(" .!?") in {
                        "sair", "encerrar conversa", "desligar voz"
                    }:
                        stopping = True
                    elif session.submit_message(uuid.uuid4().hex, transcript):
                        print("[Mensagem de voz recebida.]")
                    else:
                        print("Fila cheia: aguarde uma tarefa terminar antes de falar novamente.")
                elif audio_kind == "spoken":
                    pending_speech = max(0, pending_speech - 1)
                    if audio_payload:
                        interruption = audio_payload
                        print(f"\nVocê me interrompeu: {_safe_text(interruption)}")
                        if state.state == VoiceState.SPEAKING:
                            state.transition(VoiceState.INTERRUPTED)
                        if session.submit_message(uuid.uuid4().hex, interruption):
                            print("[Interrupção enviada ao agente.]")
                        else:
                            print("Fila cheia: a interrupção não foi enfileirada.")
                    if pending_speech == 0:
                        if state.state in {VoiceState.SPEAKING, VoiceState.INTERRUPTED}:
                            state.transition(VoiceState.LISTENING)
                    elif state.state == VoiceState.INTERRUPTED:
                        state.transition(VoiceState.THINKING)
                        state.transition(VoiceState.SPEAKING)
                elif audio_kind == "error":
                    raise RuntimeError(f"Falha no áudio local: {audio_payload}")

            try:
                line = incoming.get_nowait()
            except queue.Empty:
                line = ""
            if line is None:
                stopping = True
                continue
            if line:
                command = line.strip()
                if command.casefold() in {"/sair", "/exit", "/quit"}:
                    stopping = True
                    continue
                approval = _approval_command(command)
                if approval:
                    action, request_id = approval
                    if request_id not in pending:
                        print("ID desconhecido ou já resolvido; nenhuma ação foi autorizada.")
                    else:
                        resolved = broker.resolve(request_id, action == "approve")
                        pending.pop(request_id, None)
                        if resolved:
                            print("Autorização aprovada." if action == "approve" else "Autorização negada.")
                        else:
                            print("Pedido já resolvido; nenhuma ação foi autorizada.")
                    continue
                if command:
                    if session.submit_message(uuid.uuid4().hex, command):
                        print("[Mensagem de texto recebida.]")
                    else:
                        print("Fila cheia: aguarde uma tarefa terminar.")

            time.sleep(0.03)
    except (EOFError, KeyboardInterrupt):
        print("\nEncerrando a sessão...")
    except (ModelError, RuntimeError, ValueError) as exc:
        print(f"Erro no modo de voz do agente: {_safe_text(str(exc))}")
        return 2
    finally:
        agent.set_progress_callback(None)
        audio.close()
        broker.close()
        session.close(wait=True, cancel_pending=True)
    return 0
