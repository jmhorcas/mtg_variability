# Decisiones de diseño y su justificación

Este documento recoge **qué se decidió y por qué**, incluidos los problemas
que los datos reales (773 expansiones, ~79 000 cartas) destaparon.

## 1. Principio rector: abstracción, no ingeniería inversa

El feature model de una expansión debe:

1. **contener** todas las configuraciones observadas,
2. **poder** contener otras que no existan en ninguna carta,
3. **excluir** combinaciones sin sentido según las Comprehensive Rules (CR),
4. ser **lo bastante compacto** para Z3.

Consecuencias directas: se relajan restricciones que dejarían cartas reales
fuera (§4.6, §4.8) y se aceptan restricciones de reglas aunque no las "vea" el
dato. Esto se *mide*: `--validate` comprueba (1) con Z3 (§6).

Solo se modela variabilidad **funcional** (afecta al juego). Representación
(borde, marca de agua) y coleccionismo (rareza, número) existen como categorías
en Fase 2 pero se podan por defecto (`--include-categories` las reincorpora);
el nombre de la carta no se modela (variabilidad infinita).

## 2. Arquitectura y patrones

| Necesidad | Patrón | Dónde |
|-----------|--------|-------|
| Añadir un tipo de extractor sin tocar el resto | Strategy + Registry | `variability/extractors/` |
| Un constructor por tipo de punto de variación | Strategy (`supports/build`) | `feature_model/variation_points/` |
| Plantilla + sustitución de huecos | Template Method (builder) | `feature_model/builder.py` |
| Restricciones derivadas de las reglas | Strategy (`ConstraintRule`) | `constraints/rules.py` |
| Política de outliers intercambiable | Strategy | `feature_model/outliers.py` |
| Inferir `rule` de una feature | Chain of Responsibility | `documentation.py` |
| Patrones de texto como datos | Open/Closed | `text_rules/patterns.py` |

Las fases son independientes: cada una lee ficheros y escribe ficheros. El
clasificador de texto y los nombres (`naming.py`) son una única fuente de
verdad compartida por Fase 2, Fase 3 y la validación.

## 2b. Fase 1: Scryfall en lugar de mtgsdk

`mtgsdk` está abandonada (y no lo señalé antes: debí revisar la dependencia de
la Fase 1 en cuanto la leí). Fase 1 es hexagonal (`CardDataProvider`), así que
Scryfall es un adaptador nuevo y el resto del pipeline no cambia.

- **Bulk por defecto.** La documentación de Scryfall pide los ficheros *bulk*
  para ingestas grandes (se regeneran a diario y se sirven desde
  `*.scryfall.io`, sin límite de peticiones). `default_cards` (~0,5 GB) se
  descarga una vez, se lee **en streaming** (`iter_json_array`, no cabe en memoria
  cómodamente) y se parte en un `.jsonl` por set. El modo API
  (`--source api`) existe para quien no quiera el fichero grande.
- **Formato del bulk.** Scryfall publica ahora los ficheros como JSON Lines
  (`jsonl_download_uri`, una carta por línea) y el objeto ya no trae
  `download_uri`; se detectó con una ejecución real (el primer intento fallaba
  con `KeyError`). El cliente acepta ambos enlaces (prefiere JSONL), detecta el
  formato por el contenido (línea JSON o array) y descomprime gzip si procede, y
  el error enumera las claves recibidas si la API vuelve a cambiar.
- **Cortesía y límites** (rate-limits oficiales): `User-Agent` descriptivo +
  `Accept` obligatorios (los genéricos se bloquean), `/cards/search` ≤ 2
  peticiones/s, resto ≤ 10/s, espera de 30 s ante HTTP 429, reintentos con
  espera exponencial en 5xx. Los retardos por debajo de lo permitido se
  rechazan al configurar.
- **Una fila por impresión** (`unique=prints`, `include_variations`), no por carta
  Oracle: es el mismo criterio que el dataset anterior (una fila por carta de
  cada expansión) y lo que necesitan las métricas por expansión.
