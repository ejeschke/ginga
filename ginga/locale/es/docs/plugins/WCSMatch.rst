``WCSMatch`` es un complemento global para el visor de imágenes Ginga que le
permite alinear a grandes rasgos imágenes con diferentes escalas y
orientaciones utilizando el sistema de coordenadas mundial (WCS) de las
imágenes con fines de visualización.  También puede bloquear juntas las
vistas de los canales por posición de píxel.

**Tipo de complemento: Global**

``WCSMatch`` es un complemento global.  Solo se puede abrir una instancia.

**Uso**

Para usarlo, simplemente inicie el complemento y, desde la interfaz del
complemento, seleccione un canal en el menú desplegable «Canal de referencia».
La imagen contenida en ese canal se usará como referencia para sincronizar las
imágenes de los demás canales.

Los canales se sincronizarán en la visualización (panorámica, escala (zoom),
transformaciones (volteos) y rotación).  Las casillas «Igualar la panorámica»,
«Igualar la escala», «Igualar las transformaciones» e «Igualar la rotación»
pueden marcarse o no para controlar qué atributos se sincronizan entre canales.

El menú desplegable «Igualar por:» elige cómo se igualan las vistas:

- «WCS» iguala las vistas en el cielo: en el centro de cada canal se muestra
  la misma posición del cielo, con la misma escala angular y, en la medida de
  lo posible, con el norte y el este en las mismas direcciones.  Las imágenes
  sin un WCS utilizable no se modifican.
- «Píxel» bloquea las vistas por posición de píxel: en el centro de cada canal
  se muestra el mismo píxel (X e Y de los datos), con la misma escala,
  rotación y transformaciones.  Las imágenes no necesitan un WCS para ello.

Para «desbloquear» por completo la sincronización, simplemente seleccione
«None» en el menú desplegable «Canal de referencia».

Actualmente no hay forma de limitar los canales afectados por el complemento.
