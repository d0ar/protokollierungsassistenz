# Protokollierungsassistenz – Betrieb aus fertigen Images

Dieses Startpaket enthält keinen Quellcode. Die Anwendung läuft aus zwei Images aus eurer Registry:
`protokollierungsassistenz-frontend` und `protokollierungsassistenz-backend` (GPU, Modelle für Transkription
und Sprechererkennung sind enthalten). Welche Version, steht in `.env` (`REGISTRY`, `VERSION`) und in `VERSION.txt`.

Inhalt: `docker-compose.yml`, `.env.example`, `branding/`, diese Anleitung, `VERSION.txt`.

## 1. Voraussetzungen

| | |
|---|---|
| Betriebssystem | Linux (getestet: Debian 12). Windows geht mit Docker Desktop und WSL 2 (GPU-Unterstützung von WSL 2 nötig). |
| Grafikkarte | NVIDIA ab RTX 20xx bis RTX 50xx (Blackwell), mindestens 8 GB frei für die Transkription |
| Treiber | NVIDIA-Treiber **≥ 570** (`nvidia-smi` zeigt die Version) |
| Docker | Docker Engine mit **NVIDIA Container Toolkit**, Docker Compose **≥ 2.24** (`docker compose version`) |
| Speicher | ca. 30 GB für die Images, dazu Platz für Aufnahmen in `./data` (eine 3-h-Sitzung ≈ 100–200 MB) |
| Sprachmodell | ein OpenAI-kompatibler Endpunkt (Strata, vLLM, Ollama …) im Netz; empfohlen: **qwen3.8-flash-next** mit abgeschaltetem Denkmodus (siehe `.env.example`), braucht rund 20 GB Grafikspeicher bei 128 k Kontext |
| https | ein Reverse-Proxy mit Zertifikat (meist von der IT), siehe Schritt 6 |

GPU in Docker prüfen:

```bash
docker run --rm --gpus all nvidia/cuda:12.8.1-base-ubuntu22.04 nvidia-smi
```

## 2. Paket auspacken und anmelden

```bash
tar -xzf protokollierungsassistenz-<version>.tar.gz
cd protokollierungsassistenz-<version>
docker login <registry-adresse>          # Zugangsdaten der IT, Leserecht genügt
```

## 3. Einstellungen

```bash
cp .env.example .env
nano .env
```

Mindestens anpassen: `LLM_BASE_URL`, `LLM_MODEL`, `TRUSTED_PROXY` (Schritt 6), `BRANDING`, `PUID`/`PGID`
(Ausgabe von `id -u` und `id -g`). `REGISTRY` und `VERSION` sind schon eingetragen.

Braucht das Sprachmodell einen Schlüssel, gehört er **nicht** in `.env`, sondern in `secrets.env`:

```bash
printf 'LLM_API_KEY=%s\n' 'schluessel' > secrets.env
chmod 600 secrets.env
```

## 4. Starten

```bash
mkdir -p data
docker compose pull                      # ca. 24 GB beim ersten Mal
docker compose up -d
docker compose ps                        # backend wird nach 1–3 min "healthy"
curl -s http://localhost:3000/health     # {"status":"healthy","models_loaded":true,…}
```

`./data` enthält die Datenbank `protokoll.db` (Sitzungen, Konten, Gruppen, Sprecherprofile, Änderungsprotokoll),
die Aufnahmen und unter `./data/backups/` die täglichen Kopien der Datenbank (die letzten 7). Bitte auf einem
**verschlüsselten Datenträger** ablegen und `./data` regelmäßig auf einen anderen Rechner sichern (Backups ebenfalls
verschlüsselt). Kopie der Datenbank auf Knopfdruck: `docker compose exec backend python -m backup`.

## 5. Erstes Administratorkonto

```bash
docker compose exec backend python -m auth admin <windows-anmeldename> --name "Vorname Nachname"
```

Der Befehl gibt ein **Einmalpasswort** aus (7 Tage gültig). Bei der ersten Anmeldung wird ein eigenes Passwort
gesetzt. Derselbe Befehl ist der Notfallzugang, falls alle Administratoren ihr Passwort vergessen haben.

Danach im Browser unter „Verwaltung“ (Benutzermenü oben rechts): Gruppen anlegen, Konten anlegen, Mitglieder eintragen. Ohne
Gruppe kann niemand Sitzungen anlegen.

## 6. https und `TRUSTED_PROXY`

