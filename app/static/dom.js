export const $ = (id) => document.getElementById(id);

/** Membuat elemen tanpa innerHTML, sehingga teks dari pengguna/dokumen selalu aman. */
export function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  const { dataset, ...rest } = props;
  Object.assign(node, rest);
  Object.assign(node.dataset, dataset);
  node.append(...[].concat(children));
  return node;
}

export function formatBytes(bytes) {
  return bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${(bytes / 1024).toFixed(1)} KB`;
}

export function formatMinutes(minutes) {
  return minutes < 1 ? "kurang dari 1 menit" : `±${Math.round(minutes)} menit`;
}

export const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
