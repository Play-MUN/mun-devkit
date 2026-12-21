# Llevar un juego a un devkit más nuevo

[English](upgrading.md) · **Español**

Para un juego que se empezó con una revisión anterior del devkit: qué hay
que actualizar, qué se vuelve a compilar, qué crea otra edición del juego,
qué pasa con sus partidas y cómo volver atrás.

`mdk` nunca edita un proyecto. Un devkit más nuevo no cambia nada en tu
carpeta salvo `build/`, que es salida; lo que quieras de él en tus propios
archivos lo traes tú, y esta página dice cómo.

Los comandos se escriben en la carpeta del proyecto, con el proyecto dentro
de la del devkit como en [tu primer juego para MUN](first-game.es.md);
`star-well` es su nombre.

## Qué es tuyo y qué es del devkit

| Parte | Dónde la tiene un proyecto | Con un devkit más nuevo |
| --- | --- | --- |
| `mdk`, sus comprobaciones y el simulador | en el devkit | se usan de inmediato |
| El cliente en C (`client/c`) y las opciones de endurecimiento (`mk/hardening.mk`) | en el devkit, que tu makefile nombra con `MUN_DEVKIT` | se compilan en tu próximo `mdk build` |
| Las herramientas de MUN OS | `.local/mun-os`, en el devkit | siguen en la revisión anterior hasta `mdk os fetch` |
| El entorno de compilación | una imagen de contenedor | otra, si cambió su definición: `mdk env build` |
| La versión del motor para MUN | `.local/`, en el devkit | **sigue como estaba hasta que la compilas de nuevo** |
| El adaptador de Godot (`game/addons/mun`) | tu propia copia | te toca a ti ponerlo al día |
| `Makefile`, `mun-project.toml`, `README.md`, el código | tuyos | tuyos |

## 1. Antes

- Haz un commit de tu proyecto, para poder leer y deshacer cada cambio
  posterior.
- Guarda el paquete y el registro de todo lo que hayas dado a alguien
  (`build/star-well.mun` o `.img`, y `build/star-well.card.json`):
  `build/` se vuelve a escribir.
- Apunta la revisión del devkit que dejas. Es `commit` en
  `mun-devkit.lock.json` si has mantenido ese archivo al día y, en
  cualquier caso, esto:

```sh
git -C .. log -1 --format=%H
```

## 2. El devkit

```sh
git -C .. fetch origin
git -C .. checkout dev && git -C .. pull --ff-only
../mdk os fetch                  # MUN OS's tools, at the revision this devkit names
../mdk env build                 # the build environment; does nothing new if it has not changed
../mdk doctor                    # every line should say `ok`
```

Un proyecto que está dentro de la carpeta del devkit se queda donde está:
Git no lo conoce y no lo toca. Hasta `mdk os fetch`, los comandos siguen
con el MUN OS anterior; cuando sus herramientas no son las que nombra este
devkit, `mdk doctor` dice `differs` y cada comando avisa.

### El motor, para un juego de Godot

Ni `mdk` ni tu makefile saben que el motor de `.local/` lo compiló un
devkit anterior: la compilación lo pone en el juego tal cual y no dice
nada. El juego funciona, sin lo que trae el motor más nuevo. Con un motor
anterior a la pantalla frontal, por ejemplo, `Mun.front_display()` responde
`"unavailable"` también donde hay panel.

Mira si ha cambiado algo de lo que se hace el motor (`OLD` es la revisión
del paso 1):

```sh
git -C .. diff --stat OLD HEAD -- client/c mk/hardening.mk tools/env engines/godot3/template engines/godot/template
```

Si aparece algo, compila tu motor de nuevo (tarda menos que la primera
vez):

```sh
../engines/godot3/template/build.sh      # Godot 3
../engines/godot/template/build.sh       # Godot 4
```

## 3. Compílalo y pruébalo

```sh
../mdk build
../mdk check
../mdk sim --container
```

Sin `--fresh`, el simulador entrega al juego la partida que la revisión
anterior dejó en `build/sim-card`, que es lo que hay que ver.

- **Un juego en C se vuelve a compilar solo** cuando cambian el cliente o
  las opciones de endurecimiento: su makefile depende de ellos.
