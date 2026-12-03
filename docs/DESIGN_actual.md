# ESART — Lenguaje de diseño actual (extraído del código)

> **Qué es este documento:** una foto del sistema de diseño **tal como está implementado hoy** en
> `frontend/esart` (Angular 22 + Tailwind CSS 4), extraída del código el 2026-12-03. No es una
> propuesta: describe lo que existe, cuánto se usa y dónde se aparta de sus propios tokens.
>
> **Fuente de verdad de los tokens:** el bloque `@theme` de `frontend/esart/src/styles.css`
> (tomado del sistema institucional diseñado en Stitch). Las cifras de uso salen de contar las clases en
> los 116 archivos `.html`/`.ts` de `src/app` (sin pruebas).
>
> **Cobertura:** lectura estática del código. No se midieron estilos calculados en el navegador ni
> capturas; los contrastes se calcularon con la fórmula WCAG 2.1 a partir de los valores de los tokens.

---

## 1. Tema visual

**Institucional, sobrio, claro y legible: una herramienta administrativa militar.**

Interfaz clara sobre un fondo azul hielo muy tenue, con tarjetas blancas de borde fino y casi sin
sombras. La identidad la llevan el escudo de la Escuela, el azul institucional `#20a9d3` como acento y
el azul pizarra `#172638` como color de texto (no negro puro). La tipografía de títulos, Jost (geométrica),
contrasta con Radio Canada Big en el cuerpo. Los estados (APTO / NO APTO, aprobado, por vencer) son
protagonistas y siempre van con ícono y texto, no solo color. No hay modo oscuro: `index.html` fija
`scheme-light`.

---

## 2. Paleta de color

### 2.1 Institucionales (`@theme`)

| Token Tailwind | Valor | Rol | Usos* |
|---|---|---|---|
| `azul-pizarra` | `#172638` | Texto principal (también con opacidad /50–/80 para texto secundario), avatar, sidebar activo | 380 |
| `gris-bordes` | `#e2e8f0` | Bordes de tarjetas, inputs, tablas y divisores | 267 |
| `azul-institucional` | `#20a9d3` | Acento: botón primario, enlace, foco, ítem activo del menú, insignia "ESART" | 174 |
| `negro-institucional` | `#111111` | Títulos (`h1`, nombres) y fondo de los modales (`/40`) | 94 |
| `gris-claro` | `#f1f5f9` | Cabecera de tablas, hover del menú, fondos neutros | 43 |
| `azul-hielo` | `#eaf7fc` | Fondo de la app (`/40`–`/50`), ítem activo del menú | 31 |
| `azul-claro` | `#70cbe7` | Acentos puntuales (pocos usos) | 17 |
| `white` | `#ffffff` | Superficie de tarjetas, encabezado, sidebar | 217 |

\* Apariciones de la clase (bg/text/border/ring…) en `src/app`.

### 2.2 Estado (semánticos)

| Rol | Token | Valor | Texto sobre el color | Patrón de uso |
|---|---|---|---|---|
| Éxito / APTO / Aprobado | `success` | `#15803d` | `on-success` `#ffffff` | `bg-success/10 text-success border-success/30` |
| Error / NO APTO / Vencido | `error` | `#dc2626` | `on-error` `#ffffff` | `bg-error/10 text-error border-error/30` |
| Advertencia / Por vencer | `warning` | `#d97706` | `on-warning` `#2a2a2a` | `bg-warning/10 text-warning border-warning/40` |
| Información / En curso | `info` | `#0284c7` | `on-info` `#131313` | `bg-info/10 text-info border-info/30` |

El fondo de un estado es siempre su color al 10 % (a veces al 5 %), el borde al 30–40 % y el texto el
color pleno.

### 2.3 Colores fuera de los tokens

