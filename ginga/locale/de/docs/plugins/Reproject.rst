``Reproject`` reprojiziert ein Bild auf ein anderes World Coordinate System
(WCS) oder entfernt die Verzeichnung seines WCS, mit dem zu Astropy gehörenden
Paket 'reproject'.

**Plugin-Typ: Lokal**

``Reproject`` ist ein lokales Plugin, d. h. es ist einem Kanal zugeordnet.
Für jeden Kanal kann eine Instanz geöffnet werden.

**Voraussetzungen**

Das Paket 'reproject' muss installiert sein (z. B. ``pip install reproject``).
Die Bilder müssen ein himmelsbezogenes WCS haben, das Astropy lesen kann
(gleich welches WCS-Paket Ginga verwenden soll: für die Reprojektion wird
Astropy verwendet).

**Verwendung**

*Ein Bild auf das WCS eines anderen Bildes reprojizieren*

1. Starten Sie das Plugin in einem Kanal (im Menü „Operations“ unter
   „Utils“).
2. Laden Sie das Bild mit dem WCS, auf das reprojiziert werden soll, in den
   Kanal (z. B. indem Sie es auf den Viewer ziehen) und klicken Sie auf „WCS
   festlegen“.  Das Bild wird im Viewer des Plugins angezeigt, und dort
   erscheint kurz „WCS festgelegt“.
3. Laden Sie das zu reprojizierende Bild in den Kanal, wählen Sie Typ und
   Ordnung der Reprojektion und klicken Sie auf „Reprojizieren“.
4. Wenn sie fertig ist, wird das reprojizierte Bild dem Kanal hinzugefügt,
   mit dem Namen des Bildes gefolgt von „-rpjt-<n>“.

Sie können weitere Bilder laden und auf dasselbe WCS reprojizieren oder
jederzeit erneut auf „WCS festlegen“ klicken, um ein anderes zu speichern.

Das reprojizierte Bild hat die Projektion, den Bezugspunkt und die
Ausrichtung des gespeicherten WCS, behält aber den Pixelmaßstab des
reprojizierten Bildes.  Die beiden WCS dürfen in verschiedenen
Himmelskoordinatensystemen sein (z. B. kann ein galaktisches Bild auf ein
äquatoriales WCS reprojiziert werden).  Das Ergebnis wird gerade so groß
gemacht, dass es das ganze reprojizierte Bild aufnimmt, sodass nichts
abgeschnitten wird; die Pixel, die das Bild nicht abdeckt, sind NaN.  Eine
Reprojektion mit mehr als dem 16-fachen der Pixel des Bildes wird abgelehnt.

Mit dem Steuerelement „Raster“ kann das Ergebnis stattdessen auf das
Pixelraster des gespeicherten Bildes gelegt werden (seinen Pixelmaßstab und
sein WCS, einschließlich jeder Verzeichnung: SIP-Polynome oder HST-Tabellen,
die als Erweiterungen in die Datei des Ergebnisses geschrieben werden):

- „Gespeichertes Raster“: Das Ergebnis ist so groß wie das gespeicherte Bild,
  sodass beide Pixel für Pixel übereinstimmen (z. B. um sie zu vergleichen
  oder eines als Maske für das andere zu verwenden).  Die Teile des Bildes,
  die außerhalb des gespeicherten Bildes liegen, werden abgeschnitten.
- „Gespeichertes Raster, erweitert“: Die Pixel sind die des gespeicherten
  Bildes, aber das Ergebnis deckt sowohl das gespeicherte Bild als auch das
  ganze Bild ab, sodass nichts abgeschnitten wird.  Der Bereich des
  gespeicherten Bildes ist ein Teil davon, um ganze Pixel versetzt (das WCS
  gibt den Versatz an).  Ein Ergebnis mit mehr als dem 16-fachen der Pixel
  des größeren der beiden Bilder wird abgelehnt.

*Verzeichnung entfernen*

