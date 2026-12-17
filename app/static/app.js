import { $, el, formatBytes } from "./dom.js";
import { createJob, detectWatermark, pollJob, startJob } from "./api.js";
import { collectEdits, renderReview, summarizeSelection } from "./review.js";
import { refreshSources, renderResults, renderStats } from "./results.js";

const MIN_DOWNLINK_MARGIN = 1.5;
const ui = {
  steps: { upload: $("step-upload"), review: $("step-review"), listen: $("step-listen") },
  file: $("file"), fileName: $("file-name"), fileHint: $("file-hint"), dropzone: $("dropzone"),
  ratio: $("ratio"), ratioValue: $("ratio-value"), mode: $("mode"), words: $("words"), wordsField: $("words-field"),
  analyze: $("analyze"), start: $("start"), back: $("back-to-upload"), restart: $("restart"),
  title: $("material-title"), reviewList: $("review-list"), reviewSummary: $("review-summary"),
  statusText: $("status-text"), progress: $("progress"),
  bitrate: $("bitrate"), listener: $("listener"), listenerHint: $("listener-hint"),
  chapters: $("chapter-list"), stats: $("stats"),
  wmFile: $("wm-file"), wmCandidates: $("wm-candidates"), wmButton: $("wm-button"), wmResult: $("wm-result"),
};
let currentJob = null;

/* ---------- status dan langkah ---------- */
function setStatus(message, { error = false } = {}) {
  ui.statusText.textContent = message;
  ui.statusText.classList.toggle("is-error", error);
}

function setProgress(done, total) {
  ui.progress.hidden = total === 0;
  ui.progress.max = Math.max(total, 1);
  ui.progress.value = done;
}

function showStep(name) {
  Object.entries(ui.steps).forEach(([key, section]) => { section.hidden = key !== name; });
}

/* ---------- langkah 1: unggah ---------- */
function showSelectedFile(file) {
  ui.fileName.textContent = file ? file.name : "Unggah dokumen kamu";
  ui.fileHint.textContent = file ? formatBytes(file.size) : "Pilih file atau seret ke sini · TXT, PDF, DOCX · maks. 10 MB";
  ui.dropzone.classList.toggle("has-file", Boolean(file));
  ui.analyze.disabled = !file;
}

ui.file.addEventListener("change", () => showSelectedFile(ui.file.files[0]));
["dragover", "dragenter"].forEach((type) => ui.dropzone.addEventListener(type, (event) => {
  event.preventDefault();
  ui.dropzone.classList.add("is-over");
}));
["dragleave", "drop"].forEach((type) => ui.dropzone.addEventListener(type, () => ui.dropzone.classList.remove("is-over")));
ui.dropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  if (event.dataTransfer.files.length) {
    ui.file.files = event.dataTransfer.files;
    showSelectedFile(ui.file.files[0]);
  }
});
ui.ratio.addEventListener("input", () => { ui.ratioValue.textContent = `${Math.round(ui.ratio.value * 100)}%`; });
ui.mode.addEventListener("change", () => { ui.wordsField.hidden = ui.mode.value !== "words"; });

ui.analyze.addEventListener("click", async () => {
  ui.analyze.disabled = true;
  try {
    setStatus("Mengunggah dan menganalisis dokumen...");
    const id = await createJob(ui.file.files[0], { ratio: ui.ratio.value, mode: ui.mode.value, words: ui.words.value });
    currentJob = await pollJob(id, { isFinished: (job) => job.status === "review", onUpdate: () => {} });
    ui.title.value = currentJob.title;
    renderReview(ui.reviewList, currentJob, updateReviewSummary);
    showStep("review");
    setStatus(`Dokumen terbagi menjadi ${currentJob.outline.length} bab. Periksa dulu sebelum audio dibuat.`);
  } catch (error) {
    setStatus(`Gagal: ${error.message}`, { error: true });
  } finally {
    ui.analyze.disabled = !ui.file.files[0];
  }
});

/* ---------- langkah 2: tinjau ---------- */
function updateReviewSummary() {
  const summary = summarizeSelection(ui.reviewList);
  ui.reviewSummary.textContent = summary.text;
  ui.start.disabled = summary.count === 0;
}

ui.back.addEventListener("click", () => { showStep("upload"); setStatus("Siap menerima materi kamu."); });

