/**
 * Sathya Assist - Plug-and-Play Embeddable Chat Widget
 * Owner: Vikram (Full-Stack Integration & API Engineer)
 * Usage: Include widget.css + widget.js in any HTML page, optionally set window.SATHYA_API_BASE
 */
(function () {
  const API_BASE = window.SATHYA_API_BASE || "";

  const launcher = document.createElement("button");
  launcher.id = "sa-widget-launcher";
  launcher.innerHTML = "<span>Sathya Assist</span>";

  const panel = document.createElement("div");
  panel.id = "sa-widget-panel";
  panel.innerHTML = `
    <div class="sa-header">
      <div>
        <div class="sa-header-title">Sathya Assist</div>
        <div class="sa-header-sub">Sathyabama Official Campus AI • Microsoft Club</div>
      </div>
      <button class="sa-close-btn" id="sa-close" aria-label="Close chat">&times;</button>
    </div>
    <div class="sa-messages" id="sa-messages">
      <div class="sa-msg bot">Hi! Ask me about Sathyabama attendance rules, exams, hostel curfew, bus timings, or placement policies. Every answer cites official university sources.</div>
    </div>
    <div class="sa-quick-chips">
      <button class="sa-chip" data-q="What is the minimum attendance required for semester exams?">Attendance Rule</button>
      <button class="sa-chip" data-q="What is the hostel curfew time?">Hostel Curfew</button>
      <button class="sa-chip" data-q="What are the college bus timings?">Bus Timings</button>
      <button class="sa-chip" data-q="What is the Dream company CTC difference rule?">Placements</button>
    </div>
    <form class="sa-input-row" id="sa-form">
      <input id="sa-input" type="text" placeholder="Ask a campus question..." autocomplete="off" required />
      <button id="sa-send" type="submit">Send</button>
    </form>
    <div class="sa-disclaimer">AI assistant for reference only. Verify critical exam, fee, and placement deadlines with official Sathyabama circulars.</div>
  `;

  document.body.appendChild(launcher);
  document.body.appendChild(panel);

  const messagesEl = panel.querySelector("#sa-messages");
  const formEl = panel.querySelector("#sa-form");
  const inputEl = panel.querySelector("#sa-input");
  const sendBtn = panel.querySelector("#sa-send");

  launcher.addEventListener("click", () => {
    panel.classList.toggle("open");
    if (panel.classList.contains("open")) inputEl.focus();
  });

  panel.querySelector("#sa-close").addEventListener("click", () => {
    panel.classList.remove("open");
  });

  panel.querySelectorAll(".sa-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      inputEl.value = chip.getAttribute("data-q");
      formEl.dispatchEvent(new Event("submit"));
    });
  });

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatBotText(text, hasCitations) {
    let cleaned = text;
    if (hasCitations) {
      cleaned = cleaned.replace(/\s*\[Source:\s*[^\]]+\]\s*$/i, "").trim();
    }
    const escaped = escapeHtml(cleaned);
    return escaped.replace(/(https?:\/\/[^\s<]+)/g, (url) => {
      const cleanUrl = url.replace(/[.,;)]+$/, "");
      const suffix = url.slice(cleanUrl.length);
      return `<a href="${cleanUrl}" target="_blank" rel="noopener noreferrer">${cleanUrl}</a>${suffix}`;
    });
  }

  function extractCleanUrl(ref) {
    if (!ref) return null;
    const match = ref.match(/https?:\/\/[^\s)]+/);
    return match ? match[0].replace(/[.,;]+$/, "") : null;
  }

  function attachCitations(msg, citations) {
    if (!citations || citations.length === 0) return;
    const citeBox = document.createElement("div");
    citeBox.className = "sa-citations";
    const seenUrls = new Set();
    citations.forEach((c) => {
      const cleanUrl = extractCleanUrl(c.reference);
      const dedupeKey = cleanUrl || c.document_id;
      if (seenUrls.has(dedupeKey)) return;
      seenUrls.add(dedupeKey);

      const pill = document.createElement(cleanUrl ? "a" : "span");
      pill.className = "sa-cite-pill";
      pill.textContent = c.document_id.replace(/_/g, " ");
      pill.title = cleanUrl || c.reference || c.document_id;
      if (cleanUrl) {
        pill.href = cleanUrl;
        pill.target = "_blank";
        pill.rel = "noopener noreferrer";
      }
      citeBox.appendChild(pill);
    });
    msg.appendChild(citeBox);
  }

  function attachFeedback(msg, answerText, queryText) {
    if (!queryText) return;
    const fbRow = document.createElement("div");
    fbRow.className = "sa-feedback-row";
    fbRow.innerHTML = `<span>Helpful?</span>`;
    const upBtn = document.createElement("button");
    upBtn.className = "sa-fb-btn";
    upBtn.textContent = "Yes";
    const downBtn = document.createElement("button");
    downBtn.className = "sa-fb-btn";
    downBtn.textContent = "No";

    const sendFb = async (rating) => {
      try {
        const res = await fetch(`${API_BASE}/api/feedback`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: queryText, answer: answerText, rating }),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || `HTTP ${res.status}`);
        }
        fbRow.textContent = "Feedback recorded. Thank you!";
      } catch (err) {
        fbRow.textContent = `Unable to record feedback (${err.message || "request failed"}).`;
      }
    };
    upBtn.addEventListener("click", () => sendFb(5));
    downBtn.addEventListener("click", () => sendFb(1));
    fbRow.appendChild(upBtn);
    fbRow.appendChild(downBtn);
    msg.appendChild(fbRow);
  }

  function appendMessage(text, sender, citations = [], queryText = "") {
    const msg = document.createElement("div");
    msg.className = `sa-msg ${sender}`;

    if (sender === "bot") {
      const bodyEl = document.createElement("div");
      bodyEl.innerHTML = formatBotText(text, citations.length > 0);
      msg.appendChild(bodyEl);
    } else {
      msg.textContent = text;
    }

    if (sender === "bot") {
      attachCitations(msg, citations);
      attachFeedback(msg, text, queryText);
    }

    messagesEl.appendChild(msg);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return msg;
  }

  async function fetchJsonFallback(query) {
    const res = await fetch(`${API_BASE}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, stream: false }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `HTTP ${res.status}`);
    }
    return await res.json();
  }

  async function streamChatResponse(res, msgEl, bodyEl) {
    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let fullText = "";
    let citations = [];

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const events = buffer.split(/\r?\n\r?\n/);
      buffer = events.pop() || "";

      for (const rawEvent of events) {
        const lines = rawEvent.split(/\r?\n/);
        for (const line of lines) {
          if (!line.startsWith("data:")) continue;
          const payloadStr = line.slice(5).trim();
          if (!payloadStr || payloadStr === "[DONE]") continue;
          try {
            const ev = JSON.parse(payloadStr);
            if (ev.type === "token" && typeof ev.content === "string") {
              fullText += ev.content;
              bodyEl.innerHTML = formatBotText(fullText, false);
              messagesEl.scrollTop = messagesEl.scrollHeight;
            } else if (ev.type === "metadata") {
              citations = ev.citations || [];
            }
          } catch (_parseErr) {
            // Ignore malformed SSE keepalive/partial lines
          }
        }
      }
    }

    if (!fullText.trim()) {
      throw new Error("Empty SSE stream");
    }

    bodyEl.innerHTML = formatBotText(fullText, citations.length > 0);
    attachCitations(msgEl, citations);
    return { fullText, citations };
  }

  formEl.addEventListener("submit", async (e) => {
    e.preventDefault();
    const query = inputEl.value.trim();
    if (!query) return;

    appendMessage(query, "user");
    inputEl.value = "";
    sendBtn.disabled = true;

    const thinking = appendMessage("Searching official documents...", "bot");
    try {
      const res = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query, stream: true }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }

      const contentType = (res.headers.get("content-type") || "").toLowerCase();
      if (contentType.includes("text/event-stream") && res.body && res.body.getReader) {
        const bodyEl = thinking.querySelector("div") || thinking;
        try {
          const { fullText } = await streamChatResponse(res, thinking, bodyEl);
          attachFeedback(thinking, fullText, query);
        } catch (_streamErr) {
          const data = await fetchJsonFallback(query);
          thinking.remove();
          appendMessage(data.answer, "bot", data.citations || [], query);
        }
      } else {
        const data = await res.json();
        thinking.remove();
        appendMessage(data.answer, "bot", data.citations || [], query);
      }
    } catch (err) {
      thinking.textContent = `Unable to reach Sathya Assist API (${err.message}).`;
    } finally {
      sendBtn.disabled = false;
      inputEl.focus();
    }
  });
})();
