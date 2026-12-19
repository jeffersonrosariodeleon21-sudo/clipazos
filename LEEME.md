# Clipazos en la nube

Todos los días a las 11:30 PM (hora de New York) GitHub saca 15 clips verticales de GTA 6
de los streamers de `streamers.json`. Nada se publica: solo quedan para descargar.

## Descargar los clips
1. Entra al repositorio → pestaña **Actions** → la corrida más reciente "Clipazos GTA 6".
2. Abajo, en **Artifacts**, descarga `clipazos-N` (un .zip con los .mp4 y `textos.txt`).
   Se guardan 7 días.

## Sacar clips ahora o de un link
Actions → "Clipazos GTA 6" → **Run workflow** → pega un link (opcional) → Run.

## Cambiar streamers
Edita `streamers.json` desde la web de GitHub (icono del lápiz).

## Publicar en TikTok e Instagram (Buffer)
Al terminar, `publicar.py` toma los 4 mejores clips (01-04) y los programa en Buffer
a las 12, 3, 6 y 9 PM (New York) en TikTok e Instagram.
- YouTube ya no recibe clips de streams (desde oct 2026 YouTube frena a los canales que resuben
  clips ajenos). Variable `CLIPS_REDES` (default `tiktok,instagram`) para cambiarlo.
- Necesita el secreto `BUFFER_API_KEY` (Settings → Secrets and variables → Actions).
- Variable `PUBLICAR`: `borrador` (default, quedan como borradores para revisar en Buffer),
  `si` (se publican solos) o `no` (no toca Buffer).
- Variable `POR_RED`: cuantos clips por red al dia (default 4).

## Frutinovela: "Frutas del Crimen" (GTA 6 pero con frutas)
Serie original hecha con código (personajes dibujados, voces gratis de Edge, efectos sintetizados). No usa Claude.
- Todos los días a las 5:10 PM (New York) se hace el siguiente capítulo y se programa en Buffer para las
  7 PM en TikTok, Instagram y YouTube (usa la misma variable `PUBLICAR` que Cazaclips).
- Guiones: `frutinovela/episodios/epNN.json`. Los ya publicados quedan en `estado/frutinovela.json`.
- Probar sin publicar: Actions → "Frutinovela (Frutas del Crimen)" → Run workflow → publicar = `no`.
- Cuando se acaben los capítulos, la corrida lo dice en el registro: pide la siguiente temporada.

## Videos de trading (@themarketrecap0)
Robot `trading/diario.py` (workflow "Videos de trading"). No usa Claude: los datos salen de Yahoo Finance,
las noticias y el guion los hace Gemini (gratis) y el video lo hace `trading/plantilla3d.py` (estilo 3D oscuro).
- 7 por semana: dom lo que viene (9 am) · lun concepto en 60 s (1 pm) · mar mito vs realidad (6 pm) ·
  mié error de novato (6 pm) · jue noticia del día (1 pm) · vie así cerró la semana (6 pm) · sáb guarda esto (11 am).
- Corre a las 8:45 am (viernes 4:30 pm) y lo programa en Buffer en el TikTok de trading.
- Necesita el secreto `GEMINI_API_KEY` y el TikTok @themarketrecap0 conectado en Buffer.
- Probar sin publicar: Actions → "Videos de trading" → Run workflow → publicar = `no` (el video queda en Artifacts).
- Variable `TRADING_PUBLICAR`: `si` (default), `borrador` o `no`.

## El General (jefe de todos los bots)
Robot `general/general.py` (workflow "El General"). Todos los días a las 6:20 AM (New York) revisa a todos los bots,
arregla errores y los mejora solo, con un consejo de IAs gratis. No usa Claude.
- Cerebros: Gemini (`GEMINI_API_KEY`, obligatoria) + Groq (`GROQ_API_KEY`) + OpenRouter (`OPENROUTER_API_KEY`, solo modelos gratis).
  Con más claves, más IAs revisan cada cambio antes de aplicarlo.
- Cada cambio pasa pruebas y lo vota el consejo. Si un cambio hace fallar a un bot, lo deshace solo al día siguiente.
- Te pregunta por el teléfono (botones Sí/No en ntfy) antes de gastar dinero, borrar cuentas o archivos que él no creó,
  o cuando cree que necesita tu permiso.
- No puede tocar `.github/`, los secretos, ni Trading Master (está en tu PC): ahí solo te avisa.
- Memoria y decisiones: `estado/general.json`. Probar sin cambiar nada: Actions → "El General" → Run workflow → prueba = `si`.
- Trabajos medianos: los hace Gemini gratis (etiqueta gemini). Claude solo hace lo muy difícil.
