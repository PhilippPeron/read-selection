# Read Selection - Product and Implementation Plan

## Product goal

Build a fast, minimal Windows desktop utility that reads text selected in any application. A configurable global shortcut captures the selection, starts speech immediately, and opens a topmost playback overlay. The first speech provider is Supertonic 3, running locally. The provider architecture also supports cloud text-to-speech and duplex realtime models so users can later start a voice conversation grounded in the selected text. Azure OpenAI is the first configurable cloud provider and can supply both TTS and realtime capabilities through separate deployments.

## Product principles

1. **Immediate:** the shortcut must produce visible feedback quickly, and playback must start from the first synthesized sentence instead of waiting for the complete selection.
2. **Unobtrusive:** the overlay must not take focus when it appears, and the app must remain useful from the tray without forcing the full window open.
3. **Private by default:** Supertonic runs locally, history is memory-only, logs exclude selected text, and cloud transfer always requires an informed first-use decision.
4. **Predictable:** replacement, cancellation, edits, seeking, speed changes, voice changes, and provider changes have explicit sentence-level semantics.
5. **Capability-driven:** provider accounts can expose TTS and/or realtime conversation capabilities. The common UI exposes universal controls, while provider-specific settings appear only when supported.
6. **Accessible:** keyboard operation, high contrast, scalable text, screen-reader metadata, reduced motion, and opaque material fallbacks are first-class requirements.
7. **Recoverable:** model downloads, hotkey conflicts, capture failures, audio-device changes, and worker crashes must produce actionable errors rather than silent fallback behavior.

## Agreed product decisions

- Platform: Windows 11 23H2+ first, with platform-specific behavior behind portable interfaces.
- Working name: Read Selection.
- License: MIT.
- Initial distribution may be unsigned; document Windows SmartScreen expectations and publish checksums.
- UI languages: English and German, selected from the Windows display language with a settings override.
- Launch at login: offered during onboarding, off by default.
- Closing the main window: keep running in the system tray. Tray actions include Show, Pause/Stop, and Quit.
- Updates: check GitHub Releases, notify the user, and launch the installer only after consent.
- Diagnostics: structured local logs with automatic redaction and a user-initiated diagnostic bundle. No telemetry.
- Cloud provider for the initial provider-settings design: Azure OpenAI.
- Voice chat: a post-core milestone lets the user discuss the active selected text through an Azure OpenAI realtime model.

## Core interaction

1. User selects text in another application.
2. User presses the configurable Read Selection shortcut (default: Ctrl+Alt+Space).
3. Capture tries Windows UI Automation first.
4. If direct access fails, capture performs a controlled Copy operation, reads the text, and restores the previous clipboard contents and formats.
5. Text is normalized, segmented into sentences, and sent to the selected TTS provider.
6. Playback begins as soon as the first sentence-aware chunk is ready; later chunks synthesize with a small look-ahead buffer.
7. The compact overlay appears without taking focus from the source application.
8. Triggering a new selection stops the current reading and replaces it.

Optional global Play/Pause and Stop shortcuts are configurable but disabled unless the user assigns them. Hardware media-key integration is out of scope for v1.

### Limits and failures

- Selections up to 100,000 characters start normally.
- Above 100,000 characters, show a non-focus-stealing confirmation with truncate and cancel actions.
- Empty selections and capture failures produce a brief overlay message with an actionable hint and a redacted diagnostic event.
- Protected applications may block both capture methods; this must be explained without claiming success.

## Text handling

- Normalize whitespace and unsafe/control characters while preserving wording and punctuation.
- Detect likely Markdown.
- Remove Markdown formatting markers.
- Read link labels instead of raw destination URLs.
- Convert headings and lists into natural pauses rather than spoken structural labels.
- Read fenced code blocks verbatim.
- Language defaults to the provider's automatic/language-agnostic mode, with per-reading and default overrides.
- Sentence segmentation is the unit for synthesis, navigation, highlighting, seeking, cancellation, and settings changes.

## Playback behavior

- Progressive sentence-aware synthesis with a small look-ahead queue.
- Current sentence is highlighted and kept centered in visible text.
- Previous/next navigation is sentence-based.
- Speed changes take effect at the next sentence boundary and invalidate/regenerate queued audio.
- Voice changes restart the current sentence immediately and regenerate the queue.
- Provider changes stop and restart the current sentence. The first switch to a cloud provider requires explicit confirmation that selected text will leave the device.
- Editing active text in the main window pauses playback and invalidates queued audio. Resume starts from the clicked/caret sentence.
- Full window: editable text and click-to-seek.
- Expanded overlay: read-only text and click-to-seek.
- Audio follows the Windows default output device, with an optional device override.

## Overlay

The topmost overlay remembers its position per monitor and has three manually selected states:

1. Expanded panel
   - Scrollable sentence-highlighted text
   - Click a sentence to continue from it
   - Previous sentence, play/pause, next sentence, stop
   - Speed, voice, volume, progress
   - Collapse controls
2. Compact pill
   - Previous sentence, play/pause, next sentence, stop
   - Speed and expand controls
3. Draggable icon
   - Selection-cursor plus sound-wave visual
   - Active/paused/error status
   - Click to restore the compact pill

The overlay stays topmost while visible, avoids activation when shown, and returns focus to the source application after control clicks when practical.

### Foreground player design

The compact pill is a purpose-built foreground control, not a scaled-down copy of the full window.

#### Shape and materials

- Target footprint: approximately 360-420 logical px wide and 60-64 logical px high, adapting to translation length and display scaling.
- Outer corner radius: 20-24 logical px, producing a soft rounded rectangle rather than a capsule with fully semicircular ends.
- Expanded overlay target: approximately 420-480 logical px wide and 280-360 logical px high with a 20-24 logical px radius.
- Icon state target: 48-52 logical px square with a 15-18 logical px radius.
- Use a restrained acrylic-like surface with strong enough tint to remain legible above arbitrary content.
- Add a subtle 1 px inner border, a soft ambient shadow, and a very small highlight along the upper edge. Avoid heavy glow, neon gradients, or deep skeuomorphic shadows.
- Use an opaque high-contrast fallback whenever transparency, battery-saving settings, remote desktop, or accessibility settings make blur unsuitable.
- Clip content, focus rings, hover fills, and progress effects to the same rounded geometry.