- **No cuando solo ha cambiado el entorno de compilación.** Para compilar
  desde cero, borra los archivos de la compilación y deja la partida
  simulada:

```sh
rm -rf build/star-well build/content build/compile-commands.json
```

- **`make clean` borra también la partida simulada.** Está en
  `build/sim-card`, y `make clean` borra `build/` entero. Si quieres
  conservarla, copia antes esa carpeta a otro sitio.

## 4. El adaptador de Godot

`game/addons/mun/mun.gd` es una copia, y puede que la hayas cambiado. Git
puede traer lo que cambió en el devkit desde tu copia y conservar lo que
cambiaste tú, a partir de tres archivos: el tuyo, aquel del que partiste y
el nuevo. Para Godot 3 (para Godot 4, escribe `godot` en vez de `godot3`):

```sh
git -C .. show OLD:engines/godot3/addons/mun/mun.gd > build/mun-old.gd
git merge-file game/addons/mun/mun.gd build/mun-old.gd ../engines/godot3/addons/mun/mun.gd
git diff game/addons/mun
```

`git merge-file` termina con 0 cuando los dos grupos de cambios no se
encuentran. Si no, termina con el número de sitios donde sí lo hacen y
marca cada uno en tu archivo con `<<<<<<<`, `=======` y `>>>>>>>`: quédate
con lo que corresponda y quita las marcas. Unas líneas añadidas al final
del archivo son uno de esos sitios siempre que el devkit también haya
añadido algo ahí.

`OLD` es aquí la revisión de la que salió tu copia, que es aquella con la
que empezaste el proyecto si nunca has actualizado el adaptador. Un
adaptador que no hayas cambiado puede sustituirse sin más por el archivo
nuevo.

Un adaptador anterior sigue funcionando con un motor más nuevo: le falta lo
que hay de nuevo en él, nada más. Actualiza el motor y el adaptador juntos
cuando quieras algo nuevo de los dos.

## 5. El resto de lo que te dio `mdk new`

Crea al lado un proyecto con el mismo nombre y compáralos. Es para leerlo:
toma a mano lo que quieras y bórralo después.

```sh
../mdk new star-well --title "Star Well" --engine godot4 --directory ../star-well-new
diff -r -x build -x .git . ../star-well-new
```

Lo que merece la pena tomar, según cuándo se empezó el proyecto:

| Empezado antes de | En | Qué | Si lo dejas |
| --- | --- | --- | --- |
| el 19 de diciembre de 2026 | `Makefile`, C | `make host` y `make test` compilan en `build-host/` | `make host` pone el programa de tu ordenador en `build/star-well`; el siguiente `mdk build` lo da por actualizado y `mdk check` lo rechaza (`E-NOT-ELF`). Borra `build/star-well` y compila otra vez |
| el 19 de diciembre de 2026 | `mun-project.toml` | sin `size_mib` | El paquete conserva el tamaño que dice ahí (64 MiB en esos proyectos). Sin la línea, la herramienta de MUN OS lo ajusta al juego y deja sitio para sus partidas |
| que el devkit siguiera la versión publicada v0.1.0-dev.6 | `Makefile`, Godot 4 | las líneas con `COMMANDS` | `mdk check` sigue diciendo `W-HARDEN-BUILD`. Con ellas lee los comandos con que se compiló el motor, y un motor compilado antes de que se guardaran se rechaza con el motivo |

Después, escribe la revisión nueva en `mun-devkit.lock.json`:

```sh
git -C .. log -1 --format=%H     # the value of "commit"
```

Esa línea es una nota para ti y para quien trabaje en el juego: `mdk` no la
compara con el devkit en uso ni la cambia. `"engine"`, en el mismo archivo,
sí lo lee: déjalo como está.

## 6. El paquete y su edición

Con un devkit que sigue v0.1.0-dev.6, `mdk pack` escribe
`build/star-well.mun`. Un `build/star-well.img` anterior se borra, y se
dice, una vez que el paquete nuevo está en su sitio, si sigue siendo el
archivo que nombra su registro.

