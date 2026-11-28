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
   `Color Identity White`, `White Mana`, efectos con prefijo de categoría
   (`Triggered Destroy`, `Spell Destroy`), y sufijo ` (Ability)` o
   ` (Creature)` ante colisiones. El builder valida unicidad.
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
pregunta a Z3 si el modelo la acepta. Resultado de la última pasada completa
(muestra de hasta 60 cartas por expansión): **773/773 modelos satisfacibles;
23 536 de 23 539 cartas cubiertas**. Excepciones conocidas:

- UNH, *Atinlay Igpay*: tipo "Eaturecray" (broma en pig latin), sin tipo
  reconocible pero con P/T.
- UGL, *B.F.M.*: criatura con parte de tipo/P/T anómala.
- PMEI, *Hypnotic Sprite // Mesmeric Glare*: carta de aventura; no se llegó a
  aislar la causa (la misma carta aislada sí es aceptada).

## 7. Limitaciones y trabajo futuro

- La validación es muestreada; `--validate` en el script recorre todas las
  cartas del CSV, pero es lenta (~10-40 ms/carta).
- Los patrones de texto cubren la gran mayoría pero no todo; el efecto concreto
  (objetivos, cantidades) se abstrae a categorías.
- `Colorless Mana` y similares casi constantes no tienen outliers por diseño.
- Los nombres `Standard/Outlier` solo existen en modelos con outliers.
- Con flamapy 3.0, cambiar `RELAX_LARGE_GROUPS` a `False` y repetir la
  validación.
- Phase 4 (análisis de evolución y complejidad) sigue pendiente.
