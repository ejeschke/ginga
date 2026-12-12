Visualizza l'output di registro del visualizzatore di riferimento.

**Tipo di plugin: Globale**

``Log`` è un plugin globale.  Può essere aperta una sola istanza.

**Uso**

Il plugin ``Log`` costruisce un'interfaccia che include un grande widget di
testo scorrevole che mostra l'output attivo del logger.  L'output più recente
compare in basso.  Questo può essere utile per la risoluzione dei problemi.

Ogni riga mostra, dopo l'ora e il livello del messaggio, l'*area di
registrazione* da cui proviene (``-`` se nessuna): ad es. ``render`` (il
disegno dei visualizzatori), ``viewer.image`` (un visualizzatore di
immagini), ``data.image`` (un'immagine), ``plugin.pick`` (il plugin
``Pick``) o ``ginga`` (il visualizzatore di riferimento stesso).  Il
livello di ogni area può essere impostato separatamente dal resto.

I controlli sono:

* «Livello» imposta il livello dei messaggi mostrati qui: «Error», «Warn»,
  «Info» o «Debug», dal minor numero di messaggi al maggiore.  Non cambia
  ciò che viene scritto nel file di registro (``--log``) o nel terminale
  (``--stderr``), il cui livello si imposta con ``--loglevel``.  Parte
  dall'impostazione ``loglevel`` di ``general.cfg`` (INFO per
  impostazione predefinita).
* «Cronologia» imposta quanti messaggi conservare (ad es. conservare solo
  gli ultimi 1000 messaggi).
* «Area» sceglie un'area di registrazione, e «Livello dell'area» ne
  imposta il livello: il livello dei suoi messaggi ovunque vengano scritti
  (qui, nel file di registro e nel terminale).  «Default» le fa seguire il
  livello dell'area di cui fa parte (ad es. ``viewer`` per
  ``viewer.image``), o altrimenti quello del resto.  Un'area che fa parte
  di un'altra segue il livello dato a quella, a meno che non ne abbia uno
  proprio.
* «Solo quest'area», se selezionata, mostra solo i messaggi dell'area
  scelta con «Area» (e delle aree che ne fanno parte).
* «Scorrimento automatico», se selezionata, fa scorrere il grande widget di
  testo fino alla fine man mano che vengono aggiunti nuovi messaggi.
  Deselezionala se vuoi esaminare con calma i messaggi più vecchi.
* «Cancella» cancella i messaggi, così che compaiano solo quelli nuovi.
* «Salva» salva in un file i messaggi mostrati.
