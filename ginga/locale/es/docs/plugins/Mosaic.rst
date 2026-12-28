Complemento para crear un mosaico de imágenes construyendo una imagen compuesta.

**Tipo de complemento: Local**

``Mosaic`` es un complemento local, lo que significa que está asociado a un
canal.  Se puede abrir una instancia para cada canal.

**Uso**

.. warning:: Esto puede consumir mucha memoria.

Este complemento se usa para construir automáticamente una imagen de mosaico en
el canal usando imágenes proporcionadas por el usuario (p. ej., usando
``FBrowser``).
La posición de una imagen en el mosaico se determina por su WCS (vea «Método»
más abajo para saber cómo se trata la distorsión).  Está pensado como una
herramienta de vista rápida, no como un sustituto del «drizzling» de imágenes
que remuestrea y combina las imágenes correctamente.  El mosaico solo existe en
memoria, pero puede guardarlo en un archivo FITS usando ``SaveImage``.

Cuando un mosaico se sale de la memoria, deja de ser accesible en Ginga.  Para
evitarlo, debe configurar su sesión de modo que la caché de datos de Ginga sea
lo suficientemente grande (consulte «Customizing Ginga» en el manual).

Para crear un nuevo mosaico, establezca el FOV y arrastre archivos a la ventana
de visualización.  Las imágenes deben tener un WCS que funcione.  El WCS de la
primera imagen se usará para orientar las demás teselas.

**Controles**

El control «Método» se usa para elegir un método para mosaicar las imágenes del
mosaico.  Tiene dos valores: 'simple' y 'warp':

- 'simple' intentará rotar y voltear las imágenes según el WCS.  Es un método
  rápido, a costa de la precisión.  No manejará las distorsiones cerca del borde
  del campo que deberían sesgar la imagen.
- 'warp' usará el WCS de cada imagen para proyectar cada píxel en el marco del
  WCS de la imagen de referencia (tomando el píxel más cercano), lo que corrige
  las diferencias de escala y rotación, y la distorsión descrita por el WCS.
  Suele ser algo más lento que el método simple.

Ambos métodos colocan cada tesela en el píxel entero más cercano, salvo que se
marque «Subpíxel».  En ese caso las teselas se interpolan (bilinealmente), de
modo que se colocan con una precisión de una pequeña fracción de píxel.  Un
píxel del borde de una tesela que solo está cubierto en parte por ella se
comparte con la tesela contigua, según cuánto del píxel cubre cada una.  Tenga
en cuenta que la interpolación suaviza un poco los datos: el ruido es menor y
está correlacionado entre píxeles, y un píxel defectuoso puede afectar hasta a
cuatro píxeles.  La imagen que orienta el mosaico no se modifica, si es una de
las teselas.  «Subpíxel» se aplica a partir del siguiente mosaico nuevo.

El cuadro «Número de hilos» establece cuántos hilos se usan para cargar los
archivos y transformar las teselas.  El botón «Detener» detiene la carga o el
mosaicado; las teselas mosaicadas hasta entonces se conservan.

«Capa alfa» da al mosaico una capa alfa (de transparencia) que es transparente
donde ninguna tesela lo cubre, de modo que en los huecos entre teselas se ve el
fondo del visor.  Sin ella, el mosaico tiene las mismas dimensiones que las
teselas (p. ej., una imagen 2D, que es lo que se quiere para guardarlo en un
archivo FITS), y los huecos contienen un valor de relleno: NaN para datos de
punto flotante, o 0 para datos enteros (que no pueden contener NaN).  Se aplica
a partir del siguiente mosaico nuevo.

**Diferencia con el complemento `Collage`**

- Asigna una única matriz grande para contener todo el contenido del mosaico
- Más lento de construir, pero puede ser más rápido manipular imágenes
  resultantes grandes
- Puede guardar el mosaico como un nuevo archivo de datos
- Rellena los valores entre teselas con un valor de relleno (puede ser `NaN`)
