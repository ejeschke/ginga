Plugin per creare un mosaico di immagini costruendo un'immagine composita.

**Tipo di plugin: Locale**

``Mosaic`` è un plugin locale, il che significa che è associato a un canale.
È possibile aprire un'istanza per ciascun canale.

**Uso**

.. warning:: Questo può richiedere molta memoria.

Questo plugin serve a costruire automaticamente un'immagine mosaico nel canale
usando immagini fornite dall'utente (ad es. usando ``FBrowser``).
La posizione di un'immagine nel mosaico è determinata dal suo WCS (vedi
« Metodo » più sotto per come viene gestita la distorsione).  È pensato come uno
strumento di visione rapida, non come un sostituto del « drizzling » di immagini
che ricampiona e combina correttamente le immagini.  Il mosaico esiste solo in
memoria, ma puoi salvarlo in un file FITS usando ``SaveImage``.

Quando un mosaico esce dalla memoria, non è più accessibile in Ginga.  Per
evitarlo, devi configurare la sessione in modo che la cache dati di Ginga sia
sufficientemente grande (vedi « Customizing Ginga » nel manuale).

Per creare un nuovo mosaico, imposta il FOV e trascina i file sulla finestra di
visualizzazione.  Le immagini devono avere un WCS funzionante.  Il WCS della
prima immagine verrà usato per orientare le altre tessere.

**Controlli**

Il controllo « Metodo » serve a scegliere un metodo per comporre a mosaico le
immagini del mosaico.  Ha due valori: 'simple' e 'warp':

- 'simple' tenterà di ruotare e capovolgere le immagini secondo il WCS.  È un
  metodo veloce, a scapito della precisione.  Non gestirà le distorsioni vicino
  al bordo del campo che dovrebbero deformare l'immagine.
- 'warp' userà il WCS di ogni immagine per proiettare ogni pixel nel sistema
  del WCS dell'immagine di riferimento (prendendo il pixel più vicino), il che
  corregge le differenze di scala e di rotazione, e la distorsione descritta
  dal WCS.  Di solito è un po' più lento del metodo semplice.

Entrambi i metodi posizionano ogni tessera sul pixel intero più vicino, a meno
che « Subpixel » non sia selezionato.  In tal caso le tessere vengono interpolate
(in modo bilineare), così da essere posizionate con la precisione di una piccola
frazione di pixel.  Un pixel al bordo di una tessera che ne è coperto solo in
parte viene condiviso con la tessera adiacente, in base a quanto del pixel copre
ciascuna.  Si noti che l'interpolazione attenua un po' i dettagli dei dati: il
rumore è minore e correlato tra i pixel, e un pixel difettoso può influire su un
massimo di quattro pixel.  L'immagine che orienta il mosaico non viene
modificata, se è una delle tessere.  « Subpixel » ha effetto con il prossimo
nuovo mosaico.

La casella « Numero di thread » imposta quanti thread vengono usati per caricare
i file e trasformare le tessere.  Il pulsante « Ferma » interrompe il
caricamento o la composizione del mosaico; le tessere composte fino a quel
momento vengono mantenute.

« Livello alfa » dà al mosaico un livello alfa (di trasparenza) che è
trasparente dove nessuna tessera lo copre, così negli spazi tra le tessere si
vede lo sfondo del visualizzatore.  Senza di esso, il mosaico ha le stesse
dimensioni delle tessere (ad es. un'immagine 2D, che è ciò che serve per
salvarlo in un file FITS), e gli spazi contengono un valore di riempimento: NaN
per i dati in virgola mobile, o 0 per i dati interi (che non possono contenere
NaN).  Ha effetto con il prossimo nuovo mosaico.

**Differenza rispetto al plugin `Collage`**

- Alloca un unico grande array per contenere tutto il contenuto del mosaico
- Più lento da costruire, ma può essere più rapido da manipolare per grandi
  immagini risultanti
- Può salvare il mosaico come un nuovo file di dati
- Riempie i valori tra le tessere con un valore di riempimento (può essere
  `NaN`)
