# fax-web

Auch wenn das Fax heute nur noch selten genutzt wird, ist es nicht ausgestorben: Hin und wieder
ist es weiterhin nötig, ein Dokument per Fax zu versenden.

## Hintergrund

Die klassische Faxlösung der FRITZ!Box wird von AVM nicht mehr weiterentwickelt. Insbesondere der
ursprüngliche CAPI-Treiber wird unter aktuellen Windows-Systemen wie Windows 11 nicht zuverlässig
unterstützt. Dadurch lässt sich die FRITZ!Box-Faxfunktion häufig nicht mehr direkt vom PC aus betreiben.

Dieses Projekt umgeht die Windows-seitige Faxanbindung: Die PDF-Dateien werden auf einem lokalen
Linux-System beziehungsweise Raspberry Pi verarbeitet, Asterisk übernimmt den SIP- und Faxversand,
und die FRITZ!Box stellt lediglich die Telefonieverbindung bereit.

Grundsätzlich kann die Lösung dadurch auch mit anderen Routern oder SIP-Anbietern verwendet werden.
Die eigentliche Faxverarbeitung wird durch Asterisk unabhängig vom jeweiligen Router umgesetzt.
Entsprechende SIP-Zugangsdaten und Konfigurationswerte müssen dann in der PJSIP-Konfiguration angepasst werden.