#### Compact reading layout

From left to right:

1. A narrow drag region containing the Read Selection mark and a small state indicator.
2. Previous sentence.
3. Primary play/pause button, visually emphasized with the indigo accent.
4. Next sentence.
5. Stop.
6. A compact speed chip such as `1.0x`; clicking opens a small anchored speed selector.
7. Expand/collapse control.

Additional behavior:

- The whole background is draggable except interactive controls.
- Controls use a consistent 36-40 logical px visual size and at least a 40 logical px practical pointer target.
- The state indicator distinguishes preparing, buffering, playing, paused, voice chat, and error without relying on color alone.
- Buffering uses restrained motion; under Reduce Motion it becomes a static progress/state glyph.
- Hover and pressed states use tonal surface changes rather than scale animations that make the topmost window feel unstable.
- The pill remembers whether the user prefers the compact or icon state after playback ends.
- The compact pill does not show the entire selected text. A one-line status or truncated current sentence may appear only when sufficient width remains without compressing controls.

#### Expanded reading layout

- Header row: drag region, local/cloud privacy badge, provider/voice summary, compact and icon-state controls, close-to-tray action.
- Text area: read-only, sentence-highlighted, vertically scrollable, and clickable for sentence seeking.
- Footer: previous, play/pause, next, stop, progress, speed, voice, and volume.
- A secondary `Talk about this` action appears when a compatible realtime provider is configured.
- Changing size state preserves the current sentence, playback state, and screen anchor.

#### Icon state

- Use the selection-cursor-plus-sound-wave mark as the main visual.
- A small corner/state treatment communicates playing, paused, listening, speaking, or error.
- Single click restores the compact pill.
- Drag moves the icon and updates the remembered per-monitor anchor.
- A context menu exposes Show, Play/Pause, Stop/End conversation, and Quit without requiring the full window.

#### Voice-chat foreground mode

When a conversation starts, the same foreground surface changes mode instead of opening a separate floating window:

- Before a session starts, one `Talk about this` button starts the voice chat.
- After connection, the compact layout shows microphone/listening state, live input level, automatic turn state, mute, end conversation, and expand.
- The selected-text context is represented by a small `Selected text` context chip; it is not repeated inside the compact controls.
- The expanded layout shows the selected-text context preview, live user transcript, assistant transcript, connection state, microphone selector, and audio output controls.
- Assistant speech and user microphone activity must have clearly different visual states.
- The realtime model handles speech recognition, turn detection, and spoken responses within the same session; voice chat does not call a separate transcription provider.
- The microphone streams continuously while the active session is unmuted. Model-supported VAD determines when the user starts and finishes a turn.
- When the user begins speaking while the assistant is responding, automatic barge-in stops queued assistant audio and lets the realtime model continue with the new turn.
- Conversation controls must remain operable by keyboard and screen reader.
- Conversation transcript remains in memory only and is cleared on exit unless a future history feature is explicitly added.

## Full window

A focused control center rather than a document library:

- Player/current text
  - Editable text input
  - Read action
  - Sentence highlighting, scrolling, and click-to-seek
  - Current provider, voice, language, speed, volume, and playback controls
- Session recents
  - In-memory only
  - Cleared on app exit
  - No persistent history in v1
- Voices and providers
  - Provider status and setup
  - Capability-driven TTS and realtime settings
  - Supertonic preset voices
  - Validated import of compatible Voice Builder JSON profiles
  - Azure OpenAI connection profiles and deployment assignments
- Hotkeys
  - Conflict detection and clear registration errors
- Settings
  - Providers, theme, language, launch at login, input/output devices, update checks, diagnostics

### Provider settings

Settings includes a dedicated **Providers** section. Provider connections and capability assignments are separate concepts:

- A **provider connection** contains endpoint and authentication configuration.
- A **capability assignment** selects which configured connection/deployment supplies TTS or realtime conversation features.
- One provider connection can expose multiple capabilities through different model deployments.
- Multiple connection profiles of the same provider type are supported so users can separate tenants, subscriptions, regions, or development/production resources.

#### Provider list

- Show local built-ins and user-added cloud connections as cards or rows.
- Each entry displays name, provider type, local/cloud badge, connection state, available capabilities, and default assignments.
- `Add provider` initially offers Azure OpenAI; the UI is structured so more provider types can be registered later.
- Local Supertonic appears as a built-in provider with model setup, repair, remove, voice import, and quality controls.
- Azure OpenAI entries support edit, test connection, capability test, disable, and remove actions.
- Removing an active provider requires selecting a replacement or explicitly disabling the affected feature.
- Provider errors are shown on the affected connection and capability rather than as a generic application failure.

#### Azure OpenAI connection form

- User-defined display name.
- Azure OpenAI endpoint, normalized and validated without guessing a different resource.
- Authentication method:
  - Microsoft Entra ID, preferred where tenant configuration permits interactive desktop sign-in.
  - API key, stored only in Windows Credential Manager and never written to settings or logs.
- Deployment mapping:
  - TTS deployment.
  - Realtime conversation deployment.
- TTS configuration exposes only options supported by the selected deployment, such as voice, output format, and provider-specific speaking controls.
- Connection test verifies endpoint/authentication separately from deployment tests.
- Deployment tests report unsupported model, region, quota, authentication, and network errors distinctly.
- The UI explains that selected text and microphone audio leave the device when Azure OpenAI is used.
- The user must review and accept cloud transfer before the first request for each connection profile; changing the endpoint or tenant invalidates that consent.
- Non-secret metadata is stored in application settings. API keys and protected token-cache material are stored through the platform secret store.

