# Privacidad

Clanker procesa localmente:

- capturas para OCR de currencies,
- texto de item valido desde clipboard,
- estado del juego,
- memoria SQLite local.

Clanker no debe registrar:

- API keys,
- cabeceras de autenticacion,
- audio,
- contenido del portapapeles si no es un item valido.

Por defecto:

- `store_audio` es `false`,
- `store_transcripts` es `false`,
- `.env` esta ignorado por git,
- `data/clanker_memory.db` esta ignorado por git.

Si se usa proveedor OpenAI, el chat puede enviar contexto resumido al proveedor. No se mandan capturas completas ni inventario completo salvo accion explicita futura.
