(function () {
  "use strict";

  const token = window.THEME_STUDIO_TOKEN;
  const state = {
    themes: [],
    current: { theme: "", scheme: "" },
    theme: null,
    scheme: null,
    colors: {},
    baseColors: {},
    editKey: null,
    running: false,
    version: "",
    busy: false,
  };

  const el = {
    themeList: document.getElementById("theme-list"),
    themeCount: document.getElementById("theme-count"),
    selectedTheme: document.getElementById("selected-theme"),
    selectedMeta: document.getElementById("selected-meta"),
    schemeTitle: document.getElementById("scheme-title"),
    schemeList: document.getElementById("scheme-list"),
    schemeCount: document.getElementById("scheme-count"),
    customBadge: document.getElementById("custom-badge"),
    dynamicBadge: document.getElementById("dynamic-badge"),
    palette: document.getElementById("palette"),

    mock: document.getElementById("mock"),

    colorModal: document.getElementById("color-modal"),
    colorTitle: document.getElementById("color-title"),
    colorPreview: document.getElementById("color-preview"),
    colorPicker: document.getElementById("color-picker"),
    colorHex: document.getElementById("color-hex"),
    colorReset: document.getElementById("color-reset"),
    colorClose: document.getElementById("color-close"),
    colorDone: document.getElementById("color-done"),

    applyBtn: document.getElementById("apply-btn"),
    restartBtn: document.getElementById("restart-btn"),
    currentBadge: document.getElementById("current-badge"),
    runningPill: document.getElementById("running-pill"),
    runningText: document.getElementById("running-text"),
    toast: document.getElementById("toast"),
    dynamicNote: document.getElementById("dynamic-note"),
    animatedToggle: document.getElementById("animated-toggle"),
    animatedLabel: document.getElementById("animated-label"),
    animatedStatus: document.getElementById("animated-status"),
  };

  state.features = null;

  let toastTimer = 0;

  function api(path, options) {
    const opts = options || {};
    return fetch(path, {
      ...opts,
      headers: {
        "Content-Type": "application/json",
        "X-Theme-Studio-Token": token,
        ...(opts.headers || {}),
      },
    }).then(async (response) => {
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.error || response.statusText || "Request failed.");
      }
      return data;
    });
  }

  function escapeHTML(value) {
    return String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function titleCase(value) {
    return String(value)
      .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
      .replace(/([A-Za-z])(\d)/g, "$1 $2")
      .replace(/[-_]+/g, " ")
      .replace(/\s+/g, " ")
      .trim()
      .split(" ")
      .map((word) =>
        /^[A-Z0-9]{2,4}$/.test(word)
          ? word
          : word.charAt(0).toUpperCase() + word.slice(1)
      )
      .join(" ");
  }

  function schemeColor(scheme) {
    const colors = scheme.colors || {};
    return (
      colors["nav-active"] ||
      colors.button ||
      colors["play-button"] ||
      colors.accent ||
      colors.main ||
      "#1ed760"
    );
  }

  function pickColor(colors, keys, fallback) {
    for (const key of keys) {
      if (colors[key]) return colors[key];
    }
    return fallback;
  }

  function setSchemeColors(scheme) {
    const colors = scheme && scheme.colors ? scheme.colors : {};
    state.colors = { ...colors };
    state.baseColors = { ...colors };
  }

  function colorsDiffer() {
    const base = state.baseColors || {};
    const colors = state.colors || {};
    return Object.keys(base).some(
      (key) =>
        String(colors[key] || "").toLowerCase() !== String(base[key] || "").toLowerCase()
    );
  }

  function toast(message, type) {
    window.clearTimeout(toastTimer);
    el.toast.textContent = message;
    el.toast.className = "toast show" + (type === "error" ? " error" : "");
    toastTimer = window.setTimeout(
      () => {
        el.toast.className = "toast";
      },
      type === "error" ? 8000 : 4500
    );
  }

  function setBusy(busy, label) {
    state.busy = busy;
    el.applyBtn.disabled = busy || !state.theme || !state.scheme;
    el.restartBtn.disabled = busy;
    renderFeatures();
    if (busy) {
      el.applyBtn.textContent = label || "Applying...";
    } else {
      el.applyBtn.textContent = colorsDiffer()
        ? "Apply Custom & Restart Spotify"
        : "Apply & Restart Spotify";
    }
  }

  function updateRunning() {
    if (state.running) {
      el.runningPill.classList.add("running");
      el.runningText.textContent = "Spotify Running";
    } else {
      el.runningPill.classList.remove("running");
      el.runningText.textContent = "Spotify Closed";
    }
    el.runningPill.title = state.version ? "Spotify " + state.version : "";
  }

  function updateCurrentBadge() {
    if (state.current.theme) {
      el.currentBadge.innerHTML =
        "Current: <strong>" +
        escapeHTML(titleCase(state.current.theme)) +
        " / " +
        escapeHTML(titleCase(state.current.scheme)) +
        "</strong>";
    } else {
      el.currentBadge.textContent = "Current: not detected";
    }
  }

  function makeThumb(theme) {
    const thumb = document.createElement("div");
    thumb.className = "theme-thumb";
    const scheme =
      (theme.name === state.current.theme && theme.schemes.find((s) => s.name === state.current.scheme)) ||
      theme.schemes[0];
    const colors = scheme ? scheme.colors : {};
    thumb.classList.add("generated");
    thumb.style.setProperty("--thumb-a", pickColor(colors, ["main", "sidebar"], "#111"));
    thumb.style.setProperty("--thumb-b", pickColor(colors, ["main-secondary", "player"], "#222"));
    thumb.style.setProperty("--thumb-c", pickColor(colors, ["nav-active", "button", "play-button"], "#1ed760"));
    thumb.style.setProperty("--thumb-side", pickColor(colors, ["sidebar", "main"], "#000"));
    thumb.style.setProperty("--thumb-card", pickColor(colors, ["card", "main-secondary", "main"], "#1f1f1f"));
    thumb.style.setProperty("--thumb-text", pickColor(colors, ["text"], "#fff"));
    return thumb;
  }

  function renderThemeList() {
    el.themeList.innerHTML = "";
    el.themeCount.textContent = state.themes.length + " Installed";
    state.themes.forEach((theme) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "theme-card" + (state.theme && state.theme.name === theme.name ? " active" : "");
      button.appendChild(makeThumb(theme));

      const copy = document.createElement("span");
      copy.className = "theme-copy";
      const name = document.createElement("span");
      name.className = "theme-name";
      name.textContent = titleCase(theme.name);
      const sub = document.createElement("span");
      sub.className = "theme-sub";
      sub.textContent = theme.schemes.length + (theme.schemes.length === 1 ? " Scheme" : " Schemes");
      copy.append(name, sub);
      button.appendChild(copy);
      button.addEventListener("click", () => selectTheme(theme.name));
      el.themeList.appendChild(button);
    });
    revealActiveTheme();
  }

  // Scrolls only the theme list, never the page.
  function revealActiveTheme() {
    const active = el.themeList.querySelector(".theme-card.active");
    if (!active) return;
    const list = el.themeList.getBoundingClientRect();
    const card = active.getBoundingClientRect();
    if (card.top < list.top) el.themeList.scrollTop -= list.top - card.top;
    else if (card.bottom > list.bottom) el.themeList.scrollTop += card.bottom - list.bottom;
    if (card.left < list.left) el.themeList.scrollLeft -= list.left - card.left;
    else if (card.right > list.right) el.themeList.scrollLeft += card.right - list.right;
  }

  function selectTheme(name, preferredScheme) {
    const theme = state.themes.find((item) => item.name === name);
    if (!theme) return;
    state.theme = theme;
    const wanted =
      preferredScheme ||
      (theme.name === state.current.theme ? state.current.scheme : null) ||
      (state.theme && state.scheme && theme.schemes.some((item) => item.name === state.scheme.name)
        ? state.scheme.name
        : null);
    state.scheme =
      (wanted && theme.schemes.find((item) => item.name === wanted)) || theme.schemes[0];
    state.editKey = null;
    setSchemeColors(state.scheme);
    renderThemeList();
    renderSchemes();
    renderPreview();
  }

  function renderSchemes() {
    el.schemeList.innerHTML = "";
    if (!state.theme || !state.scheme) {
      el.schemeTitle.textContent = "No Scheme Selected";
      el.schemeCount.textContent = "";
      return;
    }
    el.schemeTitle.textContent = titleCase(state.scheme.name);
    const index = state.theme.schemes.findIndex((item) => item.name === state.scheme.name);
    el.schemeCount.textContent = index + 1 + " of " + state.theme.schemes.length;

    state.theme.schemes.forEach((scheme) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "scheme-chip" + (scheme.name === state.scheme.name ? " active" : "");
      chip.style.setProperty("--chip-color", schemeColor(scheme));
      const dot = document.createElement("span");
      dot.className = "scheme-dot";
      const label = document.createElement("span");
      label.textContent = titleCase(scheme.name);
      chip.append(dot, label);
      chip.addEventListener("click", () => {
        state.scheme = scheme;
        state.editKey = null;
        setSchemeColors(scheme);
        renderSchemes();
        renderPreview();
      });
      el.schemeList.appendChild(chip);
    });
  }

  function applyMockColors(colors) {
    const mock = el.mock;
    const main = pickColor(colors, ["main"], "#121212");
    const sidebar = pickColor(colors, ["sidebar", "main-secondary", "main"], "#000000");
    const player = pickColor(colors, ["player", "main-secondary", "main"], "#181818");
    const card = pickColor(colors, ["card", "main-secondary", "main"], "#1f1f1f");
    const text = pickColor(colors, ["text"], "#ffffff");
    const sub = pickColor(colors, ["subtext", "text"], "#a7a7a7");
    const accent = pickColor(colors, ["nav-active", "button", "play-button", "text"], "#1ed760");
    const button = pickColor(colors, ["play-button", "button", "nav-active", "text"], accent);
    const secondary = pickColor(colors, ["main-secondary", "main"], main);

    mock.style.setProperty("--mock-main", main);
    mock.style.setProperty("--mock-sidebar", sidebar);
    mock.style.setProperty("--mock-player", player);
    mock.style.setProperty("--mock-card", card);
    mock.style.setProperty("--mock-text", text);
    mock.style.setProperty("--mock-sub", sub);
    mock.style.setProperty("--mock-accent", accent);
    mock.style.setProperty("--mock-button", button);
    mock.style.setProperty("--mock-secondary", secondary);
  }

  function renderPalette(colors) {
    const preferred = [
      "main",
      "sidebar",
      "player",
      "card",
      "text",
      "subtext",
      "nav-active",
      "button",
    ];
    const available = preferred.filter((key) => colors[key]);
    const extra = Object.keys(colors).filter((key) => !preferred.includes(key));
    const keys = available.concat(extra);

    el.palette.innerHTML = "";
    if (!keys.length) {
      const empty = document.createElement("p");
      empty.className = "palette-empty";
      empty.textContent = "This Theme Defines No Colors, So There Is Nothing To Edit.";
      el.palette.appendChild(empty);
      return;
    }
    keys.forEach((key) => {
      const item = document.createElement("div");
      item.className = "swatch";
      const base = String(state.baseColors[key] || "").toLowerCase();
      const current = String(colors[key] || "").toLowerCase();
      const block = document.createElement("button");
      block.type = "button";
      block.className = "swatch-color" + (base && current !== base ? " edited" : "");
      block.style.background = colors[key];
      block.title = "Click to Edit " + titleCase(key);
      block.setAttribute("aria-label", "Edit " + titleCase(key));
      block.addEventListener("click", () => openColorEditor(key));
      const meta = document.createElement("div");
      meta.className = "swatch-meta";
      const label = document.createElement("span");
      label.textContent = titleCase(key);
      const hex = document.createElement("span");
      hex.textContent = String(colors[key] || "").replace("#", "").toUpperCase();
      meta.append(label, hex);
      item.append(block, meta);
      el.palette.appendChild(item);
    });
  }

  function openColorEditor(key) {
    if (!state.colors[key]) return;
    state.editKey = key;
    const value = state.colors[key];
    el.colorTitle.textContent = titleCase(key);
    el.colorPreview.style.background = value;
    el.colorPicker.value = value;
    el.colorHex.value = value.toUpperCase();
    el.colorHex.classList.remove("invalid");
    el.colorModal.hidden = false;
    document.body.style.overflow = "hidden";
  }

  function setEditedColor(value) {
    if (!state.editKey) return false;
    let normalized = String(value).trim();
    if (!normalized.startsWith("#")) normalized = "#" + normalized;
    if (!/^#[0-9a-fA-F]{6}$/.test(normalized)) {
      el.colorHex.classList.add("invalid");
      return false;
    }
    normalized = normalized.toLowerCase();
    state.colors[state.editKey] = normalized;
    el.colorHex.classList.remove("invalid");
    el.colorPreview.style.background = normalized;
    el.colorPicker.value = normalized;
    el.colorHex.value = normalized.toUpperCase();
    renderPreview();
    return true;
  }

  function closeColorEditor() {
    state.editKey = null;
    el.colorModal.hidden = true;
    document.body.style.overflow = "";
  }

  function renderPreview() {
    if (!state.theme || !state.scheme) return;
    el.selectedTheme.textContent = titleCase(state.theme.name);
    const schemeWord = state.theme.schemes.length === 1 ? "Color Scheme" : "Color Schemes";
    el.selectedMeta.textContent =
      state.theme.schemes.length +
      " " +
      schemeWord +
      " · Applied Through Spicetify";
    updateCurrentBadge();
    setBusy(false);

    const colors = state.colors || {};
    const custom = colorsDiffer();
    el.customBadge.hidden = !custom;
    el.dynamicBadge.hidden = !(state.theme.name === "SpotifyYou" && !custom);
    el.dynamicNote.hidden = el.dynamicBadge.hidden;
    renderPalette(colors);
    applyMockColors(colors);
  }

  function renderFeatures() {
    const feature = state.features && state.features.animatedCovers;
    const enabled = !!(feature && feature.enabled);
    el.animatedToggle.checked = enabled;
    el.animatedToggle.disabled = state.busy || !feature || !feature.available;
    el.animatedLabel.textContent = enabled ? "On" : "Off";
    if (!feature) {
      el.animatedStatus.textContent = "";
    } else if (!feature.available) {
      el.animatedStatus.textContent = "Unavailable: Needs ffmpeg And The Animated Covers Helper.";
    } else if (enabled && !feature.running) {
      el.animatedStatus.textContent = "Helper Is Not Running. Toggle Off And On Again To Restart It.";
    } else {
      el.animatedStatus.textContent = "";
    }
  }

  async function refreshFeatures() {
    try {
      state.features = await api("/api/features");
    } catch (error) {
      console.error(error);
    }
    renderFeatures();
  }

  async function toggleAnimatedCovers() {
    const enabled = el.animatedToggle.checked;
    if (state.busy) {
      renderFeatures();
      return;
    }
    setBusy(true, "Restarting...");
    toast((enabled ? "Enabling" : "Disabling") + " Animated Covers, Restarting Spotify...");
    try {
      const result = await api("/api/features", {
        method: "POST",
        body: JSON.stringify({ animatedCovers: enabled }),
      });
      state.features = { animatedCovers: result.animatedCovers };
      toast("Animated Covers " + (enabled ? "On" : "Off") + ". Spotify Is Reopening.");
      window.setTimeout(refreshStatus, 1200);
    } catch (error) {
      toast(String(error.message || error), "error");
      await refreshFeatures();
    } finally {
      setBusy(false);
    }
  }

  async function refreshStatus() {
    try {
      const status = await api("/api/status");
      state.current = { theme: status.theme, scheme: status.scheme };
      state.running = status.running;
      state.version = status.version;
      updateCurrentBadge();
      updateRunning();
    } catch (error) {
      console.error(error);
    }
  }

  async function refreshThemes() {
    const data = await api("/api/themes");
    state.themes = data.themes || [];
    state.current = data.current || { theme: "", scheme: "" };
    state.running = data.running;
    state.version = data.version;
    updateRunning();
    updateCurrentBadge();
    if (!state.themes.length) {
      el.selectedTheme.textContent = "No Themes Found";
      el.selectedMeta.textContent = "Install a Theme Into ~/.config/spicetify/Themes and Reload.";
      return;
    }
    const preferred =
      state.themes.find((theme) => theme.name === state.current.theme) || state.themes[0];
    selectTheme(preferred.name, state.current.scheme);
  }

  async function load() {
    try {
      await refreshThemes();
      await refreshFeatures();
      window.setInterval(refreshStatus, 5000);
    } catch (error) {
      el.selectedTheme.textContent = "Theme Studio Could Not Start";
      el.selectedMeta.textContent = String(error.message || error);
      toast(String(error.message || error), "error");
    }
  }

  async function applyTheme() {
    if (state.busy || !state.theme || !state.scheme) return;
    setBusy(true, "Applying...");
    toast("Closing Spotify, Applying " + titleCase(state.theme.name) + " / " + titleCase(state.scheme.name) + "...");
    try {
      const result = await api("/api/apply", {
        method: "POST",
        body: JSON.stringify({
          theme: state.theme.name,
          scheme: state.scheme.name,
          colors: state.colors,
        }),
      });
      state.current = { theme: result.theme, scheme: result.scheme };
      state.running = true;
      updateCurrentBadge();
      updateRunning();
      const customNote = result.custom ? " (Custom Colors)" : "";
      toast(
        "Applied " +
          titleCase(result.theme) +
          " / " +
          titleCase(result.scheme) +
          customNote +
          ". Spotify Is Reopening."
      );
      window.setTimeout(() => {
        refreshThemes().catch((error) => console.error(error));
      }, 1200);
    } catch (error) {
      toast(String(error.message || error), "error");
      refreshStatus();
    } finally {
      setBusy(false);
    }
  }

  async function restartSpotify() {
    if (state.busy) return;
    setBusy(true, "Restarting...");
    toast("Restarting Spotify...");
    try {
      await api("/api/restart", { method: "POST", body: "{}" });
      toast("Spotify Is Restarting.");
      window.setTimeout(refreshStatus, 1200);
    } catch (error) {
      toast(String(error.message || error), "error");
    } finally {
      setBusy(false);
    }
  }

  el.applyBtn.addEventListener("click", applyTheme);
  el.restartBtn.addEventListener("click", restartSpotify);
  el.animatedToggle.addEventListener("change", toggleAnimatedCovers);

  el.colorPreview.addEventListener("click", () => el.colorPicker.click());

  el.colorPicker.addEventListener("input", () => {
    setEditedColor(el.colorPicker.value);
  });

  el.colorHex.addEventListener("input", () => {
    const value = el.colorHex.value.trim();
    if (/^#?[0-9a-fA-F]{6}$/.test(value)) {
      setEditedColor(value);
    } else {
      el.colorHex.classList.add("invalid");
    }
  });

  el.colorHex.addEventListener("blur", () => {
    if (!state.editKey) return;
    el.colorHex.value = String(state.colors[state.editKey] || "").toUpperCase();
    el.colorHex.classList.remove("invalid");
  });

  el.colorReset.addEventListener("click", () => {
    if (state.editKey && state.baseColors[state.editKey]) {
      setEditedColor(state.baseColors[state.editKey]);
    }
  });

  el.colorClose.addEventListener("click", closeColorEditor);
  el.colorDone.addEventListener("click", closeColorEditor);

  el.colorModal.addEventListener("click", (event) => {
    if (event.target === el.colorModal) closeColorEditor();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !el.colorModal.hidden) closeColorEditor();
  });

  load();
})();
