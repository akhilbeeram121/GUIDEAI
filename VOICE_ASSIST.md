# GuidAI Voice Assist

GuidAI Voice Assist adds multilingual voice interaction and accessibility for **English (`en-IN`)**, **Telugu (`te-IN`)**, and **Hindi (`hi-IN`)** using your locally installed **VoiceStudio v0.6.1** desktop app (CUDA / RTX 3050 6 GB) and the self-hosted **AI4Bharat IndicTrans2** translation server running inside **Ubuntu WSL**.

## Verified Architecture

```text
React 19 + TypeScript (i18next: en.json, te.json, hi.json)
  -> Django REST Framework (/api/accessibility/*, /api/reports/<id>/translate/, /api/reports/<id>/narrate/)
    -> Provider Abstraction Layer (backend/apps/accessibility/providers/)
      -> VoiceStudioProvider (http://127.0.0.1:3900/v1 — OmniVoice TTS + Faster-Whisper Large V3 Turbo STT)
      -> IndicTrans2Provider (http://127.0.0.1:8100 — Ubuntu WSL ~/guidai-translation/server.py, CPU)
    -> Existing GuidAI 6-agent pipeline (unchanged)
    -> Original BusinessReport (never overwritten) + separate TranslatedReport & private AudioCacheEntry
```

## Quick Start (Windows PowerShell)

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\start-voice.ps1
```

`start-voice.ps1` checks each service before launching anything (no duplicates):
1. Checks **VoiceStudio** at `http://127.0.0.1:3900/health` (desktop app must be running).
2. Checks or starts **WSL IndicTrans2** (`~/guidai-translation/server.py`) at `http://127.0.0.1:8100/health`.
3. Delegates to `.\start.ps1` to start the Django API (`8000`), worker, scheduler, and Vite web app (`5173`).

## Environment Variables (`.env`)

```env
GUIDAI_VOICE_ENABLED=true
GUIDAI_VOICE_PROVIDER=voicestudio
GUIDAI_VOICESTUDIO_BASE_URL=http://127.0.0.1:3900/v1
GUIDAI_VOICESTUDIO_API_KEY=local
GUIDAI_VOICESTUDIO_TTS_MODEL=tts-1
GUIDAI_VOICESTUDIO_STT_MODEL=whisper-1
GUIDAI_VOICESTUDIO_TIMEOUT=120
GUIDAI_TRANSLATION_PROVIDER=indictrans2
GUIDAI_INDICTRANS_URL=http://127.0.0.1:8100
GUIDAI_TRANSLATION_DEVICE=cpu
GUIDAI_DEFAULT_LANGUAGE=en-IN
GUIDAI_SUPPORTED_LANGUAGES=en-IN,te-IN,hi-IN
GUIDAI_AUDIO_MAX_SIZE_MB=20
GUIDAI_AUDIO_MAX_DURATION_SECONDS=120
```

## API Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/accessibility/health/` | VoiceStudio STT/TTS & IndicTrans2 provider health |
| `GET` | `/api/accessibility/languages/` | Supported locales (`en-IN`, `te-IN`, `hi-IN`) |
| `GET` | `/api/accessibility/voices/` | Live VoiceStudio voice discovery (14 voices verified) |
| `POST` | `/api/accessibility/transcribe/` | Multipart audio upload -> original transcript (+ optional English translation) |
| `POST` | `/api/accessibility/speak/` | Synthesize speech audio with workspace-isolated caching |
| `POST` | `/api/accessibility/translate/` | Translate text with preserved-token validation (URLs, `₹`, `%`, dates, IDs) |
| `POST` | `/api/reports/<id>/translate/` | Create/fetch `TranslatedReport` without modifying original report |
| `POST` | `/api/reports/<id>/narrate/` | Narrate a report section (`summary`, `market`, `competitors`, `financials`, `requirements`, `risks`, `roadmap`, `full`) |

## Verification Commands

- **Live end-to-end verification (both services must be running):**
  ```powershell
  backend\.venv\Scripts\python.exe backend\scripts\verify_voice_live.py
  ```
- **VoiceStudio standalone check:**
  ```powershell
  .\verify-voicestudio.ps1
  ```
- **Mocked backend unit & integration tests:**
  ```powershell
  cd backend
  .\.venv\Scripts\pytest.exe apps/accessibility/tests/test_accessibility.py -v
  ```
- **Frontend unit tests (Node 26 compatible):**
  ```powershell
  npm.cmd --prefix frontend test
  ```

## Latest Live Verification Benchmarks (2026-12-19)

| Operation | HTTP | Latency | Notes |
|---|---|---|---|
| `GET /api/accessibility/health/` | 200 | 1,395 ms | STT=True, TTS=True, Translation=True |
| `GET /api/accessibility/voices/` | 200 | 2,864 ms | 14 voices discovered |
| `POST /api/accessibility/translate/` (EN→TE) | 200 | 7,445 ms | All tokens preserved (`₹1,50,000`, `15%`, `REQ-01`, `2026-12-19`, URL) |
| `POST /api/accessibility/translate/` (TE→EN) | 200 | 4,872 ms | `₹2,00,000` preserved |
| `POST /api/accessibility/translate/` (EN→HI) | 200 | 4,253 ms | `₹1,50,000`, `12.5%`, URL preserved |
| `POST /api/accessibility/translate/` (HI→EN) | 200 | 4,539 ms | `₹2,00,000` preserved |
| `POST /api/accessibility/speak/` (EN cold) | 200 | 36,013 ms | 236 KB WAV (first GPU load) |
| `POST /api/accessibility/speak/` (EN cache hit) | 200 | **4 ms** | Served from workspace cache |
| `POST /api/accessibility/speak/` (TE warm) | 200 | 6,649 ms | 145 KB WAV |
| `POST /api/accessibility/speak/` (HI warm) | 200 | 6,732 ms | 148 KB WAV |
| `POST /api/accessibility/transcribe/` (EN) | 200 | 9,859 ms | Faster-Whisper Large V3 Turbo |
| `POST /api/reports/<id>/translate/` (TE) | 200 | 10,475 ms | `validation_status=verified`, `EV-101` & URL preserved |
| `POST /api/reports/<id>/translate/` (HI) | 200 | 6,769 ms | `validation_status=verified`, `EV-101` & URL preserved |
| `POST /api/reports/<id>/narrate/` (summary EN) | 200 | 20,302 ms | 1.18 MB WAV |

## Hardware Notes & Troubleshooting

- **RTX 3050 6 GB VRAM:** GPU calls to VoiceStudio are serialized via a bounded semaphore. IndicTrans2 runs on **CPU** in WSL so it never competes with VoiceStudio for VRAM.
- **Cold start:** The first TTS request after launching VoiceStudio takes ~35–42s while OmniVoice warms up; subsequent requests drop to ~6.6s and cached repeats take ~4 ms.
- **Indian digit grouping in TTS:** OmniVoice may occasionally pronounce `1,50,000` ambiguously (e.g., transcribed back as `1,050,000`). Always use the `VoiceConfirmationDialog` to verify financial amounts before submitting.
- **WSL IndicTrans2 logs:** Check `~/guidai-translation/server.log` inside Ubuntu WSL if `http://127.0.0.1:8100/health` stops responding.
- **Security:** Keep `127.0.0.1:3900` and `127.0.0.1:8100` bound to localhost only; never expose them publicly or commit `.env` or Hugging Face tokens.
