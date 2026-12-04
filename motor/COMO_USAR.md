# Motor de videos del Candle King y Wick

Instalar (una vez por sesión):
    pip install --break-system-packages -q kokoro-onnx soundfile pillow numpy
    mkdir -p /home/claude/kokoro && cd /home/claude/kokoro
    for f in kokoro-v1.0.onnx voices-v1.0.bin; do curl -sSL -o $f https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f; done
(voz.py busca el modelo en /home/claude/kokoro). Copia esta carpeta a /home/claude/tv y trabaja ahí. Hace falta ffmpeg y la fuente DejaVu Sans.

Guion: en guiones.py, cada video es un dict con name, header, pal (3 colores del fondo), disclaimer (opcional),
endcard_text (opcional) y lines. Cada línea: who="K" (Candle King, voz em_santa) o "W" (Wick, voz em_alex),
say= lo que dice (números en palabras; palabras en inglés entre [[ ]] para pronunciarlas en inglés),
cap= subtítulo opcional con cifras, panel= opcional. Tipos de panel: text (title, lines, fs), big (title, big, bcol, sub),
bars (title, items=[(nombre, %)]), candles (title, seq, marks, note), cal (title, rows=[("MIÉ|9 DIC", texto, color)]).
Mira los ejemplos de guiones.py.

Probar fotogramas:  PYTHONHASHSEED=0 python3 run.py CLAVE 10 30   (crea out_CLAVE/test_*.png; míralos)
Render completo:    PYTHONHASHSEED=0 python3 run.py CLAVE          (crea out_CLAVE/<name>.mp4)

Estilo: chistes cortos, Wick pregunta y el Rey explica; el Rey le dice "hijo" o "muchacho". Videos normales cierran con
K "Síganme para más, que el mercado no espera." y W "¡Ni mi mesada tampoco!". El aviso "educativo, no es consejo
financiero" solo va escrito, nunca hablado. Nunca inventar cifras: todo dato debe venir de una fuente consultada ese día.
Para publicar: subir el mp4 a esta rama (videos-trading) y usar https://raw.githubusercontent.com/jeffersonrosariodeleon21-sudo/clipazos/videos-trading/ARCHIVO.mp4 como media en Metricool.
