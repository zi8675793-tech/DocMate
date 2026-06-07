/* global React, DM */
// ============================================================
// DocMate — chat message components
// ============================================================
const { useState, useEffect, useRef } = React;
const { Icon, FileGlyph, MiniGlyph } = DM;

// ---------------- user message ----------------
function UserMessage({ text, file }) {
  return (
    <div className="msg user">
      <div className="avatar user">你</div>
      <div className="msg-body">
        <div className="bubble-user">
          {file && (
            <div className="attached">{Icon.paperclip}{file.name}</div>
          )}
          <div>{text}</div>
        </div>
      </div>
    </div>
  );
}

// ---------------- agent shell (avatar + label) ----------------
function AgentMessage({ children, time }) {
  return (
    <div className="msg agent">
      <div className="avatar agent">D</div>
      <div className="msg-body">
        <div className="msg-from">DocMate {time && <span className="t">· {time}</span>}</div>
        {children}
      </div>
    </div>
  );
}

// ---------------- typing ----------------
function Typing() {
  return (
    <AgentMessage>
      <div className="card"><div className="typing"><span></span><span></span><span></span></div></div>
    </AgentMessage>
  );
}

// ---------------- understanding card ----------------
function Understanding({ u }) {
  return (
    <div className="card understanding fade-in">
      我理解你的需求是：<span className="kw">{u.label}</span>。
      {u.output && <> 输出文件名会使用 <span className="badge">{Icon.file}{u.output}</span>。</>}
    </div>
  );
}

// ---------------- privacy gate ----------------
function PrivacyGate({ onConfirm, confirmed }) {
  return (
    <div className="privacy fade-in">
      <div className="privacy-head">
        <div className="lock">{Icon.lock}</div>
        <div>
          <div className="t">需要你的授权</div>
          <div className="s">PRIVACY · 正文将发送给 AI</div>
        </div>
      </div>
      <p>
        这个需求涉及<b>正文编辑</b>。为了完成改写，需要把文档的正文文本发送给 AI 处理；
        图片、表格、页眉页脚等不会被读取，处理后即用即弃。请确认后我再开始。
      </p>
      <div className="privacy-actions">
        {confirmed ? (
          <span className="fb-done">{Icon.check} 已授权，正在继续…</span>
        ) : (
          <>
            <button className="btn btn-primary" onClick={onConfirm}>{Icon.shield}同意并继续</button>
            <button className="btn btn-ghost">改为只转换格式</button>
          </>
        )}
      </div>
    </div>
  );
}

