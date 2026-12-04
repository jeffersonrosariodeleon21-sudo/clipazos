from engine import GREEN, RED, GOLD, BLUE, INK, series
PURPLE = (140, 60, 220)
CLOSE = [
    dict(who="K", say="Síganme para más, que el mercado no espera."),
    dict(who="W", say="¡Ni mi mesada tampoco!"),
]

# ---------------- 1. NOTICIA DEL DÍA (viernes 4 dic, antes de las 8:30) ----------------
noticia = dict(name="Noticia del dia - Informe de empleo", header="NOTICIA DEL DÍA",
  pal=[(30, 60, 200), (150, 60, 220), (255, 110, 120)],
  lines=[
    dict(who="K", say="¡Muchacho, despierta! Hoy a las ocho y media sale el dato que mueve todo el mercado.",
         cap="¡Muchacho, despierta! Hoy a las 8:30 sale el dato que mueve TODO el mercado.",
         panel=dict(type="big", title="HOY · VIERNES 4 DIC", big="8:30 AM", bcol=RED, sub="Sale el informe de empleo de EE. UU. (noviembre)")),
    dict(who="W", say="¿Más importante que mi desayuno?"),
    dict(who="K", say="Mucho más. Es el informe de empleo: cuántos trabajos se crearon en noviembre."),
    dict(who="W", say="¿Y eso a mí qué? Si yo ni trabajo."),
    dict(who="K", say="Por eso eres príncipe. Mira: en octubre se crearon ciento sesenta y cinco mil empleos.",
         cap="Por eso eres príncipe. Mira: en octubre se crearon 165,000 empleos.",
         panel=dict(type="big", title="Octubre", big="165,000", bcol=GREEN, sub="empleos nuevos... y esperaban unos 65,000")),
    dict(who="K", say="¡Y los expertos esperaban unos sesenta y cinco mil! Más del doble.",
         cap="¡Y los expertos esperaban unos 65,000! Más del doble."),
    dict(who="W", say="¡Wow! ¿Y hoy cuánto esperan?"),
    dict(who="K", say="Como referencia, el promedio de los últimos tres meses anda por ciento treinta y siete mil. Y el desempleo estaba en cuatro punto uno por ciento.",
         cap="Como referencia, el promedio de los últimos 3 meses anda por 137,000. Y el desempleo estaba en 4.1%.",
         panel=dict(type="text", title="Lo que hay que vigilar", lines=["Promedio reciente: ~137,000 empleos", "Desempleo en octubre: 4.1%", ("Ojo también a las revisiones de meses anteriores", PURPLE)])),
    dict(who="W", say="¿Y por qué le importa tanto al mercado?"),
    dict(who="K", say="Por la Fed, hijo. El miércoles decide las tasas, y el mercado lleva semanas apostando a que las va a subir.",
         panel=dict(type="text", title="¿Por qué importa?", lines=["Miércoles 9: la Fed decide las tasas", ("El mercado apuesta por una subida", RED), "Este dato puede cambiar esa apuesta"])),
    dict(who="K", say="Si el dato sale muy fuerte, la Fed tiene más razones para subir. Eso suele fortalecer al dólar y presionar al oro y al Nasdaq.",
         panel=dict(type="text", title="Si sale FUERTE", tcol=GREEN, lines=["Más presión para subir tasas", ("Dólar: suele subir", GREEN), ("Oro y Nasdaq: suelen sufrir", RED)])),
    dict(who="K", say="Si sale débil, pasa lo contrario: la Fed podría pensarlo dos veces.",
         panel=dict(type="text", title="Si sale DÉBIL", tcol=RED, lines=["La Fed podría frenar", ("Dólar: suele bajar", RED), ("Oro y Nasdaq: suelen respirar", GREEN)])),
    dict(who="W", say="¡Entonces compro a las ocho y media en punto!", cap="¡Entonces compro a las 8:30 en punto!"),
    dict(who="K", say="¡Ni se te ocurra! En ese minuto el precio salta como loco. Primero deja que se calme.",
         panel=dict(type="text", title="Regla del Rey", lines=[("No operes en el segundo exacto de la noticia", RED), ("Espera a que el precio se calme", GREEN)])),
    dict(who="W", say="Ya, ya... ¿y tú qué crees que sale?"),
    dict(who="K", say="Coméntalo abajo: ¿fuerte o débil? El que acierte se gana mi respeto real.",
         panel=dict(type="text", title="¿Tú qué dices?", fs=64, lines=[("¿FUERTE?", GREEN), ("¿o DÉBIL?", RED), "Coméntalo abajo"])),
  ] + CLOSE)

