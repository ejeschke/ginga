
Plugin pour créer une mosaïque d'images via la méthode du collage.

**Type de plugin : Local**

``Collage`` est un plugin local, ce qui signifie qu'il est associé à un canal.
Une instance peut être ouverte pour chaque canal.

**Utilisation**

Ce plugin sert à créer automatiquement un collage mosaïque dans le visualiseur
de canal à partir d'images fournies par l'utilisateur.  La position d'une image
sur le collage est déterminée par son WCS (voir « Méthode » ci-dessous pour le
traitement de la distorsion).  Ceci est conçu comme un outil d'aperçu rapide,
et non comme un remplacement du « drizzling » d'images qui rééchantillonne et
combine correctement les images.

Le collage n'existe que sous forme de tracé sur le canevas de Ginga.  Aucune
nouvelle image individuelle n'est réellement construite (si vous le souhaitez,
voir le plugin « Mosaic »).  Certains plugins censés opérer sur des images
individuelles peuvent ne pas fonctionner correctement avec un collage.

Pour créer un nouveau collage, cliquez sur le bouton « Nouveau collage » et
faites glisser des fichiers sur la fenêtre d'affichage (p. ex. les fichiers
peuvent être glissés depuis le plugin `FBrowser`).  Les images doivent avoir un
WCS fonctionnel.  La première image traitée sera chargée et son WCS sera utilisé
pour orienter les autres tuiles.  Vous pouvez ajouter de nouvelles images à un
collage existant simplement en faisant glisser des fichiers supplémentaires.

**Contrôles**

Le contrôle « Méthode » sert à choisir une méthode pour mosaïquer les images du
collage.  Il a deux valeurs : 'simple' et 'warp' :

- 'simple' tentera de faire pivoter et de retourner les images selon le WCS.
  C'est une méthode rapide, au détriment de la précision.  Elle ne gérera pas
  les distorsions près du bord du champ qui devraient déformer l'image.
- 'warp' utilisera le WCS de chaque image pour projeter chaque pixel dans le
  repère du WCS de l'image de référence (en prenant le pixel le plus proche), ce
  qui corrige les différences d'échelle et de rotation, ainsi que la distorsion
  décrite par le WCS.  Elle est généralement un peu plus lente que la méthode
  simple.

Si « Sous-pixel » est coché, les tuiles sont interpolées (de façon bilinéaire)
sur les pixels de la première image, de sorte qu'elles sont placées à une petite
fraction de pixel près avec l'une ou l'autre méthode.  Là où des tuiles
partagent un pixel à leurs bords, celle du dessus est affichée (le plugin
« Mosaic » peut les combiner).  Notez que l'interpolation lisse un peu les
données : le bruit est plus faible et corrélé entre les pixels, et un pixel
défectueux peut affecter jusqu'à quatre pixels.  « Sous-pixel » prend effet pour
les tuiles ajoutées après sa modification.

Cochez le bouton « HDU du collage » pour que `Collage` tente de tracer toutes
les HDU d'image d'un fichier glissé au lieu de seulement la première trouvée.

Cochez « Étiqueter les images » pour que le plugin dessine le nom de chaque
image sur chaque tuile tracée.

Si « Égaliser l'arrière-plan » est coché, l'arrière-plan de chaque tuile est
ajusté par rapport à la médiane de la première tuile tracée (une sorte de
lissage grossier).

La case « Nombre de threads » fixe combien de threads sont utilisés pour
charger les fichiers et transformer les tuiles.  Utiliser plusieurs threads
accélère généralement la création d'un collage de nombreux fichiers.  Le bouton
« Arrêter » arrête le chargement ou la transformation ; les tuiles terminées
jusque-là sont tracées.

**Différence avec le plugin `Mosaic`**

- N'alloue pas un grand tableau pour contenir tout le contenu de la mosaïque
- Pas besoin de spécifier le FOV de sortie ni de s'en soucier
- Peut afficher le résultat plus rapidement (dépend un peu des images
  constituantes)
- Certains plugins ne fonctionneront pas correctement avec un collage, ou seront
  plus lents
- Ne peut pas enregistrer le collage comme fichier de données (mais vous pouvez
  utiliser « ScreenShot »)

Il est personnalisable à l'aide de ``~/.ginga/plugin_Collage.cfg``, où ``~`` est
votre répertoire HOME :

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
