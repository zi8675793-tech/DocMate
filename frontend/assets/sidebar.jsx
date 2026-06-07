/* global React, DM */
// ============================================================
// DocMate - Sidebar
// ============================================================
const { Icon, FileGlyph } = DM;

function Sidebar({ activeFile, history, selectedSessionId, capabilities, onNewTask, onOpenHistory, llmConfigured }) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">
          <span>D</span>
          <i className="seal-dot"></i>
        </div>
        <div>
          <div className="brand-name">DocMate<span className="dot">.</span></div>
        </div>
      </div>

      <button className="new-task" onClick={onNewTask}>
        {Icon.plus}
        新建任务
      </button>

      <div className="side-scroll">
        <div className="side-label">当前文件</div>
        {activeFile ? (
          <div className="active-file">
            <FileGlyph kind={activeFile.kind} />
            <div className="file-meta">
              <div className="file-name">{activeFile.name}</div>
              <div className="file-detail">{activeFile.size} · {activeFile.kind.toUpperCase()}</div>
              <span className="file-swap">在输入框中更换文件</span>
            </div>
          </div>
        ) : (
          <div className="active-file empty-file">
            <FileGlyph kind="docx" />
            <div className="file-meta">
              <div className="file-name">还没有选择文件</div>
              <div className="file-detail">请在输入框左侧上传 .docx 或 .pdf</div>
            </div>
          </div>
        )}

        <div className="side-label">历史会话</div>
        <div className="hist">
          {history.length === 0 && (
            <div className="hist-empty">暂无历史。完成一次处理后会自动保存。</div>
          )}
          {history.map((h) => (
            <button
              key={h.id}
              className={"hist-item" + (h.sessionId === selectedSessionId ? " on" : "")}
              onClick={() => onOpenHistory(h)}
            >
              <span className={"hist-dot" + (h.done ? " done" : "")}></span>
              <span className="hist-body">
                <span className="hist-title">{h.title}</span>
                <span className="hist-time">{h.time}</span>
              </span>
            </button>
          ))}
        </div>

        <div className="side-label">支持的能力</div>
        {capabilities.map((c, i) => (
          <div className="cap" key={i}>
            <span>{c.from}</span>
            <span className="arrow">→</span>
            <span>{c.to}</span>
            <span className="tag" style={{ marginLeft: "auto" }}>{c.tag}</span>
          </div>
        ))}
      </div>

      <div className="side-foot">
        <span className={"key-dot" + (llmConfigured ? " ok" : "")}></span>
        {llmConfigured ? "AI 模型已就绪" : "未配置 AI Key · 规则模式"}
      </div>
    </aside>
  );
}

window.Sidebar = Sidebar;
