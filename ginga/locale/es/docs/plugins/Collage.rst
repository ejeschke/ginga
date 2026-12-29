
Complemento para crear un mosaico de imágenes mediante el método de collage.

**Tipo de complemento: Local**

``Collage`` es un complemento local, lo que significa que está asociado a un
canal.  Se puede abrir una instancia para cada canal.

**Uso**

Este complemento se usa para crear automáticamente un collage de mosaico en el
visor de canal usando imágenes proporcionadas por el usuario.  La posición de
una imagen en el collage se determina por su WCS (vea «Método» más abajo para
saber cómo se trata la distorsión).  Está pensado como una herramienta de vista
rápida, no como un sustituto del «drizzling» de imágenes que remuestrea y
combina las imágenes correctamente.

El collage solo existe como un gráfico en el lienzo de Ginga.  No se construye
realmente ninguna imagen individual nueva (si desea eso, consulte el complemento
«Mosaic»).  Algunos complementos que esperan operar sobre imágenes individuales
pueden no funcionar correctamente con un collage.

Para crear un nuevo collage, haga clic en el botón «Nuevo collage» y arrastre
archivos a la ventana de visualización (p. ej., los archivos se pueden arrastrar
desde el complemento `FBrowser`).  Las imágenes deben tener un WCS que funcione.
La primera imagen procesada se cargará y su WCS se usará para orientar las demás
teselas.  Puede añadir nuevas imágenes a un collage existente simplemente
arrastrando archivos adicionales.

**Controles**

El control «Método» se usa para elegir un método para mosaicar las imágenes del
collage.  Tiene dos valores: 'simple' y 'warp':

- 'simple' intentará rotar y voltear las imágenes según el WCS.  Es un método
  rápido, a costa de la precisión.  No manejará las distorsiones cerca del borde
  del campo que deberían sesgar la imagen.
- 'warp' usará el WCS de cada imagen para proyectar cada píxel en el marco del
  WCS de la imagen de referencia (tomando el píxel más cercano), lo que corrige
  las diferencias de escala y rotación, y la distorsión descrita por el WCS.
  Suele ser algo más lento que el método simple.

Si «Subpíxel» está marcado, las teselas se interpolan (bilinealmente) a los
píxeles de la primera imagen, de modo que se colocan con una precisión de una
pequeña fracción de píxel con cualquiera de los métodos.  Donde las teselas
comparten un píxel en sus bordes, se muestra la que está encima (el complemento
«Mosaic» puede combinarlas).  Tenga en cuenta que la interpolación suaviza un
poco los datos: el ruido es menor y está correlacionado entre píxeles, y un
píxel defectuoso puede afectar hasta a cuatro píxeles.  «Subpíxel» se aplica a
las teselas añadidas después de cambiarlo.

Marque el botón «HDU del collage» para que `Collage` intente representar todas
las HDU de imagen de un archivo arrastrado en lugar de solo la primera
encontrada.

Marque «Etiquetar imágenes» para que el complemento dibuje el nombre de cada
imagen sobre cada tesela representada.

Si «Igualar fondo» está marcado, el fondo de cada tesela se ajusta en relación
con la mediana de la primera tesela representada (una especie de suavizado
aproximado).

El cuadro «Número de hilos» establece cuántos hilos se usan para cargar los
archivos y transformar las teselas.  Usar varios hilos suele acelerar la
creación de un collage de muchos archivos.  El botón «Detener» detiene la carga
o la transformación; las teselas terminadas hasta entonces se trazan.

**Diferencia con el complemento `Mosaic`**

- No asigna una matriz grande para contener todo el contenido del mosaico
- No es necesario especificar el FOV de salida ni preocuparse por él
- Puede mostrar el resultado más rápido (depende un poco de las imágenes
  constituyentes)
- Algunos complementos no funcionarán correctamente con un collage, o serán más
  lentos
- No se puede guardar el collage como archivo de datos (aunque puede usar
  «ScreenShot»)

Es personalizable usando ``~/.ginga/plugin_Collage.cfg``, donde ``~`` es su
directorio HOME:

.. code-block:: Python

  #
  # Collage plugin preferences file
  #
  # Place this in file under ~/.ginga with the name "plugin_Collage.cfg"

  # Set to True when you want to collage image HDUs in a file
  collage_hdus = False

  # annotate images with their names
  annotate_images = False

  # Try to match backgrounds
  match_bg = False

  # Method for placing tiles: 'simple' (rotate/flip according to the WCS)
  # or 'warp' (map every pixel through the WCS)
  collage_method = 'simple'

  # Place tiles to a fraction of a pixel, by interpolating them
  subpixel = False

  # Number of threads to devote to opening images and transforming tiles
  num_threads = 4

  # Center the collage in the viewer when it is done
  center_image = True
