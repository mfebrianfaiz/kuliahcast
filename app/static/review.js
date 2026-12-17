import { el, formatMinutes } from "./dom.js";

const WORDS_PER_MINUTE = 150;

/** Menampilkan daftar bab hasil analisis agar bisa diubah judulnya, dibuang, atau digabung ke atas. */
export function renderReview(list, job, onChange) {
  list.replaceChildren(...job.outline.map((chapter, position) => reviewRow(chapter, position, onChange)));
  list.dataset.ratio = job.ratio;
  onChange();
}

function reviewRow(chapter, position, onChange) {
  const include = el("input", { type: "checkbox", checked: true, className: "js-include",
                                ariaLabel: `Sertakan ${chapter.title}`, onchange: onChange });
  const title = el("input", { type: "text", value: chapter.title, maxLength: 120, className: "js-title",
                              ariaLabel: `Judul bab ${position + 1}` });
  const merge = el("button", { type: "button", className: "toggle js-merge", disabled: position === 0,
                               textContent: "Gabung ke atas", onclick: (event) => {
    const button = event.currentTarget;
    button.setAttribute("aria-pressed", String(button.getAttribute("aria-pressed") !== "true"));
    onChange();
  } });
  merge.setAttribute("aria-pressed", "false");

  const meta = el("div", { className: "review-row__meta" }, [
    el("span", { textContent: `${chapter.words} kata` }), merge,
  ]);
  const main = el("div", { className: "review-row__main" }, [
    title, meta, el("p", { className: "review-row__preview", textContent: chapter.preview }),
  ]);
  return el("li", { className: "review-row", dataset: { index: chapter.index, words: chapter.words } }, [include, main]);
}

/** Membaca pilihan pengguna dari daftar, dalam format yang diminta API. */
export function collectEdits(list) {
  return [...list.children].map((row) => ({
    index: Number(row.dataset.index),
    title: row.querySelector(".js-title").value.trim(),
    include: row.querySelector(".js-include").checked,
    merge_with_previous: row.querySelector(".js-merge").getAttribute("aria-pressed") === "true",
  }));
}

export function summarizeSelection(list) {
  const ratio = Number(list.dataset.ratio) || 1;
  let count = 0;
  let words = 0;
  [...list.children].forEach((row) => {
    const included = row.querySelector(".js-include").checked;
    row.classList.toggle("is-off", !included);
    if (!included) return;
    words += Number(row.dataset.words);
    if (row.querySelector(".js-merge").getAttribute("aria-pressed") !== "true") count += 1;
  });
  return { count, minutes: (words * Math.min(ratio, 1)) / WORDS_PER_MINUTE, text:
    `${count} audio dipilih · perkiraan ${formatMinutes((words * Math.min(ratio, 1)) / WORDS_PER_MINUTE)}` };
}
