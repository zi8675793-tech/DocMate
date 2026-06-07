/* global React, ReactDOM, DM, Sidebar, Composer, DMChat */
// ============================================================
// DocMate - App orchestration
// ============================================================
const { useState, useEffect, useRef } = React;
const { SUGGESTIONS, CAPABILITIES } = DM;
const {
  UserMessage, AgentMessage, Typing, Understanding, PrivacyGate,
  Workflow, ResultCard, UnsupportedCard, ClarifyCard, ErrorCard,
} = DMChat;

const API_BASE = getApiBase();
window.DocMateApiBase = API_BASE;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let _id = 0;
const uid = () => "m" + (++_id);

function getApiBase() {
  if (window.DOCMATE_API_BASE) return window.DOCMATE_API_BASE;
  if (window.location.protocol === "file:") return "http://localhost:8000";
  if (window.location.port && window.location.port !== "8000") return "http://localhost:8000";
  return "";
}

function getFileKind(fileName) {
  const lower = (fileName || "").toLowerCase();
  if (lower.endsWith(".pdf")) return "pdf";
  if (lower.endsWith(".docx")) return "docx";
  return "docx";
}

function formatSize(bytes) {
  if (!bytes && bytes !== 0) return "-";
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function toActiveFile(file) {
  if (!file) return null;
  return {
    file,
    name: file.name,
    kind: getFileKind(file.name),
    size: formatSize(file.size),
    pages: "-",
    paras: "-",
  };
}

function stripFileObject(fileInfo) {
  if (!fileInfo) return null;
  return {
    name: fileInfo.name,
    kind: fileInfo.kind,
    size: fileInfo.size,
    pages: fileInfo.pages || "-",
    paras: fileInfo.paras || "-",
  };
}

function stripMessage(message) {
  const clean = { ...message };
  delete clean.id;
  if (clean.file) clean.file = stripFileObject(clean.file);
  return clean;
}

function hydrateMessages(messages) {
  return (messages || []).map((message) => ({ id: uid(), ...message }));
}

function isLikelyEditRequest(text) {
  const keywords = ["润色", "改写", "编辑", "删除", "删掉", "去掉", "优化", "正式", "翻译", "修改", "调整"];
  return keywords.some((k) => text.includes(k));
}

function actionLabel(action) {
  const labels = {
    word_to_pdf: "将 Word 转换为 PDF",
    pdf_to_word: "将 PDF 转换为 Word",
    edit_document: "编辑 Word 正文并输出 Word",
    edit_word_to_pdf: "编辑 Word 正文并输出 PDF",
  };
  return labels[action] || "处理文档";
}

function actionOutputKind(action, fallback) {
  if (action === "word_to_pdf" || action === "edit_word_to_pdf") return "pdf";
  if (action === "pdf_to_word" || action === "edit_document") return "docx";
  return fallback || "docx";
}

function buildWorkflowSteps(data, activeFile) {
  const executeMs = Math.max(120, Math.round((Number(data.elapsed_seconds) || 0.5) * 1000));
  return [
    {
      label: "接收上传",
      tool: "FastAPI / UploadFile",
      ms: 120,
      detail: `已接收 ${activeFile.name}，保存到后端 uploads 目录。`,
    },
    {
      label: "解析意图",
      tool: "parse_intent()",
      ms: 260,
      detail: `识别为 ${data.action}，目标格式为 ${data.target_format || actionOutputKind(data.action)}。`,
    },
    {
      label: "执行工具",
      tool: "run_conversion()",
      ms: executeMs,
      detail: "调用文件校验、转换或文本编辑工具完成处理。",
    },
    {
      label: "写入日志",
      tool: "log_conversion_event()",
      ms: 90,
      detail: `已记录 event_id：${data.event_id}`,
    },
  ];
}

function buildResultCardData(data, activeFile) {
  const outKind = actionOutputKind(data.action, data.target_format);
  return {
    kind: data.action && data.action.includes("edit") ? "edit_pdf" : "convert",
    action: data.action,
    eventId: data.event_id,
    success: data.success,
    inName: data.input_file || activeFile.name,
    inKind: activeFile.kind,
    outName: data.output_file,
    outKind,
    elapsed: data.elapsed_seconds,
    summary: data.edit_summary,
    diff: null,
    downloadUrl: data.download_url,
    inputSuffix: `.${activeFile.kind}`,
    outputSuffix: outKind ? `.${outKind}` : null,
  };
}

function defaultClarifyPayload(question) {
  return {
    question: question || "我还不能确定你的目标。你想把这个文件转成 PDF，还是转成 Word？",
    options: [
      { text: "转成 PDF", kind: "pdf", scenario: "转成 PDF" },
      { text: "转成 Word", kind: "docx", scenario: "转成 Word" },
    ],
  };
}

function sessionTitle(fileName, label) {
  return `${fileName} · ${label}`;
}

function formatHistoryTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";

  const now = new Date();
  const sameDay = date.toDateString() === now.toDateString();
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);

  const hm = date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
  if (sameDay) return `今天 ${hm}`;
  if (date.toDateString() === yesterday.toDateString()) return `昨天 ${hm}`;
  return date.toLocaleDateString("zh-CN", { month: "numeric", day: "numeric" });
}