| Valor / clase | Dónde | Observación |
|---|---|---|
| `#1A8FB3` (hover) y `#167897` (activo) del botón primario | `inicio-sesion`, `verificar-artillero`, `habilitados`, `aviso-inactividad` | Variantes del azul institucional escritas a mano; deberían ser tokens (`azul-institucional-hover`, `-activo`). Muchos botones primarios **no** tienen hover. |
| `#22c55e`, `#16a34a`, `#052e16`, `#166534` | `styles.css` → `.esart-boton-verde` | Botón verde "Activar". Distinto del token `success`. |
| Rampa `#cde2fb` → `#0d366b` (7 pasos) | `panel-principal.ts` (`RAMPA_AZUL`) | Rampa secuencial del mapa de calor. Es intencional y está validada; es la única paleta de datos. |
| `slate-*`, `sky-*`, `emerald-*`, `blue-*`, `rose-*` (paleta por defecto de Tailwind, unos 100 usos) | `captcha`, `ventana-bloqueo`, `plataforma`, `instructores`, `plantillas-formatos` | Pantallas que no usan los tokens institucionales. |
| `#9b2226`, `#64748b`, `#ccc`, `#f6f8fb` | `unidades.ts` y otros sueltos | Restos aislados. |

### 2.4 Modo oscuro

No existe: `index.html` declara `scheme-light` y no hay ninguna variante `dark:` en `src/app`.

### 2.5 Contraste (WCAG 2.1, calculado con los valores de los tokens)

| Par | Contraste | AA texto normal (4,5) | AA texto grande / UI (3,0) |
|---|---|---|---|
| Blanco sobre `azul-institucional` (botón primario) | **2,74** | ❌ | ❌ |
| `azul-institucional` sobre blanco (enlaces, texto de acento) | **2,74** | ❌ | ❌ |
| `azul-institucional` sobre `azul-hielo` (ítem activo del menú) | **2,50** | ❌ | ❌ |
| Blanco sobre el hover `#1A8FB3` | 3,73 | ❌ | ✅ |
| `azul-pizarra` sobre blanco | 15,32 | ✅ | ✅ |
| `azul-pizarra/70` sobre blanco | 5,74 | ✅ | ✅ |
| `azul-pizarra/60` sobre blanco (134 usos) | 4,17 | ❌ | ✅ |
| `azul-pizarra/50` sobre blanco (14 usos) | 3,14 | ❌ | ✅ |
| `success` sobre `success/10` | 4,38 | ❌ por poco | ✅ |
| `error` sobre `error/10` | 4,13 | ❌ por poco | ✅ |
| `info` sobre `info/10` | 3,62 | ❌ | ✅ |
| `warning` sobre `warning/10` | **2,86** | ❌ | ❌ |
| Blanco sobre `error` | 4,83 | ✅ | ✅ |
| `#052e16` sobre `#22c55e` (botón verde) | 6,54 | ✅ | ✅ |

**Conclusión:** el azul institucional no sirve como fondo de texto blanco ni como color de texto
sobre blanco a los tamaños actuales (14 px, `text-label-lg`). Las insignias de advertencia tampoco
cumplen. Las insignias de éxito, error e información pasan como texto grande o negrita, pero no como
texto normal.

---

## 3. Tipografía

**Familias** (servidas desde `node_modules/@fontsource`, sin CDN):

| Rol | Familia | Pesos cargados (`angular.json`) |
|---|---|---|
| Display, títulos y headline (`font-display`, `font-headline`, `font-title`) | **Jost** | 400, 500, 600, 700 |
| Cuerpo y etiquetas (`font-body`, `font-label`; fuente por defecto del `body`) | **Radio Canada Big** | 400, 400 itálica, 600 |
| Código y cifras (`font-code`) | **Red Hat Mono** | 500 |

> ⚠️ Radio Canada Big no tiene cargados los pesos **500 ni 700**. Las clases `font-medium` (26 usos) y
> `font-bold` (122 usos) en texto de cuerpo hacen que el navegador **simule** el peso. En Jost sí están
> cargados.

**Escala** (`@theme`; tamaño / interlineado / peso). Es ad hoc, sin una razón constante entre pasos.

