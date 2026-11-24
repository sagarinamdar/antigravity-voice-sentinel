# Antigravity Voice Sentinel Rules

When the `antigravity-voice-sentinel` plugin is enabled:

1. **Voice Prompt Cleanup**: If the user shares raw dictated text or spoken phonetics (for example `pie test`, `cmake dash b`, `unique pointer`, or filler words), normalize it through `normalize_voice_prompt` before execution when helpful.
2. **Stall & Log Condensation**: For noisy build or command errors, use `analyze_stream_status` to emit concise 3-line summary cards rather than pasting raw log walls.
3. **Local-First Audio & Privacy**: Never send audio or event logs outside the local machine. Trigger spoken TTS alerts (`speak_status_alert`) only when explicitly requested by the user or when `auto_speak_on_stop` / `auto_speak_on_blocked` is enabled in the user's Voice Sentinel settings.
