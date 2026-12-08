``Reproject`` riproietta un'immagine su un altro sistema di coordinate (World
Coordinate System, WCS), o rimuove la distorsione del suo WCS, usando il
pacchetto 'reproject', affiliato ad Astropy.

**Tipo di plugin: locale**

``Reproject`` è un plugin locale, il che significa che è associato a un
canale.  Si può aprire un'istanza per ogni canale.

**Requisiti**

Il pacchetto 'reproject' deve essere installato (ad es. ``pip install
reproject``).  Le immagini devono avere un WCS celeste che Astropy sappia
leggere (qualunque sia il pacchetto WCS che Ginga è impostato a usare: per la
riproiezione si usa Astropy).

**Uso**

*Riproiettare un'immagine sul WCS di un'altra immagine*

1. Avvia il plugin su un canale (dal menu « Operations », sotto « Utils »).
2. Carica nel canale l'immagine con il WCS su cui riproiettare (ad es.
   trascinandola sul visualizzatore) e clicca « Imposta WCS ».  L'immagine
   viene mostrata nel visualizzatore del plugin, dove compare brevemente
   « WCS impostato ».
3. Carica nel canale l'immagine da riproiettare, scegli il tipo e l'ordine
   della riproiezione e clicca « Riproietta ».
4. Al termine, l'immagine riproiettata viene aggiunta al canale, con il nome
   dell'immagine seguito da « -rpjt-<n> ».

Puoi caricare e riproiettare altre immagini sullo stesso WCS, o cliccare di
nuovo « Imposta WCS » in qualsiasi momento per salvarne un altro.

L'immagine riproiettata ha la proiezione, il punto di riferimento e
l'orientamento del WCS salvato, ma mantiene la scala dei pixel dell'immagine
riproiettata.  I due WCS possono essere in sistemi celesti diversi (ad es.
un'immagine galattica può essere riproiettata su un WCS equatoriale).  Il
risultato è grande quanto basta per contenere tutta l'immagine riproiettata,
che quindi non viene tagliata; i pixel che l'immagine non copre valgono NaN.
Una riproiezione con più di 16 volte i pixel dell'immagine viene rifiutata.

Il controllo « Griglia » può invece mettere il risultato sulla griglia di
pixel dell'immagine salvata (la sua scala dei pixel e il suo WCS, compresa
qualsiasi distorsione: polinomi SIP, o tabelle di HST, che vengono scritte
come estensioni del file del risultato):

- « Griglia salvata »: il risultato ha le dimensioni dell'immagine salvata,
  così le due coincidono pixel per pixel (ad es. per confrontarle, o usarne
  una come maschera dell'altra).  Le parti dell'immagine che cadono fuori
  dall'immagine salvata vengono tagliate.
- « Griglia salvata, estesa »: i pixel sono quelli dell'immagine salvata, ma
  il risultato copre sia l'immagine salvata sia tutta l'immagine, così nulla
  viene tagliato.  L'area dell'immagine salvata ne è una parte, spostata di
  un numero intero di pixel (il suo WCS dà lo spostamento).  Un risultato con
  più di 16 volte i pixel della più grande delle due immagini viene
  rifiutato.

*Rimuovere la distorsione*

Il WCS di alcune immagini include una distorsione: il cielo non è proiettato
sui pixel dalla sola proiezione, ma anche da polinomi (coefficienti SIP, come
nelle immagini di HST, di Spitzer e molte altre) o da tabelle (come nelle
immagini di HST; vengono lette dal file dell'immagine).  Ginga usa la
distorsione per le coordinate celesti dell'immagine, ma i pixel stessi sono
distorti: ad es. le stelle non sono dove le metterebbe una proiezione
semplice, e l'immagine non coincide pixel per pixel con altre.  « Correggi
distorsione » crea una copia dell'immagine senza la distorsione:

1. Avvia il plugin su un canale e caricaci l'immagine.  « Correggi
   distorsione » è attivo se il suo WCS ha una distorsione (« Imposta WCS »
   non serve).
2. Scegli il tipo e l'ordine della riproiezione (come per « Riproietta ») e
   clicca « Correggi distorsione ».
3. Al termine, l'immagine corretta viene aggiunta al canale, con il nome
   dell'immagine seguito da « -rpjt-<n> ».

L'immagine corretta ha il WCS dell'immagine senza la distorsione: la stessa
proiezione, lo stesso punto di riferimento, lo stesso orientamento e la
stessa scala dei pixel, così i suoi pixel sono dove li mette il WCS
dell'immagine senza distorsione.  È grande quanto basta per contenere tutta
l'immagine corretta (i pixel che l'immagine non copre valgono NaN), quindi di
solito è un po' più grande dell'immagine, e il suo pixel di riferimento viene
spostato di conseguenza.  Poiché il suo WCS è una proiezione semplice, può
essere usata con strumenti che non gestiscono la distorsione, o salvata con
« Imposta WCS » per riproiettarvi altre immagini.  Il controllo « Griglia »
non viene usato.

**Controlli**

- « Riproietta » riproietta l'immagine del canale sul WCS salvato (è attivo
  una volta salvato un WCS).
- « Imposta WCS » salva il WCS dell'immagine del canale come quello su cui
  riproiettare.
- « Correggi distorsione » rimuove la distorsione del WCS dell'immagine del
  canale (è attivo solo se il suo WCS ha una distorsione; vedi sopra).
- « Tipo » sceglie l'algoritmo di riproiezione del pacchetto 'reproject':

  - 'interp': interpolazione (il più veloce);
  - 'adaptive': l'algoritmo adattivo e anti-aliasing di DeForest (2004);
  - 'exact': la sovrapposizione esatta dei pixel sul cielo (il più preciso,
    e il più lento).

- « Ordine » è l'ordine di interpolazione per 'interp' ('nearest-neighbor',
  'bilinear', 'biquadratic' o 'bicubic').  Per 'adaptive' si chiama
  « Nucleo » e sceglie il nucleo ('gaussian' o 'hann'); non è usato per
  'exact'.
- « Griglia » sceglie la griglia di pixel del risultato: « Scala
  dell'immagine » (il WCS salvato alla scala dei pixel dell'immagine),
  « Griglia salvata » o « Griglia salvata, estesa » (vedi sopra).  Non è
  usato da « Correggi distorsione ».
- La riga di stato mostra « In corso... » mentre una riproiezione è in
  esecuzione, e la barra di avanzamento mostra a che punto è.  « Ferma » la
  ferma (e non viene aggiunta alcuna immagine).  I pulsanti sono disattivati
  mentre una riproiezione è in esecuzione.

L'immagine riproiettata viene anche scritta con il suo nome, come file FITS,
nella directory temporanea del sistema.