## Onboarding

A short guided flow:

1. Explain local processing and how future cloud providers differ.
2. Register/test the Read Selection shortcut.
3. Download Supertonic assets with size, destination, progress, cancellation, retry, checksum verification, and actionable errors.
4. Select and test a voice.
5. Offer launch at login, off by default.

The installer remains small. The pinned Supertonic 3 revision occupied 403.5 MB in the Milestone 0 cache; the onboarding UI must calculate and show the current manifest size rather than hardcode this measurement. Assets are downloaded in-app on demand and can later be repaired or removed from provider settings.

Azure OpenAI is optional and is not required during first-run onboarding. Adding it later starts a focused provider-setup flow with authentication, deployment tests, privacy consent, microphone permission, and an optional realtime audio test.

## Visual direction

- Calm Fluent-inspired minimalism.
- Soft neutral surfaces, restrained indigo accent, subtle depth.
- Mica-like full window.
- Restrained acrylic/blur overlay with opaque fallbacks when contrast or accessibility requires it.
- Strongly rounded foreground surfaces with consistent clipping, border, focus, and shadow geometry.
- System light/dark mode with a manual override.
- High-contrast support.
- Segoe UI Variable or the current Windows UI font.
- Subtle 120-180 ms transitions, reduced or disabled with Windows Reduce Motion.
- Icon concept: text-selection cursor plus a subtle sound wave.

### Visual hierarchy and interaction design

- Playback state and the primary play/pause action receive the strongest emphasis.
- Stop and destructive actions remain visually distinct but secondary to play/pause.
- Provider, voice, and language are visible enough to prevent accidental cloud use or wrong-language playback without dominating the player.
- The current sentence uses a low-noise highlight that remains legible in light, dark, and high-contrast modes.
- Compact controls use minimum 32 px visual targets and 40-44 px practical pointer targets where the overlay size permits.
- Controls have icon, tooltip, accessible name, keyboard focus, disabled, pressed, hover, and error states.
- The overlay must remain legible over both bright and dark content; backdrop sampling cannot be the only source of contrast.
- Expanded, compact, and icon transitions preserve screen position so the overlay does not appear to jump.
- Long labels, German translations, 125-200% scaling, multiple monitors, and right-edge/bottom-edge placement must not clip controls.
- Image-generated visual concepts are not required for planning or implementation. The QML design starts from explicit tokens and low-fidelity layout specifications.

### Initial design tokens

Exact values can be tuned during the shell milestone, but all QML components must consume shared tokens:

- Spacing: 4, 8, 12, 16, 24, and 32 px logical increments.
- Corner radii: small controls (8-10 px), cards (12-16 px), expanded overlay (20-24 px), compact foreground player (20-24 px), and icon state (15-18 px).
- Typography: caption, body, emphasized body, section title, and player status roles.
- Color roles: window, elevated surface, overlay surface, overlay border, overlay highlight, primary text, secondary text, indigo accent, focus ring, success, warning, listening, speaking, and error.
- Elevation roles: main window surface, floating panel, and topmost compact control.
- Motion roles: quick feedback and state transition, both disabled or shortened under Reduce Motion.

## Technical stack

- Python 3.12.
- uv for environments, dependency resolution, and a committed lockfile.
- PySide6.
- Qt Quick/QML presentation.
- Python QObject view models; QML remains declarative.
- Qt Multimedia/QAudioSink with a buffered PCM QIODevice for playback.
- Qt Multimedia/QAudioSource for microphone capture, with explicit format conversion for provider requirements.
- Ruff for linting/formatting and mypy for type checking.
- pytest unit tests for core Python logic.
- Automated UI/integration tests are not in the initial scope; maintain a manual smoke checklist.
- No CI until the first usable prototype.
- PyInstaller one-folder build wrapped by Inno Setup.

## Architecture

Use a layered modular monolith plus managed background execution for local model inference and cloud audio sessions.

### Presentation

- QML views, components, design tokens, animations, accessibility metadata, and translations.
- Thin Python QObject view models exposing state and commands.
- No provider or Win32 logic in QML.

### Application

- Use cases: capture-and-read, read-manual-text, pause, resume, stop, seek, change speed, change voice, switch provider, download model, import voice, add/test/remove provider connection, assign capabilities, start/interrupt/end voice conversation, and update check.
- Explicit playback state machine, for example: idle, capturing, preparing, buffering, playing, paused, stopping, completed, and error.
- A separate conversation state machine, for example: inactive, connecting, ready, listening, thinking, speaking, interrupted, reconnecting, ending, and error.
- Generation/session IDs prevent stale worker results from entering a newer playback session.
- Coordinator owns sentence queue, look-ahead policy, cancellation, and state transitions.
- Conversation coordinator owns microphone capture, transport, turn handling, context construction, transcript events, output audio, interruption, and cleanup.

#### Playback state rules

- `idle -> capturing` when the global shortcut is accepted.
- `capturing -> preparing` after non-empty text is captured and normalized.
- `preparing -> buffering` after the document is segmented and the first synthesis request is dispatched.
- `buffering -> playing` only when playable PCM is available.
- `playing <-> paused` preserves the current audio position when the source text has not changed.
- Seek, voice change, provider change, or text edit increments the generation ID, discards pending audio, and follows the behavior defined in Playback behavior.
- Stop or a new selection invalidates the active generation before clearing audio buffers.
- Any asynchronous event carrying an inactive generation ID is discarded and its shared-memory resources are released.
- Recoverable errors expose retry or setup actions; unrecoverable session errors return to idle only after the error has been surfaced.

#### Conversation state rules

