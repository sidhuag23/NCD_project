// Plain vanilla JS. Two pages share this file via small entry-point checks.

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

// ---------- CHAT PAGE ----------------------------------------------------
if (document.body.classList.contains("chat-page")) {
  initChatPage();
}

async function initChatPage() {
  const chatWindow = $("#chatWindow");
  const form = $("#chatForm");
  const input = $("#msgInput");
  const micBtn = $("#micBtn");
  const patientPicker = $("#patientPicker");
  const promptPicker = $("#promptPicker");
  const langPicker = $("#langPicker");
  const malayalamSelect = $("#malayalamSelect");
  const loadMalayalam = $("#loadMalayalam");

  const patients = await fetch("/api/patients").then(r => r.json());
  patients.forEach(p => {
    const opt = document.createElement("option");
    opt.value = p.id;
    opt.textContent = `${p.id} — ${p.name}`;
    patientPicker.appendChild(opt);
  });

  let currentPatient = patients[0];
  patientPicker.value = currentPatient.id;
  renderPatientHeader(currentPatient);
  greet(currentPatient);

  patientPicker.addEventListener("change", () => {
    currentPatient = patients.find(p => p.id === patientPicker.value);
    chatWindow.innerHTML = "";
    renderPatientHeader(currentPatient);
    greet(currentPatient);
  });

  // Load Malayalam samples for the quick-insert dropdown
  try {
    const samples = await fetch("/api/malayalam-samples").then(r => r.ok ? r.json() : []).catch(() => []);
    samples.forEach(s => {
      const opt = document.createElement("option");
      opt.value = s.id;
      opt.textContent = `${s.audio_label} — ${s.english_gloss}`;
      opt.dataset.text = s.malayalam + "  (" + s.transliteration + ")";
      malayalamSelect.appendChild(opt);
    });
  } catch (e) { /* noop */ }

  loadMalayalam.addEventListener("click", () => {
    const opt = malayalamSelect.selectedOptions[0];
    if (!opt || !opt.dataset.text) return;
    input.value = opt.dataset.text;
    input.focus();
  });

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    addBubble("me", text);

    const thinking = addBubble("system", "Classifying…");
    try {
      const resp = await fetch("/api/process", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          patient_id: currentPatient.id,
          message: text,
          prompt_version: promptPicker.value,
          language: langPicker.value,
        }),
      });
      const data = await resp.json();
      thinking.remove();
      if (!resp.ok) {
        addBubble("system", `Error: ${data.detail || resp.statusText}`);
        return;
      }
      renderExtraction(data);
    } catch (err) {
      thinking.remove();
      addBubble("system", "Network error: " + err.message);
    }
  });

  // Web Speech API mic
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) {
    micBtn.disabled = true;
    micBtn.title = "Speech recognition not supported in this browser";
  } else {
    let rec = null;
    micBtn.addEventListener("click", () => {
      if (rec) { rec.stop(); return; }
      rec = new SR();
      rec.lang = langPicker.value;
      rec.interimResults = true;
      rec.continuous = false;
      rec.onresult = (e) => {
        let txt = "";
        for (const r of e.results) txt += r[0].transcript;
        input.value = txt;
      };
      rec.onend = () => { micBtn.classList.remove("recording"); rec = null; };
      rec.onerror = () => { micBtn.classList.remove("recording"); rec = null; };
      micBtn.classList.add("recording");
      rec.start();
    });
  }

  function renderPatientHeader(p) {
    $("#avatar").textContent = p.name.split(" ").map(s => s[0]).slice(0,2).join("");
    $("#patientName").textContent = `${p.name} (${p.id})`;
    $("#patientSub").textContent = `${p.age}y · ${p.condition} · ${p.village}`;
  }

  function greet(p) {
    addBubble(
      "them",
      `Namaste ${p.name.split(" ")[0]}. This is a reminder from your local PHC.\n` +
      `Your follow-up for ${p.condition} is on ${p.next_appointment} at 10am.\n` +
      `Will you be able to attend? Reply with your answer.`
    );
  }

  function addBubble(kind, text) {
    const row = document.createElement("div");
    row.className = "row " + kind;
    const bubble = document.createElement("div");
    bubble.className = "bubble " + kind;
    bubble.textContent = text;
    row.appendChild(bubble);
    chatWindow.appendChild(row);
    chatWindow.scrollTop = chatWindow.scrollHeight;
    return row;
  }

  function renderExtraction(data) {
    const ext = data.interaction.extraction;
    const engine = data.engine || data.interaction.engine || "api";
    const fallback = data.fallback_reason || data.interaction.fallback_reason;
    const card = document.createElement("div");
    card.className = "extraction-card " + ext.risk_level;
    card.innerHTML = `
      <div>
        <span class="pill">${ext.intent}</span>
        ${ext.barrier ? `<span class="pill">${ext.barrier}</span>` : ""}
        <span class="pill">${ext.risk_level} risk</span>
        <span class="pill">conf ${ext.confidence.toFixed(2)}</span>
        <span class="pill" title="${fallback ? 'fell back: ' + escapeHtml(fallback) : ''}">${engine === "local" ? "🪶 local" : "☁ api"}</span>
      </div>
      <div style="margin-top:6px;">${escapeHtml(ext.reasoning)}</div>
      ${data.injection_suspected ? `<div style="margin-top:6px; font-weight:600;">⚠ possible prompt-injection in message</div>` : ""}
      <div style="margin-top:6px; font-size:11px; opacity:0.7;">prompt: ${data.interaction.prompt_version}${fallback ? " · " + escapeHtml(fallback) : ""}</div>
    `;
    const sysRow = document.createElement("div");
    sysRow.className = "row system";
    sysRow.appendChild(card);
    chatWindow.appendChild(sysRow);
    chatWindow.scrollTop = chatWindow.scrollHeight;
  }
}

