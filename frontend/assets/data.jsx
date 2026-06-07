/* global React */
// ============================================================
// DocMate — shared icons + scenario data + scripts
// ============================================================

const Icon = {
  plus: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M12 5v14M5 12h14"/></svg>,
  check: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4 4L19 7"/></svg>,
  checkCircle: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="9"/><path d="M8.5 12.5l2.5 2.5L16 9"/></svg>,
  arrowRight: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg>,
  download: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3v12M7 11l5 5 5-5M5 21h14"/></svg>,
  lock: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>,
  paperclip: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 11.5l-8.6 8.6a5 5 0 0 1-7-7L13.8 4.5a3.3 3.3 0 0 1 4.7 4.7L10 17.6a1.7 1.7 0 0 1-2.3-2.3l7.8-7.8"/></svg>,
  send: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12l14-7-5 16-3.5-6.5L5 12z"/></svg>,
  x: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>,
  up: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M7 11v9H4v-9zM7 11l4-8a2.5 2.5 0 0 1 2.5 2.5V8h5a2 2 0 0 1 2 2.4l-1.4 7A2 2 0 0 1 17 19H7"/></svg>,
  down: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M17 13V4h3v9zM17 13l-4 8a2.5 2.5 0 0 1-2.5-2.5V16h-5a2 2 0 0 1-2-2.4l1.4-7A2 2 0 0 1 7 5h10"/></svg>,
  swap: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M7 4L4 7l3 3M4 7h12a4 4 0 0 1 4 4M17 20l3-3-3-3M20 17H8a4 4 0 0 1-4-4"/></svg>,
  parse: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>,
  shield: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z"/></svg>,
  text: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 6h14M5 11h14M5 16h9"/></svg>,
  sparkle: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M12 4l1.6 4.4L18 10l-4.4 1.6L12 16l-1.6-4.4L6 10l4.4-1.6zM18 15l.8 2.2L21 18l-2.2.8L18 21l-.8-2.2L15 18l2.2-.8z"/></svg>,
  edit: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 19h14M6 15l9-9 3 3-9 9H6z"/></svg>,
  file: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M7 3h7l4 4v14H7zM14 3v4h4"/></svg>,
  pdf: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M7 3h7l4 4v14H7zM14 3v4h4"/></svg>,
};

// ---- glyph for a file by extension ----
function FileGlyph({ kind, big }) {
  const label = kind === "pdf" ? "PDF" : "DOC";
  return <div className={"file-glyph " + kind}>{label}</div>;
}
function MiniGlyph({ kind }) {
  return <span className={"mini-glyph " + kind}></span>;
}

// ============================================================
// Scenario: active document + history
// ============================================================
const ACTIVE_FILE = { name: "毕业论文_初稿.docx", kind: "docx", size: "0.9 MB", pages: 18, paras: 142 };

const HISTORY = [
  { id: "h1", title: "ROM实验报告.docx → PDF", time: "今天 14:02", done: true },
  { id: "h2", title: "去掉文件名里的 (1)，再转 PDF", time: "今天 11:30", done: true },
  { id: "h3", title: "AI_Native实习简历 转可编辑 Word", time: "昨天 18:45", done: true },
  { id: "h4", title: "作业.docx 删除最后一句话", time: "昨天 16:10", done: true },
  { id: "h5", title: "合并三个章节文档（暂不支持）", time: "6月3日", done: false },
];

const CAPABILITIES = [
  { from: "Word", to: "PDF", tag: "convert" },
  { from: "PDF", to: "Word", tag: "convert" },
  { from: "正文", to: "AI 编辑", tag: "edit" },
  { from: "编辑", to: "PDF", tag: "edit+pdf" },
];

const SUGGESTIONS = [
  { text: "把第一段润色得更正式，并导出 PDF", icon: Icon.sparkle, scenario: "edit_pdf" },
  { text: "直接转成 PDF", icon: Icon.swap, scenario: "convert" },
  { text: "帮我合并参考文献那几个文件", icon: Icon.file, scenario: "unsupported" },
];

// ============================================================
// Scripted agent flows — each mirrors the real backend pipeline
// ============================================================