Una consola nombra el contenido de un juego por su **edición**. El mismo
contenido da la misma edición, esté donde esté. Lo que crea otra:

| Cambio | Otra edición |
| --- | --- |
| Empaquetar otra vez, o compilar otra vez desde cero, con el mismo devkit | no |
| `README.md`, `mun-devkit.lock.json` | no |
| `size_mib`, indicado o no | no (cambia el SHA-256 del archivo) |
| Un juego en C compilado de nuevo con un cliente que ha cambiado | **sí**: el programa es parte del juego |
| Un juego de Godot con un motor compilado de nuevo desde fuentes que han cambiado | **sí** |
| Sus datos, incluido el adaptador | **sí** |
| `card.version`, un color, un `[menu.ID]`, `[front_display]` | **sí**: el manifiesto es parte del juego |

Así que pasar a un devkit más nuevo suele crear otra edición aunque tú no
hayas cambiado nada. Con un juego que la gente ya tiene, hazlo cuando vayas
a publicar una versión nueva, y no entre dos copias de una misma entrega.
`edition`, en `build/star-well.card.json`, dice cuál es la de un paquete.

## 7. Las partidas

- **En el simulador**, la partida va por `card.id`, no por edición: se
  recupera después del cambio y después de volver atrás. Cambiar `card.id`
  empieza otra; la anterior se queda con su propio nombre.
- **En una consola, un juego de la biblioteca** tiene sus partidas por
  edición: un paquete de otra edición empieza sin ellas, y las de la
  edición anterior se quedan con ella: al volver a poner el paquete
  anterior, las encuentra. MUN OS no traslada partidas entre ediciones
  ([su página de la biblioteca](https://github.com/Play-MUN/mun-os/blob/v0.1.0-dev.6/docs/library.md#saves)).
- **En una tarjeta entera, o en una imagen puesta en la consola virtual,**
  la partida está dentro de la imagen. **Copiar un paquete nuevo encima
  destruye la partida.** Da otro nombre a la imagen nueva y conserva la que
  se jugó.
- Lo que hace tu juego con una partida que escribió una versión anterior
  suya es cosa del juego: la partida lleva su `schema`, y el juego decide
  cuáles lee.

## 8. Volver atrás

```sh
git -C .. checkout OLD
../mdk os fetch
../mdk env build
../engines/godot3/template/build.sh      # a Godot game: the engine is in the same place, built again
git checkout -- .                        # your project, as you committed it in step 1
../mdk build && ../mdk check
../mdk pack
```

`git checkout -- .` descarta lo que no tenga commit: mira antes
`git status`. El simulador recupera la partida que escribió la revisión más
nueva. El paquete es el que tenías: con el mismo proyecto, el mismo motor y
el mismo e2fsprogs, la imagen salió igual, byte a byte, que antes del
cambio.

Un devkit anterior al 16 de diciembre de 2026 escribe
`build/star-well.img` y no sabe nada de `.mun`, así que un
`build/star-well.mun` anterior se queda al lado. El registro,
`build/star-well.card.json`, nombra el archivo que describe.

## Con qué se ha probado esta página

Proyectos empezados con el devkit del 23 de noviembre de 2026 (en C), del
16 de diciembre (C, Godot 3 y Godot 4) y del 21 de diciembre, antes de que
siguiera la versión publicada v0.1.0-dev.6 (los mismos tres), cada uno con
cambios de su desarrollador en el código, el makefile, la página y el
adaptador. Cada uno se jugó y se guardó con su propia revisión, se llevó a
esta, se compiló, se comprobó, se empaquetó (los de Godot 4 aún no se pueden) y
se jugó otra vez con su partida, salvo el de Godot 4 del 16 de diciembre, que solo se jugó después
del cambio; cinco de ellos se devolvieron luego a su revisión. Los archivos
de cada proyecto fuera de `build/` fueron los mismos bytes en todo momento.
Eso se hizo en macOS con Apple Silicon y en el simulador.

Las partidas de dos ediciones de un juego de la biblioteca se probaron en
la consola virtual de MUN OS v0.1.0-dev.6: la nueva empezó sin partidas, y
la anterior, puesta de nuevo, encontró la suya. Nada de esto se ha visto en
una consola.