- Starting voice chat pauses normal TTS playback and preserves the active selected text as conversation context.
- `inactive -> connecting` begins only after provider readiness, cloud consent, and microphone permission checks pass.
- `connecting -> ready` requires an authenticated realtime session with agreed audio formats and instructions.
- A single explicit start action opens the session and begins continuous microphone streaming.
- Provider-supported VAD and the realtime model's integrated speech recognition control turn boundaries automatically.
- `listening -> thinking -> speaking` follows committed user turns and streamed model output.
- Voice activity detected while the model is speaking automatically interrupts and discards unplayed response audio.
- Ending the conversation stops microphone capture first, closes the remote session, drains/discards model output, clears transient buffers, and returns the foreground player to reading mode.
- Network loss surfaces reconnecting state with bounded retries. The app never records microphone audio while the session is inactive or failed.
- Selecting new text during a conversation asks whether to replace the context and start a new session; context is not silently changed mid-conversation.

### Domain/contracts

- Text document and sentence segment models.
- Playback position and session models.
- Provider type, provider connection, deployment assignment, authentication mode, voice, language, synthesis request, realtime session, conversation turn, audio chunk, progress, and provider error models.
- Provider capabilities describe TTS, realtime conversation, supported languages, voices, auto-language mode, speed range, quality controls, streaming/chunking, turn detection, interruption, custom voice import, audio formats, context limits, and cloud/local privacy class.
- Separate ports for TTS and realtime conversation prevent a provider from pretending to support capabilities it does not implement.
- Ports for text capture, microphone source, audio sink, hotkeys, settings, secret store, update service, diagnostics, startup registration, and notifications.

#### Provider contract expectations

Each provider connection adapter must:

- Expose immutable identity, display metadata, local/cloud classification, setup state, and capabilities.
- Enumerate configured deployments, voices, and languages without requiring the presentation layer to know provider-specific schemas.
- Advertise each capability independently and validate its options before dispatch.
- TTS adapters accept sentence-scoped synthesis requests and return typed progress and PCM audio.
- Realtime adapters establish duplex sessions and emit typed connection, audio, transcript, turn, usage, and error events.
- Support cancellation/interruption semantics even if the underlying SDK cannot interrupt every operation; cancelled results must never become playable or visible as current output.
- Distinguish setup, authentication, permission, connectivity, quota/rate-limit, unsupported model/option, invalid deployment/voice, synthesis, realtime session, cancellation, and internal errors.
- Avoid implicit fallback to another voice, language, provider, or cloud endpoint.

### Infrastructure

- Windows selection adapter: UI Automation first, controlled clipboard fallback second.
- Win32 RegisterHotKey adapter without a global keyboard hook.
- Windows Credential Manager/DPAPI for cloud credentials and protected token-cache material.
- Qt Multimedia audio adapter.
- Supertonic provider adapter.
- Azure OpenAI provider connection with TTS and realtime capability adapters.
- Managed model and voice asset store under the user-local application data directory.
- GitHub Releases update adapter.
- JSON or Qt settings for non-sensitive preferences; no text history database in v1.

### Process and data flow

1. The Win32 hotkey adapter notifies the application coordinator.
2. The capture adapter returns selected text plus non-sensitive source metadata needed for focus restoration.
3. The text pipeline normalizes Markdown-aware content and creates stable sentence segments.
4. The coordinator creates a playback generation and fills a bounded look-ahead queue.
5. The provider runner sends typed sentence requests to the worker.
6. The worker synthesizes PCM into shared memory and returns metadata through the event channel.
7. The main process validates generation ownership, queues PCM in the Qt audio device, and releases shared memory after copying/consumption.
8. Playback position updates the shared application state; QML reacts through view-model properties.
9. Cancellation invalidates the generation first, then cancels worker work and drains audio resources.

No selected text is written to disk as part of this flow.

### Realtime conversation data flow

1. The user chooses `Talk about this` from the full window or expanded foreground player.
2. The context builder maps the active normalized selection into the configured realtime deployment's current input budget.
3. The user reviews any required truncation and confirms cloud transfer for the selected Azure OpenAI connection.
4. The conversation coordinator opens the provider session before activating microphone capture.
5. QAudioSource captures microphone audio; the audio adapter converts it to the negotiated mono PCM format and streams bounded frames.
6. The realtime adapter emits typed user-transcript, assistant-transcript, response-audio, turn, usage, and connection events.
7. The audio sink plays model output while the foreground player reflects listening, thinking, and speaking states.
8. Model-detected user speech automatically interrupts queued assistant audio before the realtime session processes the new turn.
9. Ending the session stops microphone capture, closes the remote session, clears transient context/transcripts/audio, and restores reading mode.

Microphone audio, selected text, and transcripts are never written to local history or diagnostics.

### TTS worker

- Start with Python's spawn process model.
- Use typed command/event messages for initialize, synthesize, cancel, shutdown, ready, progress, audio, and error.
- Transfer large PCM payloads through shared memory with explicit ownership and cleanup.
- Keep model loading and inference off the UI process.
- Detect worker exit, surface the failure, clean shared-memory resources, and permit a controlled restart.
- Never silently substitute another provider after a failure.

#### Responsiveness and resource policy

- The UI process must never import or initialize the Supertonic model on its main thread.
- The active local provider is initialized in the worker after onboarding and remains resident for the tray session. The measured roughly 1.2-second reload and 500 MB warm RSS favor responsiveness; provider removal/disable, controlled recovery, and app exit unload it.
- A future memory-pressure policy may unload the worker, but an idle timer is not part of the initial implementation because it would make normal hotkey latency unpredictable.
- Initial look-ahead permits one synthesis request in flight plus at most two ready sentences or 15 seconds of queued PCM, whichever limit is reached first.
- Audio backpressure pauses synthesis dispatch when the queue is full.
- The worker is restarted only through a controlled coordinator path with a restart limit and a visible failure if repeated initialization fails.

### Provider abstraction

