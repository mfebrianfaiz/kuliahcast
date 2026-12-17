import subprocess
import time

TEXT = (
    "Bab 1 Pengantar\nSistem multimedia menggabungkan teks dan audio dalam satu sistem terpadu.\n"
    "Bab 2 Kompresi\nKompresi mengurangi ukuran data agar pengiriman lebih cepat dan hemat kuota.\n"
)


def create_job(client, content=TEXT.encode(), name="materi kuliah.txt", **form):
    data = {"ratio": "1.0", **form}
    response = client.post("/api/jobs", files={"file": (name, content)}, data=data)
    assert response.status_code == 202, response.text
    return response.json()["id"]


def wait_for(client, job_id, *statuses, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] in statuses:
            return job
        time.sleep(0.2)
    raise AssertionError(f"job tidak mencapai {statuses}")


def edits_for(job, overrides=None):
    overrides = overrides or {}
    return [{"index": o["index"], "title": o["title"], **overrides.get(o["index"], {})} for o in job["outline"]]


def start(client, job_id, chapters, title=None):
    return client.post(f"/api/jobs/{job_id}/start", json={"chapters": chapters, "title": title})


def finished_job(client, **kwargs):
    job_id = create_job(client, **kwargs)
    review = wait_for(client, job_id, "review", "failed")
    assert start(client, job_id, edits_for(review)).status_code == 202
    return job_id, wait_for(client, job_id, "done", "failed")


def audio_url(job_id, index=0):
    return f"/api/jobs/{job_id}/chapters/{index}/audio"


# ---------- alur tinjau -> mulai ----------
def test_review_step_lists_detected_chapters(client):
    review = wait_for(client, create_job(client), "review")
    assert [o["title"] for o in review["outline"]] == ["Bab 1 Pengantar", "Bab 2 Kompresi"]
    assert review["title"] == "materi kuliah"
    assert review["outline"][0]["words"] > 0 and review["outline"][0]["preview"]


def test_full_flow_produces_chapters_with_smaller_sizes(client):
    _, job = finished_job(client)
    assert job["status"] == "done" and job["done"] == job["total"] == 2
    assert all(c["state"] == "ready" for c in job["chapters"])
    sizes = job["chapters"][0]["sizes_bytes"]
    assert sizes["24"] < sizes["48"] < sizes["96"] < job["chapters"][0]["wav_bytes"]


def test_user_can_rename_exclude_and_merge_chapters(client):
    job_id = create_job(client, content=(TEXT + "Bab 3 Keamanan\nEnkripsi melindungi isi berkas dari pihak lain.\n").encode())
    review = wait_for(client, job_id, "review")
    edits = edits_for(review, {0: {"title": "Pembuka"}, 1: {"merge_with_previous": True}, 2: {"include": False}})
    assert start(client, job_id, edits).status_code == 202
    job = wait_for(client, job_id, "done", "failed")
    assert [c["title"] for c in job["chapters"]] == ["Pembuka"]


def test_start_rejects_bad_requests(client):
    job_id = create_job(client)
    review = wait_for(client, job_id, "review")
    assert start(client, job_id, [{"index": 9, "title": "x"}]).status_code == 400
    assert start(client, job_id, edits_for(review, {0: {"include": False}, 1: {"include": False}})).status_code == 400
    assert start(client, job_id, edits_for(review)).status_code == 202
    assert start(client, job_id, edits_for(review)).status_code == 409  # sudah dimulai


def test_split_modes(client):
    long_text = "\n\n".join(" ".join(["Kalimat penjelasan tentang multimedia dan kompresi data."] * 12) for _ in range(8))
    single = wait_for(client, create_job(client, content=long_text.encode(), mode="single"), "review")
    assert len(single["outline"]) == 1
    parts = wait_for(client, create_job(client, content=long_text.encode(), mode="words", words="200"), "review")
    assert len(parts["outline"]) > 1


# ---------- nama berkas ----------
def test_filename_uses_material_and_chapter_titles(client):
    job_id, _ = finished_job(client)
    response = client.get(audio_url(job_id), params={"bitrate": 48, "download": 1})
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert "materi%20kuliah%20-%2001%20Bab%201%20Pengantar.ogg" in disposition


