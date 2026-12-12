Betrachten Sie die Protokollausgabe des Referenzbetrachters.

**Plugin-Typ: Global**

``Log`` ist ein globales Plugin.  Es kann nur eine Instanz geöffnet werden.

**Verwendung**

Das Plugin ``Log`` baut eine Oberfläche mit einem großen, scrollbaren
Textwidget auf, das die laufende Ausgabe des Loggers anzeigt.  Die neueste
Ausgabe erscheint unten.  Dies kann bei der Fehlersuche nützlich sein.

Jede Zeile zeigt nach der Uhrzeit und der Stufe der Meldung den
*Protokollierungsbereich*, aus dem sie stammt (``-``, wenn keiner): z. B.
``render`` (das Zeichnen der Betrachter), ``viewer.image`` (ein
Bildbetrachter), ``data.image`` (ein Bild), ``plugin.pick`` (das Plugin
``Pick``) oder ``ginga`` (der Referenzbetrachter selbst).  Die Stufe jedes
Bereichs kann getrennt vom Rest festgelegt werden.

Die Steuerelemente sind:

* „Stufe“ legt die Stufe der hier angezeigten Meldungen fest: „Error“,
  „Warn“, „Info“ oder „Debug“, von den wenigsten Meldungen zu den meisten.
  Sie ändert nicht, was in die Protokolldatei (``--log``) oder in das
  Terminal (``--stderr``) geschrieben wird; deren Stufe wird mit
  ``--loglevel`` festgelegt.  Sie beginnt mit der Einstellung ``loglevel``
  in ``general.cfg`` (standardmäßig INFO).
* „Verlauf“ legt fest, wie viele Meldungen behalten werden (z. B. nur die
  letzten 1000 Meldungen).
* „Bereich“ wählt einen Protokollierungsbereich, und „Bereichsstufe“ legt
  seine Stufe fest: die Stufe seiner Meldungen, wo immer sie geschrieben
  werden (hier, in der Protokolldatei und im Terminal).  „Default“ lässt
  ihn der Stufe des Bereichs folgen, zu dem er gehört (z. B. ``viewer``
  für ``viewer.image``), oder sonst der Stufe des Rests.  Ein Bereich, der
  zu einem anderen gehört, folgt der Stufe, die jenem gegeben wurde, sofern
  er keine eigene hat.
* „Nur dieser Bereich“ zeigt, wenn aktiviert, nur die Meldungen des mit
  „Bereich“ gewählten Bereichs (und der Bereiche, die zu ihm gehören).
* Ist „Auto-Bildlauf“ aktiviert, scrollt das große Textwidget ans
  Ende, sobald neue Protokollmeldungen hinzukommen.  Deaktivieren Sie dies,
  wenn Sie ältere Meldungen in Ruhe durchsehen möchten.
* „Löschen“ löscht die Meldungen, sodass nur neue erscheinen.
* „Speichern“ speichert die angezeigten Meldungen in einer Datei.
