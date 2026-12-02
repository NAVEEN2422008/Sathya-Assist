# Sathya Assist — Club Website Embed Guide

This guide explains how the Microsoft Club (or any Sathyabama campus portal) Web team can embed the **Sathya Assist** floating chat widget into an existing HTML page, React/Next.js site, or static portal.

---

## 1. Quick Drop-In Integration (Static HTML)

Add the widget stylesheet in your `<head>` and configure `window.SATHYA_API_BASE` + `widget.js` just before `</body>`:

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Microsoft Club — Sathyabama</title>

  <!-- 1. Sathya Assist Widget Styles -->
  <link rel="stylesheet" href="https://api.sathya-assist.example.com/widget/widget.css" />
</head>
<body>
  <!-- Your existing website content -->

  <!-- 2. Point the widget to your deployed Sathya Assist FastAPI origin -->
  <script>
    window.SATHYA_API_BASE = "https://api.sathya-assist.example.com";
  </script>

  <!-- 3. Load the Sathya Assist Widget -->
  <script src="https://api.sathya-assist.example.com/widget/widget.js" defer></script>
</body>
</html>
```

> **Same-origin deployment:** If the FastAPI server hosts both your site and `/widget`, you may omit `window.SATHYA_API_BASE` (it defaults to `""`, using relative `/api/chat` and `/api/feedback` requests).

---

## 2. Backend CORS Configuration

When hosting the widget on a different domain (e.g., `https://microsoftclub.sathyabama.ac.in`), add that exact origin to `ALLOWED_ORIGINS` in the backend `.env`:

```env
ALLOWED_ORIGINS=https://microsoftclub.sathyabama.ac.in,http://localhost:8000,http://127.0.0.1:8000
```

- Do **not** include a trailing slash in `ALLOWED_ORIGINS`.
- Separate multiple origins with commas.

---

## 3. Features Included Out of the Box

- **SSE Token Streaming**: Calls `POST /api/chat` with `{ "query": "...", "stream": true }` and renders tokens progressively via `ReadableStream`, with automatic fallback to standard JSON if streaming is unavailable.
- **Clickable Citation Pills**: Every factual answer displays pill links pointing to the official `sathyabama.ac.in` / `feeportal.sathyabama.ac.in` source documents.
- **Feedback Buttons**: `Yes` / `No` buttons post to `POST /api/feedback` (PII-redacted before logging to `data/metadata/feedback.jsonl`).
- **Persistent Disclaimer**: Footer disclaimer reminds students to verify critical exam, fee, and placement deadlines with official circulars.

---

## 4. Local Smoke Test

1. Start the backend:
   ```bash
   uvicorn src.api.main:app --host 0.0.0.0 --port 8000
   ```
2. Open `http://localhost:8000/widget/index.html` in a browser.
3. Verify `GET http://localhost:8000/api/health` returns `"status": "ok"` and `"vectors_indexed" > 0`.
