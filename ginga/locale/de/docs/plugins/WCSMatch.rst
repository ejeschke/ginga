``WCSMatch`` ist ein globales Plugin für den Ginga-Bildbetrachter, mit dem Sie
Bilder mit unterschiedlichen Skalierungen und Ausrichtungen zu
Betrachtungszwecken mithilfe des Weltkoordinatensystems (WCS) der Bilder grob
ausrichten können.  Es kann die Ansichten der Kanäle auch nach der
Pixelposition aneinander koppeln.

**Plugin-Typ: Global**

``WCSMatch`` ist ein globales Plugin.  Es kann nur eine Instanz geöffnet werden.

**Verwendung**

Zur Verwendung starten Sie einfach das Plugin und wählen in der
Plugin-Oberfläche im Auswahlmenü „Referenzkanal“ einen Kanal aus.  Das in
diesem Kanal enthaltene Bild wird als Referenz für die Synchronisierung der
Bilder in den anderen Kanälen verwendet.

Die Kanäle werden in der Betrachtung synchronisiert (Verschiebung, Skalierung
(Zoom), Transformationen (Spiegelungen) und Drehung).  Die Kontrollkästchen
„Verschiebung angleichen“, „Skalierung angleichen“, „Transformationen
angleichen“ und „Drehung angleichen“ können aktiviert werden oder nicht, um zu
steuern, welche Eigenschaften zwischen den Kanälen synchronisiert werden.

Das Auswahlmenü „Angleichen nach:“ legt fest, wie die Ansichten
angeglichen werden:

- „WCS“ gleicht die Ansichten am Himmel an: In der Mitte jedes Kanals wird
  dieselbe Himmelsposition gezeigt, mit derselben Winkelskalierung und, soweit
  möglich, mit Norden und Osten in denselben Richtungen.  Bilder ohne
  brauchbares WCS bleiben unverändert.
- „Pixel“ koppelt die Ansichten nach der Pixelposition: In der Mitte jedes
  Kanals wird dasselbe Pixel (Daten-X und -Y) gezeigt, mit derselben
  Skalierung, Drehung und denselben Transformationen.  Die Bilder brauchen
  dafür kein WCS.

Um die Synchronisierung vollständig „aufzuheben“, wählen Sie einfach „None“ aus
dem Auswahlmenü „Referenzkanal“.

Derzeit gibt es keine Möglichkeit, die vom Plugin betroffenen Kanäle
einzuschränken.