- Typed internal provider registry with built-in provider types and user-configured connection instances.
- Design contracts so an external plugin SDK can be introduced later without committing to public compatibility now.
- TTS and realtime conversation are separate capabilities with separate contracts and lifecycle requirements.
- Local and cloud providers share domain-level audio and error models but can use different workers, transports, authentication, and deployment configuration.
- Cloud secrets use Windows Credential Manager.
- Cloud transfer is visibly labeled, and first use requires consent per connection.
- Provider defaults are selected per capability; choosing Azure OpenAI for realtime does not change the active Supertonic TTS provider.

## Supertonic 3 integration

- Use the official Python SDK rather than copying repository example code.
- MIT-compatible dependency.
- CPU-first ONNX Runtime inference.
- 44.1 kHz output converted to the audio sink's supported PCM format.
- Automatic/language-agnostic mode by default.
- Balanced quality default at 8 steps.
- Capability-driven Supertonic settings expose Fast, Balanced, and High profiles.
- Provider speed range is validated from actual SDK capabilities.
- Preset voices plus validated Voice Builder JSON import.
- Sentence-aware application chunking supersedes treating one long generated WAV as the playback unit.

## Azure OpenAI integration

- Azure OpenAI is the first addable cloud provider.
- The initial capability targets are text-to-speech and realtime speech-to-speech conversation.
- Use the Azure OpenAI `/openai/v1` endpoint conventions supported by the configured deployment.
- Prefer Microsoft Entra ID for keyless authentication where practical for a desktop client; support API-key authentication through Windows Credential Manager for users who need it.
- Treat deployment names as user configuration. Do not assume that a model name is also the deployment name.
- Use a capability test for each configured deployment before allowing it to become the default.
- TTS uses the configured Azure OpenAI speech-generation deployment. Supported model families can include `gpt-4o-mini-tts`, `tts-1`, or `tts-1-hd`, subject to the resource's current region and deployment availability.
- The Azure TTS adapter uses the same sentence-scoped `TtsProvider` contract as Supertonic, converts streamed or complete provider audio into the application's PCM pipeline, and exposes only deployment-supported voices and controls.
- Selecting Azure OpenAI as the default TTS provider sends normalized selected text to that configured cloud connection. The foreground player and provider selector must show this cloud state clearly.
- Supertonic remains the initial and privacy-preserving default TTS provider unless the user explicitly changes the TTS capability assignment.
- Realtime conversation targets WebRTC because Microsoft recommends it for low-latency client-side audio. Milestone 5 must validate a reliable native Python/Windows packaging path.
- If WebRTC proves impractical in the packaged desktop runtime, evaluate WebSocket as an explicit, measured alternative rather than a silent fallback.
- Normalize realtime microphone input to the deployment's required format; current Azure OpenAI realtime guidance uses mono PCM16 at 24 kHz.
- Realtime voice chat uses the model's integrated speech recognition and provider-supported VAD for automatic turn handling. No separate transcription deployment is part of the conversation path.
- Prefer semantic VAD when supported and validated for the selected deployment; otherwise use server VAD. Expose advanced VAD tuning only if real-world testing shows it is necessary.
- The selected text is inserted as bounded conversation context with clear instructions that answers should be grounded in that text.
- Before connection, show the exact selected-text scope and a cloud-transfer notice. Very large selections must be reduced to the provider's current context budget through explicit user-approved truncation; do not silently omit text.
- Keep user and assistant transcripts in memory only.
- Do not enable arbitrary tools, external retrieval, or access to other applications in the first voice-chat milestone.
- Display connection state, usage/rate-limit errors, and session termination clearly.

## Delivery milestones

### Milestone 0 - UX and technical spike

- Create low-fidelity layout specifications for the full window and the three overlay states.
- Define implementable QML design tokens and interaction states without relying on generated visual renders.
- Spike UI Automation selection retrieval, clipboard restoration, QAudioSink streaming, QML topmost non-activating overlay behavior, and Supertonic cold/warm synthesis latency.
- Measure Supertonic idle memory, worker startup, model load, first-sentence synthesis, cancellation, and repeated warm synthesis on a reference CPU.
- Decide the worker model-residency policy and initial look-ahead limits from measurements.
- Define a manual compatibility matrix covering Notepad, Microsoft Word, major Chromium browsers, Firefox, VS Code, PDF viewing, and at least one app where capture is expected to fail.
- Exit: measured feasibility notes, layout specifications, design tokens, and resolved high-risk assumptions.

#### Milestone 0 findings and decisions

Status: complete on the reference machine. The executable probes and redacted JSON measurements remain under `spikes/`; production package scaffolding begins in Milestone 1.

Reference environment:

- Windows 11 build 26200, Python 3.12.10.
- Intel Core i7-11370H class CPU, 4 physical/8 logical cores, 34.2 GB system memory.
- Surface Omnisonic Speakers default output.

UX and Windows feasibility:

- `design/tokens.json` and `design/layouts.json` define the shared tokens and full, expanded, compact, icon, and voice-chat layouts.
- The QML foreground-window probe passed for 460x320 expanded, 392x64 compact, and 52x52 icon geometry with 22 px foreground and 16 px icon radii.
- On the reference Windows build, Qt produced topmost, tool-window, and no-activate extended styles without an additional Win32 style patch, and showing each state left the foreground window unchanged.
- QAudioSink accepted the default device's 48 kHz stereo float format. A 250 ms simulated Supertonic source in 44.1 kHz mono float PCM was resampled and channel-converted before playback; it completed with `NoError`, with active, idle, then stopped state transitions.
- Clipboard snapshot/restore preserved plain text, HTML, and a custom binary format byte-for-byte. Qt eagerly materializes formats, so delayed-rendering ownership semantics cannot be restored. Rich text and copied-file scenarios remain explicit manual checks.
- Direct UI Automation `TextPattern` capture succeeded in Windows Notepad through a `DocumentControl`/`RichEditD2DPT` control in 66.6 ms. The result stores only method, control metadata, latency, and character count. Word, browsers, VS Code, and PDF targets remain marked pending rather than being claimed as validated.