- **Qué es una carta de juego.** Se excluyen tokens, emblemas y *art series*
  (no son cartas de mazo) y los sets `token`/`memorabilia`; se conservan planos,
  esquemas y vanguards (tipos de la CR) y las cartas solo digitales. Todo es
  configurable.
- **Cartas multicara.** Scryfall las modela como un objeto con `card_faces`, con
  coste, texto y F/R por cara. Se conserva una fila por carta: `type`,
  `mana_cost`, F/R y colores son los de la carta o, si faltan, los de la **cara
  frontal** (las cartas partidas traen el coste combinado `{1}{R} // {1}{U}` y el
  `cmc` total); el texto Oracle une todas las caras. `type_line_full` conserva la
  línea completa. Limitación: el tipo de la cara trasera no se modela como tipo
  de la carta.
- **Mismo esquema de columnas.** Los nombres que consume la Fase 2 no cambian;
  se añaden `keywords`, `oracle_id`, `type_line_full`, `set_type`...
  `keywords` permitirá comparar el clasificador de texto con la lista de
  palabras clave de Scryfall (no se usa todavía).
- **Orden.** Por fecha de salida y, a igualdad, por código: determinista. Los
  ficheros llevan el prefijo `0001-`, `0002-`... (ver §7).
- **Protección contra mezclar fuentes.** Si `data/cards` tiene CSV sin la columna
  `oracle_id`, la Fase 1 se niega a continuar (saltaría sets "ya descargados" con
  otra lista, orden y columnas); `--clean` mueve lo antiguo a
  `data/backup_previous_source/`. Las Fases 2 y 3 borran los ficheros obsoletos
  cuando reconstruyen todo, para no cargar JSON/UVL de expansiones que ya no existen.

**Qué cambia en los resultados.** El texto es el Oracle *actual* (la plantilla de
reglas moderna: «enters» en vez de «comes into play», mejor para el clasificador),
los valores de `layout` son los de Scryfall (`normal`, `split`, `transform`,
`modal_dfc`, `adventure`...), `rarity` se normaliza a `Common`, `Uncommon`, `Rare`,
`Mythic`, y el catálogo de sets (≈900) difiere del de mtgsdk. Hay que regenerar
las Fases 2-4.

**Errores que destapó la prueba de humo con datos de Scryfall de ejemplo** (los
tres ya corregidos y con test): (1) el coste combinado de las cartas partidas
(`//`) se contaba como un símbolo desconocido; (2) el validador clasificaba los
símbolos de maná con una heurística propia distinta de la de Fase 2 (ahora usa el
mismo analizador); (3) la **fusión** global trataba un componente del coste
omitido por valer siempre 0 como «no observado» y heredaba el rango 1..1 de otra
expansión (ahora ausencia = 0 constante en la fusión). Los subtipos de varias
palabras («Time Lord») se leen ya de la línea de tipos, no de la columna `subtypes`.

## 3. Fase 2 (extracción)

- **Coste de maná vacío = "sin coste"**, no `{0}` (CR 202.1b). Cuenta como
  observación ausente, de modo que `Mana Cost` es opcional.
- **Componentes de coste constantes**: solo se descartan los siempre-cero. Uno
  constante y no nulo (todas las cartas cuestan `{1}`) se conserva; si no, el
  mana value no cuadra con el coste. Igual para P/T constante.
- **Layout** se emite aunque sea constante (`keep_constant`): el dominio
  observado debe existir en el modelo.
- **Mitades** (`2.5`, `.5`, mana value 0.5): se guardan como parte entera más
  `half_values: true` (§4.4). Nunca como reales.
- **Tipos antiguos** (`legacy_types.py`): Tribal→Kindred (CR 308),
  Summon→Creature, Interrupt→Instant; si no, la carta se queda sin tipo.
- **JSON compacto**: se omiten vacíos y nulos, pero `variation_points` se
  conserva siempre (los lectores lo exigen).
- **Colores**: hay expansiones con `B` y otras con `Black`; se normalizan en
  Fase 3.

### Reglas textuales (`text_rules/`)