# ---------------- 2. RESUMEN DE LA SEMANA (domingo 6 dic) ----------------
resumen = dict(name="Resumen de la semana - 30 nov al 3 dic", header="RESUMEN DE LA SEMANA",
  disclaimer="Datos de lunes a jueves (cierre del 3 dic). Educativo, no es consejo financiero.",
  lines=[
    dict(who="K", say="¡Hijo, la semana terminó y el mercado dejó ganadores y perdedores!",
         panel=dict(type="bars", title="Lunes a jueves", items=[("Tesla", 6.2), ("Oro", 2.8), ("S&P 500", 1.5), ("Nvidia", 0.1), ("EUR/USD", -1.1), ("Apple", -3.3)])),
    dict(who="W", say="¡Dime que Tesla ganó, que tengo un póster de Elon en mi cuarto!"),
    dict(who="K", say="Pues cuelga el póster: Tesla subió más de seis por ciento de lunes a jueves.",
         cap="Pues cuelga el póster: Tesla subió más de 6% de lunes a jueves.",
         panel=dict(type="big", title="Tesla", big="+6.2%", bcol=GREEN, sub="de lunes a jueves, hasta $424")),
    dict(who="K", say="Y el [[S and P]] quinientos subió uno y medio por ciento, y cerró el jueves por encima de siete mil cuatrocientos.",
         cap="Y el S&P 500 subió 1.5%, y cerró el jueves por encima de 7,400.",
         panel=dict(type="big", title="S&P 500", big="+1.5%", bcol=GREEN, sub="cerró el jueves en 7,406")),
    dict(who="W", say="¿Y Nvidia?"),
    dict(who="K", say="Nvidia subió fuerte el martes tras presentar nuevos modelos de inteligencia artificial, pero luego lo devolvió. Terminó casi plana.",
         panel=dict(type="candles", title="Nvidia esta semana", seq=[(0.40, 0.42, 0.46, 0.37), (0.42, 0.82, 0.86, 0.40), (0.80, 0.50, 0.82, 0.47), (0.50, 0.42, 0.53, 0.38)],
                    marks=[(1, "Martes: IA", GREEN, False)], note="Subió... y lo devolvió")),
    dict(who="W", say="Como yo en el gimnasio: empiezo fuerte y termino en el sofá."),
    dict(who="K", say="Apple fue el que más sufrió: bajó más de tres por ciento. Y el oro subió casi tres, con un jueves muy fuerte.",
         cap="Apple fue el que más sufrió: bajó más de 3%. Y el oro subió casi 3%, con un jueves muy fuerte.",
         panel=dict(type="text", title="Ganador y perdedor", fs=56, lines=[("Oro: +2.8%", GREEN), ("Apple: -3.3%", RED)])),
    dict(who="W", say="¿Y el dólar?"),
    dict(who="K", say="Fuerte. El euro contra el dólar bajó un poco más de uno por ciento, porque el mercado apuesta por una subida de tasas de la Fed.",
         cap="Fuerte. El EUR/USD bajó un poco más de 1%, porque el mercado apuesta por una subida de tasas de la Fed.",
         panel=dict(type="big", title="EUR/USD", big="-1.1%", bcol=RED, sub="Dólar fuerte: el mercado apuesta por subida de tasas")),
    dict(who="W", say="¿Y el dato de empleo del viernes?"),
    dict(who="K", say="Ese lo desmenuzamos completo en nuestro Discord, [[Candle Kingdom]], con el análisis de toda la semana. Comenta [[Discord]] y te pasamos el link.",
         cap="Ese lo desmenuzamos completo en nuestro Discord, Candle Kingdom. Comenta DISCORD y te pasamos el link.",
         panel=dict(type="text", title="Únete al reino", fs=58, lines=[("CANDLE KINGDOM", PURPLE), "Nuestro Discord de trading", ("Comenta: DISCORD", GREEN)])),
    dict(who="K", say="Y prepárate, que esta semana viene la Fed el miércoles y la inflación el jueves. ¡Agárrate la corona!",
         panel=dict(type="cal", title="Esta semana", rows=[("MIÉ|9 DIC", "La Fed decide las tasas", RED), ("JUE|10 DIC", "Inflación de noviembre (IPC)", PURPLE)])),
    dict(who="W", say="¡Pero si la mía siempre está chueca!"),
  ] + CLOSE)

