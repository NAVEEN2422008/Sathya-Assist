/**
 * Sathya Assist - Plug-and-Play Embeddable Chat Widget
 * Owner: Vikram (Full-Stack Integration & API Engineer)
 * Usage: Include widget.css + widget.js in any HTML page, optionally set window.SATHYA_API_BASE
 */
(function () {
  const API_BASE = window.SATHYA_API_BASE || "";
  const MAX_HISTORY_TURNS = 5;
  const WELCOME_TEXT =
    "Hi! Ask me about Sathyabama attendance rules, exams, hostel curfew, bus timings, or placement policies. Every answer cites official university sources.";

  const DOC_TITLE_MAP = {
    ACAD_UG_BE_BTECH_REGULATIONS: "UG B.E/B.Tech Regulations",
    ACAD_PG_ME_MTECH_REGULATIONS: "PG M.E/M.Tech Regulations",
    ACAD_CALENDAR_IQAC_2020_21: "IQAC Academic Calendar (2020–21 Archive)",
    EXAM_COE_OFFICIAL_REGULATIONS_2026: "COE Exam Regulations (2026)",
    HOSTEL_OFFICIAL_RULES_AND_REGULATIONS_CIRCULAR: "Hostel Rules & Circular",
    HOSTEL_OFFICIAL_RESIDENCE_FACILITIES_2026: "Hostel Residence Facilities (2026)",
    TRANSPORT_OFFICIAL_BUS_SCHEDULE_2026: "Bus Schedule (2026)",
    PLACE_CDC_OFFICIAL_STATISTICS_POLICY_2026: "CDC Placement Policy (2026)",
    FEE_ONLINE_TRANSCRIPTS_AND_CERTIFICATES_2026: "Fees & Certificates (2026)",
    CLUB_SDC_OFFICIAL_CLUBS_DIRECTORY_2026: "SDC Clubs Directory (2026)",
    CLUB_SDC_OVERVIEW_AND_TECHNOSUMMIT_2026: "TechnoSummit & SDC (2026)",
    CLUB_TECHTALKS_SERIES_2026_27: "TechTalks Series (2026–27)",
  };

  const ACRONYMS = new Set([
    "UG",
    "PG",
    "COE",
    "IQAC",
    "CDC",
    "SDC",
    "FAQ",
    "BE",
    "BTECH",
    "ME",
    "MTECH",
    "ERP",
    "AI",
  ]);

  let chatHistory = [];

  const launcher = document.createElement("button");
  launcher.id = "sa-widget-launcher";
  launcher.type = "button";
  launcher.setAttribute("aria-label", "Open Sathya Assist chat");
  launcher.innerHTML = "<span>Sathya Assist</span>";

  const panel = document.createElement("div");
  panel.id = "sa-widget-panel";
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", "Sathya Assist Chat");
  panel.innerHTML = `
    <div class="sa-header">
      <div>
        <div class="sa-header-title">Sathya Assist</div>
        <div class="sa-header-sub">Sathyabama Official Campus AI • Microsoft Club</div>
      </div>
      <div class="sa-header-actions">
        <button class="sa-header-btn" id="sa-clear" type="button" title="Clear chat" aria-label="Clear chat">Clear</button>
        <button class="sa-close-btn" id="sa-close" type="button" aria-label="Close chat">&times;</button>
      </div>
    </div>
    <div class="sa-messages" id="sa-messages">
      <div class="sa-msg bot">${WELCOME_TEXT}</div>
    </div>
    <div class="sa-quick-chips">
      <button class="sa-chip" type="button" data-q="What is the minimum attendance required for semester exams?">Attendance Rule</button>
      <button class="sa-chip" type="button" data-q="What is the hostel curfew time?">Hostel Curfew</button>
      <button class="sa-chip" type="button" data-q="What are the college bus timings?">Bus Timings</button>
      <button class="sa-chip" type="button" data-q="What is the Dream company CTC difference rule?">Placements</button>
    </div>
    <form class="sa-input-row" id="sa-form">
      <input id="sa-input" type="text" placeholder="Ask a campus question..." autocomplete="off" enterkeyhint="send" required />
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
  const clearBtn = panel.querySelector("#sa-clear");

  function isTouchDevice() {
    return (
      (window.matchMedia && window.matchMedia("(pointer: coarse)").matches) ||
      "ontouchstart" in window ||
      (navigator.maxTouchPoints && navigator.maxTouchPoints > 0)
    );
  }

  function focusInputIfDesktop() {
    if (!isTouchDevice()) {
      inputEl.focus();
    }
  }

  launcher.addEventListener("click", () => {
    const isOpen = panel.classList.toggle("open");
    document.body.classList.toggle("sa-panel-open", isOpen);
    if (isOpen) focusInputIfDesktop();
  });

  panel.querySelector("#sa-close").addEventListener("click", () => {
    panel.classList.remove("open");
    document.body.classList.remove("sa-panel-open");
  });

  clearBtn.addEventListener("click", () => {
    chatHistory = [];
    messagesEl.innerHTML = `<div class="sa-msg bot">${escapeHtml(WELCOME_TEXT)}</div>`;
    focusInputIfDesktop();
  });

  panel.querySelectorAll(".sa-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      inputEl.value = chip.getAttribute("data-q");
      formEl.dispatchEvent(new Event("submit", { cancelable: true }));
    });
  });

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function extractErrorMessage(err, status) {
    if (err && typeof err.detail === "string" && err.detail.trim()) {
      return err.detail;
    }
    if (err && Array.isArray(err.detail) && err.detail.length > 0) {
      const msgs = err.detail
        .map((item) => {
          if (typeof item === "string") return item;
          if (item && typeof item.msg === "string") return item.msg;
          if (item && typeof item.message === "string") return item.message;
          return JSON.stringify(item);
        })
        .filter(Boolean);
      if (msgs.length > 0) return msgs.join("; ");
    }
    if (err && typeof err.message === "string" && err.message.trim()) {
      return err.message;
    }
    return `HTTP ${status}`;
  }

  function stripInlineSources(text, isStreaming = false) {
    let cleaned = String(text || "").replace(/\s*\[Source:\s*[^\]]*\]/gi, "");
    if (isStreaming) {
      cleaned = cleaned.replace(/\s*\[Source:[^\]]*$/i, "");
    }
    return isStreaming ? cleaned : cleaned.trim();
  }

  function formatInlineMarkdown(escapedLine) {
    const tokens = [];
    const stash = (html) => {
      const key = `\u0000SA_TOK_${tokens.length}\u0000`;
      tokens.push(html);
      return key;
    };

    // 1. Inline code
    let out = escapedLine.replace(/`([^`]+)`/g, (_m, code) =>
      stash(`<code>${code}</code>`)
    );

    // 2. Markdown links [label](url) - allow only http(s), mailto, tel
    out = out.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m, label, rawUrl) => {
      const url = rawUrl.replace(/&amp;/g, "&");
      if (/^(https?:\/\/|mailto:|tel:)/i.test(url)) {
        const isExternal = /^https?:\/\//i.test(url);
        const attrs = isExternal
          ? ` target="_blank" rel="noopener noreferrer"`
          : "";
        return stash(`<a href="${escapeHtml(url)}"${attrs}>${label}</a>`);
      }
      return m;
    });

    // 3. Bold (**text** or __text__)
    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    out = out.replace(/__([^_]+)__/g, "<strong>$1</strong>");

    // 4. Bare URLs
    out = out.replace(/(https?:\/\/[^\s<]+)/g, (url) => {
      const cleanUrl = url.replace(/[.,;)]+$/, "");
      const suffix = url.slice(cleanUrl.length);
      return (
        stash(
          `<a href="${cleanUrl}" target="_blank" rel="noopener noreferrer">${cleanUrl}</a>`
        ) + suffix
      );
    });

    // 5. Email addresses -> mailto:
    out = out.replace(
      /\b([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b/g,
      (email) => stash(`<a href="mailto:${email}">${email}</a>`)
    );

    // 6. Phone numbers -> tel: (Indian landlines, toll-free, 10-digit mobiles)
    out = out.replace(
      /(?<!\d)(\+91[\s-]?\d{2,4}[\s-]?\d{6,8}|1800[\s-]?\d{3}[\s-]?\d{4}|0\d{2,4}[\s-]?\d{6,8}|[6-9]\d{9})(?!\d)/g,
      (phone) => {
        const dial = phone.replace(/[\s-]/g, "");
        return stash(`<a href="tel:${dial}">${phone}</a>`);
      }
    );

    // Restore stashed HTML tokens
    out = out.replace(/\u0000SA_TOK_(\d+)\u0000/g, (_m, idx) => tokens[Number(idx)]);
    return out;
  }

  function formatBotText(text, _hasCitations, isStreaming = false) {
    const cleaned = stripInlineSources(text, isStreaming);
    const escaped = escapeHtml(cleaned);
    const lines = escaped.split(/\r?\n/);

    const htmlParts = [];
    let listType = null;
    let listItems = [];

    const flushList = () => {
      if (!listType) return;
      htmlParts.push(`<${listType}>${listItems.join("")}</${listType}>`);
      listType = null;
      listItems = [];
    };

    for (const line of lines) {
      const ulMatch = line.match(/^\s*[-*•]\s+(.+)$/);
      const olMatch = line.match(/^\s*\d+[.)]\s+(.+)$/);

      if (ulMatch) {
        if (listType && listType !== "ul") flushList();
        listType = "ul";
        listItems.push(`<li>${formatInlineMarkdown(ulMatch[1])}</li>`);
      } else if (olMatch) {
        if (listType && listType !== "ol") flushList();
        listType = "ol";
        listItems.push(`<li>${formatInlineMarkdown(olMatch[1])}</li>`);
      } else {
        flushList();
        if (line.trim() === "") {
          htmlParts.push('<div class="sa-spacer"></div>');
        } else {
          htmlParts.push(`<p>${formatInlineMarkdown(line)}</p>`);
        }
      }
    }
    flushList();

    return htmlParts.join("");
  }

  function extractCleanUrl(ref) {
    if (!ref) return null;
    const match = ref.match(/https?:\/\/[^\s)]+/);
    return match ? match[0].replace(/[.,;]+$/, "") : null;
  }

  function formatDocumentTitle(docId) {
    if (!docId) return "Official Source";
    if (DOC_TITLE_MAP[docId]) return DOC_TITLE_MAP[docId];
    return docId
      .split("_")
      .filter(Boolean)
      .map((word) => {
        if (ACRONYMS.has(word)) return word;
        if (/^\d+$/.test(word)) return word;
        return word.charAt(0).toUpperCase() + word.slice(1).toLowerCase();
      })
      .join(" ");
  }

  function extractCitationBadge(c) {
    const ref = c.reference || "";
    const pageMatch = ref.match(/\(p\.(\d+(?:-\d+)?)\)|\bp\.?\s*(\d+(?:-\d+)?)\b/i);
    if (pageMatch) {
      return `p.${pageMatch[1] || pageMatch[2]}`;
    }
    const ruleMatch = ref.match(/\bRule\s+(\d+[A-Za-z]?)\b/i);
    if (ruleMatch) {
      return `Rule ${ruleMatch[1]}`;
    }
    const clauseMatch = ref.match(/\bClause\s+(\d+(?:\.\d+)?)\b/i);
    if (clauseMatch) {
      return `Clause ${clauseMatch[1]}`;
    }
    return "";
  }

  function attachCitations(msg, citations) {
    if (!citations || citations.length === 0) return;
    const citeBox = document.createElement("div");
    citeBox.className = "sa-citations";
    const seenKeys = new Set();

    citations.forEach((c) => {
      const cleanUrl = extractCleanUrl(c.reference);
      const badge = extractCitationBadge(c);
      const dedupeKey = `${cleanUrl || c.document_id}::${badge}`;
      if (seenKeys.has(dedupeKey)) return;
      seenKeys.add(dedupeKey);

      const pill = document.createElement(cleanUrl ? "a" : "span");
      pill.className = "sa-cite-pill";
      pill.title = c.reference || c.document_id;

      const titleSpan = document.createElement("span");
      titleSpan.className = "sa-cite-title";
      titleSpan.textContent = formatDocumentTitle(c.document_id);
      pill.appendChild(titleSpan);

      if (badge) {
        const badgeSpan = document.createElement("span");
        badgeSpan.className = "sa-cite-badge";
        badgeSpan.textContent = badge;
        pill.appendChild(badgeSpan);
      }

      if (cleanUrl) {
        pill.href = cleanUrl;
        pill.target = "_blank";
        pill.rel = "noopener noreferrer";
      }
      citeBox.appendChild(pill);
    });
    msg.appendChild(citeBox);
  }

  async function copyToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
  }

  function attachFeedback(msg, answerText, queryText) {
    if (!queryText) return;
    const cleanAnswer = stripInlineSources(answerText, false);

    const actionsWrap = document.createElement("div");
    actionsWrap.className = "sa-actions-wrap";

    const fbRow = document.createElement("div");
    fbRow.className = "sa-feedback-row";

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "sa-fb-btn sa-copy-btn";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", async () => {
      try {
        await copyToClipboard(cleanAnswer);
        copyBtn.textContent = "Copied!";
        setTimeout(() => {
          copyBtn.textContent = "Copy";
        }, 2000);
      } catch (_err) {
        copyBtn.textContent = "Failed";
        setTimeout(() => {
          copyBtn.textContent = "Copy";
        }, 2000);
      }
    });

    const helpfulLabel = document.createElement("span");
    helpfulLabel.textContent = "Helpful?";

    const upBtn = document.createElement("button");
    upBtn.type = "button";
    upBtn.className = "sa-fb-btn";
    upBtn.textContent = "Yes";

    const downBtn = document.createElement("button");
    downBtn.type = "button";
    downBtn.className = "sa-fb-btn";
    downBtn.textContent = "No";

    const reportBtn = document.createElement("button");
    reportBtn.type = "button";
    reportBtn.className = "sa-fb-btn sa-report-btn";
    reportBtn.textContent = "Report wrong answer";

    const statusSpan = document.createElement("span");
    statusSpan.className = "sa-fb-status";

    const reportBox = document.createElement("div");
    reportBox.className = "sa-report-box";
    reportBox.hidden = true;
    reportBox.innerHTML = `
      <textarea class="sa-report-input" rows="2" maxlength="500" placeholder="What was wrong or missing?"></textarea>
      <div class="sa-report-actions">
        <button type="button" class="sa-fb-btn sa-report-submit">Submit</button>
        <button type="button" class="sa-fb-btn sa-report-cancel">Cancel</button>
      </div>
    `;

    const sendFb = async (rating, comment = null) => {
      try {
        const payload = { query: queryText, answer: cleanAnswer, rating };
        if (comment && comment.trim()) {
          payload.comment = comment.trim();
        }
        const res = await fetch(`${API_BASE}/api/feedback`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(extractErrorMessage(err, res.status));
        }
        reportBox.hidden = true;
        helpfulLabel.hidden = true;
        upBtn.hidden = true;
        downBtn.hidden = true;
        reportBtn.hidden = true;
        statusSpan.textContent = comment ? "Report recorded. Thank you!" : "Feedback recorded. Thank you!";
      } catch (err) {
        statusSpan.textContent = `Unable to record feedback (${err.message || "request failed"}).`;
      }
    };

    upBtn.addEventListener("click", () => sendFb(5));
    downBtn.addEventListener("click", () => sendFb(1));
    reportBtn.addEventListener("click", () => {
      reportBox.hidden = !reportBox.hidden;
      if (!reportBox.hidden && !isTouchDevice()) {
        reportBox.querySelector(".sa-report-input").focus();
      }
    });

    reportBox.querySelector(".sa-report-cancel").addEventListener("click", () => {
      reportBox.hidden = true;
    });

    reportBox.querySelector(".sa-report-submit").addEventListener("click", () => {
      const comment = reportBox.querySelector(".sa-report-input").value.trim();
      if (!comment) {
        statusSpan.textContent = "Please enter a brief comment.";
        return;
      }
      sendFb(1, comment);
    });

    fbRow.appendChild(copyBtn);
    fbRow.appendChild(helpfulLabel);
    fbRow.appendChild(upBtn);
    fbRow.appendChild(downBtn);
    fbRow.appendChild(reportBtn);
    fbRow.appendChild(statusSpan);

    actionsWrap.appendChild(fbRow);
    actionsWrap.appendChild(reportBox);
    msg.appendChild(actionsWrap);
  }

  function appendMessage(text, sender, citations = [], queryText = "") {
    const msg = document.createElement("div");
    msg.className = `sa-msg ${sender}`;

    if (sender === "bot") {
      const bodyEl = document.createElement("div");
      bodyEl.className = "sa-msg-body";
      bodyEl.innerHTML = formatBotText(text, citations.length > 0, false);
      msg.appendChild(bodyEl);
      attachCitations(msg, citations);
      attachFeedback(msg, text, queryText);
    } else {
      msg.textContent = text;
    }

    messagesEl.appendChild(msg);
    messagesEl.scrollTop = messagesEl.scrollHeight;
    return msg;
  }

  function pushHistoryTurn(userQuery, assistantAnswer) {
    const clean = stripInlineSources(assistantAnswer, false);
    chatHistory.push({ role: "user", content: userQuery });
    chatHistory.push({ role: "assistant", content: clean });
    if (chatHistory.length > MAX_HISTORY_TURNS * 2) {
      chatHistory = chatHistory.slice(-(MAX_HISTORY_TURNS * 2));
    }
  }

  async function fetchJsonFallback(query, history) {
    const res = await fetch(`${API_BASE}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, stream: false, history }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(extractErrorMessage(err, res.status));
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
              bodyEl.innerHTML = formatBotText(fullText, false, true);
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

    bodyEl.innerHTML = formatBotText(fullText, citations.length > 0, false);
    attachCitations(msgEl, citations);
    return { fullText, citations };
  }

  formEl.addEventListener("submit", async (e) => {
    e.preventDefault();
    const query = inputEl.value.trim();
    if (!query) return;

    const historySnapshot = chatHistory.slice(-(MAX_HISTORY_TURNS * 2));
    appendMessage(query, "user");
    inputEl.value = "";
    sendBtn.disabled = true;

    const thinking = appendMessage("Searching official documents...", "bot");
    try {
      const res = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query, stream: true, history: historySnapshot }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(extractErrorMessage(err, res.status));
      }

      const contentType = (res.headers.get("content-type") || "").toLowerCase();
      if (contentType.includes("text/event-stream") && res.body && res.body.getReader) {
        const bodyEl = thinking.querySelector(".sa-msg-body") || thinking;
        try {
          const { fullText } = await streamChatResponse(res, thinking, bodyEl);
          attachFeedback(thinking, fullText, query);
          pushHistoryTurn(query, fullText);
        } catch (_streamErr) {
          const data = await fetchJsonFallback(query, historySnapshot);
          thinking.remove();
          appendMessage(data.answer, "bot", data.citations || [], query);
          pushHistoryTurn(query, data.answer);
        }
      } else {
        const data = await res.json();
        thinking.remove();
        appendMessage(data.answer, "bot", data.citations || [], query);
        pushHistoryTurn(query, data.answer);
      }
    } catch (err) {
      const bodyEl = thinking.querySelector(".sa-msg-body");
      const errMsg = `Unable to reach Sathya Assist API (${err.message}).`;
      if (bodyEl) {
        bodyEl.textContent = errMsg;
      } else {
        thinking.textContent = errMsg;
      }
    } finally {
      sendBtn.disabled = false;
      focusInputIfDesktop();
    }
  });
})();
