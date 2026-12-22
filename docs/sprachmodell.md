# Sprachmodell

Die Anwendung braucht ein Sprachmodell für drei Aufgaben: die Tagesordnung aus der Einladung lesen, die Sätze den
TOPs zuordnen und die Zusammenfassungen schreiben. Sie startet kein eigenes Modell, sondern spricht einen
**externen, OpenAI-kompatiblen Endpunkt** an (Strata, vLLM, Ollama, ein Server auf Basis von llama.cpp …).
Transkription und Sprechererkennung laufen dagegen im Backend selbst (WhisperX, PyAnnote).

## Empfehlung: qwen3.8-flash-next

| | |
|---|---|
| Modell | **qwen3.8-flash-next**, auf dem Testrechner als `qwen3.8-flash-next-iq3_s` (Quantisierung IQ3_S) |
| Server | Strata, OpenAI-kompatibel unter `http://<host>:8080/v1` |
| Kontext | 128 k Token (`/v1/models` meldet 131072) |
| Grafikspeicher | rund 20 GB (gemessen mit `nvidia-smi`); auf einer RTX 5090 (32 GB) bleibt daneben Platz für die Transkription mit `WHISPER_BATCH_SIZE=8` |
| Denkmodus | aus (siehe unten) |

Mit diesem Modell läuft der Testrechner. Es liefert gute deutsche Zusammenfassungen und befolgt Prompt-Ergänzungen
(„kürzer“: im Mittel rund 40 % kürzer, Anforderung 41). Die Messungen zum Denkmodus und zur Prompt-Ergänzung in
dieser Doku stammen von diesem Modell.

Einstellungen in `.env`:

```bash
LLM_BASE_URL=http://<host>:8080/v1
LLM_MODEL=qwen3.8-flash-next-iq3_s        # Name so, wie ihn /v1/models des Servers listet
LLM_EXTRA_BODY='{"chat_template_kwargs": {"enable_thinking": false}}'
```

Der Schlüssel des Endpunkts (falls nötig) gehört als `LLM_API_KEY` in die Secrets-Datei, nie in `.env`
(siehe [Installation](installation.md)). Ob Endpunkt und Modell passen:

```bash
curl -s -H "Authorization: Bearer $LLM_API_KEY" http://<host>:8080/v1/models
```

## Andere Modelle

Jedes Modell an einem OpenAI-kompatiblen Endpunkt funktioniert grundsätzlich. Gemessen wurde im Projekt nur
qwen3.8-flash-next. Wer ein anderes Modell wählt, achtet auf:

- **Deutsch**: Die Prompts und Protokolle sind deutsch; das Modell muss sauberes Deutsch schreiben und
  Verwaltungssprache verstehen.
- **Kontext**: mindestens 32 k Token, besser 128 k. Die automatische Zuordnung schickt das ganze Transkript in einem
  Aufruf, wenn es passt (eine 4-Stunden-Sitzung mit 1728 Sätzen ging in einem Aufruf), sonst in Abschnitten von
  mindestens 250 Sätzen. Reicht der Kontext nicht einmal dafür, meldet die App das. Die Kontextgröße liest das
  Backend aus `/v1/models` (Strata, vLLM); sonst `LLM_CONTEXT_TOKENS` setzen.
- **Grafikspeicher**: Teilt sich das Modell die Grafikkarte mit der Transkription, braucht diese bis zu 7,8 GB
  (bei `WHISPER_BATCH_SIZE=8`), siehe [Betrieb](betrieb.md#grafikkarte).
- **Prüfen**: mit dem [Modellvergleich](modellvergleich.md) (`python -m bench`) gegen eine eingefrorene Sitzung messen, oder eine echte Sitzung hochladen und Tagesordnung, automatische Zuordnung und Zusammenfassungen mit dem
  bisherigen Modell vergleichen.

`qwen3:8b` in `.env.example` ist nur ein Beispiel für Ollama auf kleinen Grafikkarten. Mit langen Sitzungen ist es
nicht geprüft.

## Denkmodus

Reasoning-Modelle wie Qwen3 „denken“ vor der Antwort. Die Denk-Tokens zählen gegen `LLM_MAX_TOKENS` und
verzögern den ersten sichtbaren Text. Gemessen auf dem Testrechner mit RTX 5090 (Strata,
`qwen3.8-flash-next-iq3_s`, 15 Minuten einer echten Ratssitzung, 128 Sätze):

| Denken | erster Text nach | fertig nach |
|--------|------------------|-------------|
| an     | 27 s             | 29 s        |
| aus    | 2 s              | 6 s         |

Die Zusammenfassungen waren von vergleichbarer Qualität. **Empfehlung: Denken aus**, mit der Zeile
`LLM_EXTRA_BODY` oben. Ohne die Zeile (oder mit leerem Wert) denkt das Modell wieder. Den Parameter verstehen
vLLM, Server auf Basis von llama.cpp und Strata; andere Server ignorieren ihn möglicherweise.

## Einstellungen

| Variable | Beschreibung | Standard |
|---|---|---|
| `LLM_BASE_URL` | Externer Endpunkt (OpenAI-kompatibel), z. B. Ollama `http://<host>:11434/v1`, vLLM `http://<host>:8000/v1`, Strata `http://<host>:8080/v1` | - |
| `LLM_MODEL` | Modellname auf diesem Endpunkt | - |
| `LLM_API_KEY` | Schlüssel, nur aus der Secrets-Datei; bleibt auf dem Server und geht nie an den Browser | - |
| `LLM_EXTRA_BODY` | JSON, das in jede Anfrage übernommen wird, z. B. `{"chat_template_kwargs": {"enable_thinking": false}}` | - |
| `LLM_MAX_TOKENS` | Budget für die Antwort (Reasoning-Modelle denken innerhalb davon) | `8192` |
| `LLM_CONCURRENCY` | Parallele Anfragen (Zusammenfassungen) | `2` |
| `LLM_CONTEXT_TOKENS` | Kontextfenster für die automatische Zuordnung (sonst aus `/v1/models` gelesen) | auto / `32768` |

Die mitgelieferten Prompts (Protokolltypen „Standard“ und „Diktat“) liegen in `app/backend/prompt_*.txt`; eigene
Protokolltypen mit eigenen Prompts legt man in der App unter „Einstellungen“ an.

## Datenschutz

An den Endpunkt geht Text: Einladung, Transkript und Prompts. Er gehört deshalb auf einen eigenen Server oder zu
einem Dienstleister mit Vertrag zur Auftragsverarbeitung (siehe
[IT-Sicherheitskonzept](datenschutz/it-sicherheitskonzept.md)).
