Un complemento para generar una superposición de ejes WCS en la imagen cargada.

**Tipo de complemento: Local**

``WCSAxes`` es un complemento local, lo que significa que está asociado a un
canal.  Se puede abrir una instancia para cada canal.

**Uso**

Siempre que la imagen tenga un WCS válido, se mostrarán los ejes WCS.
Use la interfaz del complemento o el archivo de configuración para personalizar
la visualización de los ejes.

La cuadrícula se dibuja en el sistema de coordenadas WCS elegido para el canal
y se rotula en el formato de visualización WCS elegido para él (p. ej., "icrs"
y "sexagesimal"), como la lectura del cursor: elíjalos con los controles
"Coordenadas WCS" y "Visualización WCS" del plugin ``Preferences``.  La
longitud se rotula en horas en un sistema ecuatorial (p. ej., "icrs", "fk5") y
en grados en los demás (p. ej., "galactic", "ecliptic").

Para dibujar la cuadrícula en otro sistema o formato que los del canal (p.
ej., una cuadrícula galáctica mientras la lectura del cursor está en ICRS),
elíjalo con los controles "Coordenadas WCS" y "Visualización WCS" de este
plugin; "Canal", el valor predeterminado, sigue los del canal.

Las líneas se dibujan en valores redondos (p. ej., cada 10 segundos o cada
2 minutos de arco), aproximadamente tantas como se indique para RA y DEC, y
se rotulan sin más precisión de la que requiere su separación.  Una vista que
cruza RA 0h, o que contiene un polo, recibe una cuadrícula que cruza 0h, o
líneas de RA que se unen en el polo y círculos de declinación a su alrededor.

Si la imagen no tiene WCS, en lugar de la cuadrícula se muestra "Sin WCS" en
el centro de la imagen, y "WCS incorrecto" si su WCS no puede convertir las
coordenadas.
