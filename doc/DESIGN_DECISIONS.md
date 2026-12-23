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
o, si faltan, los de la **cara frontal**; el texto Oracle une todas las caras y `type_line_full`
conserva la línea completa. Limitación: el tipo de la cara trasera no se modela como tipo de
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
* Un patrón no reconocido cae en `Other …` (el 8,0 % de las líneas de habilidad en el conjunto de los 746
  sets; entre el 3,6 % y el 10,9 % según el año): preferible a descartar la línea, y es medible (auditoría, §4.4).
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
  (IQR = 0): dejaría «create 200 tokens» en un rango `1..200`. La habilidad sigue siendo concreta y
  no cuenta como punto de variación en la Fase 4.

### 5.6 Cardinalidades exactas

Los grupos multivalor usan la cardinalidad **observada** `[a..b]` (mínimo y máximo de valores en
una misma carta), sea cual sea su tamaño. Un grupo `or` admitiría cartas con todos los subtipos o
todas las palabras clave a la vez.

Las versiones antiguas de flamapy-z3 traducían `[a..b]` en tiempo **exponencial** (12 hijos ≈ 30 s,
24 no terminaba) y obligaban a relajar a `or` los grupos de más de 6 hijos, lo que inflaba el
espacio en cientos de órdenes de magnitud. La versión instalada lo hace en ~0,01 s con 64 hijos
(`scripts/benchmark_cardinality_groups.py`), así que la relajación está **desactivada**
(`RELAX_LARGE_GROUPS = False` en `variation_points/cardinality.py`). El interruptor se conserva para
quien use una versión antigua; en ese caso la cota original queda en `observed_cardinality`.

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
| color / indicador / símbolo coloreado ⇒ identidad de color | 903.4, 204 | no a la inversa (la identidad depende del texto) |
| Loyalty ⇔ Planeswalker | 209.1, 306.5 | «solo los planeswalkers tienen lealtad» |
| Battle ⇔ Defense | 210.1, 310.4 | |
| Vanguard ⇒ Hand/Life Modifier y viceversa | 211.1, 212.1 | |
| `Spell subtypes` ⇒ Instant ∨ Sorcery; `Creature subtypes` ⇒ Creature ∨ Kindred | 205.3k/m | |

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
muestra global de 438 cartas y el mismo resultado. En los otros 600 sets se comprobaron 2 121 (hasta 4 por set) y se rechazaron 3, de sets
humorísticos o promocionales con líneas de tipo no estándar (*Atinlay Igpay*, *Byode, Inverse Sun*,
*capital offense*). En ese conjunto hay 63 impresiones sin tipo de carta reconocible (sobre todo
Stickers).

---

## 7. Fase 4: análisis

### 7.1 Qué se mide

1. **Espacio del modelo**: número exacto de configuraciones permitidas por la estructura en
   árbol y los dominios numéricos. Programación dinámica sobre el árbol con enteros grandes: el
   número de formas de elegir k hijos es un polinomio simétrico elemental ponderado por el
   tamaño de cada subárbol. Es una **cota superior**: contar con las restricciones transversales
   es #SAT sobre enteros, intratable aquí.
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

### 7.3 Papel del plugin Z3 en el recuento

`Z3ConfigurationsNumber` *enumera* soluciones (~200/s): solo cuenta espacios pequeños. Se usa
(a) para contar cada punto pequeño **con** sus restricciones internas, (b) para verificar el
contador estructural (coincide exactamente en todos los casos medidos) y (c) para toda la validez
(§6). El espacio completo (~10^126 en `core` + `expansion`, ~10^142 con el catálogo completo) solo admite el contador estructural.

### 7.4 Preguntas de investigación

Las figuras y la web se organizan por las preguntas del artículo. `research_questions.py` es la
fuente única: enunciado, gráficas de cada pregunta y respuesta breve, **calculada** con los
datos (al regenerar no quedan cifras antiguas en el texto).

| Pregunta | Qué se representa | Por qué |
|----------|-------------------|---------|
| RQ1 Complejidad | Espacio por característica y un nivel por debajo, features por característica, tamaño frente a espacio | Separa *muchas features* de *muchas configuraciones*: los subtipos son numerosos, pero el espacio lo domina el texto de reglas |
| RQ2 Realización | Modelado frente a realizado por punto, cartas por configuración, tamaño de las configuraciones, uso de cada feature, repeticiones | El porcentaje global es casi cero y no dice nada por sí solo; lo informativo es cómo se reparten las cartas |
| RQ3 Evolución | Espacio acumulado y realizado, proporción, tamaño del modelo acumulado, novedad y complejidad por carta | Lo acumulado no depende del tamaño de cada expansión (§7.1) |
| RQ4 Analizabilidad | Tiempo de cada análisis, escalado con el tamaño del modelo y con la enumeración | Distingue lo que Z3 resuelve de lo que solo admite el recuento estructural |
| RQ5 Generalidad | Los dos estudios frente a frente, y complejidad por tipo de set | Mismas medidas y mismo código, solo cambia el alcance |

**Reparto del espacio.** Como el espacio es un producto de los puntos de variación, su exponente
es la suma de los exponentes: el "70 % del exponente" de un punto es su parte en esa suma.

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

Más de 350 pruebas unitarias y de integración. La Fase 1 se prueba con respuestas simuladas
(formas documentadas de la API); el pipeline completo se probó de extremo a extremo con datos
sintéticos de Scryfall, lo que destapó errores reales (§9).

---

## 9. Errores encontrados y corregidos

| Síntoma | Causa | Corrección |
|---------|-------|------------|
| Z3 no terminaba con el tipo de carta | `[a..b]` exponencial en versiones antiguas de flamapy-z3 | Relajación a `or`, ya desactivada con la versión actual (§5.6) |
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

1. **Contador consciente de las restricciones** (p. ej. coste de maná acotado por `Mana Value`),
   por componentes conectados.
2. **Más dependencias de la CR** (habilidades de hechizo solo en Instant/Sorcery, `Equip`⇒Equipment,
   `Enchant`⇒Aura…), extraíbles del texto de las reglas 702.
3. **Restricciones minadas** con validación temporal (minar con ≤ t y comprobar en t+1) para
   controlar el sobreajuste.
4. **Escalera de modelos** (estructural / cardinalidades / reglas / minado) con la razón
   observado/modelo de cada nivel.
5. **Grupos opcionales con cota inferior 0** (`Supertypes`, subtipos compartidos): «grupo ausente» y
   «grupo presente y vacío» se cuentan como dos configuraciones. El efecto es pequeño (menos de un
   factor 1,5 en total).

### 10.2 Otras limitaciones

* El vocabulario depende de la versión fijada de las reglas (§4.4).
* La cara trasera de las cartas multicara no se modela como tipo (§3.5).
* La validación comprueba estructura, rangos y restricciones, no el vocabulario: un subtipo que no
  está en la taxonomía no tiene feature y se ignora (lo mide la auditoría, §4.4).
* Contar el espacio *con* restricciones transversales (#SAT con enteros) sigue abierto.
* Los scripts `main_*.py` de la raíz son herramientas de inspección heredadas, sin pruebas.
