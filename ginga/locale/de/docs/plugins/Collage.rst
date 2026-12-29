
Plugin zum Erstellen eines Bildmosaiks mit der Collage-Methode.

**Plugin-Typ: Lokal**

``Collage`` ist ein lokales Plugin, das heißt, es ist einem Kanal zugeordnet.
Für jeden Kanal kann eine Instanz geöffnet werden.

**Verwendung**

Dieses Plugin dient dazu, im Kanalbetrachter automatisch eine Mosaik-Collage aus
vom Benutzer bereitgestellten Bildern zu erstellen.  Die Position eines Bildes
auf der Collage wird durch sein WCS bestimmt (siehe „Methode“ unten zur
Behandlung von Verzeichnungen).  Dies ist als Schnellansicht-Werkzeug gedacht,
nicht als Ersatz für ein Image-Drizzling, das die Bilder korrekt neu abtastet
und kombiniert.

Die Collage existiert nur als Plot auf der Ginga-Leinwand.  Es wird kein neues
Einzelbild erstellt (wenn Sie das möchten, siehe das Plugin „Mosaic“).  Einige
Plugins, die auf Einzelbildern arbeiten sollen, funktionieren mit einer Collage
möglicherweise nicht korrekt.

Um eine neue Collage zu erstellen, klicken Sie auf die Schaltfläche „Neue
Collage“ und ziehen Sie Dateien auf das Anzeigefenster (z. B. können Dateien aus
dem `FBrowser`-Plugin gezogen werden).  Die Bilder müssen ein funktionierendes
WCS besitzen.  Das zuerst verarbeitete Bild wird geladen, und sein WCS wird zur
Ausrichtung der anderen Kacheln verwendet.  Sie können einer vorhandenen Collage
neue Bilder hinzufügen, indem Sie einfach weitere Dateien ziehen.

**Steuerelemente**

Das Steuerelement „Methode“ dient zur Wahl einer Methode zum Mosaizieren der
Bilder in der Collage.  Es hat zwei Werte: 'simple' und 'warp':

- 'simple' versucht, die Bilder gemäß dem WCS zu drehen und zu spiegeln.  Es ist
  eine schnelle Methode auf Kosten der Genauigkeit.  Es behandelt keine
  Verzeichnungen am Feldrand, die das Bild verzerren sollten.
- 'warp' verwendet das WCS jedes Bildes, um jedes Pixel in das Bezugssystem des
  WCS des Referenzbildes abzubilden (mit dem nächstgelegenen Pixel).  Das
  korrigiert Unterschiede in Maßstab und Drehung sowie die vom WCS beschriebene
  Verzeichnung.  Es ist meist etwas langsamer als die einfache Methode.

Ist „Subpixel“ aktiviert, werden die Kacheln (bilinear) auf die Pixel des ersten
Bildes interpoliert, sodass sie mit beiden Methoden auf einen kleinen Bruchteil
eines Pixels genau platziert werden.  Wo sich Kacheln an ihren Rändern ein Pixel
teilen, wird die oberste angezeigt (das Plugin „Mosaic“ kann sie kombinieren).
Beachten Sie, dass das Interpolieren die Daten etwas glättet: Das Rauschen ist
geringer und zwischen den Pixeln korreliert, und ein defektes Pixel kann bis zu
vier Pixel beeinflussen.  „Subpixel“ wirkt für Kacheln, die nach der Änderung
hinzugefügt werden.

Aktivieren Sie die Schaltfläche „Collage-HDUs“, damit `Collage` versucht, alle
Bild-HDUs in einer gezogenen Datei zu plotten, statt nur der ersten gefundenen.

Aktivieren Sie „Bilder beschriften“, damit das Plugin den Namen jedes Bildes
über jede geplottete Kachel zeichnet.

Ist „Hintergrund angleichen“ aktiviert, wird der Hintergrund jeder Kachel
relativ zum Median der zuerst geplotteten Kachel angepasst (eine Art grobe
Glättung).

Das Feld „Anzahl Threads“ legt fest, wie viele Threads zum Laden der Dateien und
zum Transformieren der Kacheln verwendet werden.  Die Verwendung mehrerer
Threads beschleunigt das Erstellen einer Collage aus vielen Dateien in der
Regel.  Die Schaltfläche „Stopp“ beendet das Laden oder Transformieren; die bis
dahin fertigen Kacheln werden geplottet.

**Unterschied zum Plugin `Mosaic`**

- Reserviert kein großes Array für den gesamten Mosaikinhalt
- Kein Bedarf, ein Ausgabe-FOV anzugeben oder sich darum zu kümmern
- Kann das Ergebnis schneller anzeigen (hängt ein wenig von den Einzelbildern ab)
- Einige Plugins funktionieren mit einer Collage nicht korrekt oder sind langsamer
- Kann die Collage nicht als Datendatei speichern (Sie können aber „ScreenShot“
  verwenden)

Es ist über ``~/.ginga/plugin_Collage.cfg`` anpassbar, wobei ``~`` Ihr
HOME-Verzeichnis ist:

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