| Token | Tamaño | Interlineado | Peso | Rol | Usos |
|---|---|---|---|---|---|
| `display-lg` | 40 px | 48 | 700 (−0,5 px de tracking) | Portada / hero | 0 |
| `display-md` | 32 px | 40 | 700 | Cifras grandes | 1 |
| `headline-lg` | 28 px | 36 | 700 | — | 0 |
| `headline-md` | 22 px | 28 | 600 | **H1 de cada página** | 15 |
| `headline-sm` | 18 px | 24 | 600 | Subtítulos | 2 |
| `title-lg` | 16 px | 22 | 600 | Título de tarjeta / sección | 14 |
| `title-md` | 15 px | 20 | 600 | — | 1 |
| `body-lg` | 16 px | 24 | — | Texto destacado | 2 |
| `body-md` | 14 px | 20 | — | **Cuerpo por defecto, celdas, inputs** | 217 |
| `body-sm` | 12 px | 16 | — | Notas | 5 |
| `label-lg` | 14 px | 20 | 600 | Texto de botones | 84 |
| `label-md` | 12 px | 16 | 600 (+0,25 px) | Etiquetas de formulario, encabezados de tabla, insignias | 68 |
| `label-sm` | 11 px | 14 | 600 (+0,5 px) | Rótulos en mayúsculas ("MÓDULOS ESART") | 4 |
| `code-md` | 13 px | 18 | 500 | Cédulas, versión | 6 |

**Clases de tamaño fuera de la escala:** `text-xs` (217 usos, igual que `body-sm` pero sin
interlineado propio), `text-sm` (25), `text-lg`/`xl`/`2xl`/`3xl`/`4xl` (20) y tamaños fijos
`text-[10px]` (48), `text-[11px]` (25), `text-[9px]`. Los `text-[14|16|18|20|24px]` son en su mayoría
**tamaños de ícono** de Material Symbols, no de texto.

---

## 4. Componentes

### 4.1 Compartidos (`src/app/compartido`)

| Componente | Jerarquía | Propósito | Variantes |
|---|---|---|---|
| `esart-insignia-estado` | Primitivo | Píldora de estado con ícono + texto (APTO, NO APTO, Vigente, Por vencer, Vencido, Anulado, Sin registro, Aprobado, En curso) | `grande` (title-lg, ícono 20 px) / normal (label-md, ícono 14 px) |
| `esart-encabezado-institucional` | Componente | Encabezado de las pantallas públicas (escudo + nombre + "Jefatura de Educación y Doctrina • CEMIL"), `bg-white/80 backdrop-blur-sm` | — |
| `esart-pie-institucional` | Componente | Pie centrado `text-xs`, borde superior | — |
| `esart-menu-seguridad` | Componente | Menú de la "llave": estado del autenticador (TOTP) y cambio de contraseña | Según el estado: no configurado, pendiente, activo, revocado, bloqueado |
| `esart-aviso-inactividad` | Componente | Modal de sesión por vencer | — |
| `esart-en-construccion` | Plantilla | Pantalla de módulo aún no disponible | — |

### 4.2 Patrones repetidos en las páginas (no extraídos como componente)

