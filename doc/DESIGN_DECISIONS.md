# Decisiones de diseño y su justificación

Este documento recoge **qué se decidió, por qué y qué alternativas se descartaron**,
fase por fase, incluidos los problemas que aparecieron al usar datos reales y
cómo se resolvieron. Complementa al `README.md` (cómo se usa).

Índice: [1 Principios](#1-principios-rectores) · [2 Arquitectura](#2-arquitectura-y-patrones) ·
[3 Fase 1](#3-fase-1-datos-desde-scryfall) · [4 Fase 2](#4-fase-2-extracción-de-puntos-de-variación) ·
[5 Fase 3](#5-fase-3-feature-models) · [6 Validación](#6-validación-con-z3) ·
[7 Fase 4](#7-fase-4-análisis) · [8 Infraestructura](#8-infraestructura-transversal) ·
[9 Errores corregidos](#9-errores-encontrados-y-corregidos) · [10 Límites y futuro](#10-limitaciones-y-trabajo-futuro)

---

## 1. Principios rectores

### 1.1 Abstracción, no ingeniería inversa

El modelo de una expansión no reproduce las cartas impresas: es una *abstracción* del
espacio de configuraciones. Debe:

1. **contener** todas las configuraciones observadas (solidez respecto a los datos);
2. **poder** contener otras que no existan en ninguna carta;
3. **excluir** combinaciones sin sentido según las Comprehensive Rules (CR);
4. ser **suficientemente compacto** para que los solucionadores (Z3) lo analicen.

Esto se *mide*: la validación con Z3 comprueba (1) carta a carta (§6), y la Fase 4
compara el espacio permitido con el observado (§7). Cuando una decisión de modelado
choca con (1), gana (1): por eso algunas restricciones se relajan (`>=` en vez de `==`,
§5.8) y otras solo se aplican en ciertos *layouts*.

### 1.2 Variabilidad funcional

Interesa lo que **cambia el juego**. Cada punto de la plantilla lleva un atributo
`gameplay` (true/false). Lo de representación (borde, marca de agua), lo de
coleccionismo (rareza, número) y lo que la CR declara sin significado de reglas (palabras de
habilidad, §5.9) se marca `false` y se poda salvo que se pidan esas categorías. El
nombre de la carta no se modela: su dominio es ilimitado y no aporta variabilidad
funcional.

### 1.3 Reproducibilidad y honestidad de las cifras

Todo se genera con scripts deterministas (misma entrada, mismo resultado), cada paso
mide su tiempo, y las cifras que importan (tamaños de espacio) son enteros exactos. Las
cifras de este documento son de la descarga de Scryfall del 23-dic-2026 y de las reglas del
6-nov-2026.

### 1.4 Conjuntos de estudio

* **Principal**: sets `core` y `expansion` (144 sets, 42 291 impresiones). Son los lanzamientos
  que hacen avanzar el juego y forman una línea temporal homogénea.
* **Complementario**: los 740 sets publicados (110 896 impresiones), que añaden promos, mazos, Commander,
  sets humorísticos… Sirve para comprobar si las conclusiones se mantienen y como corpus de
  modelos. Se elige con `[scope] set_types` (§8.3).

Quedan fuera de ambos los sets **aún no publicados** en la fecha de la descarga (6 de los 746 del
catálogo; NAU y MDD entre los `expansion`). Scryfall solo tiene de ellos las cartas anunciadas (24 y
12), y al ser los últimos deformaban el final de todas las series de evolución.

---

## 2. Arquitectura y patrones

| Necesidad | Patrón | Dónde |
|-----------|--------|-------|
| Cambiar de fuente de datos sin tocar el pipeline | Puerto/adaptador (hexagonal) | `extraction/` (`CardDataProvider`, adaptadores Scryfall) |
| Añadir un tipo de extractor sin tocar el resto | Strategy + Registry | `variability/extractors/` |
| Un constructor por tipo de punto de variación | Strategy (`supports/build`) | `feature_model/variation_points/` |
| Plantilla + sustitución de huecos | Template Method (builder) | `feature_model/builder.py` |
| Restricciones derivadas de las reglas | Strategy (`ConstraintRule`) | `constraints/rules.py` |
| Política de outliers intercambiable | Strategy | `feature_model/outliers.py` |
| Inferir `rule` de una feature | Chain of Responsibility | `feature_model/documentation.py` |
| Patrones de texto como datos | Open/Closed | `variability/text_rules/patterns.py` |

Las fases son **independientes**: cada una lee ficheros y escribe ficheros, de modo que se
puede relanzar una sola. Hay una única fuente de verdad para lo que debe coincidir entre
fases: `naming.py` (nombres de features), el clasificador de texto y el analizador de
coste de maná (compartidos por Fase 2, Fase 3 y validación). Cuando esto no se cumplió
(§9) aparecieron discrepancias entre el modelo y el validador.

---

## 3. Fase 1: datos desde Scryfall

### 3.1 Por qué Scryfall

Scryfall se actualiza a diario, documenta su API y ofrece ficheros masivos. Gracias a la
arquitectura hexagonal queda detrás de un puerto (`CardDataProvider`) y el pipeline no
depende de él.

### 3.2 Bulk por defecto

Scryfall pide usar los ficheros *bulk* para descargas grandes (se sirven desde
`*.scryfall.io`, sin límite de peticiones). `default_cards` (~0,5 GB) se descarga una vez
(se reutiliza 24 h), se lee **en streaming** y se parte en un `.jsonl` por set; no se carga
entero en memoria. El modo `api` (una búsqueda paginada por set) existe como alternativa.

**Formato.** Scryfall publica ahora el bulk como JSON Lines (`jsonl_download_uri`, una carta por línea)
y el objeto ya no trae `download_uri`; se descubrió con una ejecución real. El cliente
acepta ambos enlaces (prefiere JSONL), detecta el formato por el contenido (línea JSON o
array), descomprime gzip si procede y, si la API vuelve a cambiar, el error enumera las
claves recibidas. Además, el problema se detecta **antes** del bucle por set (un fallo
sistémico debe parar una vez, no fallar 700).

### 3.3 Cortesía con la API

Cabeceras `User-Agent` descriptivo (con contacto) y `Accept` en cada petición, ≤ 2
peticiones/s en `/cards/search` y ≤ 10/s en el resto, espera de 30 s ante HTTP 429,
reintentos exponenciales en 5xx. Los retardos por debajo de lo permitido se rechazan al
configurar: el límite es de Scryfall, no una preferencia.

### 3.4 Qué es una carta de juego y qué es una expansión

* **Una fila por impresión** (`unique=prints`): es lo que necesitan las
  métricas por expansión. Las cartas
  distintas como objeto de juego se cuentan por `oracle_id`.
* **Se excluyen** tokens, emblemas y *art series* (no son cartas de mazo) y los sets
  `token`/`memorabilia`. **Se conservan** planos, esquemas y vanguards (tipos de la CR) y las
  cartas solo digitales. Todo configurable en `[scryfall]`.
* **Una «expansión» es un set de Scryfall**, que mezcla ediciones principales, promos, mazos
  y reediciones. El tipo de set (`type` en el catálogo) permite acotar el análisis después
  (§8.3).
* **Orden**: por fecha de salida y, a igualdad, por código (determinista); prefijo `0001-`, `0002-`…

### 3.5 Cartas multicara

Scryfall las modela como un objeto con `card_faces` (coste, texto y F/R por cara). Se conserva
**una fila por carta**: `type`, `mana_cost`, F/R, lealtad, defensa y colores son los de la carta
o, si faltan, los de la **cara frontal**; el texto Oracle reúne todas las caras, separadas por una línea `//`, y
`type_line_full` conserva la línea completa. El separador es necesario porque el texto de una cara
instantáneo o conjuro se lee de otra forma (CR 113.3a): sin él, «Draw two cards» en la segunda cara de
un artefacto pasaba por habilidad estática. En las reversibles, que son la misma carta por los dos
lados, el texto se escribe una vez. Limitación: el tipo de la cara trasera no se modela como tipo de
la carta. Alternativa descartada: una fila por cara; rompería los recuentos por carta y la
noción de configuración de «una carta».

**Coste de maná.** Solo las cartas *split* combinan el coste de sus mitades (`{1}{R} // {1}{U}`),
porque su mana value también es la suma (CR 202.3d). El resto toma el coste de la cara frontal:
las cartas de aventura, *omen* y *preparation* solo tienen sus características normales fuera de
la pila (CR 716.4, 721.4, 723.4), aunque Scryfall una ambos costes (`{2}{R} // {1}{R}` con `cmc`
3). Usar el coste unido hacía que 643 impresiones incumplieran `Mana Value >= coste`. Alternativa
descartada: relajar la restricción en esos *layouts*; el error estaba en el dato, no en la regla.
En las cartas reversibles el `cmc` solo viene en las caras: se toma el de la frontal.

### 3.6 Esquema de columnas estable

Las Fases 2-4 consumen unos nombres de columna fijos, independientes de los campos de la API;
se añaden columnas propias de Scryfall (`keywords`, `oracle_id`, `type_line_full`,
`set_type`, `defense`, `color_indicator`…). El contenido es el texto Oracle actual
(plantilla moderna: «enters»), valores de `layout` de Scryfall, `rarity` normalizada a
`Common/Uncommon/Rare/Mythic`. `keywords` permitirá comparar el clasificador con la lista de
Scryfall (hoy solo se usa en la auditoría).

---

## 4. Fase 2: extracción de puntos de variación

Cada extractor produce una especificación (`VariationPointSpec`) por punto, con variantes,
estadísticas (rango numérico, cardinalidad) y contadores de observaciones. Decisiones:

### 4.1 Valores ausentes, constantes y mitades

* **Coste de maná vacío = «sin coste»** (CR 202.1b), no `{0}`: cuenta como observación
  ausente y hace opcional `Mana Cost`.
* **Componentes constantes**: solo se descartan los siempre-cero. Uno constante y no nulo
  (todas las cartas cuestan `{1}`) se conserva: si no, el mana value no cuadraría con el coste.
  Igual para P/T constante y para expansiones de una sola carta.
* **Layout y colores** se emiten aunque sean constantes (un set promocional con una sola carta roja):
  el dominio observado debe existir en el modelo, y la Fase 3 elimina lo que no tenga punto de
  variación (§5.1).
* **Mitades** (`2.5`, `.5`, mana value 0,5): parte entera + `half_values`. Modelarlas como reales
  haría explotar el espacio (§5.5).
* **Tipos antiguos** (`Tribal`→`Kindred`, `Summon`→`Creature`, `Interrupt`→`Instant`): si no, la
  carta se quedaría sin tipo.
* **Coste combinado** de las cartas partidas (`//`): el separador no es un símbolo.
* Todos los números se leen con `split_number`, que acepta signo (también el menos tipográfico).

### 4.2 Otras características impresas (CR 204, 209-212)

Se extraen como puntos propios: **color indicator** (colores), **loyalty**, **defense**,
**hand modifier** y **life modifier** (numéricos, con valores simbólicos como `X`). Aparecen solo
en las expansiones donde alguna carta los tiene; el resto deja el hueco de la plantilla intacto.

### 4.3 Reglas textuales

El texto se clasifica con expresiones regulares y catálogos ordenados (CR 113.3), línea a línea:
palabras clave, palabras de habilidad, habilidades **disparadas, activadas** (incluidas las de
lealtad), **estáticas, de reemplazo y de hechizo**. Para cada una se extraen variantes
(condición de disparo, coste, efectos, patrón estático). Decisiones:

* La lista de **palabras clave** sale de la CR (702) y las acciones de palabra clave de la 701: no se
  escriben a mano.
* Se elimina el texto recordatorio `(...)` y se sustituye el nombre de la carta por `~`
  (todas las caras, **primero el nombre más largo**: reemplazar «Karrthus» antes que
  «Karrthus, Tyrant of Jund» dejaba la coma y rompía el análisis; además dependía del orden de un
  `set`, es decir de la semilla de hash).
* Un patrón no reconocido cae en `Other …` (el 6,5 % de las líneas de habilidad en el conjunto de los 746
  sets; ningún año pasa del 11 %): preferible a descartar la línea, y es medible (auditoría, §4.4).
* Cada categoría es opcional si alguna carta no la tiene y lleva un **contador** y grupos
  multivalor de patrones. Una habilidad puede coincidir con varios patrones (multietiqueta),
  por eso **no** se acota el número de patrones por el de habilidades (dejaría fuera cartas reales).

* **Números de las habilidades** (`text_rules/quantities.py`). Una habilidad puede tener varios,
  cada uno una *medida*:

  | Medida | Ejemplos | De dónde sale |
  |---|---|---|
  | `value` | `Scry 3`, `Toxic 1`, «draw two cards» | Palabras clave que la CR define con parámetro («Scry N»), detectadas en el texto de las reglas; y efectos o costes con una cantidad de daño, vida, cartas, fichas o contadores («a» = 1, «1,000» = 1000) |
  | `mana_value` | `Ward {2}` → 2, `Kicker {1}{R}` → 2 | Valor de maná del coste de una palabra clave, de una habilidad activada o de un cambio de coste («costs {1} less») |
  | `power_modifier`, `toughness_modifier` | `+2/-1` → 2 y -1 | Los dos lados de un `+N/+N`, con signo |

  * Solo cuentan los números **fijos**. `X`, «that many» o «equal to…» no tienen valor propio: la
    carta tiene la habilidad pero no el número.
  * Una carta con la misma habilidad y números distintos («deals 1 damage… deals 4 damage») se
    describe con el **mayor** (con signo, el más alejado de cero).
  * De los costes se guarda el **valor de maná**, no el desglose por colores: serían hasta una
    decena de Integer por cada palabra clave con coste.
  * El maná que se *produce* («Add {G}») no se cuantifica.
* **Un hecho del texto es una variante.** La multietiqueta es para facetas distintas («enchanted creature
  gets +2/+2» dice a *quién* afecta y *qué* hace), no para dos nombres de lo mismo, que inflan las
  cardinalidades. Así, `Cast or play` cubre las acciones «Cast» y «Play»; `Dies` cubre «is put into a graveyard
  from the battlefield» (CR 700.4); y «at the beginning of combat on your turn» es un solo disparador.
* **Lo que no es efecto no cuenta como efecto**: las instrucciones de activación («Activate only as a
  sorcery», CR 602.1b) se quitan, y cómo se lanza un hechizo («As an additional cost…», «This spell costs
  {1} less…») es una habilidad estática suya (CR 113.3a), no algo que haga al resolverse.
* **Una habilidad puede ocupar varias líneas.** Los modos («• …», `{P} — …`, `+ {2} — …`; CR 700.2) y las
  filas de una tabla de dados («10—19 | …»; CR 706.3) añaden sus efectos a la habilidad que los
  introduce y no suman en el contador. Tras «As ~ enters, choose Khans or Dragons», en cambio, cada
  opción es una habilidad propia (CR 614.12c). La fuerza y resistencia de un símbolo de nivel es parte de él (711.2).
* **Palabras clave con guion**: en «Escape—{2}{U}, Exile five other cards» todo lo que sigue es el coste. En
  «Boast — {1}: Draw a card» se cuentan la palabra clave y la habilidad activada que introduce.
* **Redacción actual de «enters»**: las reglas ya no dicen «enters the battlefield tapped/with…»
  sino «enters tapped/with…». Los patrones aceptan ambas; antes unas 850 cartas que entran giradas y
  600 que entran con contadores no se reconocían como efectos de reemplazo.

### 4.4 El vocabulario es el de una versión fija de las reglas

Palabras clave, tipos y subtipos salen de las Comprehensive Rules y de la taxonomía
generada a partir de ellas (hoy: CR del 6-nov-2026), **no de los datos**. La primera fase que
las necesita descarga el TXT oficial (`[rules] url`) y genera `taxonomy.json`, ambos en
`data/rules/`. La versión es fija, no «la última», para que los resultados sean reproducibles;
si cambia el fichero de reglas, la taxonomía se regenera sola. Lo posterior (o lo no cubierto por
los patrones) se pierde o cae en `Other` sin aviso; los subtipos desconocidos los detecta el
analizador de tipos pero la Fase 2 no los usa. `scripts/audit_mechanics.py` lo hace visible:
palabras clave de Scryfall desconocidas (con primera expansión y fecha), tipos fuera de la
taxonomía y porcentaje de líneas en `Other` por año.

### 4.5 JSON compacto

Se omiten vacíos y nulos, salvo `variation_points`, clave obligatoria que debe conservarse aunque
esté vacía.

---

## 5. Fase 3: feature models

### 5.1 La plantilla manda en obligatorio/opcional; el dato solo relaja

Un hueco obligatorio pasa a opcional si alguna carta carece de él; nunca se endurece uno
opcional. Así el modelo sigue siendo un superconjunto de lo observado (principio 1.1).

**Lo que la expansión no usa no está en su modelo.** Si ninguna carta tiene una característica
(lealtad antes de que existieran los planeswalkers), su hueco se **elimina**. Conservarlo admitía
cartas con características ajenas a la expansión y duplicaba el espacio por cada hueco: Alpha tenía
cinco (`Loyalty`, `Defense`, `Color Indicator`, `Hand Modifier`, `Life Modifier`), es decir, un
espacio 32 veces mayor. Así, además, la aparición de una característica en los modelos refleja la
evolución real del juego.

### 5.2 `gameplay`, `rule` y `doc`

Los puntos de la plantilla llevan `gameplay` y `rule`. `doc` es el **extracto oficial** de la
regla (parser en `rules/`), cortado en límite de frase; las reglas introductorias («hay cuatro
categorías:») añaden sus sub-reglas. Los tipos de carta y las palabras clave obtienen su
regla automáticamente por el título de su sección; las hojas que comparten la regla de su
grupo (subtipos, colores) no repiten el `doc`. `--no-doc`/`--no-rule` los omiten.

### 5.3 Nombres únicos y legibles

UVL exige nombres globales. `Color White` / `Color Identity White` / `White Mana`; los
patrones de texto llevan un **prefijo fijo por grupo** (`Trigger Attacks`, `Cost Tap this
permanent`, `Triggered Destroy`, `Static Conditional`, `Replacement Instead`, `Spell Destroy`)
y por tanto son únicos *por construcción*. (Antes se resolvían colisiones con un sufijo; fue un
error, §9.) Los subtipos con colisión usan ` (Creature)`; las palabras clave, ` (Ability)`.
El builder valida unicidad.

### 5.4 Compatibilidad del UVL

* **ASCII puro**: en un nombre entre comillas solo fallan `"` y `.`; en una cadena `'…'` solo `'`;
  pero algunos lectores abren el fichero con la codificación del sistema (cp1252 ni puede escribir
  `∞`). `uvl_text.py` transliteró comillas y guiones tipográficos, `²`→`^2`, `∞`→`infinity`, y el
  escritor comprueba que el resultado es ASCII; `--verify-read` relee con `UVLReader`.
* **Relaciones compactas** por defecto (`--no-compact` para desactivar).

### 5.5 Números: mitades, símbolos, cotas y outliers

* **Mitades**: Integer con una feature hija opcional `… Half`. **Símbolos** (`*`, `1+*`, `X`, `7-*`,
  `∞`…): alternativas del Integer con el valor original en `value` (`Power Star`, `Loyalty X`).
* **Cotas condicionadas a la selección**: `F => (F>=a & F<=b)`. Un Integer no seleccionado vale 0
  en Z3 y violaría una cota mínima positiva (p. ej. `Toughness *` con mínimo 1).
* **Outliers aparte**: valla de Tukey (k=3) sobre la distribución ponderada por cartas; solo se
  acepta si los extremos suman ≤ 1 % de las observaciones; con IQR=0 no se detecta nada (evita
  marcar como extremo el maná incoloro). Resultado: alternativa `F Standard | F Outlier`. El rango
  regular es un **intervalo** (admite valores intermedios no observados: generaliza); los outliers
  son una **lista de valores**: `F Outlier => (F == 10 | F == 11 | … | F == 1000000)`. Antes también
  eran un intervalo y `[10..1000000]` devolvía al espacio todo el hueco entre los extremos: en el
  modelo de los 746 sets, casi un millón de valores en el coste genérico y otro en el mana value.
  Se mantiene la feature entera (y no una booleana por valor) para que siga sumando en las
  restricciones del coste. `--no-outliers`/`--outlier-k`.

* **Números de las habilidades** (§4.3): Integer hijos de la habilidad (`Spell Scry Value`, `Ward
  Mana Value`, `Spell Pump Power Modifier`…), **obligatorios** si todas las cartas que la tienen
  indican ese número y **opcionales** si alguna no (`Scry X`). Van acotados como cualquier otro
  Integer. Los outliers se separan con otro criterio, `GapOutlierPolicy`: son extremos los valores
  situados tras el primer salto grande (más del doble del anterior y a 10 o más de distancia),
  mirando positivos y negativos por separado. Tukey no sirve aquí porque casi todo vale 1 o 2
  (IQR = 0): dejaría «create 200 tokens» en un rango `1..200`. El mismo criterio se aplica a las demás
  características cuando Tukey no separa nada: UNH tiene dos cartas de coste 1 000 000 entre 168, más del
  1 % admitido, y quedaba el rango `0..1000000`. Entre los 144 sets principales solo cambia ZNR. La habilidad sigue siendo concreta y
  no cuenta como punto de variación en la Fase 4.

### 5.6 Cardinalidades exactas

Los grupos multivalor usan la cardinalidad **observada** `[a..b]` (mínimo y máximo de valores en
una misma carta), sea cual sea su tamaño. Un grupo `or` admitiría cartas con todos los subtipos o
todas las palabras clave a la vez.

El plugin flamapy-z3 (hasta 3.0.0.dev0) escribe una cláusula por cada combinación **prohibida** de
hijos: 14 hijos ≈ 5 s, y el grupo `[0..6]` de 314 hijos del modelo global necesitaría ~10^94.
`feature_model/z3_translation.py` sustituye solo esa parte por `AtLeast`/`AtMost`, las restricciones
nativas de Z3, con tamaño lineal (300 hijos en 0,04 s; `scripts/benchmark_cardinality_groups.py`).
Una suma de `If(hijo, 1, 0)` es equivalente, pero las features núcleo y muertas de LEA tardan unas 4
veces más. Un test comprueba que el significado es el del plugin. La antigua relajación a `or`
(`RELAX_LARGE_GROUPS`) sigue **desactivada**: inflaba el espacio cientos de órdenes de magnitud.

La cardinalidad cuenta **variantes distintas de una carta**, sumando todas sus habilidades: no es
el número de habilidades, que tiene su propio contador. `analysis/maxima.py` busca qué cartas alcanzan cada
máximo contando las features que selecciona cada carta, un camino independiente del de la Fase 2. Sirve
de comprobación (la Fase 4 avisa si no coinciden) y para leer los extremos: mirar esas cartas fue lo
que destapó los errores de clasificación de §9. Lo muestran `scripts/cards_at_maximum.py`,
`cardinality_maxima.csv` y la web. No va en el README ni como atributo del UVL porque cambia con los datos.

### 5.7 Subtipos compartidos

Los tipos de hechizo son comunes a Instant y Sorcery (CR 205.3k) y los de criatura a Creature y
Kindred (205.3m): esos grupos cuelgan del `Type Line`, siempre opcionales, con una restricción
que los liga a sus tipos.

### 5.8 Restricciones derivadas de las reglas

Cada regla solo se emite si existen todas las features que menciona (así las exclusiones
configuradas no dejan restricciones huérfanas):

| Restricción | Regla CR | Matiz |
|-------------|----------|-------|
| `Mana Cost => Mana Value >= suma(componentes exactos)` | 202.3 | `==` solo en layout `normal` y sin símbolos compuestos (un híbrido puede contar más de 1); X cuenta 0 |
| `!Mana Cost & normal => Mana Value = 0` | 202.3a | las caras meld/transform llevan el coste en la otra cara |
| Creature ⇒ PowerToughness y PowerToughness ⇒ Creature/Vehicle/Spacecraft | 208 | |
| Land ⇒ no `Mana Cost` | 202.1b | |
| Basic ⇒ Land | 205.4 | |
| color / indicador / símbolo de maná del coste o del texto / tipo de tierra básica ⇒ identidad de color | 903.4, 204, 305.6 | los símbolos del texto, salvo en `Vanguard` (sus cartas no tienen identidad) |
| identidad de color ⇒ alguna de esas causas | 903.4 | o un layout con otra cara o parte (`transform`, `modal_dfc`, `meld`, `adventure`, `prepare`), cuyos datos no están en el modelo (903.4d-e); o un símbolo híbrido o pirexiano en una carta cuyo color define una habilidad |
| símbolo coloreado en el coste ⇒ color de la carta | 202.2 | salvo Devoid (702.114) o una habilidad que define el color (604.3) |
| Loyalty ⇔ Planeswalker | 209.1, 306.5 | «solo los planeswalkers tienen lealtad» |
| Battle ⇔ Defense | 210.1, 310.4 | |
| Vanguard ⇒ Hand/Life Modifier y viceversa | 211.1, 212.1 | |
| `Spell subtypes` ⇒ Instant ∨ Sorcery; `Creature subtypes` ⇒ Creature ∨ Kindred | 205.3k/m | |

**Color e identidad.** Antes solo se exigía «color ⇒ identidad»: una carta incolora y sin símbolos podía
tener identidad de cinco colores, y una de coste `{G}` ser incolora. Para exigir una causa hacía falta un
dato que el modelo no tenía: los colores de los **símbolos de maná del texto**. La Fase 2 los anota en
`text_rules` (`mana_symbols`), sin el texto recordatorio (903.4c) y contando los dos colores de un híbrido,
y la Fase 3 crea el grupo `Mana Symbols` (`Text Symbol White`...). La causa solo se exige si el modelo tiene
layout, texto, colores y coste. No se exige que cada color de la carta venga de su coste: lo incumplen
cartas como *Transguild Courier*.

El espacio normalmente **sube**: el global, de 1,84 × 10^66 a 5,35 × 10^66, y el de un set, 1,4 veces (mediana; en
105 de los 144 sube y en el resto baja, hasta 8 veces). No es que admita más cartas imposibles: distingue
configuraciones que antes eran una (la misma carta con distintos símbolos en el texto). En el catálogo completo, las reglas nuevas rechazan 10 cartas, todas de
sets humorísticos (`UNF`, `UNK`, `OUNK`): *Nearby Planet*, *The Waffle Restaurant* y ocho cuya identidad en Scryfall no
incluye los símbolos de su texto. No se debilitan las reglas por ellas. Sí por *Ulalek, Fused Atrocity*, que
cuesta `{C/W}{C/U}...` y tiene devoid: su identidad viene de símbolos híbridos cuyos colores no guarda el modelo.

**Límite de habilidades por carta.** La cardinalidad `[a..b]` limita cada grupo por separado: una
configuración podía tener a la vez el máximo de keywords, de disparadas, de activadas y de estáticas.
La Fase 2 anota en `text_rules` dos máximos **de una sola carta**, y la Fase 3 los convierte en
restricciones:

| Restricción | Qué cuenta | Máximo global |
|---|---|---|
| `Σ contadores + sum(pattern, "Keyword Abilities") <= maximum_abilities` | keywords + habilidades | 9 |
| `sum(pattern, "Text Rules") <= maximum_patterns` | keywords + condiciones, costes y efectos | 14 |

No salen de las CR (que no ponen límite), sino de los datos, igual que los rangos y las
cardinalidades: es la misma generalización, acotada por lo observado. Hacen falta las dos porque
los patrones no se deducen del número de habilidades (una sola puede tener varios efectos). La segunda
es la que más reduce. UVL no permite usar una feature booleana en una suma, de ahí el atributo
`pattern 1`. Al fusionar se toma el máximo. Las palabras de habilidad no cuentan (§5.9).

**Combinaciones de tipos de carta.** La cardinalidad del grupo dice cuántos tipos tiene una carta, no
cuáles: admitía `Creature` y `Planeswalker` a la vez, que ninguna carta tiene y que estaba en el 98,5 %
de las configuraciones globales, porque combina los valores de fuerza, resistencia y lealtad. La Fase 2
anota en `card_types` las combinaciones observadas (`combinations`) y la Fase 3 admite **exactamente**
esas, con tres clases de restricción:

| Restricción | Qué excluye |
|---|---|
| `A => !(B \| C ...)` | pares que nunca aparecen juntos |
| `!(A & B & C)` | tres o más tipos que aparecen por pares, pero nunca todos juntos |
| `A => (B \| C ...)` | tipos que nunca aparecen solos (`Kindred`, CR 308.1) |

Tampoco salen de las CR, sino de los datos. Es la restricción que más sigue a las cartas publicadas:
una combinación nueva no cabe en los modelos anteriores a ella. Se acepta porque los tipos son pocos y
sus combinaciones, estables: 19 en los 144 sets del estudio y 29 en el catálogo completo. Cada modelo
usa las de su set, como con los rangos, y al fusionar se unen. El espacio global baja de 1,71 × 10^68 a
2,12 × 10^66; el de un set, normalmente menos de 10 veces (`WAR`, con muchos planeswalkers, 50).

**Qué tipos de carta tienen cada característica.** Con lo anterior, un modelo aún admitía una criatura con
habilidades de hechizo, aunque en ese set solo las tuvieran instantáneos y conjuros. La Fase 2 agrupa las
cartas por combinación de tipos, pasa los mismos extractores a cada grupo y anota en `card_types` qué
combinaciones tienen cada característica (`characteristics`). La Fase 3 añade `Característica => (A \| B ...)`
con los tipos que la tienen, salvo si todas las combinaciones la admiten o si ya lo dice una regla de las CR
(fuerza y resistencia, lealtad, defensa). Si también la tiene alguna carta sin tipo reconocido, se añade
`\| !(los demás tipos)`. Al fusionar se unen las combinaciones; si falta el dato de un set, no se restringe.

Se midió hasta qué nivel llegar, minando con los sets 1..k y probando con las cartas nuevas del k+1 que
solo usan características ya vistas (niveles acumulativos; la fuerza y resistencia cuenta como una más):

| Nivel | Restricciones en LEA | Con < 5 cartas de apoyo | Reducción LEA / global | Cartas futuras rechazadas |
|---|---|---|---|---|
| **1. Características generales** | 9 | 0 | 23 / 1,2 | 0,2 % |
| 2. + supertipos y layouts | 10 | 0 | 23 / 1,8 | 0,5 % |
| 3. + cada keyword | 21 | 8 | 24 / 3 | 0,9 % |
| 4. + cada condición, coste y efecto | 132 | 83 | 104 / 5,7 | 2,4 % |

Se aplica solo el **nivel 1**: consigue casi toda la reducción de los niveles 1 a 3 en los sets, con unas 8
restricciones cada uno. El nivel 4 reduce más, pero la mayoría de sus restricciones describen una o dos
cartas (§1.1). El espacio de un set baja unas 10 veces (mediana) y el global, a 1,84 × 10^66 (antes de
añadir los símbolos del texto).

### 5.9 Las palabras de habilidad no son funcionales

CR 207.2c/d: las *ability words* y las *flavor words* «no tienen significado especial en las
reglas». Se marcan `gameplay false`, como la rareza, y solo entran con la categoría
`presentation`. Antes eran funcionales y aportaban ~10^111 al espacio global.

### 5.10 Alcance configurable

`[feature_model]`: categorías incluidas y `exclude_features` a cualquier nivel. Excluir un punto
elimina su subárbol y las restricciones que lo mencionaban (también las derivadas). Fase 3 guarda
el alcance usado (`reports/phase3_settings.json`) y Fase 4 lo lee, para que los modelos
acumulados se construyan igual. Un nombre que nunca coincide se avisa (typo).

### 5.11 Modelo global: fusión

Unión de especificaciones: variantes y puntos por nombre, cotas ensanchadas, contadores
sumados, `occurrences` = máximo (las reimpresiones no deben inflar). Los valores con
**mitades** se admiten si los tiene alguna expansión (antes se perdían salvo que fuese la primera). **Un componente del coste
ausente en una expansión significa «siempre 0» allí** (Fase 2 omite los siempre-cero), así que el
mínimo fusionado baja a 0; si no, un componente constante 1 en una expansión forzaba 1..1 en el
global y rechazaba toda carta sin ese símbolo. El **valor de una habilidad** pasa a ser opcional si
alguna expansión tiene la habilidad siempre sin número fijo.

---

## 6. Validación con Z3

`feature_model/validation.py` codifica cada carta (tipos, colores, coste, mana value, P/T,
lealtad/defensa/modificadores, texto) como una configuración y pregunta al plugin Z3 si el
modelo la acepta. Reglas del plugin descubiertas y que condicionan el diseño:

* Una feature **no listada** en la configuración queda *libre*: el solver puede seleccionarla.
  Por eso **todas** las features se dan explícitamente: valor/`True` si la carta la selecciona,
  `False` si no, **numéricas incluidas** (dar `0` sería «seleccionada con valor 0»). Si se
  omitieran, se aceptarían cartas a las que les falta una característica obligatoria (p. ej. una
  batalla sin defensa).
* Un Integer no seleccionado vale 0; un resultado `unknown` se interpreta como «no».
* Traducir un modelo grande a Z3 una vez por carta es inviable: el modelo se traduce una sola vez.

La validación puede ser **completa** o **muestreada** (`--validate-sample`, `--global-cards`), porque
cuesta 10-40 ms por carta; los resultados se guardan en `reports/phase3_validation.csv`.

**Resultado (23-dic-2026).** Las 42 327 impresiones de `core` y `expansion` (incluidas
las 36 de los dos sets aún no publicados, que después se excluyeron, §1.4) son aceptadas por el
modelo de su set. En el modelo global de esos sets se comprobó una muestra de 584 cartas, todas
aceptadas. Ambas comprobaciones se repitieron tras añadir los números de las habilidades (§5.5), con una
muestra global de 438 cartas y el mismo resultado, y tras los límites de habilidades por carta (§5.8):
42 291 de 42 291 en el modelo de su set y 635 de 635 en el global. En los otros 600 sets se comprobaron 2 121 (hasta 4 por set) y se rechazaron 3, de sets
humorísticos o promocionales con líneas de tipo no estándar (*Atinlay Igpay*, *Byode, Inverse Sun*,
*capital offense*). En ese conjunto hay 63 impresiones sin tipo de carta reconocible (sobre todo
Stickers).

---

## 7. Fase 4: análisis

### 7.1 Qué se mide

1. **Espacio del modelo**: número **exacto** de configuraciones con todas las restricciones,
   booleanas y aritméticas (§7.3). Como dato secundario, la **cota superior** que da solo la
   estructura en árbol y los dominios numéricos (`model_space_upper_bound`): la diferencia es lo
   que eliminan las restricciones.
2. **Espacio observado**: cada carta se codifica en el modelo **global** (mismo vocabulario en
   todas las expansiones) y se cuentan las configuraciones **distintas**: las cartas que el modelo
   no distingue (todas las Plains) cuentan una vez.
3. **Evolución acumulada**: la comparación por expansión está dominada por el tamaño de la
   expansión (los promos hunden o disparan la gráfica). La medida significativa es el modelo de
   la unión de las expansiones 1..k frente a las configuraciones observadas en 1..k.
4. **Complejidad de una carta**: features seleccionadas, habilidades y palabras clave (media, mediana, p90).
5. **Por punto de variación** (hasta profundidad 3): espacio, configuraciones observadas
   (la carta proyectada sobre el punto), % observado, % de cartas que lo usan.

### 7.2 Notación y gráficas

Tamaños como enteros exactos (`model_space`) + `a x 10^b` + `log10`; nunca floats. Las gráficas
dibujan los números enormes por su exponente (ejes 10^50, 10^100…). No hay alternativa lineal:
con estos tamaños solo se vería el valor mayor. El eje X de la evolución es la **fecha**
(marcas cada 5 años) o el orden de la Fase 1. Las columnas tienen nombres descriptivos y
`data_dictionary.csv` explica cada una; cada gráfica lleva su explicación (fuente única en
`dictionary.py`, usada por las figuras y por la web). Colores distinguibles con daltonismo y en
orden fijo, los mismos en figuras y web; nunca dos ejes Y en una gráfica.

### 7.3 Recuento exacto

`analysis/exact_counting.py`. Programación dinámica sobre el árbol: las configuraciones de cada parte
se agrupan por lo que las restricciones pendientes aún necesitan saber, y solo se guarda el tamaño de cada
grupo. Las restricciones se escriben como cláusulas, y de cada grupo se guarda qué cláusulas pendientes
cumple ya y el valor parcial de cada suma. Unir dos partes es combinar sus grupos; cuando una parte cubre
todo lo que menciona una cláusula, se descartan los grupos que no la cumplen y la cláusula se olvida. El README lo explica paso a paso con un
ejemplo y el artículo (§4, Phase 4) lo formaliza.

| Alternativa | Por qué no basta |
|---|---|
| Solo estructura | Cota superior: 10^126 frente a 10^66 reales en el modelo global |
| Enumerar con Z3 | ~200 configuraciones/s; el set más pequeño tiene 10^17 |
| BDD (`BDDConfigurationsNumber`) | Solo cuenta la parte booleana: daría 10^85 en el global. Además, el plugin escribe una cláusula por combinación prohibida de cada grupo y no termina ni con LEA |

El contador es genérico (no conoce nombres de features) y falla con una restricción que no sabe tratar,
en vez de ignorarla. Decisiones que lo hacen rápido (2,4 s en el modelo global, incluida la elección del
orden, y como mucho ~3 000 grupos en cualquier parte):

* **Cláusulas cumplidas en vez de features seleccionadas.** Con las causas de la identidad, unas 40 features
  quedaban pendientes hasta el final. Da igual cuál de ellas cumple la cláusula; solo importa si está cumplida.
* **Orden de unión.** No cambia el resultado, pero sí el trabajo, más de 10 veces en la raíz. Ningún
  criterio local acierta siempre, así que se prueba un orden por cada parte inicial, se corta en cuanto supera al
  mejor y el elegido se reutiliza para todas las variantes.
* **En la raíz, las cláusulas a las que les falta lo mismo son una.** Solo es correcto en una de las dos
  tablas que se unen: aplicado a ambas, daba totales que dependían del orden. Lo vigila un test con modelos
  aleatorios contra la enumeración completa.
* Descartar las sumas que ya superan su límite y guardar cada grupo en un solo entero.

El coste crece con el ancho de los rangos que participan en
sumas, otra razón para separar los outliers (§5.5).

**Verificación.** (a) Contra la enumeración de Z3: los puntos de variación con hasta 2 000
configuraciones y 545 modelos aleatorios (40 en la suite). (b) Contra un BDD con una codificación propia de los
grupos, por contador de hijos (`scripts/check_count_with_bdd.py`): los 145 modelos coinciden en la parte
booleana. El BDD del global tiene ~51 000 nodos y tarda unos 2 s: con esa codificación, el plugin de
flamapy podría contar la parte booleana de estos modelos.

**Configuraciones con cada variante** (`ExactCounter.counts_with`). Son las del modelo menos las que
quedan al prohibir la variante. Las uniones de la raíz se recorren una vez hacia atrás para saber de cuántas
formas se completa cada grupo de cada parte; después solo se recalculan los antecesores de la variante, y las
hermanas con la misma tabla comparten el resultado: unos 2 s para el modelo global y 1 s por set. Comprobado con Z3 forzando
cada feature (modelos pequeños de la suite) y con el BDD forzando 1 650 variantes de 11 modelos completos.

### 7.4 Preguntas de investigación

Las figuras y la web se organizan por las preguntas del artículo. `research_questions.py` es la
fuente única: enunciado, gráficas de cada pregunta y respuesta breve, **calculada** con los
datos (al regenerar no quedan cifras antiguas en el texto).

| Pregunta | Qué se representa | Por qué |
|----------|-------------------|---------|
| RQ1 Complejidad | Espacio por característica y un nivel por debajo, features por característica, tamaño frente a espacio. Encabeza una tabla con las cartas (publicadas y diferentes) y los modelos de los dos estudios | Separa *muchas features* de *muchas configuraciones*: los subtipos son numerosos, pero el espacio lo domina el texto de reglas |
| RQ2 Realización | Modelado frente a realizado por punto, cartas por configuración, tamaño de las configuraciones, uso de cada feature, variantes de cada punto (cartas frente a modelos), repeticiones | El porcentaje global es casi cero y no dice nada por sí solo; lo informativo es cómo se reparten las cartas |
| RQ3 Evolución | Espacio acumulado y realizado, proporción, tamaño del modelo acumulado, novedad y complejidad por carta | Lo acumulado no depende del tamaño de cada expansión (§7.1) |
| RQ4 Analizabilidad | Tiempo de cada análisis, escalado con el tamaño del modelo y con la enumeración | Distingue lo que Z3 resuelve de lo que exige un algoritmo de recuento propio |
| RQ5 Generalidad | Los dos estudios frente a frente, y complejidad por tipo de set | Mismas medidas y mismo código, solo cambia el alcance |

**Reparto del espacio.** Cada punto se cuenta por separado, con sus restricciones internas. El
espacio total es aproximadamente el producto (algo menor, por las restricciones entre puntos), así que el
porcentaje de un punto es su parte en la suma de los exponentes.

**Variantes: cartas frente a modelos (RQ2).** `analysis/variants.py`. Cada variante se compara con
dos porcentajes de la misma forma: cartas que la tienen entre las que usan el punto, y configuraciones
que la tienen entre las que usan el punto. Se usan las cartas por nombre, para que las reimpresiones no
pesen. El porcentaje del modelo equivale a dar la misma probabilidad a todas las configuraciones, no es
una predicción: una variante con números pesa más porque cada valor es otra configuración
(`Triggered Pump`: 85 % del modelo, 8 % de las cartas). El caso extremo es `Creature` en LEA: 32 % de las cartas y
99,99996 % de las configuraciones, porque solo una criatura elige subtipos (47 971 formas) y fuerza y
resistencia (100). Por eso los porcentajes cercanos a 100 no se redondean a 100. Las variantes sin números ni restricciones
propias salen iguales entre sí (`Flying` y `Trample`): el modelo no contiene ninguna preferencia.

**Tamaño del modelo acumulado.** Son las features del modelo construido con la unión de las
expansiones 1..k, no la unión de las features de sus modelos: esta incluía los grupos
`Standard`/`Outlier` que solo existen en algunos sets (§5.5) y no coincidía con el modelo global.
Puede bajar un poco al añadir un set, cuando un valor deja de ser atípico.

**Tiempos (RQ4).** `phase4_analyzability.py` está separado de la Fase 4 porque mide tiempo y
debe ejecutarse sin otra carga. Los análisis rápidos se repiten y se guarda la mediana; los
lentos (features núcleo, muertas y falsas opcionales) se miden una vez.

**Catálogo completo (RQ5).** `config_all_sets.toml` escribe en carpetas propias, de modo que los
dos estudios conviven. La media de features por carta de RQ5 se toma en ambos casos del estudio
completo: cada estudio codifica las cartas en su propio modelo global, con grupos numéricos
distintos, y sus medias no son comparables (26,4 y 28,2 para los mismos sets). Un test comprueba que solo difiere de `config.toml` en carpetas y alcance.

### 7.5 Aplicación web

Estática y sin dependencias (sin CDN ni servidor): se abre `index.html`. Una sección por pregunta
con enlace directo (`#rq2`): enunciado, respuesta breve y gráficas. Si faltan los datos de RQ4 o
RQ5, la sección indica qué ejecutar. Aparte, el explorador: expansiones, puntos de variación,
feature models (búsqueda, filtro `gameplay`, `rule`/`doc`, restricciones) y glosario. Datos en
`docs/data/*.js` (los árboles se cargan bajo demanda). Gráficos SVG propios con detalle al pasar
el ratón, tabla con sus datos, modo oscuro y exportación a SVG y PDF.
Estática sobre Flask porque los datos son fijos, es reproducible y publicable.

---

## 8. Infraestructura transversal

### 8.1 Orden de ficheros

Fase 1 numera los CSV (`0001-LEA-…`); Fases 2 y 3 conservan el prefijo (`0001-LEA.json`,
`0001-LEA.uvl`), así que ordenar por nombre ordena por expansión. Los lectores aceptan también
ficheros sin prefijo. El modelo global es `ALL_EXPANSIONS.uvl`.

### 8.2 Ficheros obsoletos

Al reconstruir todo, las Fases 2 y 3 borran los JSON/UVL que ya no corresponden al catálogo,
para no cargar expansiones que no existen (cambio de fuente, de filtro…).

### 8.3 Filtro por tipo de set

`[scope] set_types` / `--set-types` restringe las Fases 2-4 sin volver a descargar. Un filtro
sin tipos en el catálogo es un error explícito.

`[scope] released_until` excluye los sets posteriores a una fecha. Es una fecha **fija** y no «hoy»
para que repetir el estudio más tarde con los mismos datos dé lo mismo; se cambia al volver a
descargar. El filtro es por set: en el catálogo completo quedan 8 impresiones anticipadas dentro
de sets promocionales ya abiertos.

### 8.4 Medición de tiempos

`TimingReport` (sobre `utils.Timer`) guarda una fila por paso y expansión en
`reports/phaseN_timings.csv`; el modo de medición no altera el resultado.

### 8.5 Precedencia de la configuración

Línea de comandos > `config.toml` > valores por defecto; Fase 4 hereda el alcance de Fase 3.

### 8.6 Pruebas

Más de 540 pruebas unitarias y de integración. La Fase 1 se prueba con respuestas simuladas
(formas documentadas de la API); el pipeline completo se probó de extremo a extremo con datos
sintéticos de Scryfall, lo que destapó errores reales (§9).

---

## 9. Errores encontrados y corregidos

| Síntoma | Causa | Corrección |
|---------|-------|------------|
| `Activated Effect [1..10]` por una carta con 9 | «Cast or play», «Cast» y «Play» eran tres variantes | Un hecho, una variante (§4.3) |
| «Activate» era un efecto frecuente | «Activate only as a sorcery» se leía como efecto | Se quitan las instrucciones de activación (§4.3) |
| Las cartas modales solo tenían el efecto «Choose» | Las líneas «•» se descartaban | Los modos son parte de la habilidad (§4.3) |
| Filas de dados y tamaños de nivel contados como habilidades | Una línea = una habilidad | Continuaciones (§4.3) |
| Hechizos clasificados como habilidad estática | Se usaba el tipo de la cara frontal para todo el texto | Separador entre caras (§3.5) |
| `Escape` o `Boast` no aparecían nunca | Costes con comas y prefijo «Palabra — » no reconocidos | §4.3 |
| «This creature can't…» afectaba a «otros permanentes» | Expresión regular demasiado amplia | Se excluyen `this`, `enchanted` y `equipped` |
| Z3 no termina de traducir los modelos | `[a..b]` exponencial en el plugin flamapy-z3 | Traducción propia con `AtLeast`/`AtMost` (§5.6) |
| Espacios inflados por cartas con el máximo de todo | `[a..b]` limita cada grupo, no la carta | Límites de habilidades y patrones por carta (§5.8) |
| UNH admitía un millón de costes | Dos cartas extremas superan el 1 % de Tukey en un set pequeño | Criterio del hueco si Tukey no separa nada (§5.5) |
| Cartas de aventura y *preparation* rechazadas | Coste unido de las dos partes, mana value de una | Coste de la cara frontal salvo en *split* (§3.5) |
| Mana value opcional por las cartas reversibles | Su `cmc` solo viene en las caras | Se toma el de la cara frontal (§3.5) |
| El modelo global perdía las mitades | La fusión no trataba `half_values` | Unión de `half_values` (§5.11) |
| Los outliers no reducían el espacio | Se modelaban como el intervalo entre sus extremos | Lista de valores observados (§5.5) |
| Alpha admitía cartas con lealtad | Huecos de la plantilla sin usar conservados | Se eliminan (§5.1) |
| Cobertura optimista | Features numéricas no listadas quedaban libres | Configuración cerrada también para numéricas (§6) |
| Resultado dependiente de la semilla de hash | Reemplazo del nombre de la carta en orden de `set` | Nombre más largo primero y orden fijo |
| «Enters as a copy» rechazaba cartas válidas | Sufijo de colisión ambiguo entre grupos | Prefijo fijo por grupo de patrones |
| Cartas sin ese símbolo rechazadas en el global | Componente omitido (siempre 0) tratado como no observado | Ausencia = 0 al fusionar (§5.11) |
| Validador y Fase 2 discrepaban en los símbolos de maná | Heurística propia del validador | Mismo analizador de coste |
| Cartas partidas con un componente «Other» | `//` contado como símbolo | Separador ignorado |
| Cartas «Tribal/Summon» sin tipo | Tipos antiguos no mapeados | Alias a los tipos actuales |
| Subtipos de varias palabras no seleccionados | El validador leía `subtypes` partido por espacios | Se leen de la línea de tipos, voraz |
| JSON de expansiones vacías ilegible | `compact` eliminaba `variation_points` | Clave obligatoria conservada |
| `KeyError: download_uri` y 746 errores iguales | Scryfall pasó a `jsonl_download_uri` y la descarga se hacía dentro del bucle | Ambos enlaces, error informativo, descarga antes del bucle |
| Gráficas por expansión ilegibles | Dominadas por el tamaño de la expansión | Evolución acumulada |
| `matplotlib` no figuraba en `requirements.txt` | Olvido | Añadido |

---

## 10. Limitaciones y trabajo futuro

### 10.1 El hueco entre el modelo y lo observado

El espacio admitido sigue siendo muchos órdenes de magnitud mayor que el observado. Es en parte
deseable (el modelo generaliza), pero hay **palancas pendientes** para acotarlo mejor:

1. **Más dependencias de la CR** (habilidades de hechizo solo en Instant/Sorcery, `Equip`⇒Equipment,
   `Enchant`⇒Aura…), extraíbles del texto de las reglas 702.
2. **Restricciones minadas** con validación temporal (minar con ≤ t y comprobar en t+1) para
   controlar el sobreajuste.
3. **Escalera de modelos** (estructural / cardinalidades / reglas / minado) con la razón
   observado/modelo de cada nivel.
4. **Grupos opcionales con cota inferior 0** (`Supertypes`, subtipos compartidos): «grupo ausente» y
   «grupo presente y vacío» se cuentan como dos configuraciones. El efecto es pequeño (menos de un
   factor 1,5 en total).

### 10.2 Otras limitaciones

* El vocabulario depende de la versión fijada de las reglas (§4.4).
* La cara trasera de las cartas multicara no se modela como tipo (§3.5).
* La validación comprueba estructura, rangos y restricciones, no el vocabulario: un subtipo que no
  está en la taxonomía no tiene feature y se ignora (lo mide la auditoría, §4.4).
* Contar el espacio *con* restricciones transversales (#SAT con enteros) sigue abierto.
* Los scripts `main_*.py` de la raíz son herramientas de inspección heredadas, sin pruebas.