# ---------------- 3. LO QUE VIENE (lunes 7 dic) ----------------
viene = dict(name="Lo que viene - semana del 7 dic", header="LO QUE VIENE",
  pal=[(20, 120, 200), (110, 70, 220), (240, 90, 160)],
  lines=[
    dict(who="W", say="¡Papá! ¿Por qué tienes cara de que viene una tormenta?"),
    dict(who="K", say="Porque esta es la semana más importante del mes, muchacho. Mira el calendario.",
         panel=dict(type="cal", title="Esta semana", rows=[("MIÉ|9 DIC", "La Fed decide las tasas (2:00 pm)", RED), ("MIÉ|9 DIC", "Resultados de Adobe", BLUE), ("JUE|10 DIC", "Inflación de noviembre (IPC, 8:30 am)", PURPLE), ("JUE|10 DIC", "Resultados de Costco", GREEN)])),
    dict(who="K", say="El miércoles a las dos de la tarde, la Fed decide las tasas de interés.", cap="El miércoles a las 2:00 pm, la Fed decide las tasas de interés."),
    dict(who="W", say="¿Y qué se espera?"),
    dict(who="K", say="El mercado lleva semanas apostando por una subida. Ya subieron en septiembre, y en octubre dos miembros querían subir otra vez.",
         panel=dict(type="text", title="La Fed este año", lines=["Septiembre: subió 0.25%", "Octubre: pausa, pero 2 votos querían subir", ("Diciembre: el mercado apuesta por otra subida", RED)])),
    dict(who="W", say="¿Y subir tasas es bueno o malo?"),
    dict(who="K", say="Tasas más altas hacen el dinero más caro. Eso suele fortalecer al dólar y pesar sobre la bolsa y el oro.",
         panel=dict(type="text", title="Si suben las tasas", lines=[("Dinero más caro", INK), ("Dólar: suele subir", GREEN), ("Bolsa y oro: suelen sufrir", RED)])),
    dict(who="K", say="Pero ojo: lo que más mueve es la sorpresa. Si suben, pero dicen que ya terminaron, el mercado puede hasta celebrar.",
         panel=dict(type="text", title="Lo que más mueve: la SORPRESA", lines=["Lo que hacen vs. lo que se esperaba", ("Y lo que dicen del futuro", PURPLE)])),
    dict(who="W", say="¿Y el jueves?"),
    dict(who="K", say="El jueves sale la inflación de noviembre. Si sale alta, más presión para seguir subiendo tasas.",
         panel=dict(type="big", title="Jueves 10 dic", big="IPC", bcol=PURPLE, sub="Inflación de noviembre · 8:30 am")),
    dict(who="K", say="Y en empresas: Adobe da resultados el miércoles, y Costco el jueves.",
         panel=dict(type="text", title="Resultados", fs=56, lines=[("Adobe: miércoles 9", BLUE), ("Costco: jueves 10", GREEN)])),
    dict(who="W", say="¡Costco! ¿Me compras un [[hot dog]] de un dólar cincuenta?", cap="¡Costco! ¿Me compras un hot dog de $1.50?"),
    dict(who="K", say="Si esta semana no operas como loco en plena noticia, hijo."),
  ] + CLOSE)