| Patrón | Clases canónicas | Frecuencia | Notas |
|---|---|---|---|
| **Botón primario** | `inline-flex items-center gap-2 py-2 px-4 bg-azul-institucional text-white rounded-sm text-label-lg font-headline` | Alta | El hover (`#1A8FB3`) y el anillo de foco solo aparecen en unos pocos. Contraste insuficiente (ver §2.5). |
| **Botón secundario** | `py-2 px-4 border border-gris-bordes rounded-sm text-label-lg font-headline` (+ `hover:border-azul-institucional`) | Alta | |
| **Botón de tabla (acción de fila)** | `py-1 px-2 border border-gris-bordes rounded-sm text-xs font-semibold hover:border-azul-institucional` | Alta | Desactivar: `border-error/40 text-error hover:bg-error/5`. Activar: `.esart-boton-verde`. |
| **Botón de ícono** | `w-10 h-10 rounded-sm hover:bg-azul-hielo focus:ring-2 focus:ring-azul-institucional/40` | Media | Lleva `aria-label`. |
| **Input / select** | `w-full py-2 px-3 border border-gris-bordes rounded-sm text-body-md` | 32 | Plugin `@tailwindcss/forms`. El foco solo se declara en algunos: `focus:border-azul-institucional focus:ring-2 focus:ring-azul-institucional/20`. |
| **Etiqueta de campo** | `block font-headline text-label-md` + `space-y-1` | Alta | Etiqueta visible con `for`. |
| **Tarjeta / sección** | `bg-white rounded-xl border border-gris-bordes p-5 (space-y-4)` | Alta | Sin sombra. Versión con tabla: `overflow-hidden`. |
| **Tabla** | `w-full text-body-md`; `thead.bg-gris-claro`; `th py-2.5 px-4 text-label-md font-headline text-azul-pizarra/70`; filas `border-t border-gris-bordes/70` | 14 tablas | Envuelta en `overflow-x-auto`. Fila vacía con `colspan` y texto centrado. |
| **Alerta** | `p-3 bg-error/10 border border-error/40 rounded-lg flex items-start gap-2.5 text-body-md` + ícono `error`, `role="alert"` | 40 `alert` / 52 `status` | Versiones de éxito, información y advertencia con el mismo esqueleto. |
| **Modal** | Fondo `fixed inset-0 z-40 bg-negro-institucional/40 flex items-center justify-center p-4`; panel `bg-white rounded-2xl shadow-xl` | 7 (+ captcha) | `role="dialog"` (14). La ventana del captcha usa `bg-slate-950/55 backdrop-blur-sm z-[9999]` (fuera de la norma). |
| **Tarjeta de credencial** | `border-2 border-success/50 rounded-xl p-5` + campos `bg-gris-claro rounded-lg font-mono` con botón de copiar | 1 | Se muestra una sola vez. |
| **Cabecera de página** | `h1.font-headline font-bold text-headline-md text-negro-institucional` + `p.text-body-md text-azul-pizarra/70`; acción primaria a la derecha (`flex flex-wrap justify-between`) | En todas las páginas | |
| **Pestañas** | `role="tablist"` / `role="tab"` | Parámetros | |
| **Mapa de calor** | Celdas con `RAMPA_AZUL` y texto blanco u oscuro según el paso | Panel principal | |

### 4.3 Plantillas de página

| Plantilla | Dónde | Composición |
|---|---|---|
| **Armazón autenticado** | `paginas/plataforma` | Encabezado fijo blanco de 68 px (escudo, "ESCUELA DE ARTILLERÍA" + insignia ESART, píldora "Conectado • CEMIL", avatar con iniciales, menú de seguridad, botón "Cerrar sesión"). Sidebar de 256 px con los módulos que da la malla de permisos (ítem activo: `bg-azul-hielo text-azul-institucional border-l-[3px]`). Contenido en `max-w-[1440px] mx-auto p-4 md:p-6`. |
| **Pública / acceso** | `inicio-sesion`, `cambiar-contrasena`, `totp` | `esart-encabezado-institucional` + tarjeta central + pie. |
| **Lista con filtros** | Personal militar, Cursos, Instructores, Gestión de usuarios, Auditoría | Cabecera de página → tarjeta de filtros (`p-3 flex flex-wrap items-end gap-3`) → tarjeta con tabla → paginación. |
| **Detalle** | Detalle de curso, Verificar artillero | Cabecera con insignia de estado → tarjetas por sección. |
| **Panel** | Panel principal | Selector de año, cifras y mapa de calor. |
| **Formulario por pasos** | Nuevo usuario (cédula → datos → contraseña) | Pasos numerados dentro de una tarjeta. |

### 4.4 Estados

- **Deshabilitado:** casi siempre con opacidad, pero el valor varía (`disabled:opacity-50` 34 veces, `-70` 6, `-60` 4, `-40` 3, `-30` 2).
- **Cargando:** el texto del botón cambia ("Buscando…", "Cerrando…"). Solo hay un `animate-spin` y ningún esqueleto.
- **Vacío:** fila de tabla "No hay … que coincidan." o "Consultando…".
- **Foco:** `focus:ring-2 focus:ring-azul-institucional/40` en unos 20 controles. Muchos botones y enlaces **no declaran foco** y quedan con el contorno del navegador o sin él (13 `focus:outline-none`).
- **Hover:** sobre todo cambio de borde a `azul-institucional`. Falta en muchos botones primarios.

