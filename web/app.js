const state = {
  resumes: [],
  selectedId: null,
  jobs: [],
  jobTotal: 0,
  jobMeta: { count: 0, cities: [], industries: [] },
  companies: [],
  applications: [],
  lexicon: { directions: [], cities: [] },
  tab: "match",
  filters: { q: "", city: "", tag: "", cohort: "", education: "", hideApplied: false, hideExpired: false, minScore: 0 },
  jobOffset: 0,
};

const $ = (id) => document.getElementById(id);

async function api(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      /* keep statusText */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

function fmtTime(iso) {
  if (!iso) return "";
  return iso.replace("T", " ").slice(0, 19);
}

function scoreClass(score) {
  if (score >= 55) return "score";
  if (score >= 30) return "score mid";
  return "score low";
}

async function loadAll() {
  const [resumes, lexicon, applications, jobMeta] = await Promise.all([
    api("/api/resumes"),
    api("/api/lexicon"),
    api("/api/applications"),
    api("/api/jobs/meta").catch(() => ({ count: 0, cities: [], industries: [], cohorts: [] })),
  ]);
  state.resumes = resumes;
  state.lexicon = lexicon;
  state.applications = applications;
  state.jobMeta = jobMeta;
  if (!state.selectedId && resumes[0]) state.selectedId = resumes[0].id;
  fillFilters();
  await Promise.all([loadJobs(), loadPortals()]);
  render();
}

function fillFilters() {
  const citySel = $("city");
  const tagSel = $("tag");
  const cohortSel = $("cohort");
  const citySource = state.jobMeta.count ? state.jobMeta.cities : state.lexicon.cities;
  const tagSource = state.jobMeta.count ? state.jobMeta.industries : state.lexicon.directions;
  const cities = ["全部城市", ...citySource];
  const tags = [state.jobMeta.count ? "全部行业" : "全部方向", ...tagSource];
  citySel.innerHTML = cities
    .map((c, i) => `<option value="${i === 0 ? "" : c}">${c}</option>`)
    .join("");
  tagSel.innerHTML = tags
    .map((c, i) => `<option value="${i === 0 ? "" : c}">${c}</option>`)
    .join("");
  citySel.value = state.filters.city;
  tagSel.value = state.filters.tag;
  if (cohortSel) {
    const cohorts = ["全部届次", ...(state.jobMeta.cohorts || [])];
    cohortSel.innerHTML = cohorts
      .map((c, i) => `<option value="${i === 0 ? "" : c}">${i === 0 ? c : c + "届"}</option>`)
      .join("");
    cohortSel.value = state.filters.cohort;
  }
  const edu = $("education");
  if (edu) edu.value = state.filters.education;
  const hint = $("jobs-hint");
  if (hint) {
    hint.textContent = state.jobMeta.count
      ? `本地已有 ${state.jobMeta.count} 条岗位。可重新导入 CSV / Excel 覆盖本机列表。`
      : "还没有岗位。把 data/jobs-seed.json 放到项目里后重启，或导入 CSV / Excel。";
  }
}

async function loadJobs(append) {
  const f = state.filters;
  if (!append) state.jobOffset = 0;
  const params = new URLSearchParams();
  if (state.selectedId) params.set("resume_id", String(state.selectedId));
  if (f.city) params.set("city", f.city);
  if (f.tag) params.set("industry", f.tag);
  if (f.cohort) params.set("cohort", f.cohort);
  if (f.education) params.set("education", f.education);
  if (f.q) params.set("q", f.q);
  if (f.hideApplied) params.set("hide_applied", "true");
  if (f.hideExpired) params.set("hide_expired", "true");
  if (f.minScore) params.set("min_score", String(f.minScore));
  params.set("limit", "40");
  params.set("offset", String(state.jobOffset));
  const data = await api(`/api/jobs?${params.toString()}`);
  state.jobs = append ? state.jobs.concat(data.items) : data.items;
  state.jobTotal = data.total;
  state.jobOffset = state.jobs.length;
}

async function loadPortals() {
  const f = state.filters;
  const params = new URLSearchParams();
  if (state.selectedId) params.set("resume_id", String(state.selectedId));
  if (f.q) params.set("q", f.q);
  const data = await api(`/api/companies?${params.toString()}`);
  state.companies = data.items;
}

async function loadCompanies() {
  await Promise.all([loadJobs(), loadPortals()]);
}

function selectedResume() {
  return state.resumes.find((r) => r.id === state.selectedId) || null;
}

function renderResumes() {
  const box = $("resume-list");
  if (!state.resumes.length) {
    box.innerHTML = `<div class="empty">还没有简历。先上传一份，再按关键词筛岗位。</div>`;
    $("keyword-box").classList.add("hidden");
    $("jd-box").classList.add("hidden");
    return;
  }
  box.innerHTML = state.resumes
    .map((r) => {
      const n = (r.keywords.all || []).length;
      const on = r.id === state.selectedId ? "is-on" : "";
      return `<button class="resume-card ${on}" data-id="${r.id}">
        <div class="row"><b>${escapeHtml(r.name)}</b>
        <span class="ghost" data-del="${r.id}">删除</span></div>
        <span>${n} 个关键词 · ${escapeHtml(r.filename)}</span>
      </button>`;
    })
    .join("");
  const resume = selectedResume();
  const kw = $("keyword-box");
  if (!resume) {
    kw.classList.add("hidden");
    $("jd-box").classList.add("hidden");
    return;
  }
  kw.classList.remove("hidden");
  $("jd-box").classList.remove("hidden");
  kw.innerHTML = `
    <p class="kw-label">从「${escapeHtml(resume.name)}」抽出的关键词，用来匹配岗位</p>
    <div class="chips">
      ${(resume.keywords.directions || []).map((x) => `<span class="chip dir">${escapeHtml(x)}</span>`).join("")}
      ${(resume.keywords.skills || []).map((x) => `<span class="chip">${escapeHtml(x)}</span>`).join("")}
      ${(resume.keywords.tools || []).map((x) => `<span class="chip">${escapeHtml(x)}</span>`).join("")}
      ${(resume.keywords.cities || []).map((x) => `<span class="chip city">${escapeHtml(x)}</span>`).join("")}
      ${(resume.keywords.degrees || []).map((x) => `<span class="chip">${escapeHtml(x)}</span>`).join("")}
    </div>
    ${!(resume.keywords.all || []).length ? `<p class="hint">几乎没抽出词。可能是扫描版 PDF，或用词不在词表里。可改用 HTML/Markdown，或在 data/lexicon.json 补词。</p>` : ""}
  `;
}

function renderCompanies() {
  const box = $("company-list");
  if (!state.jobMeta.count) {
    box.innerHTML = `<div class="empty">还没有岗位。确认仓库里有 data/jobs-seed.json 后重启，或点上面的「导入岗位表」。</div>`;
    return;
  }
  if (!state.jobs.length) {
    box.innerHTML = `<div class="empty">没有符合筛选的岗位（共 ${state.jobTotal} 条命中 0）。降低匹配分，或去掉城市/行业过滤。</div>`;
    return;
  }
  box.innerHTML = state.jobs
    .map((c) => {
      const applied = c.applications && c.applications[0];
      const reasons = (c.reasons || []).map((x) => escapeHtml(x)).join("；");
      const blockers = (c.blockers || []).map((x) => escapeHtml(x)).join("；");
      const cities = (c.cities || []).slice(0, 6).join(" / ");
      const url = c.apply_url || c.notice_url;
      return `<article class="card">
        <div class="card-top">
          <div>
            <h3>${escapeHtml(c.company)}</h3>
            <div class="meta">${escapeHtml(c.title || "校招岗位")} · ${escapeHtml(c.industry || "")} · ${escapeHtml(c.nature || "")} · ${escapeHtml(cities)}</div>
            <p class="reasons">${reasons}</p>
            ${blockers ? `<p class="blockers">${blockers}</p>` : ""}
            <p class="meta">${c.education ? "学历 " + escapeHtml(c.education) + " · " : ""}${c.cohort ? "届次 " + escapeHtml(c.cohort) + " · " : ""}${c.deadline ? "截止 " + escapeHtml(c.deadline) : ""}</p>
          </div>
          <div class="${scoreClass(c.score)}">
            <b>${c.score}</b>
            <span>匹配</span>
          </div>
        </div>
        <div class="actions">
          ${url ? `<a class="btn primary" href="${escapeAttr(url)}" target="_blank" rel="noreferrer">打开投递</a>` : ""}
          <label class="apply">
            <input type="checkbox" data-job="${c.id}" ${applied ? "checked" : ""} />
            ${applied ? `已投 ${fmtTime(applied.applied_at)}` : "填完网申后打钩"}
          </label>
        </div>
      </article>`;
    })
    .join("") + (state.jobTotal > state.jobs.length
      ? `<button class="btn more" id="load-more" type="button">再加载 40 条（${state.jobs.length} / ${state.jobTotal}）</button>`
      : "");
}

function renderPortals() {
  const box = $("portal-list");
  if (!box) return;
  box.innerHTML = state.companies
    .map((c) => {
      const cities = (c.cities || []).slice(0, 6).join(" / ");
      return `<article class="card">
        <div class="card-top">
          <div>
            <h3>${escapeHtml(c.name)}</h3>
            <div class="meta">${escapeHtml(c.industry || "")} · ${escapeHtml(cities)}</div>
            <p class="reasons">${(c.reasons || []).map((x) => escapeHtml(x)).join("；")}</p>
          </div>
          <div class="${scoreClass(c.score)}"><b>${c.score}</b><span>匹配</span></div>
        </div>
        <div class="actions">
          <a class="btn primary" href="${escapeAttr(c.url)}" target="_blank" rel="noreferrer">打开官网</a>
        </div>
      </article>`;
    })
    .join("");
}

function renderLog() {
  const box = $("log-list");
  if (!state.applications.length) {
    box.innerHTML = `<div class="empty">还没有打钩记录。在匹配列表里勾选「已投」后会出现在这里。</div>`;
    return;
  }
  box.innerHTML = state.applications
    .map((a) => {
      return `<article class="log-item">
        <div>
          <b>${escapeHtml(a.company_name)}</b>
          <div class="meta">${fmtTime(a.applied_at)}${a.job_title ? " · " + escapeHtml(a.job_title) : ""}${a.resume_name ? " · 简历 " + escapeHtml(a.resume_name) : ""}</div>
          ${a.note ? `<div class="meta">${escapeHtml(a.note)}</div>` : ""}
        </div>
        <div>
          ${a.company_url ? `<a class="btn" href="${escapeAttr(a.company_url)}" target="_blank" rel="noreferrer">官网</a>` : ""}
          <button class="ghost" data-unapply="${a.id}">撤销</button>
        </div>
      </article>`;
    })
    .join("");
}

function renderStats() {
  $("stat-resumes").textContent = String(state.resumes.length);
  $("stat-applied").textContent = String(state.applications.length);
  $("stat-match").textContent = state.jobMeta.count ? String(state.jobTotal) : "—";
}

function render() {
  renderResumes();
  renderCompanies();
  renderPortals();
  renderLog();
  renderStats();
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.classList.toggle("is-on", btn.dataset.tab === state.tab);
  });
  $("view-match").classList.toggle("hidden", state.tab !== "match");
  $("view-portals").classList.toggle("hidden", state.tab !== "portals");
  $("view-log").classList.toggle("hidden", state.tab !== "log");
  $("view-add").classList.toggle("hidden", state.tab !== "add");
}

