# Voz

La voz de Clanker esta disenada como una capa aislada.

Configuracion por defecto:

```json
{
  "language": "es",
  "locale": "es-ES",
  "assistant_name": "Clanker",
  "voice": "cedar",
  "mode": "push_to_talk",
  "interruptible": true
}
```

El controlador actual permite activar/desactivar, silenciar y cambiar estado de push-to-talk sin bloquear el overlay. La implementacion de captura/reproduccion real queda detras de:

- `voice/realtime_client.py`
- `voice/microphone.py`
- `voice/audio_player.py`
- `voice/voice_controller.py`

Sin API key o sin dispositivos de audio, Clanker no debe crashear.

No se guarda audio por defecto.
