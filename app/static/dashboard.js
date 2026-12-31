const state = {
  projects: [],
  activeProject: null,
  assets: [],
  scenes: [],
  automationJobs: [],
};

const $ = (selector) => document.querySelector(selector);

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function showMessage(text, error = false) {
  const box = $("#message");
  box.textContent = text;
  box.className = `message${error ? " error" : ""}`;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(payload.detail || `Request failed (${response.status})`);
  }
  return payload;
}

function formatBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** index).toFixed(index ? 1 : 0)} ${units[index]}`;
}

function renderHardware(hardware) {
  const ready = hardware.ffmpeg_available && hardware.ffprobe_available;
  const badge = $("#hardware-badge");
  badge.textContent = ready ? (hardware.software_rendering_required ? "Software queue ready" : "Hardware encoding ready") : "Install FFmpeg";
  badge.className = `status ${ready ? "good" : "warn"}`;
  const cells = [
    ["Processor", `${hardware.cpu_count} logical cores`],
    ["Memory", hardware.memory_gb ? `${hardware.memory_gb} GB` : "Unknown"],
    ["Recommended encoder", hardware.recommended_codec],
    ["Local tools", `FFmpeg ${ready ? "yes" : "no"} · Piper ${hardware.piper_available ? "yes" : "no"} · Whisper ${hardware.whisper_available ? "yes" : "no"}`],
  ];
  $("#hardware-content").innerHTML = cells
    .map(([label, value]) => `<div class="hardware-cell"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`)
    .join("");
}

function renderStepFun(stepfun) {
  const badge = $("#stepfun-badge");
  badge.textContent = stepfun.configured ? "Studio session ready" : "Sign-in required";
  badge.className = `status ${stepfun.configured ? "good" : "warn"}`;
  $("#stepfun-message").textContent = stepfun.message;
  $("#stepfun-open").disabled = !stepfun.browser_available;
}

function renderYouTube(youtube) {
  const badge = $("#youtube-badge");
  badge.textContent = youtube.authorized ? "YouTube authorized" : "YouTube authorization required";
  badge.className = `status ${youtube.authorized ? "good" : "warn"}`;
  $("#youtube-status").textContent = youtube.authorized
    ? `Free quota today: ${youtube.quota_units_remaining.toLocaleString()} units remaining. Upload + thumbnail costs ${youtube.upload_and_thumbnail_cost_units} units.`
    : "Run: .venv\\Scripts\\python.exe -m app youtube-auth";
}

function renderAutomationJobs(jobs) {
  state.automationJobs = jobs;
  $("#automation-list").innerHTML = jobs.length
    ? jobs.map((job) => {
        const statusClass = job.status === "completed" ? "good" : job.status === "failed" ? "warn" : "";
        const link = job.youtube_url ? `<a class="automation-link" href="${escapeHtml(job.youtube_url)}" target="_blank" rel="noreferrer">Open on YouTube</a>` : "";
        return `<article class="automation-job">
          <div class="automation-job-head">
            <div><strong>#${job.id} · ${escapeHtml(job.topic)}</strong><small>${escapeHtml(job.current_step)} · ${job.target_minutes} min · ${escapeHtml(job.privacy_status)}</small></div>
            <span class="status ${statusClass}">${escapeHtml(job.status)} · ${job.progress}%</span>
          </div>
          <div class="progress-track"><div class="progress-bar" style="width:${job.progress}%"></div></div>
          ${job.error ? `<small>${escapeHtml(job.error)}</small>` : link}
        </article>`;
      }).join("")
    : `<p class="muted">No automatic jobs yet. Enter a topic above to start the complete pipeline.</p>`;
}

function renderProjects() {
  $("#project-list").innerHTML = state.projects.length
    ? state.projects
        .map(
          (project) => `<div class="project-item ${project.id === state.activeProject?.id ? "active" : ""}" data-project-id="${project.id}">
            <div><strong>${escapeHtml(project.title)}</strong><small>${escapeHtml(project.aspect_ratio)} · ${project.target_width}×${project.target_height} · ${project.fps} FPS</small></div>
            <span class="status">${escapeHtml(project.status)}</span>
          </div>`
        )
        .join("")
    : `<p class="muted">No projects yet. Create the first documentary above.</p>`;
}

function renderJobs(jobs, projects = state.projects) {
  $("#job-list").innerHTML = jobs.length
    ? jobs
        .map((job) => {
          const project = projects.find((item) => item.id === job.project_id);
          const quality = job.quality_report?.honest_label || "Waiting for render";
          const seconds = job.resource_usage?.elapsed_seconds;
          return `<tr>
            <td>#${job.id}</td>
            <td>${escapeHtml(project?.title || `Project ${job.project_id}`)}</td>
            <td><span class="status ${job.status === "completed" ? "good" : job.status === "failed" ? "warn" : ""}">${escapeHtml(job.status)}</span>${job.error ? `<div class="muted">${escapeHtml(job.error)}</div>` : ""}</td>
            <td>${job.width}×${job.height}<br><small class="muted">${job.fps} FPS</small></td>
            <td>${escapeHtml(job.video_codec)}</td>
            <td>${escapeHtml(quality)}</td>
            <td>${seconds != null ? `${seconds}s` : "—"}</td>
          </tr>`;
        })
        .join("")
    : `<tr><td colspan="7" class="muted">No local render jobs yet.</td></tr>`;
}

async function refreshDashboard() {
  try {
    const dashboard = await api("/api/dashboard");
    state.projects = dashboard.projects;
    $("#metric-cost").textContent = `$${dashboard.estimated_monetary_cost_usd.toFixed(2)}`;
    $("#metric-storage").textContent = formatBytes(dashboard.storage.bytes);
    $("#metric-storage-bytes").textContent = `${dashboard.storage.bytes.toLocaleString()} bytes on disk`;
    $("#metric-assets").textContent = dashboard.downloaded_assets;
    $("#metric-render").textContent = `${dashboard.render_resource_seconds.toLocaleString()}s`;
    $("#metric-jobs").textContent = `${dashboard.render_jobs} total jobs`;
    renderHardware(dashboard.hardware);
    renderStepFun(dashboard.stepfun);
    renderYouTube(dashboard.youtube);
    renderAutomationJobs(dashboard.automation_jobs);
    renderProjects();
    renderJobs(dashboard.render_jobs);
  } catch (error) {
    showMessage(error.message, true);
  }
}

async function loadProject(projectId) {
  const project = state.projects.find((item) => item.id === projectId);
  if (!project) return;
  state.activeProject = project;
  $("#workspace").classList.remove("hidden");
  $("#workspace-title").textContent = project.title;
  $("#workspace-target").textContent = `${project.target_width}×${project.target_height} · ${project.fps} FPS`;
  renderProjects();
  await Promise.all([loadScenes(), loadAssets(), loadRenders()]);
}

async function loadScenes() {
  if (!state.activeProject) return;
  state.scenes = await api(`/api/projects/${state.activeProject.id}/scenes`);
  $("#scene-list").innerHTML = state.scenes.length
    ? state.scenes
        .map(
          (scene) => `<article class="scene-item" data-scene-id="${scene.id}">
            <div class="scene-head"><strong>${scene.position + 1}. ${escapeHtml(scene.title || "Untitled scene")}</strong><span class="status">${scene.duration_seconds}s</span></div>
            <p class="muted">${escapeHtml(scene.narration || "No narration script")}</p>
            <select aria-label="Select asset for scene ${scene.id}">
              <option value="">Select a downloaded asset…</option>
              ${state.assets.map((asset) => `<option value="${asset.id}" ${asset.id === scene.selected_asset_id ? "selected" : ""}>${escapeHtml(asset.title || `Asset ${asset.id}`)} · ${asset.original_width || "?"}×${asset.original_height || "?"}</option>`).join("")}
            </select>
          </article>`
        )
        .join("")
    : "";
  document.querySelectorAll(".scene-item select").forEach((select) => {
    select.addEventListener("change", async (event) => {
      const sceneId = Number(select.closest(".scene-item").dataset.sceneId);
      if (!event.target.value) return;
      try {
        await api(`/api/projects/${state.activeProject.id}/select-asset`, {
          method: "POST",
          body: JSON.stringify({ scene_id: sceneId, asset_id: Number(event.target.value) }),
        });
        showMessage("Asset assigned to scene.");
      } catch (error) {
        showMessage(error.message, true);
      }
    });
  });
}

async function loadAssets() {
  if (!state.activeProject) return;
  state.assets = await api(`/api/projects/${state.activeProject.id}/assets`);
  $("#asset-list").innerHTML = state.assets.length
    ? state.assets
        .map(
          (asset) => `<article class="asset">
            <div class="scene-head"><strong>${escapeHtml(asset.title || `Asset ${asset.id}`)}</strong><span class="tag ${asset.quality_tier === "native_4k_or_higher" ? "" : "upscaled"}">${escapeHtml(asset.quality_tier.replaceAll("_", " "))}</span></div>
            <small>${asset.original_width || "?"}×${asset.original_height || "?"} · ${escapeHtml(asset.license_name)} · ${escapeHtml(asset.provider)}</small><br>
            <small>${escapeHtml(asset.attribution || asset.creator || "Attribution stored in credits report")}</small>
          </article>`
        )
        .join("")
    : `<p class="muted">No downloaded assets. Search above, review the individual license, then confirm a download.</p>`;
  await loadScenes();
}

async function loadRenders() {
  if (!state.activeProject) return;
  const jobs = await api(`/api/projects/${state.activeProject.id}/renders`);
  renderJobs(jobs);
}

$("#local-import-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    await api(`/api/projects/${state.activeProject.id}/assets/import-local`, {
      method: "POST",
      body: JSON.stringify({
        local_path: form.get("local_path"),
        source_website: form.get("source_website"),
        source_page_url: "",
        title: form.get("title"),
        creator: form.get("creator"),
        license_name: form.get("license_name"),
        license_url: form.get("license_url"),
        attribution: "",
        confirm_license: form.get("confirm_license") === "on",
      }),
    });
    event.target.reset();
    await loadAssets();
    showMessage("Local asset imported with an individual license record.");
  } catch (error) {
    showMessage(error.message, true);
  }
});

function renderCandidates(result) {
  $("#provider-status").innerHTML = Object.entries(result.provider_status || {})
    .map(([provider, status]) => `<span class="provider">${escapeHtml(provider)}: ${escapeHtml(status)}</span>`)
    .join("");
  $("#candidate-list").innerHTML = result.candidates.length
    ? result.candidates
        .map(
          (candidate, index) => `<article class="candidate">
            <div class="scene-head"><strong>${escapeHtml(candidate.title || `Candidate ${index + 1}`)}</strong><span class="tag ${candidate.quality_tier === "native_4k_or_higher" ? "" : "upscaled"}">${escapeHtml(candidate.quality_tier.replaceAll("_", " "))}</span></div>
            <p>${escapeHtml(candidate.creator || "Unknown creator")} · ${escapeHtml(candidate.source_website)}</p>
            <small>${candidate.width || "?"}×${candidate.height || "?"} · ${escapeHtml(candidate.license_name)} · ${candidate.license_verified ? "license verified" : "not verified"}</small><br>
            <small>${escapeHtml(candidate.attribution || candidate.license_url || "")}</small>
            <div class="button-row"><button class="secondary download-candidate" data-candidate-index="${index}" ${candidate.license_verified ? "" : "disabled"}>Confirm license & download</button></div>
          </article>`
        )
        .join("")
    : `<p class="muted">No verified reusable candidates were returned. Browser-assisted sources may require manual review.</p>`;
  document.querySelectorAll(".download-candidate").forEach((button) => {
    button.addEventListener("click", async () => {
      const candidate = result.candidates[Number(button.dataset.candidateIndex)];
      button.disabled = true;
      button.textContent = "Downloading…";
      try {
        await api(`/api/projects/${state.activeProject.id}/assets/download`, {
          method: "POST",
          body: JSON.stringify({ project_id: state.activeProject.id, candidate, confirm_license: true }),
        });
        showMessage("Asset downloaded, probed, and added to the license ledger.");
        await loadAssets();
      } catch (error) {
        showMessage(error.message, true);
        button.disabled = false;
        button.textContent = "Confirm license & download";
      }
    });
  });
}

$("#project-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    const project = await api("/api/projects", {
      method: "POST",
      body: JSON.stringify({
        title: form.get("title"),
        aspect_ratio: form.get("aspect_ratio"),
        fps: Number(form.get("fps")),
      }),
    });
    event.target.reset();
    await refreshDashboard();
    await loadProject(project.id);
    showMessage("Project created with a UHD production target.");
  } catch (error) {
    showMessage(error.message, true);
  }
});

$("#project-list").addEventListener("click", (event) => {
  const item = event.target.closest("[data-project-id]");
  if (item) loadProject(Number(item.dataset.projectId));
});

$("#scene-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    await api(`/api/projects/${state.activeProject.id}/scenes`, {
      method: "POST",
      body: JSON.stringify({
        position: state.scenes.length,
        title: form.get("title"),
        narration: form.get("narration"),
        search_queries: String(form.get("search_queries")).split(",").map((value) => value.trim()).filter(Boolean),
        duration_seconds: Number(form.get("duration_seconds")),
        transition: form.get("transition"),
      }),
    });
    event.target.reset();
    await loadScenes();
    showMessage("Scene added.");
  } catch (error) {
    showMessage(error.message, true);
  }
});

$("#search-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = new FormData(event.target).get("query");
  try {
    const result = await api(`/api/projects/${state.activeProject.id}/search`, {
      method: "POST",
      body: JSON.stringify({ query, per_provider: 12 }),
    });
    renderCandidates(result);
  } catch (error) {
    showMessage(error.message, true);
  }
});

$("#research-button").addEventListener("click", async () => {
  try {
    showMessage("Researching scene meaning across free sources…");
    const result = await api(`/api/projects/${state.activeProject.id}/research?per_provider=8`, { method: "POST" });
    renderCandidates(result);
    showMessage(`Research complete: ${result.candidates.length} verified reusable candidates.`);
  } catch (error) {
    showMessage(error.message, true);
  }
});

$("#render-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    const job = await api(`/api/projects/${state.activeProject.id}/render`, {
      method: "POST",
      body: JSON.stringify({
        video_codec: form.get("video_codec"),
        crf: Number(form.get("crf")),
        preset: form.get("preset"),
        audio_bitrate: form.get("audio_bitrate"),
        audio_codec: "aac",
        allow_software_fallback: true,
      }),
    });
    showMessage(`Render #${job.id} queued locally. No paid service will be used.`);
    await loadRenders();
  } catch (error) {
    showMessage(error.message, true);
  }
});

