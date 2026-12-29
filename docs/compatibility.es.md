# Compatibilidad con MUN OS

[English](compatibility.md) · **Español**

**MUN Devkit — Compatible with MUN OS v0.1.0-dev.6**

Con qué MUN OS funciona el devkit, qué cambia con cada uno, y qué
establece y qué no cada uno de sus pasos. El estado de cada parte del
devkit está en el [estado](../README.es.md#estado) del README.

## El MUN OS en uso

`mdk` toma el formato de la tarjeta, su validador, las reglas de guardado
y la herramienta de tarjetas de un checkout de MUN OS, y no reimplementa
ninguno. Por eso lo que hace una orden sigue al MUN OS que encuentra, y
`mdk` dice cuál es en cada ejecución.

| MUN OS | Cómo lo trata el devkit |
| --- | --- |
| La revisión de `mun-os.lock.json` (v0.1.0-dev.6, una versión preliminar de desarrollo) | La referencia: las comprobaciones de cada pull request se ejecutan contra ella, de forma estricta |
| Una revisión posterior de la rama `dev` de MUN OS | Funciona cuando sus herramientas se leen como el devkit espera; `mdk` dice que difiere de la fijada. Para atar un ordenador a una de esas revisiones con el mismo rigor que a la fijada, ver [otra revisión de MUN OS](../README.es.md#otra-revisión-de-mun-os) |
| v0.1.0-dev.5 (publicada) | Se sigue empaquetando para ella, con lo que tiene esa versión: ver abajo |

Lo que obtiene un juego con cada uno:

| | v0.1.0-dev.5 | la revisión fijada |
| --- | --- | --- |
| Lo que escribe `mdk pack` | la imagen de disco `NAME.img` | el paquete del juego `NAME.mun` |
| La edición del juego en el registro | ninguna: esa versión no da ninguna | sí |
| Un tamaño no indicado en el proyecto | el de MUN OS por defecto, 64 MiB | ajustado al contenido, con sitio para las partidas |
| El menú propio de un juego (`[menu.ID]`) | rechazado (`E-MENU`): esa versión no tiene | sí |
| Guardados por carpeta (`[saves]`) | sí | sí |
| Profundidad, entradas y rutas del contenido comprobadas por `mdk check` | ese MUN OS no las declara, así que no se comprueban | comprobadas (`E-CONTENT-BOUNDS`) |
| Comillas en el nombre de un archivo | se empaqueta | se empaqueta, y se relee nombre a nombre |
| La pantalla frontal (`[front_display]`, experimental) | rechazada (`E-FRONT-DISPLAY`): esa versión no la tiene | se declara, se comprueba, se empaqueta y se simula ([más](front-display.es.md)); el panel simulado necesita Linux (`--container`) |

Un paquete hecho con un MUN OS es para consolas que ejecutan ese o uno
posterior. Un proyecto no está atado a uno: el mismo `mun-project.toml` se
empaqueta con cada uno, y el registro junto al paquete dice cuál lo hizo.

## Qué establece cada paso

| Paso | Establece | No establece |
| --- | --- | --- |
| `mdk check` | El ejecutable de entrada es un programa que una consola puede arrancar, enlaza solo lo que promete su perfil, y la descripción del proyecto pasa las reglas del propio MUN OS | Nada sobre cómo se ejecuta el juego |
| `mdk pack` | La herramienta de MUN OS hizo el paquete, lo releyó entero, y una consola lo aceptaría; el registro describe esos mismos bytes | Que el paquete se haya arrancado en una consola |
| `mdk sim` | El juego sigue los contratos de la sesión: sus argumentos y carpetas, guardar y recuperar, la opción de menú con la que arrancó, cómo termina | El aislamiento de la consola, sus límites de memoria y tareas, sus dispositivos, su almacenamiento, la primera imagen en una pantalla ([los límites](limits.es.md)) |
| `mdk sim --container` | Lo mismo, con las bibliotecas del entorno del SDK y, para un perfil beta, un servidor gráfico y un renderizador por software | La GPU de la consola, su controlador ni su velocidad |
| Una consola | Todo lo demás | |

## Contrato por contrato

Frente a v0.1.0-dev.6. *Igual* quiere decir que aquí lo decide el propio
código de MUN OS, o que el del devkit se ejecutó junto al de MUN OS con la
misma entrada y respondió lo mismo. *En parte* es una diferencia del
simulador que conviene conocer. *Hace falta una consola* es lo que nada de
aquí puede mostrar.

| Contrato | Igual | En parte | Hace falta una consola |
| --- | --- | --- | --- |
| El paquete `NAME.mun`: su formato y su validación | Todo: lo hace, lo relee y lo juzga la herramienta de MUN OS | — | — |
| Identidad, edición y versión | El ID, la regla de la versión y la edición, que es la que da una consola. El simulador guarda las partidas y las cachés por edición, como la biblioteca de una consola | La partida única de un título oficial para todas sus ediciones, solo cuando se pide (`--as-official`) | — |
| Tamaño y límites del contenido | El tamaño automático; la profundidad, las entradas y las rutas del contenido | Una sesión no rechaza una escritura en el contenido | — |
| Guardados a través de la sesión | La petición, sus límites, las respuestas y sus códigos, el archivo escrito | Una tarjeta lenta, llena o ausente solo si se pide (`--save-delay`, `--fail`). `--fail save_timeout` responde enseguida y siempre deja la partida en la tarjeta; una consola responde a los 20 s, y la partida puede estar o no | Un corte de corriente, un almacenamiento retirado |
| Guardados por directorio | La declaración, qué archivos se toman o se dejan fuera y por qué, el tamaño, la restauración | Una sola captura, al final; una consola las hace también durante la partida | Lo mismo |
| Una partida dañada | Se devuelve la copia anterior, o ninguna, como en una consola | — | — |
| Memoria, tareas y almacenamiento | El tamaño del ejecutable y lo que deja del almacén de arranque | — | Los límites aplicados: [límites](limits.es.md) |
| Las variables de la sesión | Cada nombre y valor que un juego puede leer, y el rechazo a definir uno | Se añaden `PATH`, `XDG_RUNTIME_DIR` y las del propio simulador; `LANG` solo se define con `--language`, y los ajustes de la consola para SDL y OpenAL solo con `--console-env`, que necesita los dispositivos que nombran. Lo que define `--lab-env` no es de ninguna consola, y el registro lo dice | — |
| Cómo termina una sesión | SIGTERM, 3 s, SIGKILL, para todos los procesos del juego (Linux); el estado del propio juego | Los 120 s para la primera imagen no se aplican a un juego de estos perfiles: el simulador no tiene una tarjeta gráfica de la que saberla | El botón del sistema, un almacenamiento retirado durante la partida |
| El menú propio del juego | Su regla, el orden, `MUN_MENU_ENTRY` | — | El aspecto de las opciones |
| MUN Shape | El comprobador de la propia consola, y los archivos byte a byte | — | Su aspecto y su movimiento |
| La pantalla frontal, `mun-display/1` | Cada mensaje aceptado o descartado, cada respuesta, los niveles de la imagen, su caducidad | `asleep` dura toda la sesión, así que el despertar no se simula; la cuenta de imágenes «que pueden haberse mostrado» es un máximo: una consola muestra esas, o unas pocas menos | Una imagen en el panel, su brillo, su cuidado, su reposo |
| Perfiles de ejecución y bibliotecas | `linux-arm64-v0` y `linux-arm64-gl-v0`: la lista es la de MUN OS | OpenGL se dibuja por software | La GPU, su controlador, la velocidad |
| Errores | Los códigos de los guardados, del paquete y de una opción de menú, tal como los escribe MUN OS | — | Los resultados que solo da su lanzador: `no_image`, `prepare_failed`, `too_hot`, `card_removed` |

Lo que v0.1.0-dev.6 no admite, y por tanto ningún paquete: un servidor
gráfico y Vulkan (`linux-arm64-wayland-v0`, la beta del devkit), y decirle
a un juego el idioma de la consola (`MUN_LANGUAGE`), que es de un MUN OS
posterior. El simulador ejecuta igualmente un juego de esa beta y, con un
MUN OS que tiene su propio compositor, da la primera imagen con el módulo de
ese MUN OS. Con v0.1.0-dev.6 las compilaciones de un juego así no tienen
edición: comparten una partida y una caché, por el ID, y `--fresh` renuncia
a esa partida ([más](../README.es.md#el-simulador)).

## Qué ha mostrado una consola

Un juego hecho con el devkit se ha jugado en una consola, con una persona
delante de la pantalla, el 20 de diciembre de 2026. La placa era una Radxa
Dragon Q6A. MUN OS recoge la misma sesión en sus [notas sobre esa
placa](https://github.com/Play-MUN/mun-os/blob/v0.1.0-dev.6/docs/mun-dev.md#what-has-been-checked)
(en inglés).

| | |
| --- | --- |
| El sistema | La compilación `20261220T125618Z-3be61b834089` de MUN OS. Lo que cambió desde ella hasta v0.1.0-dev.6 es documentación y herramientas para el ordenador |
| El paquete | Un juego de Godot 3, `linux-arm64-gl-v0`, hecho con `mdk pack` el 16 de diciembre con una revisión anterior del devkit y de MUN OS |
| El motor | La compilación de Godot 3 para MUN tal como era ese día, antes de llevar el cliente de la pantalla frontal. Su versión es la que nombra `engines/godot3/engine.pin`; las notas de MUN OS dan el número |
| Se vio | El juego dibujó en el televisor con la GPU de la consola (OpenGL ES 2.0), con su primera imagen a los 1,75 s del primer arranque. Respondió a un mando. La consola confirmó sus partidas, y las restauró después de salir del juego, de dos ciclos de apagado y de *Reset settings*. El botón del sistema lo cerró y la partida se conservó |
| No se vio | Su velocidad de imagen; el botón del sistema mantenido mientras un juego carga; muchos arranques seguidos; *Reset console*; ningún juego hecho con el devkit tal como es ahora |

La consola virtual de MUN OS no es una consola: dibuja por software y no
tiene pantalla frontal. En la de la v0.1.0-dev.6 pública, un juego en C y
otro en Godot 3, tal como los empieza `mdk new` y hechos con este devkit,
se inspeccionaron, se jugaron y se cerraron con el botón del sistema; los
dos guardaron, y recuperaron su partida después de apagar la máquina. Un
juego con menú y guardados por directorio se arrancó desde Jugar y desde su
opción.

Lo que solo se ha visto en ordenadores está marcado así en el README.

## La pantalla frontal: qué se ha probado, y dónde

La pantalla frontal es experimental en MUN OS y aquí. Lo que establecen
sobre ella las comprobaciones del propio devkit, y lo que solo puede
establecer una consola:

| | Probado | Dónde |
| --- | --- | --- |
| La declaración (`[front_display]`) se juzga con la regla de MUN OS, se empaqueta y se lee de vuelta del paquete | sí | cualquier ordenador, con las herramientas de MUN OS |
| El panel simulado acepta y descarta cada mensaje como el servicio de pantalla de MUN OS, y responde igual | sí | el entorno SDK (Linux), contra el código del propio servicio |
| El cliente en C entrega al servicio y al panel simulado las imágenes que recibió, sin panel, con uno ocupado, uno que desaparece, uno en reposo, y con una respuesta errónea o tardía | sí | el entorno SDK, compilado con los sanitizadores de direcciones y de comportamiento indefinido |
| `samples/panel-ramp`, `samples/panel-sonar`, `samples/panel-lock` y `samples/panel-terminal` en sesiones con el panel presente, ausente, ocupado y en reposo; la rampa con el panel perdido, y la cerradura y la terminal con el panel perdido a mitad de partida | sí | `mdk sim --container` |
| El adaptador de Godot 4: el cliente dentro de la compilación del motor para MUN, sus imágenes tal como las recibe el panel, sus rechazos, un panel borrado y uno cerrado, uno ocupado, y un juego sin panel | sí | `mdk sim --container`, la compilación de Godot 4 para MUN con su pantalla sin cabeza |
| El adaptador de Godot 3: lo mismo, y su sustituto con la compilación propia de FRT | sí | `mdk sim --container`, la compilación de Godot 3 para MUN y la propia de FRT, dibujando fuera de pantalla por software |
| Las reglas del sonar, la cerradura y la terminal (`make test`) | sí | cualquier ordenador |
| El dibujo del sonar, la cerradura y la terminal en la pantalla principal | solo a mano, con un renderizador por software y una pantalla virtual, y jugados sin panel en la consola virtual de MUN OS | fuera de las comprobaciones |
| Una imagen de los clientes del devkit en el panel de una consola; su brillo, atenuación, desplazamiento de píxeles y reposo; el ritmo que muestra de verdad. MUN OS informa de 57 fotogramas de un juego de prueba en el panel de una consola, ninguno descartado; ese juego no se hizo con estos clientes | no | hace falta una consola |
| El servicio de pantalla tal como lo ejecuta la consola: su propio usuario, su comprobación de quién se conecta, su reinicio en mitad de una sesión | no | hace falta una consola |
| Los botones y la palanca de un mando, y una pérdida de foco, llegando a las escenas; su pantalla principal en un televisor | no | hace falta una consola |

Así, un juego que supera todo lo anterior habla el protocolo del panel
tal como lo lee el código de MUN OS y se juega igual sin el panel. Si sus
imágenes se ven bien en el propio panel lo tiene que mostrar una consola.

## Motores

| Motor | Estado | Paquete |
| --- | --- | --- |
| C con SDL2, OpenGL y OpenAL | disponible | sí |
| Godot 3, la compilación que nombra `engines/godot3/engine.pin` | disponible; una compilación anterior de la misma versión se jugó en una consola (abajo) | sí |
| Godot 4.7.2 | beta | no |
| Un servidor gráfico y Vulkan 1.3 (`linux-arm64-wayland-v0`) | beta | no |

Godot 4 y Vulkan siguen en beta, y no se hace paquete para ellos, hasta
que un MUN OS publicado tenga el perfil de ejecución que da a un juego un
servidor gráfico: lo que promete el perfil beta puede cambiar hasta
entonces. Una imagen dibujada por un dispositivo Vulkan por software en el
simulador no dice nada sobre la GPU de una consola.

Godot 3 ha dibujado, guardado y restaurado en una consola, en la
compilación y con las versiones de [más
arriba](#qué-ha-mostrado-una-consola). La que hacen hoy `engine.pin` y
`template/build.sh` añade el cliente de la pantalla frontal y se ha visto
en el simulador y en la consola virtual de MUN OS. El motor abre
`libGLESv2.so.2` cuando empieza a dibujar, y SDL abre `libudev.so.1` para
encontrar los dispositivos de entrada; ninguna está en la lista de
bibliotecas del propio programa. La revisión de MUN OS a la que está
fijado el devkit promete las dos a un juego del perfil GL (`libgles2` y
`libudev1`), y el devkit toma los paquetes de un perfil de la lista del
MUN OS con el que comprueba. Frente a una revisión anterior, como el `dev`
de MUN OS en `9666e3292f91`, cuya lista e imagen del sistema no tienen
ninguna, `mdk sim --libraries` las nombra como no prometidas, y no se
espera que un paquete de Godot 3 dibuje allí. No se ha medido a qué
velocidad funciona un juego de Godot 3 en una consola.
