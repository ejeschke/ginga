Plugin pour créer une mosaïque d'images en construisant une image composite.

**Type de plugin : Local**

``Mosaic`` est un plugin local, ce qui signifie qu'il est associé à un canal.
Une instance peut être ouverte pour chaque canal.

**Utilisation**

.. warning:: Cela peut consommer beaucoup de mémoire.

Ce plugin sert à construire automatiquement une image mosaïque dans le canal à
partir d'images fournies par l'utilisateur (p. ex. en utilisant ``FBrowser``).
La position d'une image dans la mosaïque est déterminée par son WCS (voir
« Méthode » ci-dessous pour le traitement de la distorsion).  Ceci est conçu
comme un outil d'aperçu rapide, et non comme un remplacement du « drizzling »
d'images qui rééchantillonne et combine correctement les images.  La mosaïque
n'existe qu'en mémoire, mais vous pouvez l'enregistrer dans un fichier FITS en
utilisant ``SaveImage``.

Lorsqu'une mosaïque sort de la mémoire, elle n'est plus accessible dans Ginga.
Pour éviter cela, vous devez configurer votre session de sorte que le cache de
données de Ginga soit suffisamment grand (voir « Customizing Ginga » dans le
manuel).

Pour créer une nouvelle mosaïque, définissez le FOV et faites glisser des
fichiers sur la fenêtre d'affichage.  Les images doivent avoir un WCS
fonctionnel.  Le WCS de la première image sera utilisé pour orienter les autres
tuiles.

**Contrôles**

Le contrôle « Méthode » sert à choisir une méthode pour mosaïquer les images de
la mosaïque.  Il a deux valeurs : 'simple' et 'warp' :

- 'simple' tentera de faire pivoter et de retourner les images selon le WCS.
  C'est une méthode rapide, au détriment de la précision.  Elle ne gérera pas
  les distorsions près du bord du champ qui devraient déformer l'image.
- 'warp' utilisera le WCS de chaque image pour projeter chaque pixel dans le
  repère du WCS de l'image de référence (en prenant le pixel le plus proche), ce
  qui corrige les différences d'échelle et de rotation, ainsi que la distorsion
  décrite par le WCS.  Elle est généralement un peu plus lente que la méthode
  simple.

Les deux méthodes placent chaque tuile au pixel entier le plus proche, sauf si
« Sous-pixel » est coché.  Les tuiles sont alors interpolées (de façon
bilinéaire), de sorte qu'elles sont placées à une petite fraction de pixel près.
Un pixel au bord d'une tuile qui n'est que partiellement couvert par celle-ci
est partagé avec la tuile voisine, selon la part du pixel que chacune couvre.
Notez que l'interpolation lisse un peu les données : le bruit est plus faible et
corrélé entre les pixels, et un pixel défectueux peut affecter jusqu'à quatre
pixels.  L'image qui oriente la mosaïque n'est pas modifiée, si elle est l'une
des tuiles.  « Sous-pixel » prend effet avec la prochaine nouvelle mosaïque.

La case « Nombre de threads » fixe combien de threads sont utilisés pour
charger les fichiers et transformer les tuiles.  Le bouton « Arrêter » arrête le
chargement ou la mosaïque ; les tuiles mosaïquées jusque-là sont conservées.

« Couche alpha » donne à la mosaïque une couche alpha (de transparence) qui est
transparente là où aucune tuile ne la couvre, de sorte que les espaces entre les
tuiles laissent voir le fond du visualiseur.  Sans elle, la mosaïque a les mêmes
dimensions que les tuiles (p. ex. une image 2D, ce qu'il faut pour l'enregistrer
dans un fichier FITS), et les espaces contiennent une valeur de remplissage :
NaN pour les données en virgule flottante, ou 0 pour les données entières (qui
ne peuvent pas contenir NaN).  Elle prend effet avec la prochaine nouvelle
mosaïque.

**Différence avec le plugin `Collage`**

- Alloue un seul grand tableau pour contenir tout le contenu de la mosaïque
- Plus lent à construire, mais peut être plus rapide à manipuler pour les
  grandes images résultantes
- Peut enregistrer la mosaïque comme un nouveau fichier de données
- Remplit les valeurs entre les tuiles avec une valeur de remplissage (peut être
  `NaN`)