Anmelden und Live-Aufnahme gehen nur über https. Der Reverse-Proxy leitet auf Port `PORT_FRONTEND` (3000) weiter
und muss `X-Forwarded-For` und `X-Forwarded-Proto` setzen. Seine Adresse kommt in `.env`:

```bash
TRUSTED_PROXY=10.1.2.3                   # mehrere: 10.1.2.3, 10.1.5.0/24
```

Läuft der Proxy auf **demselben Rechner**, ist es die Gateway-Adresse des Docker-Netzes:

```bash
docker network inspect protokollierungsassistenz_default --format '{{range .IPAM.Config}}{{.Gateway}}{{end}}'
```

Nach jeder Änderung an `.env`: `docker compose up -d` (ein `restart` übernimmt neue Werte nicht).

Beispiel nginx:

```nginx
server {
    listen 443 ssl;
    server_name protokoll.example.de;
    ssl_certificate     /etc/ssl/protokoll.crt;
    ssl_certificate_key /etc/ssl/protokoll.key;
    client_max_body_size 2G;

    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_buffering off;
        proxy_request_buffering off;
        proxy_read_timeout 600s;
    }
}
```

Oder Caddy (setzt die Kopfzeilen selbst; `tls internal` für eine eigene Zertifizierungsstelle):

```
protokoll.example.de {
    reverse_proxy 127.0.0.1:3000 {
        flush_interval -1
    }
}
```

Port 3000 sollte per Firewall nur für den Proxy erreichbar sein.

Prüfen: `curl -sk https://protokoll.example.de/api/auth/status` zeigt `"https_ok":true`.

## 7. Prüfen

```bash
docker compose logs backend | grep "Using device"        # erwartet: cuda
docker compose exec backend python -c "import torch; print(torch.cuda.get_device_name(0))"
```

Dann im Browser anmelden, eine kurze Aufnahme hochladen und transkribieren lassen.

## 8. Neue Version einspielen

Neue Versionen veröffentlicht `scripts/release.sh` im Quellcode-Repository. Zum Aktualisieren hier nur
`VERSION` in `.env` ändern:

```bash
nano .env                                # VERSION=…
docker compose pull
docker compose up -d
```

Daten in `./data` bleiben erhalten; Änderungen am Datenbankschema macht die Anwendung beim Start selbst und
legt vorher eine Kopie der Datenbank in `./data/backups/` an. Zurück zur vorherigen Version: alte `VERSION`
eintragen, `pull`, `up -d`. Vorher `./data` sichern.

**Einmalig beim Wechsel von einer Version ohne Datenbank** (bis Dezember 2026 lagen die Daten in JSON-Dateien):
Das Backend startet erst, wenn die Daten übernommen sind (`docker compose logs backend` nennt den Befehl).

```bash
docker compose stop backend frontend
tar czf ~/pa-daten-vor-datenbank.tgz data                                   # Sicherung
docker compose run --rm --no-deps backend python -m migrate_json --check   # Probelauf
docker compose run --rm --no-deps backend python -m migrate_json           # Übernahme mit Prüfung
docker compose up -d
```

Meldet die Übernahme „FUNDE“, wurde nichts geschrieben: die genannten Einträge klären und erneut aufrufen. Die
JSON-Dateien bleiben liegen, bis `docker compose run --rm --no-deps backend python -m migrate_json --remove-json --yes`
sie löscht.

## Häufige Fragen

| Problem | Lösung |
|---|---|
| `could not select device driver "nvidia"` | NVIDIA Container Toolkit fehlt oder Docker wurde danach nicht neu gestartet |
| Anmeldeseite meldet „nur über https“ | Zugriff ohne Proxy, oder `TRUSTED_PROXY` passt nicht zur Adresse des Proxys |
| `unauthorized` bei `docker compose pull` | `docker login <registry-adresse>` fehlt |
| `manifest … not found` beim Frontend | `VERSION` in `.env` ohne `gpu-` eintragen (z. B. `2026.12.10`); das Backend bekommt `gpu-` automatisch |
| Speicher der Grafikkarte reicht nicht | `WHISPER_BATCH_SIZE=8` (oder 4) in `.env`, dann `docker compose up -d` |
| Konto gesperrt / Passwort vergessen | Administrator setzt es in der Verwaltung zurück; Notfall: Befehl aus Schritt 5 |
| Protokolle ansehen | `docker compose logs -f backend` |
| Backend startet nicht: „JSON-Daten gefunden, aber noch nicht in die Datenbank übernommen“ | Übernahme wie in Schritt 8 beschrieben |