Cada línea del texto se clasifica con expresiones regulares y catálogos
ordenados (CR 113.3): palabras clave, palabras de habilidad, disparadas,
activadas (incl. lealtad), de reemplazo, estáticas y habilidades de hechizo.
Para cada una se extraen variantes: condición de disparo, coste de
activación, efectos (los nombres de acciones salen de CR 701), patrón estático.

- La lista de **palabras clave** se lee de la CR (702), no está escrita a mano.
- Se elimina el texto recordatorio `(...)` y se sustituye el nombre de la
  carta por `~` (**más largo primero**: con nombres con coma el orden de un
  `set` hacía el resultado dependiente de la semilla de hash; corregido).
- Cada categoría es opcional si alguna carta carece de ella, y lleva un
  contador entero y grupos multivalor de patrones.
- Una línea sin patrón cae en `Other trigger/effect/static`. Se estimó en torno
  al 3-4 % de las líneas de habilidad (cola larga de Un-sets y planares).
  Ampliar `patterns.py` es el camino de mejora.

## 4. Fase 3 (feature models)

1. **La plantilla manda en obligatorio/opcional; el dato solo relaja.** Un
   hueco obligatorio pasa a opcional si alguna carta carece de él, pero nunca
   se endurece uno opcional (preserva el punto 1 del principio rector).
2. **`gameplay` y `rule`/`doc`**. Los puntos principales de la plantilla llevan
   `gameplay true/false`. `doc` es el extracto oficial de la regla indicada en
   `rule` (parser en `rules/`), cortado en límite de frase; las reglas
   introductorias ("hay cuatro categorías:") añaden sus subreglas. Los
   apóstrofos se sustituyen por `’` para no romper cadenas UVL. Las hojas que
   comparten regla con su grupo (subtipos, colores) no repiten el `doc`.
3. **Nombres únicos y legibles** (UVL exige nombres globales): `Color White` /
   `Color Identity White`, `White Mana`. Todos los patrones de texto llevan un
   prefijo fijo por grupo (`Trigger Attacks`, `Cost Tap this permanent`,
   `Triggered Destroy`, `Activated Destroy`, `Static Conditional`,
   `Replacement Instead`, `Spell Destroy`), de modo que son únicos *por
   construcción*. (Antes se resolvían colisiones con un sufijo; fue un error:
   "Enters as a copy" existe como patrón estático y de reemplazo y el
   validador elegía la feature equivocada.) Los subtipos con colisión usan
   ` (Creature)` y las palabras clave ` (Ability)`. El builder valida unicidad.
4. **P/T y mitades.** `Power value` es un Integer con una feature hija opcional
   `Power value Half`. Los valores simbólicos son **alternativas** del Integer
   (`Star`, `1 Plus Star`, `7 Minus Star`, `Star Squared`, `Infinity`...) con el
   valor original en el atributo `value`. Un real haría explotar el espacio.
5. **Cotas condicionadas a la selección.** `F => (F>=a & F<=b)`: un Integer
   deseleccionado (alternativa, padre opcional) toma 0 en Z3 y violaría una
   cota mínima positiva (p. ej. `Toughness *` con mínimo 1).
6. **Cardinalidades y Z3.** La traducción de `[a..b]` en flamapy-z3 2.9 es
   exponencial en el nº de hijos (6≈0,1 s, 8≈1 s, 12≈30 s, 24 no termina), y
   `[2..30]` es igual de caro que `[1..2]`. Los grupos de más de 6 hijos pasan a
   `or` (cotas 1..n), guardando el original en `observed_cardinality`. Es una
   relajación sana (acepta más). Migración a flamapy 3.0 documentada en
   `cardinality.py` (`RELAX_LARGE_GROUPS`) y medible con
   `scripts/benchmark_cardinality_groups.py`.
7. **Outliers aparte.** Valla de Tukey (k=3) sobre la distribución ponderada
   por cartas; solo se acepta si los extremos suman ≤1 % de las observaciones;
   con IQR=0 no se detecta nada (evita marcar como extremo el maná incoloro). El
   resultado es una alternativa `F Standard | F Outlier` cuyos rangos no se
   solapan. Parámetros: `--outlier-k`, `--no-outliers`.
