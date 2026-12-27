const SLIDE_DURATION = 10_000; // milliseconds each slide is shown

const stage = document.getElementById("stage");
const order = new Intl.Collator("en", { numeric: true }).compare;
let slides = [];

// A slide file contains exactly one of:
//   ![description](image.jpg)       fullscreen image
//   [description](https://url/)     fullscreen web page
// Relative paths are resolved from the slides folder.
function parseSlide({ name, content }) {
  const text = content.replace(/<!--[\s\S]*?-->/g, "").trim();
  const match = text.match(/^(!?)\[([^\]]*)\]\((.+)\)$/);
  if (!match) {
    console.warn(`Skipping ${name}: expected a single image or link`);
    return null;
  }
  const target = match[3].trim().replace(/\s+"[^"]*"$/, "").replace(/^<(.*)>$/, "$1");
  return {
    name,
    type: match[1] ? "image" : "page",
    title: match[2],
    url: new URL(target, new URL("slides/", location.href)).href,
  };
}

// Re-read before every slide, so files can be edited while the show runs.
async function loadSlides() {
  try {
    const response = await fetch("slides.json", { signal: AbortSignal.timeout(5000) });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    slides = (await response.json())
      .flatMap((file) => {
        try {
          return parseSlide(file) ?? [];
        } catch (error) {
          console.warn(`Skipping ${file.name}:`, error);
          return [];
        }
      })
      .sort((a, b) => order(a.name, b.name));
  } catch (error) {
    console.warn("Could not refresh slides, keeping the current ones:", error);
  }
}

// Pages that forbid being embedded are loaded through the proxy of server.py.
async function getSource(slide) {
  if (slide.type === "image" || new URL(slide.url).origin === location.origin) return slide.url;
  try {
    const response = await fetch(`frame.json?url=${encodeURIComponent(slide.url)}`, {
      signal: AbortSignal.timeout(8000),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return (await response.json()).url;
  } catch (error) {
    console.warn(`Could not check ${slide.url}, embedding it directly:`, error);
    return slide.url;
  }
}

function createElement(slide, source) {
  const element = document.createElement("section");
  element.className = "slide";
  const content = document.createElement(slide.type === "image" ? "img" : "iframe");
  if (slide.type === "image") {
    content.alt = slide.title;
  } else {
    content.title = slide.title;
    content.allow = "autoplay";
  }
  content.src = source;
  element.append(content);
  stage.append(element);
  return element;
}

// Proxied pages are kept running in the background between their turns, as they
// can take long to load. An iframe reloads when it is moved or removed from the
// document, so their elements stay in the stage for as long as the slide exists.
const background = new Map(); // slide key -> element
const preloaded = new Set(); // keys of the page slides already looked at
const keyOf = (slide) => `${slide.name} ${slide.url}`;

function keepRunning(slide, source) {
  const key = keyOf(slide);
  if (!background.has(key)) {
    const element = createElement(slide, source);
    element.classList.add("background");
    background.set(key, element);
  }
  return background.get(key);
}

async function preload(slide) {
  const source = await getSource(slide);
  if (source !== slide.url) keepRunning(slide, source);
}

// Start new proxied pages right away and stop those whose slide is gone.
function updateBackground(shown) {
  const pages = new Map(slides.filter((s) => s.type === "page").map((s) => [keyOf(s), s]));
  for (const [key, slide] of pages) {
    if (preloaded.has(key)) continue;
    preloaded.add(key);
    preload(slide);
  }
  for (const key of preloaded) {
    if (!pages.has(key)) preloaded.delete(key);
  }
  for (const [key, element] of background) {
    if (pages.has(key) || element === shown) continue;
    element.remove();
    background.delete(key);
  }
}

async function getElement(slide) {
  const running = background.get(keyOf(slide));
  if (running) return running;
  const source = await getSource(slide);
  const proxied = slide.type === "page" && source !== slide.url;
  return proxied ? keepRunning(slide, source) : createElement(slide, source);
}

const isKept = (element) => [...background.values()].includes(element);

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function run() {
  let current = null;
  let element = null;

  while (true) {
    const shownAt = performance.now();
    await loadSlides();
    updateBackground(element);
    const next = slides.find((s) => current && order(s.name, current.name) > 0) ?? slides[0];

    if (!next) {
      if (!element) stage.innerHTML = '<p class="message">No slides found in slides/</p>';
      await sleep(2000);
      continue;
    }

    // With a single unchanged slide there is nothing to move to.
    if (current && next.name === current.name && next.url === current.url && next.type === current.type) {
      await sleep(SLIDE_DURATION);
      continue;
    }

    const nextElement = await getElement(next); // loads while the current slide shows
    stage.querySelector(".message")?.remove();
    if (element) await sleep(SLIDE_DURATION - (performance.now() - shownAt));

    nextElement.classList.remove("background", "done");
    nextElement.getBoundingClientRect(); // apply the start position before animating
    if (!element) nextElement.style.transition = "none"; // cover background pages at once
    nextElement.classList.add("active");
    nextElement.getBoundingClientRect();
    nextElement.style.transition = "";
    if (element) {
      const old = element;
      old.classList.replace("active", "done");
      setTimeout(() => {
        if (old === element) return; // already shown again
        if (isKept(old)) old.classList.replace("done", "background");
        else old.remove();
      }, 2000);
    }
    current = next;
    element = nextElement;
  }
}

function toggleFullscreen() {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen().catch(console.warn);
}
document.addEventListener("click", toggleFullscreen);
document.addEventListener("keydown", (event) => {
  if (event.key === "f") toggleFullscreen();
});

// Keep the display awake where the browser supports it.
async function keepAwake() {
  if (document.visibilityState !== "visible") return;
  try {
    await navigator.wakeLock?.request("screen");
  } catch (error) {
    console.warn("Wake lock unavailable:", error);
  }
}
document.addEventListener("visibilitychange", keepAwake);
keepAwake();

run();
