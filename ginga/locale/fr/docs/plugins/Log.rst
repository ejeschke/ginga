Consultez la sortie de journalisation du visualiseur de référence.

**Type de plugin : Global**

``Log`` est un plugin global.  Une seule instance peut être ouverte.

**Utilisation**

Le plugin ``Log`` construit une interface comprenant un grand widget de texte
défilant qui affiche la sortie active du journaliseur.  La sortie la plus
récente apparaît en bas.  Cela peut être utile pour résoudre les problèmes.

Chaque ligne indique, après l'heure et le niveau du message, la *zone de
journalisation* dont il provient (``-`` s'il n'y en a pas) : p. ex.
``render`` (le dessin des visionneuses), ``viewer.image`` (une
visionneuse d'images), ``data.image`` (une image), ``plugin.pick`` (le
plugin ``Pick``) ou ``ginga`` (la visionneuse de référence elle-même).  Le
niveau de chaque zone peut être réglé à part du reste.

Les contrôles sont :

* « Niveau » règle le niveau des messages affichés ici : « Error »,
  « Warn », « Info » ou « Debug », du moins de messages au plus.  Il ne
  change pas ce qui est écrit dans le fichier journal (``--log``) ni dans
  le terminal (``--stderr``), dont le niveau est réglé avec
  ``--loglevel``.  Il part du réglage ``loglevel`` de ``general.cfg``
  (INFO par défaut).
* « Historique » règle le nombre de messages conservés (p. ex. ne garder
  que les 1000 derniers messages).
* « Zone » choisit une zone de journalisation, et « Niveau de la zone »
  règle son niveau : celui de ses messages partout où ils sont écrits (ici,
  dans le fichier journal et dans le terminal).  « Default » lui fait
  suivre le niveau de la zone dont elle fait partie (p. ex. ``viewer`` pour
  ``viewer.image``), ou sinon celui du reste.  Une zone qui fait partie
  d'une autre suit le niveau donné à celle-ci, à moins d'avoir le sien.
* « Seulement cette zone », si elle est cochée, n'affiche que les messages
  de la zone choisie avec « Zone » (et des zones qui en font partie).
* « Défilement auto », si elle est cochée, fait défiler le grand
  widget de texte jusqu'à la fin à mesure que de nouveaux messages sont
  ajoutés.  Décochez-la si vous voulez parcourir et étudier les messages
  plus anciens.
* « Effacer » efface les messages, de sorte que seuls les nouveaux
  s'affichent.
* « Enregistrer » enregistre les messages affichés dans un fichier.
