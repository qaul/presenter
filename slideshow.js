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

function createElement(slide) {
  const element = document.createElement("section");
  element.className = "slide";
  const content = document.createElement(slide.type === "image" ? "img" : "iframe");
  if (slide.type === "image") {
    content.alt = slide.title;
  } else {
    content.title = slide.title;
    content.allow = "autoplay";
  }
  content.src = slide.url;
  element.append(content);
  stage.append(element);
  return element;
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function run() {
  let current = null;
  let element = null;

  while (true) {
    const shownAt = performance.now();
    await loadSlides();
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

    if (!element) stage.replaceChildren();
    const nextElement = createElement(next); // loads off-screen while the current slide shows
    if (element) await sleep(SLIDE_DURATION - (performance.now() - shownAt));

    nextElement.getBoundingClientRect(); // apply the start position before animating
    nextElement.classList.add("active");
    if (element) {
      const old = element;
      old.classList.replace("active", "done");
      setTimeout(() => old.remove(), 2000);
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