Supertonic 3 measurements at 8 steps, speed 1.05, voice M1:

- Repeated first-cache setups downloaded about 403.5 MB in 32.4-33.4 seconds.
- SDK import took 0.39-0.42 seconds; model loading took 1.19-1.53 seconds.
- The 73-character benchmark sentence produced 5.016 seconds of 44.1 kHz PCM. First synthesis took 1.39-1.64 seconds; subsequent runs took 1.37-1.54 seconds, for a 0.275-0.327 real-time factor.
- The SDK-reported duration was 45.9 ms shorter than `sampleCount / sampleRate`. Queue duration and progress must use PCM frame count; the SDK value is diagnostic only.
- Warm worker RSS settled near 525 MB (about 500 MiB); cold-cache runs peaked around 567-569 MB (about 541-543 MiB).
- The SDK exposes no cooperative cancellation parameter. Terminating the worker during a deliberately long synthesis took 34-70 ms, but process termination is reserved for shutdown/recovery rather than normal playback control.

Resulting policies:

- Keep the active Supertonic worker resident for the tray session.
- Use sentence-sized requests and generation IDs. Normal stop, seek, voice, speed, and provider changes invalidate results; they do not kill an inference already in progress.
- Start with one in-flight request and a ready queue capped at two sentences or 15 seconds of PCM, calculated from frame count and sample rate. Backpressure stops dispatch when either ready limit is reached.
- Set the initial resident-worker acceptance target to at most 2.0 seconds for the benchmark sentence on the reference CPU. Milestone 3 must test a representative sentence corpus before turning this into a percentile target.
- Keep model size and download time dynamic in the product UI; the measurements are planning evidence, not constants.

### Milestone 1 - Runnable shell with fake provider

- Project/tooling skeleton, translations, design tokens, single-instance app, tray lifecycle.
- Main window and three-state overlay.
- Playback state machine and deterministic fake TTS provider.
- Qt audio sink using generated test PCM.
- Core settings and dependency-injection composition root.
- Core unit tests.
- Exit: manually entered text plays through full controls without blocking QML.

#### Milestone 1 findings and status

Status: **complete** on the reference machine (Windows 11, Python 3.12.10, PySide6 6.11.1).

Milestone 1 now ships a fully wired PySide6/Qt Quick vertical slice under `src/read_selection/` with dependency-injected composition, typed playback/audio ports, and validated foreground UI behavior:

