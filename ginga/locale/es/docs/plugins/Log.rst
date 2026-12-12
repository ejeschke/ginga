Vea la salida de registro del visor de referencia.

**Tipo de complemento: Global**

``Log`` es un complemento global.  Solo se puede abrir una instancia.

**Uso**

El complemento ``Log`` construye una interfaz que incluye un gran widget de
texto desplazable que muestra la salida activa del registrador.  La salida más
reciente aparece en la parte inferior.  Esto puede ser útil para resolver
problemas.

Cada línea muestra, después de la hora y el nivel del mensaje, el *área
de registro* de la que procede (``-`` si no hay ninguna): p. ej.
``render`` (el dibujo de los visores), ``viewer.image`` (un visor de
imágenes), ``data.image`` (una imagen), ``plugin.pick`` (el complemento
``Pick``) o ``ginga`` (el propio visor de referencia).  El nivel de cada
área puede establecerse aparte del resto.

Los controles son:

* «Nivel» establece el nivel de los mensajes mostrados aquí: «Error»,
  «Warn», «Info» o «Debug», de menos mensajes a más.  No cambia lo que se
  escribe en el archivo de registro (``--log``) ni en la terminal
  (``--stderr``), cuyo nivel se establece con ``--loglevel``.  Empieza en
  el ajuste ``loglevel`` de ``general.cfg`` (INFO por defecto).
* «Historial» establece cuántos mensajes se conservan (p. ej., conservar
  solo los últimos 1000 mensajes).
* «Área» elige un área de registro, y «Nivel del área» establece su nivel:
  el nivel de sus mensajes dondequiera que se escriban (aquí, en el archivo
  de registro y en la terminal).  «Default» hace que siga el nivel del área
  de la que forma parte (p. ej. ``viewer`` para ``viewer.image``) o, si no,
  el nivel del resto.  Un área que forma parte de otra sigue el nivel que
  se le dé a esa, a menos que tenga uno propio.
* «Solo esta área», si está marcada, muestra solo los mensajes del área
  elegida con «Área» (y de las áreas que forman parte de ella).
* «Desplazamiento automático», si está marcada, hace que el gran widget de
  texto se desplace al final a medida que se añaden nuevos mensajes.
  Desmárquela si quiere revisar y estudiar los mensajes anteriores.
* «Borrar» borra los mensajes, de modo que solo aparezcan los nuevos.
* «Guardar» guarda en un archivo los mensajes mostrados.