function escapeHtml(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function escapeAttr(s) {
  return escapeHtml(s).replaceAll("'", "&#39;");
}

$("file").addEventListener("change", async (ev) => {
  const files = [...ev.target.files];
  ev.target.value = "";
  try {
    for (const file of files) {
      const body = new FormData();
      body.append("file", file);
      body.append("name", file.name.replace(/\.[^.]+$/, ""));
      const created = await api("/api/resumes", { method: "POST", body });
      state.selectedId = created.id;
    }
    await loadAll();
  } catch (err) {
    alert(err.message);
  }
});

$("jd-match").addEventListener("click", async () => {
  const jd = $("jd-text").value.trim();
  if (!state.selectedId) {
    alert("先选一份简历");
    return;
  }
  if (!jd) {
    alert("先粘贴 JD");
    return;
  }
  try {
    const data = await api("/api/match-jd", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ resume_id: state.selectedId, jd_text: jd }),
    });
    $("jd-result").innerHTML = `
      <p class="reasons">JD 匹配 ${data.score}</p>
      <p class="kw-label">命中</p>
      <div class="chips">${data.hits.map((x) => `<span class="chip city">${escapeHtml(x)}</span>`).join("") || "<span class='hint'>无</span>"}</div>
      <p class="kw-label">简历有、JD 没写到</p>
      <div class="chips">${data.missing.map((x) => `<span class="chip">${escapeHtml(x)}</span>`).join("") || "<span class='hint'>无</span>"}</div>
    `;
  } catch (err) {
    alert(err.message);
  }
});

