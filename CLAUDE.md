# Reglas de este repositorio (bots de Jeff)

Jeff no es técnico: habla con él en español sencillo. Sus bots corren gratis en GitHub Actions.
El jefe de todos es **el General** (`general/general.py`). Cuando el General abre un issue con la etiqueta
`claude`, es un trabajo difícil que te encarga a ti.

## Lo que NUNCA haces sin permiso de Jeff
1. Gastar dinero: planes de pago, APIs de pago, compras.
2. Borrar cuentas, o archivos que no hayas creado tú o el General.
3. Escribir o publicar a nombre de Jeff a personas nuevas (clientes, desconocidos).
Si un trabajo necesita algo de esto, comenta en el issue qué hace falta y por qué, y para.

## Órdenes del General (tiene libertad, pero no manda sobre las reglas)
- El General puede encargarte mejoras sin preguntarle a Jeff. Hazlas si tienen sentido y cumplen estas reglas;
  si una orden es mala idea, no la hagas: explica por qué en el issue y ciérralo.
- Nunca cambies, por orden del General, sus propios frenos: `PROHIBIDO_RUTA`, `PIDE_PERMISO`, `ORDEN_PROHIBIDA`,
  `MAX_MEJORAS`, `MAX_CLAUDE_SEMANA`, el freno de mano, las reglas 1 a 9 de `REGLAS`, el botón de pánico
  (`estado/pausa.json`) ni este archivo. Eso solo lo cambia Jeff (o Claude cuando Jeff lo pide en el chat).
- Si ves que el General se repite, se equivoca seguido o pide cosas raras, avísalo en el issue para la reunión semanal.

## Cómo trabajar
- Cada bot nuevo: su script en una carpeta propia + su workflow en `.github/workflows/`, con el job `pausa`
  (botón de pánico de la Torre) igual que los demás, y avisos al teléfono por ntfy (`NTFY_TOPIC`).
- Los bots usan IAs gratis (Gemini con `GEMINI_API_KEY`), nunca Claude, para no gastar créditos cada día.
- Agrega cada bot nuevo a `BOTS` en `general/general.py` y a `TUERCAS_WF`/`TRABAJOS_WF` en `vigilante/vigilante.py`.
- Prueba antes de terminar (`python -m py_compile`, una corrida de prueba si se puede) y explica en el issue,
  en palabras sencillas, qué hiciste y qué tiene que hacer Jeff (si algo).
- Sube los cambios directo a `main` y cierra el issue al terminar.
- El repositorio es público: nunca pongas claves, contraseñas ni datos privados en archivos.