# ---------------- 4. WICK METIÓ LA PATA (miércoles 9 dic, en bucle) ----------------
_p_fed = dict(type="big", title="HOY · MIÉRCOLES", big="2:00 PM", bcol=RED, sub="La Fed decide las tasas")
_whip = [(0.45, 0.47, 0.49, 0.44), (0.47, 0.46, 0.49, 0.44), (0.46, 0.47, 0.49, 0.45), (0.47, 0.88, 0.93, 0.46), (0.88, 0.22, 0.90, 0.15), (0.22, 0.70, 0.74, 0.20), (0.70, 0.60, 0.72, 0.55), (0.60, 0.64, 0.67, 0.58)]
pata = dict(name="Wick metio la pata - Comprar en plena noticia", header="WICK METIÓ LA PATA",
  pal=[(220, 60, 90), (160, 50, 200), (255, 160, 50)],
  lines=[
    dict(who="W", say="¡Papá, tengo el plan perfecto: hoy compro justo cuando hable la Fed!", panel=_p_fed),
    dict(who="K", say="¿Justo en el segundo de la noticia? Hijo, eso es como cruzar la calle con los ojos cerrados."),
    dict(who="W", say="Pero si sube, me hago rico en un minuto."),
    dict(who="K", say="Mira lo que suele pasar en ese minuto.",
         panel=dict(type="candles", title="El minuto de la noticia", seq=_whip, marks=[(3, "¡Sube!", GREEN, False), (4, "¡Baja!", RED, True)], note="...y te saca de la operación")),
    dict(who="K", say="El precio sube como cohete, baja como piedra y luego vuelve a subir. Te saca de la operación antes de decidir a dónde va."),
    dict(who="W", say="¡Uy! Como la montaña rusa a la que me subiste de chiquito."),
    dict(who="K", say="Y encima, en ese momento el costo de entrar, el [[spread]], se agranda. Empiezas perdiendo antes de empezar.",
         panel=dict(type="text", title="En plena noticia...", lines=[("Saltos locos en los dos sentidos", RED), ("El spread (costo) se agranda", RED), ("Tu stop puede saltar peor de lo planeado", RED)])),
    dict(who="W", say="¿Entonces qué hago?"),
    dict(who="K", say="Espera. Deja que pase el primer golpe, mira hacia dónde se acomoda el precio, y ahí decides con calma.",
         panel=dict(type="text", title="Regla del Rey", lines=[("1. Espera el primer golpe", GREEN), ("2. Mira hacia dónde se acomoda", GREEN), ("3. Decide con calma y con stop", GREEN)])),
    dict(who="W", say="Entendido: paciencia, calma y stop. Lección aprendida."),
    dict(who="W", say="Aunque... ¡ya sé!", panel=_p_fed, pause=0.05),
  ])