8. **Restricciones derivadas** (cada una solo se emite si existen las features):
   - *Mana value*: `Mana Cost => MV >= suma(componentes exactos)` (CR 202.3);
     la igualdad solo en layout `normal` y sin símbolos compuestos (los híbridos
     pueden valer más; en cartas partidas el dato incluye la otra cara). Sin
     coste, `MV = 0` solo en layout `normal` (las caras meld/transform llevan el
     coste en la otra cara). X cuenta 0.
   - *P/T*: `Creature => PowerToughness` y `PowerToughness => Creature | Vehicle
     | Spacecraft` (CR 208).
   - *Tierras sin coste* (202.1b); *Basic => Land* (205.4).
   - *Identidad de color*: color, indicador de color o símbolo coloreado del
     coste implican la identidad (903.4); no a la inversa.
   - *Subtipos compartidos*: tipos de hechizo ↔ Instant|Sorcery (205.3k);
     subtipos de criatura ↔ Creature|Kindred (205.3m). Esos grupos cuelgan del
     Type Line, siempre opcionales.
9. **Puntos sin información** (todo ausente) y expansiones sin supertipos o
   sin P/T dejan el hueco de la plantilla intacto en vez de fallar.
10. **Modelo global**: unión de las especificaciones (variantes y puntos por
    nombre, cotas ensanchadas, contadores sumados, `occurrences` = máximo para
    no inflar reimpresiones).

## 5. Observaciones sobre flamapy/Z3

- `Z3SatisfiableConfiguration` trata las features **no listadas** como libres:
  para validar, hay que dar explícitamente `False` a todas las booleanas.
- Un Integer deseleccionado vale 0.
- Un resultado `unknown` se interpreta como "no satisfacible".
- Con flamapy 2.6 el writer no entrecomilla nombres en restricciones; con la
  versión fijada (2.9.0.dev0) sí. Se usa `requirements.txt` tal cual.

## 6. Validación

`feature_model/validation.py` codifica cada carta (tipos, colores, coste,
mana value, P/T, reglas textuales) como configuración de mundo cerrado y
pregunta a Z3 si el modelo la acepta. Todo se hace con el plugin Z3 de flamapy
(`Z3Satisfiable`, `Z3SatisfiableConfiguration`) y los resultados se guardan en
`data/reports/phase3_validation.csv` (también alimentan la Fase 4). Última
pasada completa tras todos los cambios: **773/773 modelos satisfacibles**;
5 419 de 5 420 cartas muestreadas (10 por expansión) aceptadas por su modelo, y
605 de 610 (la primera carta de cada expansión) por el modelo global
(traducido a Z3 una sola vez). Los fallos tienen una única causa: cartas sin
ningún tipo de carta reconocible. En todo el dataset son **56 de 79 446
(0,07 %)**: 48 hojas de *Stickers* (SUNF), 6 cartas *Hero* de Theros Hero's
Path, un *Universewalker* promocional y *Atinlay Igpay* (UNH, "Eaturecray" en
pig latin). No son tipos de la CR, así que la taxonomía no los incluye; se
documentan en vez de ensuciar el modelo. (El caso de *Hypnotic Sprite // Mesmeric
Glare* de una pasada anterior no se reprodujo.)

## 7. Compatibilidad del UVL, orden de ficheros e informes

- **UVL en ASCII puro.** Probando el lexer de UVL: dentro de un nombre entre
  comillas solo fallan `"` y `.`; dentro de una cadena `'...'` solo `'`; un
  identificador sin comillas solo admite letras, dígitos y `_`. Además hay
  lectores que abren el fichero con la codificación del sistema (cp1252 ni
  siquiera puede *escribir* `∞`). Por eso `uvl_text.py` transliteró: comillas y
  apóstrofos tipográficos fuera, `–`/`—`→`-`, `²`→`^2`, `∞`→`infinity`, tildes
  eliminadas, y los nombres de feature sin `"` ni `.`. El escritor
  comprueba que el fichero resultante es ASCII y `--verify-read` lo relee con
  `UVLReader` (y falla ante cualquier mensaje del lexer).
