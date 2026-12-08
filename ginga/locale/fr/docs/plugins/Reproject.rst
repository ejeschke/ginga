``Reproject`` reprojette une image sur un autre système de coordonnées
(World Coordinate System, WCS), ou supprime la distorsion de son WCS, à l'aide
du paquet 'reproject' affilié à Astropy.

**Type de plugin : local**

``Reproject`` est un plugin local, ce qui signifie qu'il est associé à un
canal.  Une instance peut être ouverte pour chaque canal.

**Prérequis**

Le paquet 'reproject' doit être installé (p. ex. ``pip install reproject``).
Les images doivent avoir un WCS céleste qu'Astropy sait lire (quel que soit
le paquet WCS utilisé par Ginga : la reprojection utilise Astropy).

**Utilisation**

*Reprojeter une image sur le WCS d'une autre image*

1. Démarrez le plugin sur un canal (menu « Operations », sous « Utils »).
2. Chargez dans le canal l'image dont le WCS est celui sur lequel reprojeter
   (p. ex. en la faisant glisser sur l'afficheur) et cliquez sur « Définir le
   WCS ».  L'image s'affiche dans l'afficheur du plugin et « WCS défini » y
   apparaît brièvement.
3. Chargez dans le canal l'image à reprojeter, choisissez le type et l'ordre
   de la reprojection, puis cliquez sur « Reprojeter ».
4. Une fois terminé, l'image reprojetée est ajoutée au canal, sous le nom de
   l'image suivi de « -rpjt-<n> ».

Vous pouvez charger et reprojeter d'autres images sur le même WCS, ou cliquer
à nouveau sur « Définir le WCS » à tout moment pour en enregistrer un autre.

L'image reprojetée a la projection, le point de référence et l'orientation du
WCS enregistré, mais garde l'échelle des pixels de l'image reprojetée.  Les
deux WCS peuvent être dans des repères célestes différents (p. ex. une image
galactique peut être reprojetée sur un WCS équatorial).  Le résultat est
juste assez grand pour contenir toute l'image reprojetée, qui n'est donc pas
rognée ; les pixels que l'image ne couvre pas valent NaN.  Une reprojection
qui aurait plus de 16 fois les pixels de l'image est refusée.

Le contrôle « Grille » permet au contraire de placer le résultat sur la grille
de pixels de l'image enregistrée (son échelle des pixels et son WCS, y
compris toute distorsion : polynômes SIP, ou tables de HST, qui sont écrites
comme extensions du fichier du résultat) :

- « Grille enregistrée » : le résultat a la taille de l'image enregistrée, de
  sorte que les deux se superposent pixel pour pixel (p. ex. pour les
  comparer, ou utiliser l'une comme masque de l'autre).  Les parties de
  l'image situées hors de l'image enregistrée sont coupées.
- « Grille enregistrée, étendue » : les pixels sont ceux de l'image
  enregistrée, mais le résultat couvre à la fois l'image enregistrée et toute
  l'image, de sorte que rien n'est coupé.  La zone de l'image enregistrée en
  est une partie, décalée d'un nombre entier de pixels (son WCS donne le
  décalage).  Un résultat de plus de 16 fois les pixels de la plus grande des
  deux images est refusé.

*Supprimer la distorsion*

Le WCS de certaines images comprend une distorsion : le ciel n'est pas projeté
sur les pixels par la seule projection, mais aussi par des polynômes
(coefficients SIP, comme dans les images de HST, de Spitzer et bien d'autres)
ou des tables (comme dans les images de HST ; elles sont lues dans le fichier
de l'image).  Ginga utilise la distorsion pour les coordonnées célestes de
l'image, mais les pixels eux-mêmes sont déformés : p. ex. les étoiles ne sont
pas là où une projection simple les placerait, et l'image ne se superpose pas
pixel pour pixel aux autres.  « Corriger la distorsion » crée une copie de
l'image sans la distorsion :

1. Démarrez le plugin sur un canal et chargez-y l'image.  « Corriger la
   distorsion » est activé si son WCS a une distorsion (« Définir le WCS »
   n'est pas nécessaire).
2. Choisissez le type et l'ordre de la reprojection (comme pour
   « Reprojeter ») et cliquez sur « Corriger la distorsion ».
3. Une fois terminé, l'image corrigée est ajoutée au canal, sous le nom de
   l'image suivi de « -rpjt-<n> ».

L'image corrigée a le WCS de l'image sans la distorsion : la même projection,
le même point de référence, la même orientation et la même échelle des
pixels, de sorte que ses pixels sont là où le WCS de l'image sans distorsion
les place.  Elle est juste assez grande pour contenir toute l'image corrigée
(les pixels que l'image ne couvre pas valent NaN) ; elle est donc en général
un peu plus grande que l'image, et son pixel de référence est déplacé en
conséquence.  Son WCS étant une projection simple, elle peut être utilisée
avec des outils qui ne gèrent pas la distorsion, ou enregistrée avec
« Définir le WCS » pour y reprojeter d'autres images.  Le contrôle « Grille »
n'est pas utilisé.

**Contrôles**

- « Reprojeter » reprojette l'image du canal sur le WCS enregistré (il est
  activé dès qu'un WCS a été enregistré).
- « Définir le WCS » enregistre le WCS de l'image du canal comme celui sur
  lequel reprojeter.
- « Corriger la distorsion » supprime la distorsion du WCS de l'image du canal
  (il n'est activé que si son WCS a une distorsion ; voir ci-dessus).
- « Type » choisit l'algorithme de reprojection du paquet 'reproject' :

  - 'interp' : interpolation (le plus rapide) ;
  - 'adaptive' : l'algorithme adaptatif et anti-repliement de DeForest
    (2004) ;
  - 'exact' : le recouvrement exact des pixels sur le ciel (le plus précis,
    et le plus lent).

- « Ordre » est l'ordre d'interpolation pour 'interp' ('nearest-neighbor',
  'bilinear', 'biquadratic' ou 'bicubic').  Pour 'adaptive', il s'appelle
  « Noyau » et choisit le noyau ('gaussian' ou 'hann') ; il n'est pas utilisé
  pour 'exact'.
- « Grille » choisit la grille de pixels du résultat : « Échelle de l'image »
  (le WCS enregistré à l'échelle des pixels de l'image), « Grille
  enregistrée » ou « Grille enregistrée, étendue » (voir ci-dessus).  Il
  n'est pas utilisé par « Corriger la distorsion ».
- La ligne d'état affiche « En cours... » pendant une reprojection, et la
  barre de progression montre où elle en est.  « Arrêter » l'arrête (et
  aucune image n'est ajoutée).  Les boutons sont désactivés pendant une
  reprojection.

L'image reprojetée est aussi écrite sous son nom, comme fichier FITS, dans le
répertoire temporaire du système.
