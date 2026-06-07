/* global React, DM */
// ============================================================
// DocMate - composer
// ============================================================
const { useState: useStateC, useRef: useRefC, useEffect: useEffectC } = React;

function Composer({ activeFile, suggestions, onSend, onSuggest, onFileChange, busy }) {
  const [text, setText] = useStateC("");
  const taRef = useRefC(null);
  const fileRef = useRefC(null);
  const canSend = Boolean(activeFile && activeFile.file);

  useEffectC(() => {
    const ta = taRef.current;
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = Math.min(ta.scrollHeight, 140) + "px";
  }, [text]);

  function submit() {
    const t = text.trim();
    if (!t || busy || !canSend) return;
    onSend(t);
    setText("");
  }

  function pickFile() {
    if (busy) return;
    fileRef.current?.click();
  }

  function handleFileInput(event) {
    const file = event.target.files && event.target.files[0];
    if (file) onFileChange(file);
  }

  function clearFile() {
    if (busy) return;
    if (fileRef.current) fileRef.current.value = "";
    onFileChange(null);
  }

  return (
    <div className="composer-wrap">
      <div className="composer">
        <div className="suggest">
          {suggestions.map((s, i) => (
            <button key={i} className="suggest-chip" disabled={busy || !canSend}
              onClick={() => onSuggest(s)}>
              <span className="ic">{s.icon}</span>
              {s.text}
            </button>
          ))}
        </div>

        <div className="composer-box">
          <input
            ref={fileRef}
            className="file-input-hidden"
            type="file"
            accept=".docx,.pdf"
            onChange={handleFileInput}
          />

          <div className="composer-main">
            <button className="composer-attach" title="附加 Word / PDF" onClick={pickFile}>
              {DM.Icon.paperclip}
            </button>
            <textarea
              ref={taRef}
              value={text}
              rows={1}
              placeholder={
                !activeFile
                  ? "先点击左侧回形针，上传 Word / PDF 文件…"
                  : canSend
                    ? "输入需求，例如：转成 PDF…"
                    : "已打开历史；如需继续处理，请重新上传文件…"
              }
              onChange={e => setText(e.target.value)}
              onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }}
            />
            <button className="send" disabled={!text.trim() || !canSend || busy} onClick={submit}>{DM.Icon.send}</button>
          </div>

          <div className="attach-row">
            {activeFile ? (
              <span className="attach-pill">
                <DM.MiniGlyph kind={activeFile.kind} />
                {activeFile.name}
                <button className="x" title="移除" onClick={clearFile}>{DM.Icon.x}</button>
              </span>
            ) : (
              <span className="attach-empty">支持 .docx / .pdf，文件会上传到本地后端处理</span>
            )}
          </div>
        </div>

        <div className="composer-foot">DocMate 会先告诉你它的理解，再执行 · 仅做文本级编辑，复杂排版不保证完整保留</div>
      </div>
    </div>
  );
}

window.Composer = Composer;