$("resume-list").addEventListener("click", async (ev) => {
  const del = ev.target.closest("[data-del]");
  if (del) {
    ev.preventDefault();
    const id = Number(del.dataset.del);
    if (!confirm("删除这份简历？本地文件也会去掉。")) return;
    await api(`/api/resumes/${id}`, { method: "DELETE" });
    if (state.selectedId === id) state.selectedId = null;
    await loadAll();
    return;
  }
  const card = ev.target.closest("[data-id]");
  if (!card) return;
  state.selectedId = Number(card.dataset.id);
  await loadCompanies();
  render();
});

$("company-list").addEventListener("change", async (ev) => {
  const box = ev.target.closest("[data-job]");
  if (!box) return;
  const jobId = Number(box.dataset.job);
  const job = state.jobs.find((c) => c.id === jobId);
  if (box.checked) {
    await api("/api/applications", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: jobId,
        resume_id: state.selectedId,
      }),
    });
  } else if (job && job.applications[0]) {
    await api(`/api/applications/${job.applications[0].id}`, { method: "DELETE" });
  }
  state.applications = await api("/api/applications");
  await loadJobs();
  render();
});

$("jobs-file").addEventListener("change", async (ev) => {
  const file = ev.target.files[0];
  ev.target.value = "";
  if (!file) return;
  const body = new FormData();
  body.append("file", file);
  try {
    const result = await api("/api/jobs/import", { method: "POST", body });
    alert(`已导入 ${result.imported} 条岗位`);
    await loadAll();
  } catch (err) {
    alert(err.message);
  }
});