// ---------------- workflow stepper ----------------
function Workflow({ steps, activeIndex, done }) {
  const total = steps.length;
  const completed = done ? total : Math.max(0, activeIndex);
  return (
    <div className="card workflow fade-in">
      <div className="wf-head">
        <span className="t">{Icon.parse} Agent Workflow</span>
        <span className="count">{completed}/{total} 步</span>
      </div>
      <div className="wf-steps">
        {steps.map((s, i) => {
          const state = done || i < activeIndex ? "done" : i === activeIndex ? "active" : "pending";
          return (
            <div className={"wf-step " + state} key={i}>
              <div className="wf-rail">
                <div className="wf-node">
                  {state === "done" && Icon.check}
                  {state === "active" && <div className="spinner"></div>}
                </div>
                <div className="wf-line"></div>
              </div>
              <div className="wf-main">
                <div className="wf-label">
                  <span>{s.label}</span>
                  {state === "done" && <span className="wf-ms">{s.ms}ms</span>}
                </div>
                <div className="wf-tool">{s.tool}</div>
                {(state === "active" || state === "done") && (
                  <div className="wf-detail">{s.detail}</div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ---------------- result card ----------------
function ResultCard({ r }) {
  const [showDiff, setShowDiff] = useState(true);
  function downloadResult() {
    if (r.downloadUrl) window.open(r.downloadUrl, "_blank", "noopener,noreferrer");
  }

  return (
    <div className="result fade-in">
      <div className="result-banner">
        {Icon.checkCircle}
        {r.kind === "edit_pdf" ? "编辑并转换完成" : "转换完成"}
        <span className="ms">{r.elapsed}s</span>
      </div>
      <div className="result-body">
        <div className="result-files">
          <div className="rfile">
            <FileGlyph kind={r.inKind} />
            <div className="rfile-meta">
              <div className="rfile-name">{r.inName}</div>
              <div className="rfile-tag">源文件</div>
            </div>
          </div>
          <div className="r-arrow">{Icon.arrowRight}</div>
          <div className="rfile out">
            <FileGlyph kind={r.outKind} />
            <div className="rfile-meta">
              <div className="rfile-name">{r.outName}</div>
              <div className="rfile-tag">结果</div>
            </div>
          </div>
        </div>

        {r.summary && (
          <div className="edit-summary">
            <span className="lab">摘要</span>
            <span>{r.summary}</span>
          </div>
        )}

        {r.diff && (
          <div className="diff">
            <div className="diff-head">
              <span>首段 · 编辑前后对比</span>
              <button className="diff-toggle" onClick={() => setShowDiff(v => !v)}>
                {showDiff ? "收起" : "展开"}
              </button>
            </div>
            {showDiff && (
              <>
                <div className="diff-row del">
                  <span className="diff-mark">−</span>
                  <span className="diff-text">{r.diff.before}</span>
                </div>
                <div className="diff-row add">
                  <span className="diff-mark">+</span>
                  <span className="diff-text">{r.diff.after}</span>
                </div>
              </>
            )}
          </div>
        )}

        <div className="result-actions">
          <button className="btn btn-primary" disabled={!r.downloadUrl} onClick={downloadResult}>{Icon.download}下载结果</button>
          <button className="btn btn-ghost">在新会话中继续处理</button>
        </div>

        <Feedback result={r} />
      </div>
    </div>
  );
}

// ---------------- inline feedback ----------------
function Feedback({ result }) {
  const [rating, setRating] = useState(null); // 'up' | 'down'
  const [submitted, setSubmitted] = useState(false);
  const [sending, setSending] = useState(false);
  const [issue, setIssue] = useState("AI 理解错了");
  const [comment, setComment] = useState("");

  async function submitFeedback(nextRating) {
    const pickedRating = nextRating || rating;
    if (!pickedRating || sending) return;

    setSending(true);
    try {
      await fetch(`${window.DocMateApiBase || ""}/api/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          feedback_for_event_id: result?.eventId || null,
          rating: pickedRating === "up" ? "满意" : "不满意",
          issue_type: pickedRating === "down" ? issue : null,
          expected_action: result?.action || null,
          comment,
          action: result?.action || null,
          success: result?.success ?? true,
          elapsed_seconds: Number(result?.elapsed || 0),
          input_suffix: result?.inputSuffix || null,
          output_suffix: result?.outputSuffix || null,
        }),
      });
      setSubmitted(true);
    } catch (error) {
      setComment((old) => old || `反馈提交失败：${error.message || "后端不可用"}`);
    } finally {
      setSending(false);
    }
  }

  if (submitted) {
    return <div className="feedback"><span className="fb-done">{Icon.check} 反馈已记录，感谢你帮我改进。</span></div>;
  }

  return (
    <div className="feedback">
      <div className="fb-prompt">
        <span>这次结果符合预期吗？</span>
        <div className="fb-btns">
          <button className={"fb-chip up" + (rating === "up" ? " sel-up" : "")} onClick={() => { setRating("up"); }}>
            {Icon.up} 满意
          </button>
          <button className={"fb-chip down" + (rating === "down" ? " sel-down" : "")} onClick={() => setRating("down")}>
            {Icon.down} 不满意
          </button>
        </div>
        {rating === "up" && (
          <button className="btn btn-ghost" disabled={sending} style={{ padding: "6px 12px", fontSize: 12 }} onClick={() => submitFeedback("up")}>提交</button>
        )}
      </div>
      {rating === "down" && (
        <div style={{ marginTop: 11, display: "flex", flexDirection: "column", gap: 9 }}>
          <select className="fb-select" value={issue} onChange={e => setIssue(e.target.value)}
            style={{ fontFamily: "var(--font-sans)", fontSize: 12.5, color: "var(--ink-2)", padding: "8px 10px", borderRadius: 8, border: "1px solid var(--line-2)", background: "var(--surface)", maxWidth: 240 }}>
            <option>AI 理解错了</option>
            <option>转换失败</option>
            <option>文件名不对</option>
            <option>排版效果不好</option>
            <option>提示不清楚</option>
            <option>其他</option>
          </select>
          <textarea placeholder="可以简单写一下哪里不符合预期…" rows={2}
            value={comment}
            onChange={e => setComment(e.target.value)}
            style={{ fontFamily: "var(--font-sans)", fontSize: 12.5, color: "var(--ink)", padding: "9px 11px", borderRadius: 8, border: "1px solid var(--line-2)", background: "var(--surface)", resize: "none", outline: "none", maxWidth: 360 }} />
          <button className="btn btn-primary" disabled={sending} style={{ padding: "8px 14px", fontSize: 12.5, alignSelf: "flex-start" }} onClick={() => submitFeedback("down")}>提交反馈</button>
        </div>
      )}
    </div>
  );
}

// ---------------- error card ----------------
function ErrorCard({ title, message, eventId }) {
  return (
    <div className="ask error-card fade-in">
      <div className="ask-head">{Icon.x} {title || "处理出错"}</div>
      <div className="ask-val">{message}</div>
      {eventId && (
        <div className="ask-block">
          <div className="ask-lab">event_id</div>
          <div className="ask-val">{eventId}</div>
        </div>
      )}
    </div>
  );
}

// ---------------- ask: unsupported ----------------
function UnsupportedCard({ a }) {
  return (
    <div className="ask fade-in">
      <div className="ask-head">{Icon.parse} 暂不支持 · 已记录</div>
      <div className="ask-block">
        <div className="ask-lab">我理解你的需求</div>
        <div className="ask-val"><span className="em">{a.goal}</span></div>
      </div>
      <div className="ask-block">
        <div className="ask-lab">当前版本做不到</div>
        <div className="ask-val">{a.reason}</div>
      </div>
      <div className="ask-block">
        <div className="ask-lab">建议下一步</div>
        <div className="ask-val">{a.next}</div>
      </div>
    </div>
  );
}

// ---------------- ask: clarify ----------------
function ClarifyCard({ a, onPick }) {
  return (
    <div className="ask fade-in">
      <div className="ask-head">{Icon.parse} 需要确认一下</div>
      <div className="ask-val" style={{ fontSize: 14 }}>{a.question}</div>
      <div className="ask-options">
        {a.options.map((o, i) => (
          <button className="ask-opt" key={i} onClick={() => onPick(o.scenario)}>
            <MiniGlyph kind={o.kind} />
            {o.text}
          </button>
        ))}
      </div>
    </div>
  );
}

window.DMChat = {
  UserMessage, AgentMessage, Typing, Understanding, PrivacyGate,
  Workflow, ResultCard, Feedback, UnsupportedCard, ClarifyCard, ErrorCard,
};
