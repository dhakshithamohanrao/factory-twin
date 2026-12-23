# Digitaler Zwilling einer Fabrik mit KI-Planer

[English version](README.md)

Fällt eine Maschine aus, kann eine Fabrik auf die Reparatur warten oder umplanen. Dieses Projekt misst den Unterschied. Es enthält eine simulierte Metallteile-Fabrik, einen digitalen Zwilling, der ihr live folgt, und mehrere Planer, die um den besten neuen Plan konkurrieren. Ein Mensch gibt den Plan frei, bevor er in die Fabrik geht.

Von **Dhakshitha Mohan Rao**.

![Maschine 3 fällt um 10:00 Uhr aus. Warten im Vergleich zum Umplanen](docs/gifs/m3-replan.gif)

[Video ansehen](docs/video/machine-3.mp4) (90 Sekunden, englische Untertitel, ohne Ton)

## Ergebnis

Maschine 3 fällt für vier Stunden aus. Auf 200 vorher nie benutzten Auftragssätzen **senkt das Umplanen die mittlere Verspätung pro Auftrag von 171 auf 41 Minuten** (Median). Der Optimierer schlägt das Warten immer und alle vier einfachen Regeln auf 196 von 200 Sätzen. Der gelernte Planer braucht 47 Minuten, die beste einfache Regel 55.

![Verspätung aller Planer im Hauptszenario](docs/images/results.png)

[Alle Ergebnisse und Grenzen (Englisch)](docs/results.md)

## Was drin steckt

- **Digitaler Zwilling:** Fabrik und Zwilling sind getrennte Programme und tauschen nur Nachrichten aus (MQTT). Der Zwilling verkraftet doppelte, verspätete und verlorene Nachrichten.
- **Verwaltungsschalen:** Jede Maschine beschreibt sich selbst nach dem Industrie-4.0-Standard (Asset Administration Shell).
- **Optimierer:** Ein exakter Löser (CP-SAT) und eine robuste Variante, die mit sieben möglichen Reparaturzeiten zugleich rechnet.
- **Gelernter Planer:** Ein kleines neuronales Netz, trainiert mit Reinforcement Learning. Es antwortet in etwa 10 Millisekunden.
- **KI-Agent:** Versteht Wünsche wie „Müller muss heute raus, und M2 nicht benutzen“ auf Deutsch und Englisch. Das Sprachmodell läuft auf dem eigenen Rechner, ohne API-Schlüssel. Freigeben kann nur ein Mensch.

![Der Agent plant nach einem Wunsch in Worten](docs/gifs/agent.gif)

## Ausprobieren

Mit Docker:

```
docker compose up --build
```

Dann http://localhost:8000 öffnen und eine Maschine ausfallen lassen. Der Weg ohne Docker und alle weiteren Befehle stehen in der [englischen Anleitung](README.md#try-it).

## Grenzen

Es gibt keine echte Fabrik hinter dem Projekt. Aufträge, Ausfälle und Reparaturzeiten sind erfunden. Die Zahlen zeigen, wie die Planer in dieser Simulation abschneiden, und nicht, was ein echter Betrieb sparen würde.