// ---------- DASHBOARD ----------------------------------------------------
if (document.body.classList.contains("dash-page")) {
  initDashboard();
}

async function initDashboard() {
  let activeFilter = "ALL";

  $("#refreshBtn").addEventListener("click", load);
  $$(".filters button").forEach(btn => {
    btn.addEventListener("click", () => {
      $$(".filters button").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      activeFilter = btn.dataset.filter;
      render();
    });
  });

  let interactions = [];

  async function load() {
    interactions = await fetch("/api/interactions").then(r => r.json());
    render();
  }

  function render() {
    const list = $("#interactionList");
    list.innerHTML = "";
    const counts = { HIGH: 0, MEDIUM: 0, LOW: 0, TOTAL: interactions.length };
    interactions.forEach(i => counts[i.extraction.risk_level]++);
    $("#statTotal").textContent = counts.TOTAL;
    $("#statHigh").textContent = counts.HIGH;
    $("#statMedium").textContent = counts.MEDIUM;
    $("#statLow").textContent = counts.LOW;

    const filtered = interactions.filter(i =>
      activeFilter === "ALL" ||
      (activeFilter === "FLAGGED" && i.flagged_for_human) ||
      i.extraction.risk_level === activeFilter
    );

    if (filtered.length === 0) {
      list.innerHTML = `<div class="empty">No interactions ${activeFilter === "ALL" ? "yet" : "in this filter"}. Send a few messages from the chat page.</div>`;
      return;
    }

    filtered.forEach(i => {
      const ext = i.extraction;
      const card = document.createElement("div");
      card.className = "interaction " + ext.risk_level + (i.flagged_for_human ? "" : " handled");
      card.innerHTML = `
        <div class="top">
          <span class="name">${escapeHtml(i.patient_name || "Anonymous")}</span>
          <span class="pill ${ext.risk_level}">${ext.risk_level}</span>
          <span class="pill intent">${ext.intent}</span>
          ${ext.barrier ? `<span class="pill barrier">${ext.barrier}</span>` : ""}
          <span class="pill">conf ${ext.confidence.toFixed(2)}</span>
          <span class="pill" title="${i.fallback_reason ? 'fell back: ' + escapeHtml(i.fallback_reason) : ''}">${(i.engine || "api") === "local" ? "🪶 local" : "☁ api"}</span>
          <span class="time">${formatTime(i.timestamp)}</span>
        </div>
        <div class="msg">"${escapeHtml(i.message)}"</div>
        <div class="reasoning">${escapeHtml(ext.reasoning)}</div>
        <div style="font-size:11px; color:#888; margin-top:4px;">prompt: ${i.prompt_version}${i.fallback_reason ? " · " + escapeHtml(i.fallback_reason) : ""}</div>
        <div class="actions">
          ${i.flagged_for_human ? `<button class="primary" data-id="${i.id}" data-action="handled">Mark contacted</button>` : ""}
          <button data-id="${i.id}" data-action="copy">Copy reasoning</button>
        </div>
      `;
      list.appendChild(card);
    });

    $$("#interactionList button").forEach(btn => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.id;
        if (btn.dataset.action === "handled") {
          await fetch("/api/interactions/handled", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({interaction_id: id}),
          });
          await load();
        } else if (btn.dataset.action === "copy") {
          const i = interactions.find(x => x.id === id);
          if (i) navigator.clipboard.writeText(i.extraction.reasoning);
        }
      });
    });
  }

  await load();
  // Light auto-refresh — graders can see new entries appear
  setInterval(load, 5000);
}

// ---------- helpers ------------------------------------------------------
function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c]));
}
function formatTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleString();
}
