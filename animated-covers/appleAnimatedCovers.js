// Plays Apple Music motion artwork over album covers, via the helper on 127.0.0.1:8792.
// The helper converts Apple's H.264 video to VP9, which Spotify's Chromium build can decode.
(function appleAnimatedCovers() {
  "use strict";

  if (!window.Spicetify || !Spicetify.Player || !Spicetify.GraphQL || !Spicetify.Platform || !document.body) {
    setTimeout(appleAnimatedCovers, 400);
    return;
  }

  const HELPER = "http://127.0.0.1:8792";
  const POLL_MS = 3000;
  const MIN_SIZE = 40;
  const VIEW_MARGIN = 300;

  const hashToAlbum = new Map(); // image hash -> album id
  const albums = new Map(); // album id -> { state: "new"|"info"|"pending"|"ready"|"none"|"error", url, priority }
  const overlays = new Map(); // img -> video
  const checked = new WeakMap(); // img -> hash already examined
  let scanQueued = false;
  let helperDown = false;

  function imageHash(value) {
    const match = String(value || "").match(/image[/:](ab67616d[0-9a-f]{32})/i);
    return match ? match[1].slice(-24).toLowerCase() : null;
  }

  function albumIdFrom(value) {
    const match = String(value || "").match(/album[/:]([A-Za-z0-9]{22})/);
    return match ? match[1] : null;
  }

  function learn(hash, id, priority) {
    if (!hash || !id) return;
    hashToAlbum.set(hash, id);
    const album = albums.get(id);
    if (!album) {
      albums.set(id, { state: "new", priority });
      fetchInfo(id);
    } else if (priority < album.priority) {
      album.priority = priority;
      if (album.state === "pending") poll(id);
    }
  }

  async function fetchInfo(id) {
    const album = albums.get(id);
    album.state = "info";
    try {
      const response = await Spicetify.GraphQL.Request(Spicetify.GraphQL.Definitions.getAlbum, {
        uri: "spotify:album:" + id,
        locale: "",
        offset: 0,
        limit: 1,
      });
      const data = response && response.data && response.data.albumUnion;
      const artist = data && data.artists && data.artists.items && data.artists.items[0];
      if (!data || !data.name || !artist) throw new Error("No album data");
      album.name = data.name;
      album.artist = artist.profile && artist.profile.name;
      album.tracks = (data.tracksV2 && data.tracksV2.totalCount) || 0;
      if (!album.artist) throw new Error("No artist name");
      album.state = "pending";
      poll(id);
    } catch (error) {
      album.state = "error";
      album.retryAt = Date.now() + 10 * 60 * 1000;
    }
  }

  async function poll(id) {
    const album = albums.get(id);
    if (!album || album.state !== "pending" || album.polling) return;
    album.polling = true;
    try {
      const query = new URLSearchParams({
        key: "spotify:album:" + id,
        album: album.name,
        artist: album.artist,
        tracks: String(album.tracks || 0),
        priority: String(album.priority),
      });
      const response = await fetch(`${HELPER}/lookup?${query}`, { credentials: "omit", cache: "no-store" });
      const data = await response.json();
      helperDown = false;
      if (data.status === "ready") {
        album.state = "ready";
        album.url = data.url;
        queueScan();
      } else if (data.status === "none") {
        album.state = "none";
      } else if (data.status === "error") {
        album.state = "error";
        album.retryAt = Date.now() + 10 * 60 * 1000;
      }
    } catch (_) {
      helperDown = true;
      album.state = "error";
      album.retryAt = Date.now() + 60 * 1000;
    } finally {
      album.polling = false;
    }
  }

  setInterval(() => {
    for (const [id, album] of albums) {
      if (album.state === "pending") poll(id);
      else if (album.state === "error" && Date.now() > album.retryAt) {
        album.state = album.name ? "pending" : "new";
        if (album.name) poll(id);
        else fetchInfo(id);
      }
    }
  }, POLL_MS);

  function nearView(rect) {
    return (
      rect.bottom > -VIEW_MARGIN &&
      rect.top < innerHeight + VIEW_MARGIN &&
      rect.right > -VIEW_MARGIN &&
      rect.left < innerWidth + VIEW_MARGIN
    );
  }

  function albumLinkFor(img) {
    // Nearest ancestor that holds a link; use it only if it is a single album.
    let node = img.parentElement;
    for (let depth = 0; node && depth < 7; depth += 1, node = node.parentElement) {
      const links = node.matches("a[href]") ? [node] : [...node.querySelectorAll("a[href]")];
      if (!links.length) continue;
      const ids = new Set(links.map((a) => albumIdFrom(a.getAttribute("href"))).filter(Boolean));
      return ids.size === 1 && links.every((a) => !/\/(playlist|show|episode)\//.test(a.getAttribute("href")))
        ? [...ids][0]
        : null;
    }
    return null;
  }

  function discover() {
    const meta = (Spicetify.Player.data && Spicetify.Player.data.item && Spicetify.Player.data.item.metadata) || {};
    learn(imageHash(meta.image_xlarge_url || meta.image_large_url || meta.image_url), albumIdFrom(meta.album_uri), 0);

    const path = (Spicetify.Platform.History.location && Spicetify.Platform.History.location.pathname) || "";
    const openAlbum = albumIdFrom(path);
    if (openAlbum) {
      const header = document.querySelector(
        'img.main-entityHeader-image, .main-entityHeader-image img, .main-entityHeader-container img[src*="ab67616d"]'
      );
      if (header) learn(imageHash(header.currentSrc || header.src), openAlbum, 0);
    }

    document.querySelectorAll('img[src*="ab67616d"]').forEach((img) => {
      const hash = imageHash(img.src);
      if (!hash || hashToAlbum.has(hash) || checked.get(img) === hash) return;
      if (img.offsetWidth < MIN_SIZE || !nearView(img.getBoundingClientRect())) return;
      checked.set(img, hash);
      learn(hash, albumLinkFor(img), 1);
    });
  }

  function urlFor(img) {
    const id = hashToAlbum.get(imageHash(img.currentSrc || img.src));
    const album = id && albums.get(id);
    return album && album.state === "ready" ? album.url : null;
  }

  function removeOverlay(img) {
    const video = overlays.get(img);
    if (video) {
      video.pause();
      video.removeAttribute("src");
      video.load();
      video.remove();
    }
    overlays.delete(img);
  }

  function place(img, video) {
    video.style.left = img.offsetLeft + "px";
    video.style.top = img.offsetTop + "px";
    video.style.width = img.offsetWidth + "px";
    video.style.height = img.offsetHeight + "px";
    video.style.borderRadius = getComputedStyle(img).borderRadius;
  }

  function addOverlay(img, url) {
    if (!img.parentElement) return;
    // Don't position the parent: card images anchor to an outer box, and anchoring
    // them to the zero-height wrapper collapses the cover.
    const video = document.createElement("video");
    video.className = "apple-animated-cover";
    video.muted = true;
    video.loop = true;
    video.playsInline = true;
    video.preload = "auto";
    video.setAttribute("aria-hidden", "true");
    video.style.cssText =
      "position:absolute;margin:0;object-fit:cover;pointer-events:none;opacity:0;transition:opacity 450ms ease;";
    video.addEventListener("playing", () => (video.style.opacity = "1"), { once: true });
    video.addEventListener("error", () => removeOverlay(img), { once: true });
    video.src = url;
    place(img, video);
    img.insertAdjacentElement("afterend", video);
    overlays.set(img, video);
  }

  function scan() {
    scanQueued = false;
    discover();

    for (const [img, video] of overlays) {
      if (!img.isConnected || urlFor(img) !== video.getAttribute("src")) removeOverlay(img);
    }

    document.querySelectorAll('img[src*="ab67616d"]').forEach((img) => {
      if (overlays.has(img) || img.offsetWidth < MIN_SIZE || img.offsetHeight < MIN_SIZE) return;
      const url = urlFor(img);
      if (url && nearView(img.getBoundingClientRect())) addOverlay(img, url);
    });

    for (const [img, video] of overlays) {
      if (video.previousElementSibling !== img) img.insertAdjacentElement("afterend", video);
      place(img, video);
      // Only decode covers that are actually on screen.
      const visible = !document.hidden && nearView(img.getBoundingClientRect());
      if (visible && video.paused) video.play().catch(() => {});
      else if (!visible && !video.paused) video.pause();
    }
  }

  function queueScan() {
    if (scanQueued) return;
    scanQueued = true;
    requestAnimationFrame(() => setTimeout(scan, 80));
  }

  new MutationObserver(queueScan).observe(document.body, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["src"],
  });
  document.addEventListener("scroll", queueScan, { capture: true, passive: true });
  window.addEventListener("resize", queueScan);
  document.addEventListener("visibilitychange", queueScan);
  setInterval(queueScan, 1500);
  Spicetify.Player.addEventListener("songchange", () => setTimeout(queueScan, 200));
  queueScan();

  window.AppleAnimatedCovers = {
    state: () => ({
      helperDown,
      overlays: overlays.size,
      albums: [...albums.entries()].map(([id, a]) => ({ id, name: a.name, state: a.state, priority: a.priority })),
    }),
  };
})();
