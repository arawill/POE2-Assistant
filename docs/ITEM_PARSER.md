# Parser de Items

La lectura recomendada de items usa el texto copiado por POE2 con `Ctrl+C`.

El parser conserva:

- prefix modifiers,
- suffix modifiers,
- implicit modifiers,
- rune modifiers,
- desecrated revelados,
- `Unrevealed Desecrated Modifier`,
- encabezados desconocidos,
- modifiers sin tier,
- modifiers multilínea.

Cada modifier estructurado conserva:

```json
{
  "affix_type": "prefix | suffix | implicit | unknown",
  "source": "normal | desecrated | rune | implicit | unknown",
  "modifier_name": null,
  "tier": null,
  "tier_source": "clipboard | database | unknown",
  "tags": [],
  "raw_header": "",
  "lines": [],
  "stats": []
}
```

Los desecrated se guardan en `desecrated_modifiers` y, si son prefix/suffix, tambien en `explicit_modifiers`.

Diagnostico:

```powershell
python main.py debug-copied-item --output debug/copied_item_parse.json
```

El diagnostico incluye texto original, lineas limpias, secciones, headers detectados, clasificacion de lineas y resultado final.