# ---------------- 5. DÍA 2 (lo sube él) ----------------
_up = series([0.08, 0.07, -0.04, 0.08, 0.07, -0.05, 0.09, 0.06, -0.04, 0.08], start=0.12, seed=4)
_down = series([-0.08, -0.07, 0.04, -0.08, -0.07, 0.05, -0.09, -0.06, 0.04, -0.07], start=0.88, seed=5)
_chase = series([0.06, 0.07, 0.08, 0.12, 0.14, -0.10, -0.12, -0.09], start=0.15, seed=6)
dia2 = dict(name="Wick empieza de cero - Dia 2", header="WICK EMPIEZA DE CERO · DÍA 2",
  pal=[(120, 40, 200), (235, 70, 150), (255, 150, 60)],
  endcard_text="Síguenos para el Día 3",
  lines=[
    dict(who="W", say="¡Papá! Ya sé leer velas. Ahora quiero comprar... ¡todo lo que esté verde!",
         panel=dict(type="text", title="DÍA 2", fs=64, lines=[("¿Cuándo COMPRAR?", GREEN), ("¿Cuándo VENDER?", RED)])),
    dict(who="K", say="¡Alto ahí, muchacho! Hoy aprendes cuándo comprar y cuándo vender."),
    dict(who="K", say="Primero: en el trading puedes ganar en las dos direcciones.",
         panel=dict(type="text", title="Dos caminos", fs=54, lines=[("COMPRAR: ganas si el precio SUBE", GREEN), ("VENDER: ganas si el precio BAJA", RED)])),
    dict(who="W", say="¿Ganar cuando baja? ¿Eso es legal?"),
    dict(who="K", say="Totalmente. Se llama vender en corto. Compras si crees que va a subir, y vendes si crees que va a bajar."),
    dict(who="W", say="¿Y cómo sé hacia dónde va? ¿Le pregunto a mi bola de cristal?"),
    dict(who="K", say="Miras la tendencia. Si el precio hace escalones hacia arriba, cada subida más alta y cada bajada menos profunda, la tendencia es alcista.",
         panel=dict(type="candles", title="Tendencia ALCISTA", tcol=GREEN, seq=_up, marks=[(5, "COMPRA", GREEN, True)], note="Escalones hacia arriba")),
    dict(who="K", say="Ahí buscas comprar en los descansos, cuando el precio baja un poquito. No cuando ya subió muchísimo."),
    dict(who="W", say="O sea, comprar en oferta. ¡Como en [[Black Friday]]!", cap="O sea, comprar en oferta. ¡Como en Black Friday!"),
    dict(who="K", say="¡Exacto! Y al revés: si hace escalones hacia abajo, la tendencia es bajista, y buscas vender cuando rebota.",
         panel=dict(type="candles", title="Tendencia BAJISTA", tcol=RED, seq=_down, marks=[(5, "VENDE", RED, False)], note="Escalones hacia abajo")),
    dict(who="W", say="¿Y si compro solo porque la vela está verde y bonita?"),
    dict(who="K", say="Eso se llama perseguir el precio, y es la forma más rápida de comprar justo en la cima.",
         panel=dict(type="candles", title="Perseguir el precio", tcol=RED, seq=_chase, marks=[(4, "Wick compró aquí", RED, False)], note="Compró tarde... y se cayó")),
    dict(who="W", say="¡Eso me pasó con mis ahorros de Navidad!"),
    dict(who="K", say="Por eso, recuerda: a favor de la tendencia, y en los descansos.",
         panel=dict(type="text", title="Resumen del Día 2", lines=[("Tendencia sube: COMPRA en los descansos", GREEN), ("Tendencia baja: VENDE en los rebotes", RED), ("Nunca persigas el precio", INK)])),
    dict(who="W", say="¡Entendido! Pero... ¿y si me equivoco y el precio se va en mi contra?"),
    dict(who="K", say="Para eso existe tu escudo: el [[stop loss]]. Mañana te lo enseño.", cap="Para eso existe tu escudo: el stop loss. Mañana te lo enseño.",
         panel=dict(type="text", title="MAÑANA · DÍA 3", fs=60, lines=[("El stop loss:", PURPLE), ("tu escudo", PURPLE)])),
    dict(who="W", say="¡Mañana aprendo el [[stop loss]]! ¡Síguenos para el Día 3!"),
  ])

ALL = {"noticia": noticia, "resumen": resumen, "viene": viene, "pata": pata, "dia2": dia2}