$("company-list").addEventListener("click", async (ev) => {
  const more = ev.target.closest("#load-more");
  if (more) {
    more.disabled = true;
    await loadJobs(true);
    render();
    return;
  }
  const del = ev.target.closest("[data-del-company]");
  if (!del) return;
  await api(`/api/companies/${del.dataset.delCompany}`, { method: "DELETE" });
  await loadCompanies();
  render();
});

$("log-list").addEventListener("click", async (ev) => {
  const btn = ev.target.closest("[data-unapply]");
  if (!btn) return;
  await api(`/api/applications/${btn.dataset.unapply}`, { method: "DELETE" });
  state.applications = await api("/api/applications");
  await loadCompanies();
  render();
});

document.querySelector(".tabs").addEventListener("click", (ev) => {
  const btn = ev.target.closest("[data-tab]");
  if (!btn) return;
  state.tab = btn.dataset.tab;
  render();
});

$("q").addEventListener("input", debounce(async (ev) => {
  state.filters.q = ev.target.value.trim();
  await loadCompanies();
  render();
}, 250));

$("city").addEventListener("change", async (ev) => {
  state.filters.city = ev.target.value;
  await loadCompanies();
  render();
});

$("tag").addEventListener("change", async (ev) => {
  state.filters.tag = ev.target.value;
  await loadCompanies();
  render();
});

$("cohort").addEventListener("change", async (ev) => {
  state.filters.cohort = ev.target.value;
  await loadJobs();
  render();
});

$("education").addEventListener("change", async (ev) => {
  state.filters.education = ev.target.value;
  await loadJobs();
  render();
});

$("hide-applied").addEventListener("change", async (ev) => {
  state.filters.hideApplied = ev.target.checked;
  await loadCompanies();
  render();
});

$("hide-expired").addEventListener("change", async (ev) => {
  state.filters.hideExpired = ev.target.checked;
  await loadJobs();
  render();
});

$("min-score").addEventListener("input", (ev) => {
  $("min-score-val").textContent = ev.target.value;
});

$("min-score").addEventListener("change", async (ev) => {
  state.filters.minScore = Number(ev.target.value);
  await loadCompanies();
  render();
});

$("add-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const fd = new FormData(ev.target);
  const split = (s) =>
    String(s || "")
      .split(/[,，]/)
      .map((x) => x.trim())
      .filter(Boolean);
  await api("/api/companies", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: fd.get("name"),
      url: fd.get("url"),
      industry: fd.get("industry") || "",
      cities: split(fd.get("cities")),
      tags: split(fd.get("tags")),
      keywords: split(fd.get("keywords")),
      note: fd.get("note") || "",
    }),
  });
  ev.target.reset();
  state.tab = "match";
  await loadCompanies();
  render();
});

function debounce(fn, ms) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

loadAll().catch((err) => {
  $("company-list").innerHTML = `<div class="empty">启动失败：${escapeHtml(err.message)}</div>`;
});
