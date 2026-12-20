# La pantalla frontal

[English](front-display.md) · **Español**

Una consola MUN puede tener un pequeño panel en el frontal, junto a la
pantalla: 256 por 64 píxeles, cada uno con dieciséis niveles de gris. Un
juego puede poner imágenes en él mientras se juega: una puntuación, una
cuenta atrás, un mapa, una pista que la pantalla principal no da.

Es **experimental** en MUN OS, y por tanto también aquí: lo que sigue
puede cambiar con él. La
[página](https://github.com/Play-MUN/mun-os/blob/dev/docs/front-display.md)
de MUN OS es la referencia del panel y del protocolo que habla un juego.

Esta página cubre lo que el devkit hace hoy: un proyecto puede decir que
su juego usa el panel, y `mdk check` y `mdk pack` llevan esa declaración
al paquete del juego. Un panel simulado y un cliente en C vienen después.

## El panel es un extra

Todo en él es opcional, para el juego y para la consola:

- Una consola puede no tener panel. El jugador puede apagarlo. Se duerme,
  y atenúa una imagen que no cambia.
- Ningún juego fija su brillo ni lo despierta. Ambas cosas las decide la
  consola.
- Una imagen que el juego envía puede no verse nunca, y al juego no se le
  dice.
- Un juego debe jugarse igual sin el panel, cuando está ocupado y cuando
  desaparece en mitad de una sesión.

Así que úsalo para lo que añade al juego, nunca para algo que el jugador
necesita.

## Decir que el juego lo usa

En `mun-project.toml`:

```toml
[front_display]
api = "mun-display/1"
```

Esa es toda la tabla. Una consola solo da el panel a un juego cuyo
paquete lo declara; un juego que no lo declara arranca sin él.

`mdk check` lo dice entonces:

```
panel    front display mun-display/1 (experimental): 256 x 64, 16 levels; a console may have none
```

y `mdk pack` escribe la declaración en el paquete, lo relee y comprueba
que una consola lee de él la misma API. El registro que acompaña al
paquete la lleva como `card.front_display`.

Tres cosas que conviene saber:

- **La declaración forma parte de la edición del juego.** Está en el
  manifiesto del paquete, y la edición nombra el manifiesto con el resto
  del juego. El mismo juego con y sin la tabla son dos ediciones. Decídelo
  antes de distribuir, no entre dos copias de una misma versión.
- **Un proyecto sin la tabla se empaqueta exactamente como antes.** A un
  juego que no usa el panel no se le pide nada sobre él.
- **Hace falta un MUN OS que tenga el panel** (desde v0.1.0-dev.6). Con
  v0.1.0-dev.5 se rechaza un proyecto que declara la tabla, y no se hace
  ningún paquete sin lo que el proyecto declara.

## Qué se rechaza, y por qué

Todo con `E-FRONT-DISPLAY`, antes de hacer ningún paquete:

| | Por qué |
| --- | --- |
| Una `api` que MUN OS no conoce (`"mun-display/2"`, un error al teclear) | Una consola lo lee como si no hubiera declaración: el juego se jugaría sin el panel y nada diría por qué |
| Una clave que no sea `api` | MUN OS la ignora, lo que esconde una clave mal escrita. Ninguna clave fija el brillo ni despierta el panel: eso lo decide la consola |
| Una tabla sin `api`, o con una que no es texto | La propia regla de MUN OS la rechaza; se muestra su motivo |
| La tabla, con un MUN OS que no tiene panel | Sus consolas no dan ninguno a un juego |

## En el simulador

`mdk sim` todavía no tiene un panel que dar a un juego. A un juego que lo
declara se le dice, y se ejecuta como en una consola sin panel: la
variable `MUN_DISPLAY_SOCKET` está ausente. Es una sesión que todo juego
así debe superar de todos modos.

`--env MUN_DISPLAY_SOCKET=...` se rechaza (`E-SIM-ENV`): esa variable la
pone la sesión, como en una consola.