---

## 5. Diseño y espaciado

- **Unidad base:** 4 px (escala por defecto de Tailwind). Los valores más usados son `py-2` (8 px),
  `px-3` (12), `px-4` (16), `gap-2` (8), `p-3` (12), `p-5` (20) y `gap-3` (12).
- **Espaciados con nombre en `@theme` (sin uso todavía):** `gutter-xs` 4 · `gutter-sm` 8 ·
  `gutter-md` 16 · `gutter-lg` 24 · `gutter-xl` 32 · `section` 48 · `page-margin` 24.
- **Ritmo vertical de una página:** `space-y-4` (16 px) entre bloques y `space-y-1` entre etiqueta y campo.
- **Ancho del contenido:** máximo 1440 px. Los modales usan `max-w-md` o `max-w-lg`.
- **Rejilla:** CSS grid o flex por pantalla, sin rejilla global. Formularios en
  `grid-cols-1 md:grid-cols-3 gap-4` y credenciales en `sm:grid-cols-2`.

### Radios

| Clase | Valor | Usos | Uso típico |
|---|---|---|---|
| `rounded-sm` | 6 px | 165 | Botones, inputs, ítems del menú |
| `rounded-lg` | 12 px | 84 | Alertas, bloques internos |
| `rounded-xl` | 16 px | 66 | Tarjetas y secciones |
| `rounded-2xl` | 16 px (valor por defecto de Tailwind) | 45 | Modales y tarjetas destacadas. **Mide lo mismo que `xl`.** |
| `rounded-full` | — | 44 | Insignias, avatar, puntos |
| `rounded-md` 10 px, `rounded` 4 px, `rounded-xs` 4 px, `rounded-[4px]` | | 33 | Restos |

---

## 6. Profundidad

El diseño es casi plano: la separación la hacen los **bordes** `gris-bordes`, no las sombras.

| Nivel | Valor | Uso |
|---|---|---|
| 0 | Borde de 1 px `gris-bordes` | Tarjetas, tablas, inputs |
| 1 | `shadow-sm` (20 usos) / `shadow` (13) | Botón de acceso, tarjetas puntuales |
| 2 | `shadow-lg` / `shadow-md` (5) | Menús desplegables |
| 3 | `shadow-xl` (11) / `shadow-2xl` (2) | Modales |

**Capas (z-index):** sidebar móvil y su fondo en `z-20`, encabezado fijo en `z-30`, modales en `z-40`,
avisos superpuestos en `z-50` y el captcha en `z-[9999]` (fuera de la norma).

**Movimiento:** `--ease-state-change: cubic-bezier(0.4, 0, 0.2, 1)`, con duraciones de 150 y 200 ms
(`transition-colors`, `transition-transform` del sidebar). `styles.css` anula todas las transiciones con
`prefers-reduced-motion: reduce`.

---

## 7. Qué hacer y qué evitar (según lo observado)

### Hacer
- Usar **solo los tokens de `@theme`** (`azul-pizarra`, `gris-bordes`, `azul-institucional`, `success`…), nunca la paleta por defecto de Tailwind (`slate-*`, `sky-*`, `emerald-*`).
- Mostrar cada estado con **ícono + texto + color** (`esart-insignia-estado`), nunca solo con color.
- Separar las superficies con **borde `gris-bordes`** y `rounded-xl`; reservar la sombra para lo que flota (modales y menús).
- Poner etiqueta visible a cada campo (`label for` + `font-headline text-label-md`) y `role="alert"` o `role="status"` a los mensajes.
- Usar `text-body-md` para el cuerpo y las celdas, `text-label-md` para etiquetas y `text-headline-md` para el H1.

### Evitar
- Texto blanco sobre `azul-institucional` o texto `azul-institucional` sobre blanco a 14 px: **no cumple AA** (2,74:1).
- Hex escritos a mano (`hover:bg-[#1A8FB3]`, `#22c55e`). Si hace falta un color nuevo, se crea un token.
- `text-xs`, `text-[10px]` y `text-[11px]` para texto: usar `text-body-sm` o `text-label-sm`.
- `font-bold` o `font-medium` sobre Radio Canada Big (pesos no cargados): usar `font-semibold` o cargar el peso.
- Inventar una opacidad distinta para deshabilitado o un z-index fuera de la escala (`z-[9999]`).