Das WCS mancher Bilder enthält eine Verzeichnung: Der Himmel wird nicht allein
durch die Projektion auf die Pixel abgebildet, sondern auch durch Polynome
(SIP-Koeffizienten, wie in HST- und Spitzer-Bildern und vielen anderen) oder
Tabellen (wie in HST-Bildern; sie werden aus der Datei des Bildes gelesen).
Ginga verwendet die Verzeichnung für die Himmelskoordinaten des Bildes, aber
die Pixel selbst sind verzerrt: z. B. liegen Sterne nicht dort, wo eine
einfache Projektion sie hinsetzen würde, und das Bild stimmt nicht Pixel für
Pixel mit anderen überein.  „Entzerren“ erstellt eine Kopie des Bildes ohne
die Verzeichnung:

1. Starten Sie das Plugin in einem Kanal und laden Sie das Bild hinein.
   „Entzerren“ ist aktiviert, wenn sein WCS eine Verzeichnung hat („WCS
   festlegen“ ist nicht nötig).
2. Wählen Sie Typ und Ordnung der Reprojektion (wie für „Reprojizieren“) und
   klicken Sie auf „Entzerren“.
3. Wenn sie fertig ist, wird das korrigierte Bild dem Kanal hinzugefügt, mit
   dem Namen des Bildes gefolgt von „-rpjt-<n>“.

Das korrigierte Bild hat das WCS des Bildes ohne die Verzeichnung: dieselbe
Projektion, denselben Bezugspunkt, dieselbe Ausrichtung und denselben
Pixelmaßstab, sodass seine Pixel dort liegen, wo das WCS des Bildes ohne
Verzeichnung sie hinsetzt.  Es wird gerade so groß gemacht, dass es das ganze
korrigierte Bild aufnimmt (die Pixel, die das Bild nicht abdeckt, sind NaN),
daher ist es meist etwas größer als das Bild, und sein Bezugspixel wird
entsprechend verschoben.  Da sein WCS eine einfache Projektion ist, kann es
mit Werkzeugen verwendet werden, die die Verzeichnung nicht beherrschen, oder
mit „WCS festlegen“ gespeichert werden, um andere Bilder darauf zu
reprojizieren.  Das Steuerelement „Raster“ wird nicht verwendet.

**Steuerelemente**

- „Reprojizieren“ reprojiziert das Kanalbild auf das gespeicherte WCS (es ist
  aktiviert, sobald ein WCS gespeichert wurde).
- „WCS festlegen“ speichert das WCS des Kanalbildes als dasjenige, auf das
  reprojiziert wird.
- „Entzerren“ entfernt die Verzeichnung des WCS des Kanalbildes (es ist nur
  aktiviert, wenn sein WCS eine Verzeichnung hat; siehe oben).
- „Typ“ wählt den Reprojektionsalgorithmus des Pakets 'reproject':

  - 'interp': Interpolation (die schnellste);
  - 'adaptive': der adaptive, Aliasing vermeidende Algorithmus von DeForest
    (2004);
  - 'exact': die exakte Überlappung der Pixel am Himmel (die genaueste und
    die langsamste).

- „Ordnung“ ist die Interpolationsordnung für 'interp' ('nearest-neighbor',
  'bilinear', 'biquadratic' oder 'bicubic').  Für 'adaptive' heißt es „Kern“
  und wählt den Kern ('gaussian' oder 'hann'); für 'exact' wird es nicht
  verwendet.
- „Raster“ wählt das Pixelraster des Ergebnisses: „Bildmaßstab“ (das
  gespeicherte WCS im Pixelmaßstab des Bildes), „Gespeichertes Raster“ oder
  „Gespeichertes Raster, erweitert“ (siehe oben).  „Entzerren“ verwendet es
  nicht.
- Die Statuszeile zeigt „In Arbeit...“, während eine Reprojektion läuft, und
  der Fortschrittsbalken zeigt, wie weit sie ist.  „Stopp“ hält sie an (und
  es wird kein Bild hinzugefügt).  Die Schaltflächen sind deaktiviert,
  während eine Reprojektion läuft.

Das reprojizierte Bild wird außerdem unter seinem Namen als FITS-Datei in das
temporäre Verzeichnis des Systems geschrieben.
