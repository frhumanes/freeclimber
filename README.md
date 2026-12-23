# FreeClimber

Juego de escalada 2D desarrollado originalmente en 2008 para la Junta de Andalucia.
Portado a Python 3 y pygame-ce con motor propio basado en SDL2 Renderer.

## Requisitos

- Python 3.9+
- pygame-ce >= 2.4.0

## Instalacion

```bash
pip install -e .
```

## Ejecucion

```bash
# Lanzador (Linux): la primera vez instala lo necesario en .venv
./jugar.sh

# Mediante entry point
freeclimber

# Mediante modulo
python -m freeclimber
```

El volumen, la dificultad, el modo de pantalla y el tamano se cambian en el menu OPCIONES y se recuerdan entre sesiones.
Las diez mejores puntuaciones se guardan en RECORDS; no cuentan el
modo demo ni las partidas abandonadas en el primer edificio.
Formatos soportados: 4:3 (por defecto) y 16:9. Si un modo de pantalla completa
guardado no funciona en tu monitor, arranca con `freeclimber --window`.

## Flujo del juego

Intro (logo) → Menu principal → Juego → Menu principal

El menu permite empezar una partida, cambiar las opciones, ver los
records o salir. Tras 40 segundos de
inactividad se lanza un modo demo automatico.

Se empieza a escalar por la manana y, segun se gana altura, atardece y se hace
de noche mientras se van encendiendo las ventanas. El minimapa de la izquierda
muestra el edificio completo, sus obstaculos y la posicion actual.

Al llegar a la azotea amanece en otro edificio, cinco plantas mas alto y algo mas
dificil, con los mismos puntos y vidas. La partida dura hasta perder todas las
vidas.

## Controles

- **Teclado**: S+I / W+K (subir derecha/izquierda), D+L / A+J (derecha/izquierda), S+K (bajar). Tambien numpad (4, 6, 7, 9, 2).
- **Gamepad**: Ejes analogicos.
- **P**: Pausar.
- **Escape**: Volver al menu / Salir.

## Tests

```bash
python -m freeclimber.tests.test_engine
python -m freeclimber.tests.test_settings
```

## Creditos

- **Programacion**: Fernando Ruiz, Javier Munoz
- **Diseno grafico**: Nieves Pantion
- **Musica y FX**: German Hurtado, Banco de imagenes y sonidos del MEC

## Licencia

GPLv3 - Ver archivo LICENSE.
