``Reproject`` reproyecta una imagen a otro sistema de coordenadas (World
Coordinate System, WCS), o elimina la distorsión de su WCS, usando el paquete
'reproject', afiliado a Astropy.

**Tipo de plugin: local**

``Reproject`` es un plugin local, lo que significa que está asociado a un
canal.  Se puede abrir una instancia para cada canal.

**Requisitos**

El paquete 'reproject' debe estar instalado (p. ej. ``pip install
reproject``).  Las imágenes deben tener un WCS celeste que Astropy pueda leer
(sea cual sea el paquete WCS que Ginga esté configurado para usar: la
reproyección usa Astropy).

**Uso**

*Reproyectar una imagen al WCS de otra imagen*

1. Inicie el plugin en un canal (desde el menú «Operations», en «Utils»).
2. Cargue en el canal la imagen con el WCS al que quiere reproyectar (p. ej.
   arrastrándola al visor) y pulse «Fijar WCS».  La imagen se muestra en el
   visor del plugin y allí aparece brevemente «WCS fijado».
3. Cargue en el canal la imagen que quiere reproyectar, elija el tipo y el
   orden de la reproyección y pulse «Reproyectar».
4. Cuando termina, la imagen reproyectada se añade al canal, con el nombre de
   la imagen seguido de «-rpjt-<n>».

Puede cargar y reproyectar más imágenes al mismo WCS, o pulsar «Fijar WCS» de
nuevo en cualquier momento para guardar otro.

La imagen reproyectada tiene la proyección, el punto de referencia y la
orientación del WCS guardado, pero conserva la escala de píxel de la imagen
reproyectada.  Los dos WCS pueden estar en sistemas celestes distintos (p.
ej. una imagen galáctica puede reproyectarse a un WCS ecuatorial).  El
resultado se hace justo del tamaño necesario para contener toda la imagen
reproyectada, de modo que no se recorta; los píxeles que la imagen no cubre
son NaN.  Se rechaza una reproyección que tendría más de 16 veces los píxeles
de la imagen.

El control «Rejilla» permite, en cambio, poner el resultado en la rejilla de
píxeles de la imagen guardada (su escala de píxel y su WCS, incluida
cualquier distorsión: polinomios SIP, o tablas de HST, que se escriben como
extensiones del archivo del resultado):

- «Rejilla guardada»: el resultado tiene el tamaño de la imagen guardada, de
  modo que ambas coinciden píxel a píxel (p. ej. para compararlas, o usar una
  como máscara de la otra).  Las partes de la imagen que quedan fuera de la
  imagen guardada se recortan.
- «Rejilla guardada, ampliada»: los píxeles son los de la imagen guardada,
  pero el resultado cubre tanto la imagen guardada como toda la imagen, de
  modo que no se recorta nada.  El área de la imagen guardada es una parte de
  él, desplazada un número entero de píxeles (su WCS da el desplazamiento).
  Se rechaza un resultado con más de 16 veces los píxeles de la mayor de las
  dos imágenes.

*Eliminar la distorsión*

El WCS de algunas imágenes incluye una distorsión: el cielo no se proyecta
sobre los píxeles solo mediante la proyección, sino también mediante
polinomios (coeficientes SIP, como en las imágenes de HST, de Spitzer y
muchas otras) o tablas (como en las imágenes de HST; se leen del archivo de
la imagen).  Ginga usa la distorsión para las coordenadas celestes de la
imagen, pero los propios píxeles están distorsionados: p. ej. las estrellas
no están donde las pondría una proyección simple, y la imagen no coincide
píxel a píxel con otras.  «Corregir distorsión» hace una copia de la imagen
sin la distorsión:

1. Inicie el plugin en un canal y cargue en él la imagen.  «Corregir
   distorsión» se activa si su WCS tiene una distorsión (no hace falta
   «Fijar WCS»).
2. Elija el tipo y el orden de la reproyección (como para «Reproyectar») y
   pulse «Corregir distorsión».
3. Cuando termina, la imagen corregida se añade al canal, con el nombre de la
   imagen seguido de «-rpjt-<n>».

La imagen corregida tiene el WCS de la imagen sin la distorsión: la misma
proyección, punto de referencia, orientación y escala de píxel, de modo que
sus píxeles están donde los pone el WCS de la imagen sin distorsión.  Se hace
justo del tamaño necesario para contener toda la imagen corregida (los
píxeles que la imagen no cubre son NaN), por lo que suele ser un poco mayor
que la imagen, y su píxel de referencia se desplaza en consecuencia.  Como su
WCS es una proyección simple, puede usarse con herramientas que no manejan la
distorsión, o guardarse con «Fijar WCS» para reproyectar otras imágenes a
él.  El control «Rejilla» no se usa.

**Controles**

- «Reproyectar» reproyecta la imagen del canal al WCS guardado (se activa una
  vez guardado un WCS).
- «Fijar WCS» guarda el WCS de la imagen del canal como aquel al que
  reproyectar.
- «Corregir distorsión» elimina la distorsión del WCS de la imagen del canal
  (solo se activa si su WCS tiene una distorsión; véase arriba).
- «Tipo» elige el algoritmo de reproyección del paquete 'reproject':

  - 'interp': interpolación (el más rápido);
  - 'adaptive': el algoritmo adaptativo y antialias de DeForest (2004);
  - 'exact': la superposición exacta de los píxeles en el cielo (el más
    preciso, y el más lento).

- «Orden» es el orden de interpolación para 'interp' ('nearest-neighbor',
  'bilinear', 'biquadratic' o 'bicubic').  Para 'adaptive' se llama «Núcleo»
  y elige el núcleo ('gaussian' o 'hann'); no se usa para 'exact'.
- «Rejilla» elige la rejilla de píxeles del resultado: «Escala de la imagen»
  (el WCS guardado a la escala de píxel de la imagen), «Rejilla guardada» o
  «Rejilla guardada, ampliada» (véase arriba).  «Corregir distorsión» no lo
  usa.
- La línea de estado muestra «Trabajando...» mientras se ejecuta una
  reproyección, y la barra de progreso muestra cuánto ha avanzado.
  «Detener» la detiene (y no se añade ninguna imagen).  Los botones están
  desactivados mientras se ejecuta una reproyección.

La imagen reproyectada también se escribe con su nombre, como archivo FITS,
en el directorio temporal del sistema.