- **Relaciones compactas** (`set_compact_relations(True)`) por defecto
  (`--no-compact` para desactivar): menos bloques `mandatory` repetidos.
- **`doc`/`rule` opcionales**: `--no-doc` y `--no-rule` (esta última también
  elimina `doc`, que se deriva de `rule`). `gameplay` nunca se elimina.
- **Orden de expansiones**: Fase 1 numera los CSV (`0001-LEA-...`); Fases 2 y 3
  conservan ese índice como prefijo (`0001-LEA.json`, `0001-LEA.uvl`) y los
  lectores aceptan también ficheros sin prefijo. El modelo global es
  `ALL_EXPANSIONS.uvl`.
- **Tiempos**: `TimingReport` (sobre `utils.Timer`) guarda una fila por paso y
  expansión en `data/reports/phaseN_timings.csv`.

## 8. Fase 4: análisis

**Cifras y notación.** El tamaño del espacio es siempre un **entero exacto**
(`model_space`, con cientos de dígitos), acompañado de su forma `a x 10^b`
(`model_space_sci`) y de `log10`. Nunca se usan floats ni escalas implícitas.
Las gráficas dibujan los números enormes por su exponente y rotulan los ejes
como potencias de 10; la web y `phase4_plots.py --yscale` permiten alternar
log10/lineal (lineal solo cuando los valores caben en un float, <10^300).
Porcentajes: (1) del espacio del modelo que se observa (`a x 10^b %`; ~10^-394 %
en el global, por construcción), (2) de features del modelo usadas por alguna
carta, (3) de cartas validadas que el modelo acepta (Z3), y por punto de
variación el porcentaje observado de su propio espacio.

**Eje X.** Las gráficas de evolución usan el **año de lanzamiento** (marcas
cada 5 años desde el primero y el último: 1993, 1998, ..., 2024); también hay
modo "orden de la Fase 1". **Cabeceras**: todas las columnas tienen nombre
descriptivo (`distinct_configurations_observed`, `indistinguishable_cards_pct`,
`cumulative_model_space_log10`...) y `data_dictionary.csv` explica cada una;
cada gráfica lleva su explicación (`chart_descriptions.json`, fuente única de
la web y de las figuras).

**Papel del plugin Z3 en el recuento.** `Z3ConfigurationsNumber` *enumera*
las soluciones (~200/s), por lo que solo cuenta espacios pequeños; medido: 8, 100
y 16 800 configuraciones coinciden exactamente con el contador estructural. Se
usa para (a) contar cada punto de variación pequeño **incluyendo sus
restricciones internas** (`model_space_with_constraints_z3`), (b) verificar el
contador (`z3_matches_structural`, 13 de 13 puntos coinciden) y (c) toda la
validez (§6). El modelo completo (10^400) solo admite el contador estructural.

**Puntos de variación.** `variation_points.csv` analiza los 34 nodos con
hijos hasta profundidad 3 (Type Line y sus grupos, Mana Cost, P/T y cada
categoría de Text Rules con sus patrones): espacio del punto, configuraciones
distintas observadas (la carta proyectada sobre el punto), % observado, % de
cartas que lo usan y evolución acumulada por expansión.

**Qué se mide y por qué.**

1. *Espacio del modelo*: nº exacto de configuraciones permitidas por la
   estructura en árbol y los dominios numéricos (DP sobre el árbol con enteros
   grandes; el número de formas de elegir k hijos es un polinomio simétrico
   elemental ponderado por el tamaño de cada subárbol). Es una **cota
   superior**: contar con restricciones transversales es #SAT sobre enteros y
   no es tratable. Sirve para comparar modelos y para ver *dónde* vive la
   complejidad (`contributions.csv`).
