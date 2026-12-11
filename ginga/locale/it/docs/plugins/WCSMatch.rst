``WCSMatch`` è un plugin globale per il visualizzatore di immagini Ginga che
permette di allineare grossolanamente immagini con scale e orientamenti diversi
a scopo di visualizzazione, usando il sistema di coordinate mondiale (WCS)
delle immagini.  Può anche bloccare insieme le viste dei canali in base alla
posizione dei pixel.

**Tipo di plugin: Globale**

``WCSMatch`` è un plugin globale.  Può essere aperta una sola istanza.

**Uso**

Per usarlo, avvia semplicemente il plugin e, dall'interfaccia del plugin,
seleziona un canale dal menu a discesa « Canale di riferimento ».  L'immagine
contenuta in quel canale verrà usata come riferimento per sincronizzare le
immagini negli altri canali.

I canali verranno sincronizzati nella visualizzazione (panoramica, scala (zoom),
trasformazioni (capovolgimenti) e rotazione).  Le caselle « Allinea la
panoramica », « Allinea la scala », « Allinea le trasformazioni » e « Allinea la
rotazione » possono essere selezionate o meno per controllare quali attributi
vengono sincronizzati tra i canali.

Il menu a discesa « Allinea in base a: » sceglie come vengono allineate le
viste:

- « WCS » allinea le viste sul cielo: al centro di ogni canale viene mostrata
  la stessa posizione in cielo, con la stessa scala angolare e, per quanto
  possibile, con il nord e l'est nelle stesse direzioni.  Le immagini senza un
  WCS utilizzabile non vengono modificate.
- « Pixel » blocca le viste in base alla posizione dei pixel: al centro di
  ogni canale viene mostrato lo stesso pixel (X e Y dei dati), con la stessa
  scala, rotazione e trasformazioni.  Per questo le immagini non hanno
  bisogno di un WCS.

Per « sbloccare » completamente la sincronizzazione, seleziona semplicemente
« None » dal menu a discesa « Canale di riferimento ».

Attualmente non c'è modo di limitare i canali interessati dal plugin.
