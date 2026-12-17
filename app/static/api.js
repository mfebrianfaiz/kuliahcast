import { sleep } from "./dom.js";

async function request(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const detail = await response.json().catch(() => ({}));
    throw new Error(detail.detail || `Permintaan gagal (${response.status})`);
  }
  return response.json();
}

export async function createJob(file, { ratio, mode, words }) {
  const body = new FormData();
  body.append("file", file);
  body.append("ratio", ratio);
  body.append("mode", mode);
  body.append("words", words);
  return (await request("/api/jobs", { method: "POST", body })).id;
}

export const getJob = (id) => request(`/api/jobs/${id}`);

export const startJob = (id, chapters, title) =>
  request(`/api/jobs/${id}/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chapters, title }),
  });

export function detectWatermark(file, candidates) {
  const body = new FormData();
  body.append("file", file);
  body.append("candidates", candidates);
  return request("/api/watermark/detect", { method: "POST", body });
}

/** Alamat audio. Nama di ujung URL membuat menu unduh bawaan player ikut memakai judul. */
export function audioUrl(jobId, index, bitrate, { listener = "", name = "audio", download = false } = {}) {
  const params = new URLSearchParams({ bitrate });
  if (listener) params.set("listener", listener);
  if (download) params.set("download", "1");
  return `/api/jobs/${jobId}/chapters/${index}/audio/${encodeURIComponent(name)}.ogg?${params}`;
}

/** Memantau pekerjaan sampai `isFinished(job)`; melempar error bila status failed. */
export async function pollJob(id, { isFinished, onUpdate, intervalMs = 1000 }) {
  for (;;) {
    const job = await getJob(id);
    if (job.status === "failed") throw new Error(job.message);
    onUpdate(job);
    if (isFinished(job)) return job;
    await sleep(intervalMs);
  }
}
