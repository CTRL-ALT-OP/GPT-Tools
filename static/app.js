const statusBar = document.getElementById("status-bar");
const finalMessage = document.getElementById("final-message");
const errorMessage = document.getElementById("error-message");
const toolList = document.getElementById("tool-list");
const toolRegistry = document.getElementById("tool-registry");
const toolCount = document.getElementById("tool-count");
const form = document.getElementById("chat-form");
const promptInput = document.getElementById("prompt");
const submitBtn = document.getElementById("submit-btn");
const modelSelect = document.getElementById("model-select");
const reasoningSelect = document.getElementById("reasoning-select");
const defaultToolsToggle = document.getElementById("default-tools-toggle");

const toolEntries = new Map();

function setStatus(text) {
  statusBar.textContent = `Status: ${text}`;
}

function addToolCall(event) {
  const li = document.createElement("li");
  li.id = `call-${event.id}`;
  li.innerHTML = `
    <div class="call-title">
      <span>${event.name}</span>
      <span class="pill">running</span>
    </div>
    <div class="muted small">Args: ${JSON.stringify(event.args)}</div>
    <div class="muted small" id="call-output-${event.id}"></div>
  `;
  toolEntries.set(event.id, li);
  toolList.appendChild(li);
}

function updateToolResult(event) {
  const li = toolEntries.get(event.id);
  if (!li) return;
  const pill = li.querySelector(".pill");
  const output = li.querySelector(`#call-output-${event.id}`);

  pill.textContent = "done";
  output.textContent = `Output: ${event.output}`;
}

function resetUI() {
  finalMessage.textContent = "";
  errorMessage.textContent = "";
  toolList.innerHTML = "";
  toolEntries.clear();
}

async function loadTools() {
  try {
    const res = await fetch("/api/tools");
    const data = await res.json();
    const tools = data.tools || [];
    toolCount.textContent = `${tools.length} loaded`;
    toolRegistry.innerHTML = "";
    tools.forEach((tool) => {
      const name = tool.function?.name || "unknown";
      const desc = tool.function?.description || "No description";
      const li = document.createElement("li");
      li.innerHTML = `<strong>${name}</strong><div class="muted">${desc}</div>`;
      toolRegistry.appendChild(li);
    });
  } catch (err) {
    toolCount.textContent = "Failed to load";
  }
}

async function handleSubmit(event) {
  event.preventDefault();
  resetUI();
  setStatus("thinking");
  submitBtn.disabled = true;

  const payload = {
    prompt: promptInput.value,
    model: modelSelect.value,
    reasoning_effort: reasoningSelect.value || null,
    use_default_tools: defaultToolsToggle.checked,
  };

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";

      for (const line of lines) {
        if (!line.trim()) continue;
        const eventPayload = JSON.parse(line);
        handleEvent(eventPayload);
      }
    }

    if (buffer.trim()) {
      handleEvent(JSON.parse(buffer));
    }
  } catch (err) {
    errorMessage.textContent = `Request failed: ${err}`;
    setStatus("error");
  } finally {
    submitBtn.disabled = false;
  }
}

function handleEvent(event) {
  switch (event.type) {
    case "status":
      setStatus(event.value);
      break;
    case "tool_call":
      addToolCall(event);
      setStatus("running tool");
      break;
    case "tool_result":
      updateToolResult(event);
      setStatus("thinking");
      break;
    case "final":
      finalMessage.textContent = event.message || "";
      setStatus("done");
      break;
    case "error":
      errorMessage.textContent = event.message || "Unknown error";
      setStatus("error");
      break;
    default:
      break;
  }
}

form.addEventListener("submit", handleSubmit);
loadTools();