$("#credits-button").addEventListener("click", async () => {
  try {
    const report = await api(`/api/projects/${state.activeProject.id}/credits`);
    $("#credits-output").textContent = `${report.markdown_path}\n\n${report.assets.length} assets recorded · software/media cost $0.00`;
    showMessage("Asset credits report generated.");
  } catch (error) {
    showMessage(error.message, true);
  }
});

$("#stepfun-open").addEventListener("click", async () => {
  try {
    await api("/api/stepfun/open", { method: "POST" });
    showMessage("Opened the local StepFun browser workflow using your existing account.");
  } catch (error) {
    showMessage(error.message, true);
  }
});

$("#quota-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    const quota = await api("/api/stepfun/quota", {
      method: "POST",
      body: JSON.stringify({ used: Number(form.get("used")), limit: Number(form.get("limit")), reset_at: form.get("reset_at") || null }),
    });
    event.target.reset();
    showMessage(`Visible free StepFun quota recorded: ${quota.remaining} remaining.`);
  } catch (error) {
    showMessage(error.message, true);
  }
});

$("#refresh-button").addEventListener("click", refreshDashboard);

$("#automation-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  const button = event.target.querySelector('button[type="submit"]');
  button.disabled = true;
  button.textContent = "Queued — monitoring progress…";
  try {
    const job = await api("/api/automation", {
      method: "POST",
      body: JSON.stringify({
        topic: form.get("topic"),
        target_minutes: Number(form.get("target_minutes")),
        privacy_status: form.get("privacy_status"),
        auto_publish: form.get("auto_publish") === "on",
        language: "English",
      }),
    });
    showMessage(`Automatic documentary job #${job.id} queued. StepFun Studio is writing the plan.`);
    event.target.reset();
    await refreshDashboard();
  } catch (error) {
    showMessage(error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = "Generate documentary and publish";
  }
});

refreshDashboard();
setInterval(refreshDashboard, 15000);