Die Anwendung läuft auf einem Raspberry Pi oder einem anderen Linux-System mit Docker.
PDF-Seiten werden in ein Faxformat umgewandelt und über einen [Asterisk](https://www.asterisk.org/)
SIP-Client als Anruf über die FRITZ!Box gesendet. Der Fortschritt und das Ergebnis werden in einem
einfachen Webformular angezeigt.

## Worum geht es

Mit `fax-web` können PDF-Dokumente über den Browser versendet werden:

1. Empfänger-Faxnummer eingeben.
2. Eine PDF-Datei auswählen.
3. Die Aufgabe absenden.
4. Registrierung, Wartestatus und Ergebnis im Sendeprotokoll verfolgen.

![Benutzeroberfläche von fax-web](ui-screen.png)

Die Kommunikation erfolgt lokal im Heimnetz. Das Projekt enthält kein öffentliches Upload-Portal,
keine Benutzerauthentifizierung und keine Datenbank. Für den sicheren Betrieb sollte die Weboberfläche
deshalb nur im vertrauenswürdigen Netz oder hinter einem authentifizierenden Reverse Proxy erreichbar sein.

## Technische Nutzung

- [Python 3.11](https://www.python.org/) - Laufzeitumgebung der Webanwendung
- [Flask](https://flask.palletsprojects.com/) - Webserver und Benutzeroberfläche
- [Ghostscript](https://www.ghostscript.com/) - Umwandlung von PDF-Seiten in TIFF-G3-Daten
- [Asterisk](https://www.asterisk.org/) - SIP-Registrierung und Steuerung des Faxversands
- [PJSIP](https://docs.asterisk.org/Latest_API/API_Documentation/PJSIP/) - SIP-Transport zwischen Asterisk und FRITZ!Box
- [Docker](https://www.docker.com/) - Ausführung der beiden Dienste in isolierten Containern
- [Docker Compose](https://docs.docker.com/compose/) - Gemeinsame Installation und Verwaltung der Dienste
- [FRITZ!Box](https://en.avm.de/products/fritzbox/) - SIP-Endpunkt und Anbindung ans Telefonnetz
- [Raspberry Pi](https://www.raspberrypi.com/) - Typischer Host für den dauerhaften Betrieb

## Voraussetzungen

Folgende Komponenten werden benötigt:

- Eine FRITZ!Box mit Zugang zu Benutzeroberfläche und Telefonie-Einstellungen.
- Einen eingerichteten SIP-/LAN-Telefonanschluss in der FRITZ!Box, der für ausgehende Faxanrufe verwendet wird.
- Einen Raspberry Pi oder einen anderen Linux-Rechner im selben LAN.
- Eine aktuelle Docker- und Docker-Compose-Installation.
- Ausreichende Netzwerkfreigaben für SIP (UDP 5060) zwischen den Containern und der FRITZ!Box.
- PDF-Dateien als Eingabe. Andere Dateiformate werden nicht direkt unterstützt.

Der Beispiel-Host-Port der Weboberfläche ist `8087`.

## Architektur

```mermaid
flowchart TB
    Browser["Browser"]
    Web["fax-web<br/>Flask + Ghostscript"]
    Spool["Gemeinsame Spool-Verzeichnisse"]
    Outgoing["outgoing"]
    Fax["fax"]
    Status["status"]
    Asterisk["Asterisk Container<br/>PJSIP + FAX"]
    Fritz["FRITZ!Box"]
    Telefonnetz["Telefonnetz"]

    Browser -->|"HTTP :8087"| Web
    Web -->|"PDF speichern"| Fax
    Web -->|"PDF -> TIFF-G3"| Fax
    Web -->|"Call-Datei erzeugen"| Outgoing
    Outgoing -->|"Call-Datei erkennen"| Asterisk
    Asterisk -->|"SIP-Registrierung"| Fritz
    Fritz -->|"Telefonanruf"| Telefonnetz
    Asterisk -->|"FAX-Status als JSON"| Status
    Status -->|"Ergebnis anzeigen"| Web
```

Die Weboberfläche wandelt eine hochgeladene PDF-Datei in eine A4-TIFF-Datei im G3-Format um.
Anschließend schreibt sie eine Asterisk-Call-Datei in das gemeinsame `outgoing`-Verzeichnis.
Asterisk verarbeitet die Datei, ruft die Empfänger-Faxnummer über die FRITZ!Box an und schreibt das
Ergebnis in das gemeinsame `status`-Verzeichnis.

## Einrichtung

### 1. FRITZ!Box konfigurieren

Die Beispielkonfiguration verwendet in [pjsip.conf](asterisk/config/pjsip.conf) folgende Werte:

```ini
username=pifaxuser
password=<<password>>
client_uri=sip:pifaxuser@fritz.box
server_uri=sip:fritz.box
```

Auf der FRITZ!Box ist dafür ein SIP-/LAN-Telefon anzulegen:

1. In der FRITZ!Box-Benutzeroberfläche zu **Telefonie > Telefoniegeräte** wechseln.
2. Ein neues Gerät als **LAN/WLAN (IP-Telefon)** bzw. SIP-Telefon hinzufügen.
3. Einen Benutzernamen und ein Passwort vergeben. Diese Werte müssen mit `pjsip.conf` übereinstimmen.
4. Das Gerät einer eigenen Rufnummer oder einer vorhandenen Faxrufnummer zuordnen.
5. Ausgehende Anrufe für die gewünschte Rufnummer beziehungsweise den gewünschten Telefonanschluss erlauben.
6. Das SIP-Telefon aktivieren und die Registrierung testen.

Danach die Platzhalter in `asterisk/config/pjsip.conf` in [pjsip.conf](asterisk/config/pjsip.conf)
durch die tatsächlich angelegten Zugangsdaten ersetzen:

- `pifaxuser` -> Benutzername des SIP-Telefons
- `pass` -> Passwort des SIP-Telefons
- `sip:fritz.box` bzw. `fritz.box` -> IP-Adresse oder Hostname der FRITZ!Box, falls nötig

Bei einer FRITZ!Box ist `fritz.box` im LAN üblicherweise als Hostname verfügbar. Eine feste IP-Adresse
ist als Alternative möglich. Die Datei richtet das Beispiel mit UDP auf Port `5060` ein.

### 2. Dateien für Docker vorbereiten

Das mitgelieferte [Docker-Compose-Beispiel](asterisk/config/docker-compose-example.yml) erwartet
folgende relative Verzeichnisstruktur:

```text
docker-compose.yml
data/
├── fax-web/
│   ├── Dockerfile
│   └── app.py
└── asterisk/
    ├── config/
    │   ├── pjsip.conf
    │   ├── extensions.conf
    │   └── modules.conf
    └── spool/
        ├── outgoing/
        ├── fax/
        └── status/
```

Zum Beispiel kann auf dem Host im Arbeitsverzeichnis `~/fax-web` folgendes eingerichtet werden:

```bash
mkdir -p ~/fax-web/data/fax-web
mkdir -p ~/fax-web/data/asterisk/config
mkdir -p ~/fax-web/data/asterisk/spool/{outgoing,fax,status}

cp app/Dockerfile app/app.py ~/fax-web/data/fax-web/
cp asterisk/config/*.conf ~/fax-web/data/asterisk/config/
cp asterisk/config/docker-compose-example.yml ~/fax-web/docker-compose.yml
cd ~/fax-web
```

### 3. Docker-Konfiguration verstehen

Das Compose-Beispiel startet zwei Container:

- `asterisk-fax` verwendet das [Asterisk-Image](https://hub.docker.com/r/andrius/asterisk).
- `fax-web-ui` wird aus dem lokalen Verzeichnis mit dem [Dockerfile](app/Dockerfile) gebaut.

Das Dockerfile der Webanwendung:

- basiert auf `python:3.11-slim`,
- installiert Ghostscript,
- installiert Flask,
- startet `app.py` auf Port `8080`.

Compose veröffentlicht diese Anwendung als `8087:8080`. Die Weboberfläche ist daher auf
`http://<IP-DES-RASPBERRY-PI>:8087` erreichbar.

Der Asterisk-Container verwendet `network_mode: host`, damit SIP und die FRITZ!Box zuverlässig
kommunizieren können. Drei Spool-Verzeichnisse werden als gemeinsame Volumes eingebunden:

| Verzeichnis | Zweck |
|---|---|
| `spool/outgoing` | Asterisk-Call-Dateien |
| `spool/fax` | Konvertierte TIFF-Faxdateien |
| `spool/status` | Registrierungs- und Sendeprotokoll als JSON |

Das Compose-Beispiel kann direkt mit Docker Compose gestartet werden:

```bash
docker compose up -d --build
```

Dabei wird `fax-web-ui` neu gebaut und beide Dienste werden gestartet. Nach dem Start prüfen:

```bash
docker compose ps
docker compose logs -f asterisk-fax
docker compose logs -f fax-web-ui
```

Im Asterisk-Log beziehungsweise über

```bash
docker exec asterisk-fax asterisk -rx "pjsip show registrations"
```

erwartet man eine erfolgreiche Registrierung als `Registered`.

Änderungen an der Asterisk-Konfiguration werden mit

```bash
docker compose restart asterisk-fax
```

übernommen. Die Container und Daten werden mit

```bash
docker compose down
```

gestoppt; die Spool-Dateien in `data/asterisk/spool/` bleiben erhalten.