ui.start.addEventListener("click", async () => {
  ui.start.disabled = true;
  try {
    await startJob(currentJob.id, collectEdits(ui.reviewList), ui.title.value.trim() || null);
    ui.chapters.replaceChildren();
    showStep("listen");
    updateListenerHint();
    const finished = await pollJob(currentJob.id, {
      isFinished: (job) => job.status === "done",
      onUpdate: (job) => {
        currentJob = job;
        if (!ui.bitrate.options.length) renderBitrateOptions(job.bitrates);
        renderResults(ui.chapters, job, resultContext());
        setProgress(job.done, job.total);
        setStatus(`Membuat audio: ${job.done} dari ${job.total} bab siap. Bab yang sudah siap bisa langsung diputar.`);
      },
    });
    currentJob = finished;
    renderStats(ui.stats, finished);
    setProgress(0, 0);
    setStatus("Selesai. Tekan putar pada bab yang ingin didengar.");
  } catch (error) {
    setProgress(0, 0);
    setStatus(`Gagal: ${error.message}`, { error: true });
    if (!ui.chapters.children.length) showStep("review");
  } finally {
    ui.start.disabled = false;
  }
});

/* ---------- langkah 3: dengarkan ---------- */
function renderBitrateOptions(bitrates) {
  ui.bitrate.replaceChildren(
    el("option", { value: "auto", textContent: "Otomatis (sesuai jaringan)" }),
    ...bitrates.map((b) => el("option", { value: b, textContent: `${b} kbps` })),
  );
}

function autoBitrate(bitrates) {
  const downlinkKbps = (navigator.connection?.downlink ?? 10) * 1000;
  const usable = bitrates.filter((b) => downlinkKbps >= b * MIN_DOWNLINK_MARGIN);
  return usable.length ? Math.max(...usable) : Math.min(...bitrates);
}

function resultContext() {
  return {
    bitrate: () => (ui.bitrate.value === "auto" ? autoBitrate(currentJob.bitrates) : Number(ui.bitrate.value)),
    listenerId: () => (ui.listener.checkValidity() ? ui.listener.value.trim() : ""),
    onPlay: (chapter) => setStatus(`Memutar "${chapter.title}"...`),
    onAudioError: explainAudioError,
  };
}

async function explainAudioError(audio) {
  const response = await fetch(audio.src).catch(() => null);
  if (response && !response.ok) {
    const detail = await response.json().catch(() => ({}));
    setStatus(`Audio gagal dimuat: ${detail.detail || response.status}`, { error: true });
    return;
  }
  response?.body?.cancel();
  setStatus("Browser ini tidak bisa memutar audio Ogg/Opus. Coba Chrome, Edge, atau Firefox terbaru.", { error: true });
}

function updateListenerHint() {
  const id = ui.listener.value.trim();
  ui.listenerHint.classList.toggle("warn", !id || !ui.listener.checkValidity());
  if (!ui.listener.checkValidity()) {
    ui.listenerHint.textContent = "ID hanya boleh huruf, angka, titik, garis bawah, atau strip (tanpa spasi).";
  } else {
    ui.listenerHint.textContent = id
      ? `Watermark aktif untuk ID "${id}". Rekaman ini bisa dilacak ke ID tersebut.`
      : "ID kosong: audio TANPA watermark, jadi tidak bisa dilacak bila bocor.";
  }
}

function refreshAll() {
  updateListenerHint();
  if (currentJob && ui.listener.checkValidity()) refreshSources(ui.chapters, currentJob, resultContext());
}
ui.bitrate.addEventListener("change", refreshAll);
ui.listener.addEventListener("input", updateListenerHint);
ui.listener.addEventListener("change", refreshAll);

ui.restart.addEventListener("click", () => {
  ui.file.value = "";
  showSelectedFile(null);
  currentJob = null;
  showStep("upload");
  setStatus("Siap menerima materi kamu.");
});

/* ---------- periksa watermark ---------- */
function renderWatermarkResult(rows) {
  const found = rows.filter((row) => row.detected).map((row) => row.id);
  const verdict = found.length
    ? `Rekaman ini cocok dengan: ${found.join(", ")}.`
    : "Tidak ada kandidat yang cocok (rekaman tanpa watermark, atau ID kandidat tidak lengkap).";
  const header = el("tr", {}, ["ID", "Skor", "Hasil"].map((t) => el("th", { textContent: t })));
  const body = rows.map((row) => el("tr", {}, [row.id, String(row.score), row.detected ? "TERDETEKSI" : "-"]
    .map((text) => el("td", { textContent: text }))));
  ui.wmResult.replaceChildren(el("p", { className: "verdict", textContent: verdict }), el("table", {}, [header, ...body]));
}

ui.wmButton.addEventListener("click", async () => {
  const file = ui.wmFile.files[0];
  if (!file || !ui.wmCandidates.value.trim()) {
    ui.wmResult.textContent = "Pilih file audio dan isi ID kandidat dulu.";
    return;
  }
  ui.wmResult.textContent = "Memeriksa...";
  try {
    renderWatermarkResult(await detectWatermark(file, ui.wmCandidates.value));
  } catch (error) {
    ui.wmResult.textContent = `Gagal: ${error.message}`;
  }
});

showStep("upload");
updateListenerHint();
