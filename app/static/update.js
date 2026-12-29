// SPDX-License-Identifier: GPL-3.0-or-later
"use strict";
// Updates (Settings page, "Updates" box, and the top-bar pill): the latest release on GitHub,
// compared with this version; in the Windows app, download its installer (verified by the server,
// app/updater.py) and install it, which closes and reopens the app. Uses $, $$, el, api, showError
// from app.js and MG from manage.js.

const UP = { st: null, timer: null };

const fmtMB = b => `${(b / 1048576).toFixed(b < 10485760 ? 1 : 0)} MB`;

async function upCheck({ force = false, auto = false } = {}) {
  const msg = $("#up-msg");
  if (!auto) { msg.classList.remove("bad", "good"); msg.textContent = "Checking…"; }
  try {
    UP.st = await api(`/api/update?force=${force ? 1 : 0}&auto=${auto ? 1 : 0}`, null, null, { quiet: true });
  } catch (e) { if (!auto) { msg.textContent = e.message; msg.classList.add("bad"); } return; }
  upRender();
}

function upRender() {
  const st = UP.st;
  const desktop = !!(MG.status && MG.status.desktop);
  const msg = $("#up-msg"), how = $("#up-how");
  const show = (id, on) => { $(id).hidden = !on; };
  msg.classList.remove("bad", "good");
  ["#up-release", "#up-progress", "#up-get", "#up-install", "#up-cancel", "#up-page"].forEach(id => show(id, false));
  how.textContent = "";
  $("#update-pill").hidden = true;
  if (MG.status && MG.status.settings) $("#up-auto").checked = MG.status.settings.check_updates !== false;
  if (!st || st.skipped && !st.release && !st.error) {
    msg.textContent = `This is Lexidion Lab ${(st && st.current) || (MG.status && MG.status.version) || ""}.`;
    return;
  }
  if (st.error && !st.release) { msg.textContent = `Could not check for updates: ${st.error}`; msg.classList.add("bad"); return; }
  const r = st.release;
  if (!r.newer) {
    msg.textContent = `Lexidion Lab ${st.current} is the latest version.`;
    msg.classList.add("good");
    if (st.error) { msg.textContent += ` (Last check failed: ${st.error})`; }
    return;
  }
  $("#update-pill").textContent = `Update: ${r.latest}`;
  $("#update-pill").hidden = false;
  show("#up-release", true);
  $("#up-title").textContent = `Version ${r.latest} is available`;
  $("#up-date").textContent = r.published ? `published ${new Date(r.published).toLocaleDateString()}; you have ${st.current}` : `you have ${st.current}`;
  $("#up-notes").textContent = (r.notes || "").trim() || "No notes for this version.";
  $("#up-page").href = r.url;
  show("#up-page", true);
  if (!st.can_install) {
    msg.textContent = "";
    how.textContent = desktop
      ? "This copy of the app was not installed with the Windows installer: update it the way it was installed."
      : "Install it from the release page: on a server, rebuild the Docker image or update the checkout (see the manual's appendix).";
    return;
  }
  if (!r.asset) {
    msg.textContent = `The installer of version ${r.latest} is still being prepared on GitHub. Try again in an hour.`;
    return;
  }
  const d = st.download;
  if (d.state === "downloading") {
    show("#up-progress", true); show("#up-cancel", true);
    const f = d.total ? d.done / d.total : 0;
    $("#up-bar").style.width = `${(100 * f).toFixed(1)}%`;
    $("#up-pct").textContent = `${fmtMB(d.done)} of ${fmtMB(d.total)}`;
    msg.textContent = "Downloading the installer…";
    upPoll();
    return;
  }
  if (d.state === "ready" && d.version === r.latest) {
    show("#up-install", true);
    msg.textContent = "Downloaded, and checked against GitHub's checksum.";
    msg.classList.add("good");
    how.textContent = `Install and restart closes the app, installs version ${r.latest} (about a minute) and opens it again. Your corpora, subcorpora, lexicons and settings are kept.`;
    return;
  }
  show("#up-get", true);
  $("#up-get").textContent = `Download the update (${fmtMB(r.asset.size)})`;
  if (d.error) { msg.textContent = d.error; msg.classList.add("bad"); }
  how.textContent = "Your corpora, subcorpora, lexicons and settings are kept when the app is updated.";
}

function upPoll() {
  clearTimeout(UP.timer);
  UP.timer = setTimeout(async () => {
    try { UP.st = await api("/api/update", null, null, { quiet: true }); } catch { /* next check shows it */ }
    upRender();
  }, 500);
}

async function upAction(path) {
  showError("");
  try { UP.st = await api(path, {}, null, { quiet: true }); upRender(); return UP.st; } catch (e) { showError(e.message); return null; }
}

function upInit() {
  $("#up-check").addEventListener("click", () => upCheck({ force: true }));
  $("#up-get").addEventListener("click", () => upAction("/api/update/download"));
  $("#up-cancel").addEventListener("click", () => upAction("/api/update/cancel"));
  $("#up-install").addEventListener("click", async () => {
    const v = UP.st.release.latest;
    const r = await upAction("/api/update/install");
    if (!r) return;
    document.body.replaceChildren(el("div", { class: "card pad mg-bye" },
      el("h2", {}, `Installing Lexidion Lab ${v}…`),
      el("p", {}, "The app closes now and opens again by itself once the new version is installed (about a minute).")));
  });
  $("#up-auto").addEventListener("change", async e => {
    try { MG.status = await api("/api/manage/settings", { check_updates: e.target.checked }, "PUT"); }
    catch (err) { showError(err.message); e.target.checked = !e.target.checked; }
  });
  upRender();
  upCheck({ auto: true });   // the server decides: desktop app, setting on, not checked in the last 6 hours
}
upInit();
