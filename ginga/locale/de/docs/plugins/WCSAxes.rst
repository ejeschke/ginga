Ein Plugin zum Erzeugen einer WCS-Achsenüberlagerung im geladenen Bild.

**Plugin-Typ: Lokal**

``WCSAxes`` ist ein lokales Plugin, das heißt, es ist einem Kanal zugeordnet.
Für jeden Kanal kann eine Instanz geöffnet werden.

**Verwendung**

Solange das Bild ein gültiges WCS besitzt, werden WCS-Achsen angezeigt.
Verwenden Sie die Plugin-Oberfläche oder die Konfigurationsdatei, um die
Achsenanzeige anzupassen.

Das Gitter wird im WCS-Koordinatensystem gezeichnet, das für den Kanal
gewählt ist, und im dafür gewählten WCS-Anzeigeformat beschriftet (z. B.
„icrs“ und „sexagesimal“), wie die Cursor-Anzeige: Legen Sie sie mit den
Einstellungen „WCS-Koordinaten“ und „WCS-Anzeige“ des Plugins ``Preferences``
fest.  Die Länge wird bei einem äquatorialen System (z. B. „icrs“, „fk5“) in
Stunden beschriftet und sonst in Grad (z. B. „galactic“, „ecliptic“).

Um das Gitter in einem anderen System oder Format als dem des Kanals zu
zeichnen (z. B. ein galaktisches Gitter, während die Cursor-Anzeige in ICRS
ist), wählen Sie es mit den Einstellungen „WCS-Koordinaten“ und „WCS-Anzeige“
dieses Plugins; „Kanal“, die Voreinstellung, folgt denen des Kanals.

Die Linien werden bei runden Werten gezeichnet (z. B. alle 10 Sekunden oder
alle 2 Bogenminuten), etwa so viele wie für RA und DEC eingestellt, und nicht
genauer beschriftet, als ihr Abstand es erfordert.  Eine Ansicht über RA 0h
hinweg oder mit einem Pol erhält ein Gitter über 0h hinweg bzw. RA-Linien, die
sich im Pol treffen, und Deklinationskreise um ihn.

Hat das Bild kein WCS, wird statt des Gitters „Kein WCS“ in der Mitte des
Bildes angezeigt, und „Fehlerhaftes WCS“, wenn sein WCS die Koordinaten
nicht umrechnen kann.