// The flagship: edit_word_to_pdf (parse → validate → extract → AI edit → apply → word_to_pdf)
const FLOW_EDIT_PDF = {
  action: "edit_word_to_pdf",
  needsPrivacy: true,
  userText: "把第一段润色得更正式，并导出 PDF",
  understanding: {
    label: "文本级编辑 Word 文档并转换为 PDF",
    goal: "润色正文首段 → 导出 PDF",
    output: null,
  },
  steps: [
    { label: "解析意图", tool: "parse_intent()", ms: 420, detail: "识别为 edit_word_to_pdf：先做正文文本级编辑，再转换为 PDF。" },
    { label: "校验文件", tool: "validate_file() · validate_action_file_match()", ms: 110, detail: "毕业论文_初稿.docx · 0.9 MB · 格式与动作匹配。" },
    { label: "提取正文段落", tool: "extract_word_paragraphs()", ms: 260, detail: "抽取 142 个正文段落，定位首段 paragraph_id = 0。" },
    { label: "AI 文本编辑", tool: "call_llm() · EDIT_SYSTEM_PROMPT", ms: 1900, detail: "仅改写首段，提升书面化与正式度；不触碰图片、表格、页眉页脚。" },
    { label: "应用文本修改", tool: "apply_word_text_edits()", ms: 180, detail: "回写 1 处段落修改，保留原有样式。" },
    { label: "转换为 PDF", tool: "word_to_pdf()", ms: 740, detail: "生成 毕业论文_初稿.pdf，18 页。" },
  ],
  result: {
    kind: "edit_pdf",
    inName: "毕业论文_初稿.docx", inKind: "docx",
    outName: "毕业论文_初稿.pdf", outKind: "pdf",
    elapsed: "4.61",
    summary: "已将首段改写为更正式的书面表达，并导出为 PDF。",
    diff: {
      before: "这篇论文主要就是研究了一下深度学习在医学影像里面的应用，做了不少实验，效果还挺不错的。",
      after: "本文系统研究了深度学习方法在医学影像分析中的应用，通过多组对照实验验证了所提方法的有效性与稳健性。",
    },
  },
};

// Simple convert: word_to_pdf
const FLOW_CONVERT = {
  action: "word_to_pdf",
  needsPrivacy: false,
  userText: "直接转成 PDF",
  understanding: {
    label: "将 Word 转换为 PDF",
    goal: "保持排版，导出 PDF",
    output: null,
  },
  steps: [
    { label: "解析意图", tool: "parse_intent()", ms: 360, detail: "识别为 word_to_pdf：仅格式转换，不改动正文。" },
    { label: "校验文件", tool: "validate_file() · validate_action_file_match()", ms: 90, detail: "毕业论文_初稿.docx · 0.9 MB · 校验通过。" },
    { label: "转换为 PDF", tool: "word_to_pdf()", ms: 820, detail: "原样导出排版，生成 18 页 PDF。" },
  ],
  result: {
    kind: "convert",
    inName: "毕业论文_初稿.docx", inKind: "docx",
    outName: "毕业论文_初稿.pdf", outKind: "pdf",
    elapsed: "1.27",
    summary: null,
    diff: null,
  },
};

// Unsupported → ask card
const FLOW_UNSUPPORTED = {
  action: "ask",
  needsPrivacy: false,
  userText: "帮我合并参考文献那几个文件",
  ask: {
    kind: "unsupported",
    goal: "把多个文档合并成一个",
    reason: "当前版本只支持 Word / PDF 单文件互转与单文件正文编辑，还没有多文件合并工具。",
    next: "可以先把每个文件分别转换好；多文件合并能力已记录，会作为后续迭代加入。",
  },
};

// Vague → clarify card
const FLOW_CLARIFY = {
  action: "ask",
  needsPrivacy: false,
  understanding: null,
  ask: {
    kind: "clarify",
    question: "想确认一下你的目标 —— 是直接转换格式，还是要先编辑正文内容？",
    options: [
      { text: "直接转成 PDF", kind: "pdf", scenario: "convert" },
      { text: "先编辑正文，再导出", kind: "docx", scenario: "edit_pdf" },
    ],
  },
};

window.DM = {
  Icon, FileGlyph, MiniGlyph,
  ACTIVE_FILE, HISTORY, CAPABILITIES, SUGGESTIONS,
  FLOW_EDIT_PDF, FLOW_CONVERT, FLOW_UNSUPPORTED, FLOW_CLARIFY,
};
