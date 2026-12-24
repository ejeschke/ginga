Un plugin pour générer une superposition d'axes WCS dans l'image chargée.

**Type de plugin : Local**

``WCSAxes`` est un plugin local, ce qui signifie qu'il est associé à un canal.
Une instance peut être ouverte pour chaque canal.

**Utilisation**

Tant que l'image possède un WCS valide, les axes WCS sont affichés.
Utilisez l'interface du plugin ou le fichier de configuration pour personnaliser
l'affichage des axes.

La grille est tracée dans le système de coordonnées WCS choisi pour le
canal et étiquetée dans le format d'affichage WCS choisi pour lui (p. ex.
« icrs » et « sexagesimal »), comme l'affichage du curseur : choisissez-les
avec les réglages « Coordonnées WCS » et « Affichage WCS » du plugin
``Preferences``.  La longitude est étiquetée en heures pour un système
équatorial (p. ex. « icrs », « fk5 ») et en degrés sinon (p. ex.
« galactic », « ecliptic »).

Pour tracer la grille dans un autre système ou format que ceux du canal
(p. ex. une grille galactique pendant que l'affichage du curseur est en
ICRS), choisissez-le avec les réglages « Coordonnées WCS » et « Affichage
WCS » de ce plugin ; « Canal », la valeur par défaut, suit ceux du canal.

Les lignes sont tracées à des valeurs rondes (p. ex. toutes les 10 secondes
ou toutes les 2 minutes d'arc), à peu près aussi nombreuses que le nombre
choisi pour RA et DEC, et étiquetées sans plus de précision que leur
espacement ne l'exige.  Une vue qui traverse RA 0h, ou qui contient un pôle,
reçoit une grille qui traverse 0h, ou des lignes de RA qui se rejoignent au
pôle et des cercles de déclinaison autour de lui.

Si l'image n'a pas de WCS, « Pas de WCS » est affiché au milieu de l'image à
la place de la grille, et « WCS incorrect » si son WCS ne parvient pas à
convertir les coordonnées.
