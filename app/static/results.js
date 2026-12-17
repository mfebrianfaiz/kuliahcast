import { audioUrl } from "./api.js";
import { el, formatBytes } from "./dom.js";

/** Menambah atau memperbarui kartu bab. Kartu yang sudah siap tidak dibuat ulang agar player tidak ter-reset. */
export function renderResults(list, job, ctx) {
  job.chapters.forEach((chapter) => {
    let card = list.querySelector(`[data-index="${chapter.index}"]`);
    if (!card) {
      card = el("li", { className: "chapter", dataset: { index: chapter.index, state: "" } });
      list.append(card);
    }
    if (card.dataset.state !== chapter.state) fillCard(card, chapter, job, ctx);
  });
}

function fillCard(card, chapter, job, ctx) {
  card.dataset.state = chapter.state;
  const ready = chapter.state === "ready";
  const subtitle = ready ? `${chapter.words_in}→${chapter.words_out} kata · ${chapter.duration_s} detik` : "Sedang dibuat...";
  const head = el("div", { className: "chapter__head" }, [
    el("span", { className: "chapter__no", textContent: String(chapter.index + 1) }),
    el("div", { className: "chapter__title" }, [el("strong", { textContent: chapter.title }), el("small", { textContent: subtitle })]),
    el("span", { className: `state state--${chapter.state}`, textContent: ready ? "Siap" : "Dibuat" }),
  ]);
  card.replaceChildren(head);
  if (!ready) return;

  const audio = el("audio", { controls: true, preload: "none" });
  const download = el("a", { className: "btn btn--small", textContent: "Unduh" });
  audio.addEventListener("play", () => ctx.onPlay(chapter));
  audio.addEventListener("error", () => ctx.onAudioError(audio));
  card.append(audio, el("div", { className: "chapter__actions" }, [download]));
  setSources(card, job, ctx);
}

function setSources(card, job, ctx) {
  const audio = card.querySelector("audio");
  const download = card.querySelector("a.btn");
  if (!audio) return;
  const index = Number(card.dataset.index);
  const options = { listener: ctx.listenerId(), name: card.querySelector("strong").textContent };
  if (audio.paused) audio.src = audioUrl(job.id, index, ctx.bitrate(), options);
  download.href = audioUrl(job.id, index, ctx.bitrate(), { ...options, download: true });
}

/** Dipanggil saat kualitas atau ID pendengar berubah. Audio yang sedang diputar tidak diganggu. */
export function refreshSources(list, job, ctx) {
  list.querySelectorAll('[data-state="ready"]').forEach((card) => setSources(card, job, ctx));
}

export function renderStats(container, job) {
  const ready = job.chapters.filter((c) => c.state === "ready");
  const total = (pick) => ready.reduce((sum, c) => sum + pick(c), 0);
  const wav = total((c) => c.wav_bytes);
  const rows = job.bitrates.map((bitrate) => {
    const size = total((c) => c.sizes_bytes[bitrate]);
    return el("tr", {}, [
      el("td", { textContent: `Opus ${bitrate} kbps` }),
      el("td", { textContent: formatBytes(size) }),
      el("td", { textContent: `${(wav / size).toFixed(1)} : 1` }),
    ]);
  });
  const header = el("tr", {}, ["Format", "Ukuran total", `Rasio vs WAV (${formatBytes(wav)})`].map((t) => el("th", { textContent: t })));
  container.replaceChildren(el("table", {}, [header, ...rows]));
}