function normalizeSessionSummary(session) {
  return {
    id: session.session_id,
    sessionId: session.session_id,
    title: session.title || "未命名会话",
    time: formatHistoryTime(session.updated_at),
    done: session.done !== false,
    activeFile: session.active_file,
  };
}

function App() {
  const [thread, setThread] = useState([]);
  const [history, setHistory] = useState([]);
  const [activeFile, setActiveFile] = useState(null);
  const [sessionId, setSessionId] = useState(null);
  const [selectedSessionId, setSelectedSessionId] = useState(null);
  const [busy, setBusy] = useState(false);
  const [privacyOn, setPrivacyOn] = useState(false);
  const [llmConfigured, setLlmConfigured] = useState(false);

  const privacyOnRef = useRef(false);
  const privacyResolver = useRef(null);
  const scrollRef = useRef(null);

  useEffect(() => { privacyOnRef.current = privacyOn; }, [privacyOn]);

  useEffect(() => {
    fetch(`${API_BASE}/api/health`)
      .then((res) => res.json())
      .then((data) => setLlmConfigured(Boolean(data.llm_configured)))
      .catch(() => setLlmConfigured(false));
    loadHistory();
  }, []);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [thread]);

  const push = (msg) => {
    const id = uid();
    setThread((t) => [...t, { id, ...msg }]);
    return id;
  };
  const patch = (id, p) => setThread((t) => t.map((m) => (m.id === id ? { ...m, ...p } : m)));
  const remove = (id) => setThread((t) => t.filter((m) => m.id !== id));

  async function loadHistory(activeId = selectedSessionId) {
    try {
      const res = await fetch(`${API_BASE}/api/sessions`);
      const data = await res.json();
      const items = (data.sessions || []).map(normalizeSessionSummary);
      setHistory(items);
      if (activeId) setSelectedSessionId(activeId);
    } catch {
      setHistory([]);
    }
  }

  async function openHistory(sessionToOpen) {
    if (busy || !sessionToOpen?.sessionId) return;

    try {
      const res = await fetch(`${API_BASE}/api/sessions/${sessionToOpen.sessionId}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "打开历史会话失败");

      setThread(hydrateMessages(data.messages));
      setActiveFile(data.active_file || null);
      setSessionId(data.session_id);
      setSelectedSessionId(data.session_id);
      setPrivacyOn(false);
      privacyOnRef.current = false;
    } catch (error) {
      push({
        type: "error",
        title: "打开历史失败",
        message: error.message || "没有找到这条历史会话。",
      });
    }
  }

  async function saveCurrentSession(messages, title, done) {
    const payload = {
      session_id: sessionId,
      title,
      active_file: stripFileObject(activeFile),
      messages: messages.map(stripMessage),
      done,
    };

    const res = await fetch(`${API_BASE}/api/sessions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "保存历史会话失败");

    setSessionId(data.session_id);
    setSelectedSessionId(data.session_id);
    await loadHistory(data.session_id);
    return data.session_id;
  }

  async function run(userText) {
    if (busy) return;
    if (!activeFile || !activeFile.file) {
      push({
        type: "error",
        title: "请先上传文件",
        message: activeFile
          ? "这是一条历史记录里的文件名。如果要继续处理，请重新上传这个文件。"
          : "在输入框左侧点击回形针，选择一个 .docx 或 .pdf 文件后再发送需求。",
      });
      return;
    }

    setBusy(true);
    const userMessage = { type: "user", text: userText, file: activeFile };
    const savedMessages = [userMessage];
    push(userMessage);

    if (isLikelyEditRequest(userText) && !privacyOnRef.current) {
      const pid = push({ type: "privacy", confirmed: false });
      await new Promise((resolve) => {
        privacyResolver.current = () => {
          patch(pid, { confirmed: true });
          setPrivacyOn(true);
          privacyOnRef.current = true;
          resolve();
        };
      });
      await sleep(350);
    }

    const tid = push({ type: "typing" });

    try {
      const data = await submitTask(userText, activeFile.file);
      remove(tid);

      if (data.type === "ask") {
        const assistantMessage = data.unsupported_reason
          ? {
              type: "unsupported",
              a: {
                goal: data.user_goal || userText,
                reason: data.unsupported_reason,
                next: data.suggested_next_step || data.question || "你可以换成当前支持的 Word/PDF 单文件处理任务。",
              },
            }
          : { type: "clarify", a: defaultClarifyPayload(data.question) };

        push(assistantMessage);
        savedMessages.push(assistantMessage);
        await saveCurrentSession(
          savedMessages,
          sessionTitle(activeFile.name, "需要确认"),
          false,
        );
        return;
      }

      if (!data.success) {
        const errorMessage = {
          type: "error",
          title: "处理失败",
          message: data.error || "后端没有返回明确错误原因。",
          eventId: data.event_id,
        };
        push(errorMessage);
        savedMessages.push(errorMessage);
        await saveCurrentSession(
          savedMessages,
          sessionTitle(activeFile.name, "处理失败"),
          false,
        );
        return;
      }

      const understandingMessage = {
        type: "understanding",
        u: {
          label: actionLabel(data.action),
          output: data.output_file,
        },
      };
      push(understandingMessage);
      savedMessages.push(understandingMessage);

      const steps = buildWorkflowSteps(data, activeFile);
      const wid = push({ type: "workflow", steps, activeIndex: 0, done: false });
      for (let i = 0; i < steps.length; i++) {
        patch(wid, { activeIndex: i, done: false });
        await sleep(260);
      }
      patch(wid, { activeIndex: steps.length, done: true });
      const workflowMessage = { type: "workflow", steps, activeIndex: steps.length, done: true };
      savedMessages.push(workflowMessage);
      await sleep(220);

      const resultMessage = { type: "result", r: buildResultCardData(data, activeFile) };
      push(resultMessage);
      savedMessages.push(resultMessage);

      await saveCurrentSession(
        savedMessages,
        sessionTitle(activeFile.name, actionLabel(data.action)),
        true,
      );
    } catch (error) {
      remove(tid);
      const errorMessage = {
        type: "error",
        title: "连接后端失败",
        message: error.message || "请确认 FastAPI 服务正在运行。",
      };
      push(errorMessage);
      savedMessages.push(errorMessage);
      try {
        await saveCurrentSession(
          savedMessages,
          sessionTitle(activeFile.name, "连接失败"),
          false,
        );
      } catch {
        // Saving a failed task should not hide the original error from the user.
      }
    } finally {
      setBusy(false);
    }
  }

  async function submitTask(userText, file) {
    const form = new FormData();
    form.append("text", userText);
    form.append("file", file);

    const res = await fetch(`${API_BASE}/api/tasks`, {
      method: "POST",
      body: form,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || "后端请求失败");
    }
    return data;
  }

  function handleSend(text) { run(text); }
  function handleSuggest(s) { run(s.text); }
  function handlePick(text) { run(text); }
  function confirmPrivacy() { if (privacyResolver.current) privacyResolver.current(); }
  function newTask() {
    if (busy) return;
    setThread([]);
    setActiveFile(null);
    setSessionId(null);
    setSelectedSessionId(null);
    setPrivacyOn(false);
    privacyOnRef.current = false;
  }
  function togglePrivacy() { setPrivacyOn((v) => { const nv = !v; privacyOnRef.current = nv; return nv; }); }
  function handleFileChange(file) {
    setActiveFile(toActiveFile(file));
    setSelectedSessionId(null);
    if (!sessionId) setThread([]);
  }

  const fileLabel = activeFile ? activeFile.name : "未选择文件";

  return (
    <div className="app-shell">
      <Sidebar
        activeFile={activeFile}
        history={history}
        selectedSessionId={selectedSessionId}
        capabilities={CAPABILITIES}
        onNewTask={newTask}
        onOpenHistory={openHistory}
        llmConfigured={llmConfigured}
      />

      <main className="main">
        <header className="topbar">
          <div className="top-left">
            <span className="top-title">文档工作台</span>
            <span className="top-file-chip">
              {activeFile ? <DM.MiniGlyph kind={activeFile.kind} /> : null}
              {fileLabel}
            </span>
          </div>
          <div className="top-right">
            <button className={"privacy-toggle" + (privacyOn ? " on" : "")} onClick={togglePrivacy}>
              <span className="switch"></span>
              <span>{privacyOn ? "已允许正文发送给 AI" : "正文编辑需先授权 AI"}</span>
            </button>
            <span className="status-chip"><span className="pulse"></span>Word / PDF · Agent</span>
          </div>
        </header>

        <div className="thread-wrap" ref={scrollRef}>
          <div className="thread">
            {thread.length === 0 && (
              <div className="thread-intro fade-in">
                <div className="eyebrow">DOCMATE · AGENT WORKFLOW</div>
                <h2>把文档需求，交给会动手的助手</h2>
                <p>上传 Word 或 PDF，用一句话说出你想做什么。我会先告诉你我的理解，再调用后端 Agent 执行转换、文本级编辑和日志记录。</p>
              </div>
            )}

            {thread.map((m) => {
              switch (m.type) {
                case "user":
                  return <UserMessage key={m.id} text={m.text} file={m.file} />;
                case "typing":
                  return <Typing key={m.id} />;
                case "understanding":
                  return <AgentMessage key={m.id}><Understanding u={m.u} /></AgentMessage>;
                case "privacy":
                  return <AgentMessage key={m.id}><PrivacyGate confirmed={m.confirmed} onConfirm={confirmPrivacy} /></AgentMessage>;
                case "workflow":
                  return <AgentMessage key={m.id}><Workflow steps={m.steps} activeIndex={m.activeIndex} done={m.done} /></AgentMessage>;
                case "result":
                  return <AgentMessage key={m.id}><ResultCard r={m.r} /></AgentMessage>;
                case "unsupported":
                  return <AgentMessage key={m.id}><UnsupportedCard a={m.a} /></AgentMessage>;
                case "clarify":
                  return <AgentMessage key={m.id}><ClarifyCard a={m.a} onPick={handlePick} /></AgentMessage>;
                case "error":
                  return <AgentMessage key={m.id}><ErrorCard title={m.title} message={m.message} eventId={m.eventId} /></AgentMessage>;
                default:
                  return null;
              }
            })}
          </div>
        </div>

        <Composer
          activeFile={activeFile}
          suggestions={SUGGESTIONS}
          onSend={handleSend}
          onSuggest={handleSuggest}
          onFileChange={handleFileChange}
          busy={busy}
        />
      </main>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