- **domain/** — `models.py` includes `SynthesisRequest`, `SynthesisError`, playback/session models, and overlay modes; `ports.py` defines `TtsProvider`, `AudioSinkPort`, and `SettingsPort`.
- **application/** — `coordinator.py` now invalidates generation IDs explicitly, keeps `COMPLETED` visible for replay semantics, and preserves `reset_to_idle()` for external recovery only.
- **infrastructure/** — `fake_tts.py` supports deterministic speed-aware PCM plus targeted synthesis failures; `audio_adapter.py` adds pause/resume, strict device/source-format validation, explicit disconnect/cleanup, and PCM conversion; `single_instance.py` combines `QLockFile` with tested cross-process `QLocalServer`/`QLocalSocket` activation; `smoke_audio_sink.py` provides timer-based playback for offscreen smoke runs; `settings_adapter.py` remains the QSettings-backed preference store.
- **presentation/** — `tokens.py` exposes a `ThemeViewModel` backed by `design/tokens.json` (with wheel packaging via Hatch force-include); `player_vm.py` is fully DI-driven, generation-aware, and converts both expected and unexpected provider failures into recoverable error state; `translator_vm.py` exposes `translate()`; `overlay_vm.py` tracks tray availability and main-window visibility persistence; `MainWindow.qml` and `OverlayWindow.qml` consume theme tokens, support runtime language switching, keyboard-accessible controls, speed cycling, tray-aware hide/restore behavior, stable dragging, and the three overlay geometries (expanded 460×320, compact 392×64, icon 52×52).
- **entry point** — `__main__.py` is the composition root for the app and smoke mode, including async smoke validation, tray setup, startup-safe activation handling for the primary instance, and configurable `--auto-exit-ms` behavior for `--no-tray` runs.

Validation results after the milestone fixes:

- `uv run ruff format --check .` — passed (`40 files already formatted`)
- `uv run ruff check .` — passed
- `uv run mypy src spikes tests` — passed (`Success: no issues found in 40 source files`)
- `uv run pytest` — passed (`60 passed`)
- `$env:QT_QPA_PLATFORM='offscreen'; uv run python -m read_selection --smoke-test` — passed (`Smoke test PASSED`)
- `$env:QT_QPA_PLATFORM='offscreen'; uv run python -m read_selection --no-tray --auto-exit-ms 250` — passed (exit 0)
- `uv build` — passed; the wheel was inspected and contains `design/tokens.json` plus both QML entry points.
- Final independent acceptance review findings were fixed and regression-tested: unexpected provider exceptions, startup activation requests, and icon drag displacement.

Entry point: `uv run python -m read_selection` (or `uv run read-selection` via the console script).

### Milestone 2 - Selection-to-audio vertical slice

- Register configurable global hotkey.
- UI Automation capture and clipboard fallback with restoration.
- Text cleanup, Markdown handling, sentence segmentation.
- Immediate overlay and replace-current-reading behavior.
- Error overlay and redacted diagnostics.
- Exit: selected text from the agreed Windows app matrix is read through the fake provider.

#### Milestone 2 implementation and automated validation

Status: **implementation complete and automated acceptance passed** on the reference machine.
The manual application-matrix exit check remains pending and is not claimed as complete.

The selection-to-audio path is now wired end to end:

- **capture and hotkey** — the Windows adapter tries UI Automation `TextPattern` before a
  controlled Ctrl+C fallback, blocks known protected fields, restores materialized clipboard
  formats in `finally`, and reports typed failures. The `RegisterHotKey` adapter uses
  `MOD_NOREPEAT`; failed shortcut changes transactionally restore the previous registration.
- **text pipeline** — conservative Markdown detection removes presentation markers while
  retaining wording, preserves fenced-code whitespace, maps normalized characters back to source
  offsets, and enforces the 100,000-character confirmation policy without claiming an exact
  length after the capped read.
- **playback flow** — hotkey feedback is emitted before capture runs, a new capture invalidates
  current playback, and successful text proceeds through `CAPTURING`, `PREPARING`, `BUFFERING`,
  and `PLAYING`. Synthesis completed while paused between sentences is retained and played on
  resume rather than being discarded.
- **presentation and privacy** — the full window and non-focus-stealing expanded overlay show
  localized capture errors and truncate/cancel actions. Diagnostics accept only allow-listed
  metadata and never log selected text or free-form diagnostic messages.
- **platform composition** — Windows uses the production capture and hotkey adapters; smoke mode
  and unsupported platforms use explicit null ports.

Final automated validation:

- `uv run ruff format --check .` — passed (`56 files already formatted`)
- `uv run ruff check .` — passed
- `uv run mypy src spikes tests` — passed (`Success: no issues found in 56 source files`)
- `uv run pytest` — passed (`151 passed`)
- `$env:QT_QPA_PLATFORM='offscreen'; uv run python -m read_selection --smoke-test` — passed
  (`Smoke test PASSED`)
- `$env:QT_QPA_PLATFORM='offscreen'; uv run python -m read_selection --no-tray
  --auto-exit-ms 500` — passed (exit 0)
- `uv build` — passed; wheel inspection verified both QML entry points, design tokens, and the
  production `uiautomation` dependency.
- Repository text-file trailing-whitespace scan — passed.
- Final independent review — passed after fixing and regression-testing pause/resume during
  inter-sentence synthesis.

Compatibility evidence remains limited to the Milestone 0 Notepad `TextPattern` probe. Microsoft
Word, Chromium browsers, Firefox, VS Code, PDF viewing, clipboard-manager interaction, protected
fields, and real hotkey conflicts still require the manual smoke coverage listed below.

### Milestone 3 - Supertonic provider

Status: **implementation complete and automated acceptance passed** on the reference machine.

- Worker IPC and shared-memory audio.
- In-app model download, validation, repair, and removal.
- Preset voice catalog and custom profile import.
- Progressive synthesis, look-ahead, cancellation, speed/voice changes, seeking, and worker recovery.
- Benchmark-backed model-residency, queue, and backpressure settings.
- Exit: cold/warm latency and cancellation meet the acceptance targets on a reference CPU.

Final automated validation:

- `uv run ruff format src tests` - passed.
- `uv run ruff check src tests` - passed.
- `uv run mypy src spikes tests` - passed.
- `uv run pytest -q` - passed (`175 passed`).
- Offscreen QML smoke test - passed (`Smoke test PASSED`).
- Offscreen production no-tray launch - passed (exit 0).
- `uv build` - passed; wheel inspection verified packaged QML and design-token assets.

### Milestone 4 - Complete reading UX and provider management

- Full provider/voice/settings/hotkey surfaces.
- Providers section with built-in Supertonic and addable Azure OpenAI connection profiles.
- Azure OpenAI endpoint/authentication, TTS and realtime deployment configuration, secret storage, connection tests, capability tests, privacy consent, and independent default capability assignments.
- Azure OpenAI TTS adapter with voice discovery/configuration, sentence synthesis, cancellation, cloud-state indication, and playback through the shared audio pipeline.
- English and German translations.
- Theme, high contrast, reduce motion, keyboard navigation, and scaling checks.
- Session recents, input/output-device override, launch-at-login, update notification, diagnostic export.
- Onboarding and empty/error states.
- Exit: all manual UX and accessibility smoke scenarios pass.

### Milestone 5 - Voice chat about selected text

- Add the Azure OpenAI realtime capability adapter; its model-integrated speech recognition supplies conversation transcripts.
- Add microphone capture, input-device selection, format conversion, input-level monitoring, permission/error handling, and guaranteed capture shutdown.
- Spike and select the packaged realtime transport:
  - Target WebRTC for client-side low latency.
  - Measure connection time, round-trip speech latency, interruption latency, CPU use, and packaging reliability.
  - Use WebSocket only if the spike documents why WebRTC cannot meet reliability or packaging requirements.
- Build selected-text context preparation with provider-token limits, user-visible truncation choices, and cloud consent.
- Add one `Talk about this` button to the full window and expanded overlay when a compatible realtime deployment is ready. This single action establishes the session and starts hands-free conversation.
- Add compact and expanded conversation modes to the rounded foreground player.
- Implement continuous streamed input/output audio, model-generated user/assistant transcripts, automatic VAD turn handling, assistant speaking state, automatic interruption/barge-in, mute, and end-session cleanup.
- Do not add push-to-talk or invoke a separate transcription service for realtime conversation; the selected realtime deployment owns speech recognition and turn handling.
- Keep conversation transcripts and selected-text context in memory only.
- Handle network loss, authentication expiration, quota/rate limits, invalid deployments, microphone loss, audio-device changes, and remote session termination.
- Exit: the user can select text in another application, start voice chat, ask a spoken question about that text, hear a grounded spoken response, interrupt it, ask a follow-up, and end the session without stale audio or microphone capture.

### Milestone 6 - Distribution

- PyInstaller one-folder build.
- Inno Setup installer/uninstaller.
- GitHub Release update metadata, checksum publication, and unsigned-release warning documentation.
- Clean-machine installation, upgrade, uninstall, model-cache retention/removal, microphone permission, realtime dependency packaging, and offline/local-only tests.
- Exit: reproducible release artifact and verified install/update path.

## Initial acceptance targets

- Hotkey feedback appears within 150 ms after a successful capture begins.
- QML remains responsive during capture, synthesis, cancellation, model download, and worker restart.
- With a resident Supertonic worker on the reference CPU, the 73-character benchmark sentence becomes playable within 2.0 seconds at the balanced 8-step profile.
- Pause/resume control response is perceptually immediate.
- Stop/new-selection invalidates old work; stale audio never plays afterward.
- Clipboard content and available formats are restored after fallback capture.
- No selected text or credential values appear in logs.
- No network request is made for synthesis while Supertonic is active.
- Overlay positions remain visible after monitor topology or DPI changes.
- The compact foreground player preserves its rounded geometry, hit targets, contrast, and control layout at 100-200% scaling.
- Microphone capture starts only after an explicit voice-chat action and stops before the conversation is considered ended.
- Starting a user turn while the model is speaking prevents stale assistant audio from continuing.
- Voice chat sends only the approved selected-text context and live conversation audio/transcripts to the configured Azure OpenAI connection.

## Verification strategy

### Automated core unit tests

- Playback state transitions and invalid transition rejection.
- Generation invalidation and stale-result disposal.
- Sentence segmentation and source-to-normalized-text position mapping.
- Markdown normalization for headings, lists, links, inline code, fenced code, malformed Markdown, and plain text.
- Large-selection threshold behavior.
- Queue ordering, look-ahead bounds, backpressure, cancellation, seek, speed, voice, and provider change semantics.
- Provider capability validation and typed error mapping.
- Provider connection, deployment assignment, consent invalidation, and per-capability default logic.
- Conversation state transitions, interruption, bounded reconnect, context replacement, and end-session cleanup.
- Selected-text context budgeting and explicit truncation behavior.
- Settings defaults, migration, and language/theme resolution.
- Diagnostic redaction.
- Model manifest/checksum validation and interrupted-download recovery logic.
- Worker protocol serialization and shared-memory ownership bookkeeping where testable without starting Qt.

### Manual smoke coverage

- Selection capture in every application in the Milestone 0 matrix.
- Clipboard restoration for text, rich text, HTML, and common copied-file scenarios.
- Hotkey conflict, re-registration, and app restart.
- Overlay focus behavior, dragging, collapse/expand, monitor removal, mixed DPI, and taskbar edge cases.
- Full-window editing and click-to-seek; overlay read-only click-to-seek.
- Compact/expanded/icon rounded geometry, control hit targets, state transitions, and foreground readability over varied backgrounds.
- Device disconnect/default-device switch during playback.
- Model download cancellation, loss of connectivity, insufficient storage, invalid checksum, repair, and removal.
- Worker crash/restart and stale-audio prevention.
- Azure OpenAI Entra ID and API-key setup, secret removal, invalid endpoint/deployment, quota/rate-limit, and consent reset.
- Single-button startup, automatic turn detection, microphone denial/loss, mute/unmute, realtime connection loss, automatic interruption, follow-up turns, transcript clearing, and end-session microphone shutdown.
- English/German layouts, keyboard-only use, screen-reader names, high contrast, reduced motion, and 125-200% scaling.
- Clean install, upgrade, uninstall, launch at login, tray lifecycle, and unsigned SmartScreen messaging.

## Known risks and spike resolutions

- UI Automation works directly in the tested Windows Notepad control, but coverage still varies by application and control type. The remaining compatibility matrix is intentionally pending.
- Clipboard fallback restores materialized bytes but can race clipboard managers or slow source applications and cannot reproduce delayed-rendering ownership semantics.
- QML topmost/no-activation styles worked without a Win32 patch on the reference build. Focus behavior after interactive control clicks, mixed DPI, and other Windows builds still require smoke testing.
- Supertonic synthesis is synchronous and non-cooperative. Sentence-sized requests and generation invalidation are mandatory; worker termination is a bounded recovery action.
- The measured Supertonic cache is about 403.5 MB and warm worker RSS about 500 MiB. The resident-worker policy intentionally trades this memory for predictable playback latency.
- Long-text edge cases and custom voice-profile validation remain Milestone 3 work against the pinned SDK.
- Shared-memory lifecycle must remain correct after cancellation or worker crashes.
- Sentence highlighting is exact; word highlighting is intentionally out of scope because Supertonic does not provide word timestamps.
- Unsigned installers will trigger trust warnings.
- Markdown detection must remain conservative so ordinary punctuation is not misclassified or removed.
- Native WebRTC integration and PyInstaller packaging may require a focused dependency/codec spike.
- Open-microphone speakerphone mode can create echo and feedback. Milestone 5 must validate acoustic echo cancellation/noise suppression behavior and provide clear headphone guidance when the device path cannot prevent feedback.
- Realtime model availability, deployment versions, context limits, audio formats, and pricing can change and must be discovered or validated rather than hardcoded.
- Selected text can exceed a realtime model's context budget; truncation must be explicit and visible.
- Entra ID desktop authentication and token caching must be implemented without embedding client secrets.

## Deferred

- Image-model visual renders.
- macOS/Linux platform adapters.
- Public third-party plugin SDK.
- Additional TTS and realtime provider types beyond Supertonic and Azure OpenAI.
- Persistent or synchronized reading history.
- Windows system media controls.
- Accurate word-level alignment.
- Fully automatic updates.
- CI and automated GUI/end-to-end tests until after the first usable prototype.

## Technical references

- [Azure OpenAI Realtime API for speech and audio](https://learn.microsoft.com/azure/foundry/openai/how-to/realtime-audio)
- [Azure OpenAI audio generation quickstart](https://learn.microsoft.com/azure/foundry/openai/audio-completions-quickstart)
- [Azure OpenAI text-to-speech quickstart](https://learn.microsoft.com/azure/ai-foundry/openai/text-to-speech-quickstart)
- [Azure OpenAI audio capabilities](https://learn.microsoft.com/azure/ai-foundry/openai/concepts/audio)
- [Supertonic repository](https://github.com/supertone-inc/supertonic)
