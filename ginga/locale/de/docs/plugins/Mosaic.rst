Plugin zum Erstellen eines Bildmosaiks durch Konstruktion eines Kompositbildes.

**Plugin-Typ: Lokal**

``Mosaic`` ist ein lokales Plugin, das heißt, es ist einem Kanal zugeordnet.
Für jeden Kanal kann eine Instanz geöffnet werden.

**Verwendung**

.. warning:: Dies kann sehr speicherintensiv sein.

Dieses Plugin dient dazu, im Kanal automatisch ein Mosaikbild aus vom Benutzer
bereitgestellten Bildern zu erstellen (z. B. mit ``FBrowser``).
Die Position eines Bildes im Mosaik wird durch sein WCS bestimmt (siehe
„Methode“ unten zur Behandlung von Verzeichnungen).  Dies ist als
Schnellansicht-Werkzeug gedacht, nicht als Ersatz für ein Image-Drizzling, das
die Bilder korrekt neu abtastet und kombiniert.  Das Mosaik existiert nur im
Speicher, doch Sie können es mit ``SaveImage`` in eine FITS-Datei speichern.

Fällt ein Mosaik aus dem Speicher, ist es in Ginga nicht mehr zugänglich.  Um
dies zu vermeiden, müssen Sie Ihre Sitzung so konfigurieren, dass Ihr
Ginga-Datencache ausreichend groß ist (siehe „Customizing Ginga“ im Handbuch).

Um ein neues Mosaik zu erstellen, legen Sie das FOV fest und ziehen Sie Dateien
auf das Anzeigefenster.  Die Bilder müssen ein funktionierendes WCS besitzen.
Das WCS des ersten Bildes wird zur Ausrichtung der anderen Kacheln verwendet.

**Steuerelemente**

Das Steuerelement „Methode“ dient zur Wahl einer Methode zum Mosaizieren der
Bilder im Mosaik.  Es hat zwei Werte: 'simple' und 'warp':

- 'simple' versucht, die Bilder gemäß dem WCS zu drehen und zu spiegeln.  Es ist
  eine schnelle Methode auf Kosten der Genauigkeit.  Es behandelt keine
  Verzeichnungen am Feldrand, die das Bild verzerren sollten.
- 'warp' verwendet das WCS jedes Bildes, um jedes Pixel in das Bezugssystem des
  WCS des Referenzbildes abzubilden (mit dem nächstgelegenen Pixel).  Das
  korrigiert Unterschiede in Maßstab und Drehung sowie die vom WCS beschriebene
  Verzeichnung.  Es ist meist etwas langsamer als die einfache Methode.

Beide Methoden platzieren jede Kachel auf das nächste ganze Pixel, sofern nicht
„Subpixel“ aktiviert ist.  Dann werden die Kacheln (bilinear) interpoliert,
sodass sie auf einen kleinen Bruchteil eines Pixels genau platziert werden.  Ein
Pixel am Rand einer Kachel, das nur teilweise von ihr bedeckt ist, wird mit der
benachbarten Kachel geteilt, je nachdem, wie viel des Pixels jede bedeckt.
Beachten Sie, dass das Interpolieren die Daten etwas glättet: Das Rauschen ist
geringer und zwischen den Pixeln korreliert, und ein defektes Pixel kann bis zu
vier Pixel beeinflussen.  Das Bild, das das Mosaik ausrichtet, wird nicht
verändert, falls es eine der Kacheln ist.  „Subpixel“ wirkt ab dem nächsten
neuen Mosaik.

Das Feld „Anzahl Threads“ legt fest, wie viele Threads zum Laden der Dateien und
zum Transformieren der Kacheln verwendet werden.  Die Schaltfläche „Stopp“
beendet das Laden oder Mosaizieren; die bis dahin mosaizierten Kacheln bleiben
erhalten.

„Alpha-Ebene“ gibt dem Mosaik eine Alpha-(Transparenz-)Ebene, die dort
transparent ist, wo keine Kachel liegt, sodass in den Lücken zwischen den
Kacheln der Hintergrund des Betrachters zu sehen ist.  Ohne sie hat das Mosaik
dieselben Dimensionen wie die Kacheln (z. B. ein 2D-Bild, wie man es in eine
FITS-Datei speichern möchte), und die Lücken enthalten einen Füllwert: NaN für
Gleitkommadaten oder 0 für Ganzzahldaten (die kein NaN aufnehmen können).  Die
Einstellung wirkt ab dem nächsten neuen Mosaik.

**Unterschied zum Plugin `Collage`**

- Reserviert ein einziges großes Array für den gesamten Mosaikinhalt
- Langsamer im Aufbau, aber die Bearbeitung großer Ergebnisbilder kann schneller
  sein
- Kann das Mosaik als neue Datendatei speichern
- Füllt Werte zwischen den Kacheln mit einem Füllwert (kann `NaN` sein)