def test_playback_url_also_carries_filename_inline(client):
    job_id, _ = finished_job(client)
    response = client.get(audio_url(job_id) + "/judul.ogg", params={"bitrate": 48})
    assert response.status_code == 200 and response.headers["content-disposition"].startswith("inline;")


def test_user_can_rename_material_title(client):
    job_id = create_job(client)
    review = wait_for(client, job_id, "review")
    start(client, job_id, edits_for(review), title="Sistem Multimedia Minggu 3")
    wait_for(client, job_id, "done")
    header = client.get(audio_url(job_id), params={"bitrate": 48, "download": 1}).headers["content-disposition"]
    assert "Sistem%20Multimedia%20Minggu%203%20-%2001" in header


# ---------- pengiriman audio ----------
def test_audio_supports_range_requests(client):
    job_id, _ = finished_job(client)
    full = client.get(audio_url(job_id), params={"bitrate": 48})
    assert full.headers["accept-ranges"] == "bytes"
    part = client.get(audio_url(job_id), params={"bitrate": 48}, headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and part.content == full.content[:100]
    assert part.headers["content-range"] == f"bytes 0-99/{len(full.content)}"


def test_served_duration_matches_reported_duration(client, tmp_path):
    job_id, job = finished_job(client)
    path = tmp_path / "bab.ogg"
    path.write_bytes(client.get(audio_url(job_id), params={"bitrate": 48}).content)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    )
    assert abs(float(probe.stdout) - job["chapters"][0]["duration_s"]) < 0.5


def test_chapter_not_ready_returns_404(client):
    job_id = create_job(client)
    wait_for(client, job_id, "review")
    assert client.get(audio_url(job_id), params={"bitrate": 48}).status_code == 404


def test_delivery_embeds_watermark_that_can_be_traced(client):
    job_id, _ = finished_job(client)
    audio = client.get(audio_url(job_id), params={"bitrate": 96, "listener": "budi"})
    assert audio.status_code == 200 and audio.content.startswith(b"OggS")
    result = client.post(
        "/api/watermark/detect", files={"file": ("bocor.ogg", audio.content)}, data={"candidates": "sari,budi,andi"}
    ).json()
    assert result[0]["id"] == "budi" and result[0]["detected"] is True


def test_audio_without_listener_has_no_watermark(client):
    job_id, _ = finished_job(client)
    audio = client.get(audio_url(job_id), params={"bitrate": 96}).content
    result = client.post(
        "/api/watermark/detect", files={"file": ("a.ogg", audio)}, data={"candidates": "budi"}
    ).json()
    assert result[0]["detected"] is False


def test_watermarked_copy_is_cached_and_listeners_differ(client, tmp_path):
    job_id, _ = finished_job(client)
    first = client.get(audio_url(job_id), params={"bitrate": 96, "listener": "budi"}).content
    assert len(list((tmp_path / "jobs" / job_id / "cache").glob("*.bin"))) == 1
    assert client.get(audio_url(job_id), params={"bitrate": 96, "listener": "budi"}).content == first
    assert client.get(audio_url(job_id), params={"bitrate": 96, "listener": "Budi"}).content != first


# ---------- validasi ----------
def test_rejects_unsupported_format_ratio_and_mode(client):
    assert client.post("/api/jobs", files={"file": ("a.png", b"x")}).status_code == 400
    assert client.post("/api/jobs", files={"file": ("a.txt", b"x")}, data={"ratio": "5"}).status_code == 400
    assert client.post("/api/jobs", files={"file": ("a.txt", b"x")}, data={"mode": "aneh"}).status_code == 400


def test_unknown_job_and_bad_bitrate(client):
    assert client.get("/api/jobs/tidakada").status_code == 404
    job_id, _ = finished_job(client)
    assert client.get(audio_url(job_id), params={"bitrate": 7}).status_code == 400
    assert client.get(audio_url(job_id, 9)).status_code == 404


def test_empty_document_fails_with_clear_message(client):
    job = wait_for(client, create_job(client, content=b"   "), "failed")
    assert "teks" in job["message"].lower()
