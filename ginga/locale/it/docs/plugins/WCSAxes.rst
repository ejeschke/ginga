Un plugin per generare una sovrapposizione di assi WCS nell'immagine caricata.

**Tipo di plugin: Locale**

``WCSAxes`` è un plugin locale, il che significa che è associato a un canale.
È possibile aprire un'istanza per ciascun canale.

**Uso**

Finché l'immagine possiede un WCS valido, verranno visualizzati gli assi WCS.
Usa l'interfaccia del plugin o il file di configurazione per personalizzare la
visualizzazione degli assi.

La griglia è disegnata nel sistema di coordinate WCS scelto per il canale ed
etichettata nel formato di visualizzazione WCS scelto per esso (ad es. "icrs" e
"sexagesimal"), come la lettura del cursore: sceglieteli con i controlli
"Coordinate WCS" e "Visualizzazione WCS" del plugin ``Preferences``.  La
longitudine è etichettata in ore per un sistema equatoriale (ad es. "icrs",
"fk5") e in gradi negli altri casi (ad es. "galactic", "ecliptic").

Per disegnare la griglia in un sistema o formato diverso da quelli del
canale (ad es. una griglia galattica mentre la lettura del cursore è in
ICRS), sceglietelo con i controlli "Coordinate WCS" e "Visualizzazione WCS"
di questo plugin; "Canale", il valore predefinito, segue quelli del canale.

Le linee sono tracciate a valori tondi (ad es. ogni 10 secondi o ogni 2
primi d'arco), più o meno quante quelle impostate per RA e DEC, ed
etichettate senza più precisione di quanta ne richieda la loro spaziatura.
Una vista che attraversa RA 0h, o che contiene un polo, ottiene una griglia
che attraversa 0h, oppure linee di RA che si incontrano nel polo e cerchi di
declinazione attorno ad esso.

Se l'immagine non ha un WCS, al posto della griglia viene mostrato "Nessun
WCS" al centro dell'immagine, e "WCS errato" se il suo WCS non riesce a
convertire le coordinate.