2. *Espacio observado*: cada carta se codifica como configuración del modelo
   **global** (mismo vocabulario en todas las expansiones) y se cuentan las
   configuraciones **distintas**. Las cartas que el modelo no distingue (todas
   las Plains) cuentan una vez; `duplicate_ratio` y `max_multiplicity` lo
   cuantifican. Así observado y modelo se comparan en la misma unidad.
3. *Evolución*: la comparación por expansión está dominada por el tamaño de
   la expansión (los promocionales hunden o disparan la gráfica). La medida
   significativa es **acumulada**: modelo construido con la unión de las
   expansiones 1..k (fusión incremental de especificaciones) frente a las
   configuraciones distintas observadas en 1..k (`cum_*`, `--cumulative-step`).
4. *Complejidad de carta*: nº de features seleccionadas, de habilidades y de
   palabras clave por carta (media, mediana, p90).

Con los datos actuales: 79 446 cartas, 28 717 nombres distintos y 27 053
configuraciones distintas; el modelo global tiene un espacio estructural de
~10^400 frente a ~10^4,4 observado. Casi todo (~10^248) viene de `Text Rules`,
porque los patrones y subtipos se modelan como grupos `or` independientes
(sección 4.6): el hueco no es un error, es la holgura de la abstracción, y es
exactamente lo que se reducirá con grupos de cardinalidad exactos (flamapy 3.0)
y más restricciones.

**Gráficas.** `phase4_plots.py` (matplotlib, SVG/PDF vectoriales) y la web
dibujan: espacio modelo vs observado (acumulado), crecimiento del modelo,
configuraciones nuevas por expansión y acumuladas, ratio de duplicados,
complejidad de carta, y reparto de la complejidad por feature. Recomendación:
matplotlib para explorar (ya hecho) y, para el artículo, redibujar con
**PGFPlots** leyendo los mismos CSV (tipografía de LaTeX, sin pasos
intermedios); R/ggplot2 solo si ya lo usáis en el grupo. Otras gráficas
útiles: línea temporal de aparición de features por grupo
(`feature_first_seen.csv`), curva de rendimientos decrecientes de nuevas
configuraciones, y un diagrama de la fracción de features del modelo usada por
las cartas (`model_features_used_ratio`).

## 9. Aplicación web

`build_site.py` genera `site/`, una web **estática y sin dependencias** (sin
CDN ni servidor; funciona abriendo `index.html` o con `python -m http.server`).
Datos en `site/data/*.js` (los árboles se cargan bajo demanda); gráficos SVG
propios con botones **SVG** (descarga) y **PDF** (diálogo de impresión del
navegador), un botón por gráfica para **alternar eje log10/lineal** y, bajo cada
una, su explicación. Pestañas: *Overview* (cifras y porcentajes), *Evolution*
(años en el eje X u orden de la Fase 1), *Expansions* (tabla ordenable con
tooltips de cada columna), *Variation points* (barras modelo vs observado por
punto, tabla con el recuento Z3 y evolución del punto elegido), *Feature model*
(árbol plegable con búsqueda, filtro `gameplay`, `rule`/`doc`, restricciones y
métricas de la expansión) y *Glossary* (diccionario de datos). Se eligió
estática sobre Flask porque los datos son fijos, es reproducible y publicable
(p. ej. como material suplementario); si se quisieran consultas dinámicas, los
CSV de la Fase 4 pueden servirse desde Flask sin cambiar la parte de gráficos.

## 10. Limitaciones y trabajo futuro

- La validación es muestreada; `--validate` en el script recorre todas las
  cartas del CSV, pero es lenta (~10-40 ms/carta).
- Los patrones de texto cubren la gran mayoría pero no todo; el efecto concreto
  (objetivos, cantidades) se abstrae a categorías.
- `Colorless Mana` y similares casi constantes no tienen outliers por diseño.
- Los nombres `Standard/Outlier` solo existen en modelos con outliers.
- Con flamapy 3.0, cambiar `RELAX_LARGE_GROUPS` a `False` y repetir la
  validación.
- Contar el espacio *con* restricciones transversales (#SAT con enteros) sigue abierto; de momento se usa la cota estructural.