---

## 8. Responsivo

- **Puntos de quiebre** (los de Tailwind por defecto): `sm` 640 · `md` 768 · `lg` 1024 · `xl` 1280.
  Usos: `md:` 46, `sm:` 31, `xl:` 16, `lg:` 7.
- **Debajo de `md`:** el sidebar se oculta fuera de la pantalla y se abre con un botón de menú
  (`aria-expanded`), sobre un fondo `bg-azul-pizarra/40`. El encabezado esconde el lema, el nombre del
  usuario y el texto de "Cerrar sesión" (deja solo el ícono).
- **Debajo de `lg`:** se oculta la píldora "Conectado • CEMIL".
- **Tablas:** se desplazan horizontalmente (`overflow-x-auto`); no se convierten en tarjetas en el celular.
- **Formularios:** una columna en el celular y 2 o 3 desde `sm`/`md`.

---

## 9. Guía para agentes

1. **Los tokens viven en `frontend/esart/src/styles.css` (`@theme`).** Todo color, tamaño de texto,
   radio y fuente sale de ahí. No uses la paleta de Tailwind (`slate`, `sky`, `blue`…) ni hex sueltos;
   si falta algo, agrega un token con nombre en español.
2. **El texto es `azul-pizarra`, no negro.** Lo secundario usa `azul-pizarra/70` (no bajes de /70 en
   texto de menos de 18 px). Los títulos son `negro-institucional` con `font-headline`.
3. **Superficie = `bg-white rounded-xl border border-gris-bordes p-5`; controles = `rounded-sm`.**
   Sin sombras, salvo en modales (`shadow-xl`) y menús.
4. **Los estados se muestran con `esart-insignia-estado` o con el patrón `bg-{estado}/10 text-{estado}
   border-{estado}/30` más un ícono de Material Symbols y texto.** Los colores de estado no se usan
   para decorar.
5. **Accesibilidad mínima en cada control nuevo:** etiqueta visible, `focus:ring-2
   focus:ring-azul-institucional/40`, `aria-label` en los botones de solo ícono y `role="alert"` o
   `role="status"` en los mensajes. Nunca pongas texto blanco sobre `azul-institucional` sin oscurecer
   el fondo.

---

## Anexo: deuda de diseño detectada (por prioridad)

| # | Hallazgo | Impacto | Esfuerzo |
|---|---|---|---|
| 1 | Contraste del botón primario, de los enlaces y del ítem activo del menú (azul institucional, 2,5–2,7:1) | Alto: accesibilidad del flujo principal | M: definir `azul-institucional-oscuro` (≥ 4,5:1) para fondos y texto, y conservar `#20a9d3` como acento decorativo |
| 2 | Insignias de advertencia (2,86:1) y texto `azul-pizarra/60` (134 usos, 4,17:1) | Medio | S: oscurecer `warning` para texto y pasar /60 a /70 |
| 3 | Foco no declarado en muchos botones y enlaces | Medio: navegación con teclado | M: estilo base de `:focus-visible` en `styles.css` |
| 4 | Pantallas con la paleta por defecto de Tailwind (captcha, ventana de bloqueo, instructores, plantillas de formatos) | Medio: consistencia | S–M |
| 5 | Botones repetidos como cadenas de clases (sin componente ni `@utility`): el hover y el foco varían | Medio | M: `@utility boton-primario` / `boton-secundario` o un componente |
| 6 | Pesos 500/700 de Radio Canada Big no cargados (148 usos simulados) | Bajo-medio | S |
| 7 | `text-xs` y `text-[10px]`/`[11px]` en vez de la escala; `rounded-2xl` igual a `xl`; opacidades de deshabilitado distintas; `z-[9999]` | Bajo | S |
| 8 | Espaciados con nombre (`gutter-*`, `section`) definidos pero sin uso | Bajo | S: usarlos o quitarlos |
