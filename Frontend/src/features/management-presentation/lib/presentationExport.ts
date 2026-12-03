import { useCallback, useEffect, useRef, useState } from "react";

export const SLIDE_W = 1536;
export const SLIDE_H = 864;

export function useSlideScale() {
  const [scale, setScale] = useState(1);
  const observer = useRef<ResizeObserver | null>(null);
  const ref = useCallback((element: HTMLDivElement | null) => {
    observer.current?.disconnect();
    observer.current = null;
    if (!element) return;
    const update = () => setScale(element.clientWidth / SLIDE_W);
    update();
    observer.current = new ResizeObserver(update);
    observer.current.observe(element);
  }, []);
  useEffect(() => () => observer.current?.disconnect(), []);
  return { scale, ref };
}

function getSlideBackground(node: HTMLElement): string {
  const attr = node.getAttribute("data-slide-bg");
  if (attr) return attr;
  const styleBg = node.style.backgroundColor;
  if (styleBg && styleBg !== "transparent") return styleBg;
  const computed = window.getComputedStyle(node).backgroundColor;
  if (computed && computed !== "rgba(0, 0, 0, 0)" && computed !== "transparent") return computed;
  return "#f7f7f5";
}

/** Renders every slide to an image and assembles a real PDF in the browser, then downloads it. */
export async function downloadPdf(fileName: string, onProgress: (done: number, total: number) => void) {
  const nodes = Array.from(document.querySelectorAll<HTMLElement>(".presentation-page .slide-canvas"));
  if (!nodes.length) throw new Error("اسلایدی برای خروجی وجود ندارد.");
  if (document.fonts?.ready) await document.fonts.ready;
  const [{ toJpeg }, { jsPDF }] = await Promise.all([import("html-to-image"), import("jspdf")]);

  const pdf = new jsPDF({ orientation: "landscape", unit: "px", format: [SLIDE_W, SLIDE_H], hotfixes: ["px_scaling"], compress: true });

  const makeOptions = (node: HTMLElement) => {
    const bg = getSlideBackground(node);
    return {
      width: SLIDE_W,
      height: SLIDE_H,
      pixelRatio: 2,
      quality: 0.92,
      backgroundColor: bg,
      cacheBust: false,
      style: { transform: "none", top: "0", left: "0", backgroundColor: bg },
    };
  };

  // Warm-up pass using the first slide's correct background options
  await toJpeg(nodes[0]!, makeOptions(nodes[0]!)).catch(() => undefined);

  for (let index = 0; index < nodes.length; index += 1) {
    const node = nodes[index]!;
    const image = await toJpeg(node, makeOptions(node));
    if (index > 0) pdf.addPage([SLIDE_W, SLIDE_H], "landscape");
    pdf.addImage(image, "JPEG", 0, 0, SLIDE_W, SLIDE_H, undefined, "FAST");
    onProgress(index + 1, nodes.length);
  }
  pdf.save(`${fileName}.pdf`);
}

async function toDataUrl(url: string): Promise<string | null> {
  try {
    const response = await fetch(url);
    if (!response.ok) return null;
    const blob = await response.blob();
    return await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(reader.error);
      reader.onload = () => resolve(String(reader.result));
      reader.readAsDataURL(blob);
    });
  } catch {
    return null;
  }
}

async function collectPageCss(): Promise<string> {
  const inline = Array.from(document.querySelectorAll("style"), (style) => style.textContent ?? "");
  const stylesheetUrls = Array.from(document.querySelectorAll<HTMLLinkElement>('link[rel="stylesheet"]'))
    .map((link) => link.href)
    .filter(Boolean);
  const external = await Promise.all(stylesheetUrls.map(async (url) => {
    try {
      const response = await fetch(url);
      return response.ok ? await response.text() : "";
    } catch {
      return "";
    }
  }));
  return [...inline, ...external].join("\n");
}

async function inlineImages(root: HTMLElement, onProgress: (done: number, total: number) => void) {
  const images = Array.from(root.querySelectorAll<HTMLImageElement>("img"));
  await Promise.all(images.map(async (image, index) => {
    const source = image.currentSrc || image.src;
    if (!source || source.startsWith("data:")) {
      onProgress(index + 1, images.length);
      return;
    }
    const dataUrl = await toDataUrl(source);
    if (dataUrl) image.src = dataUrl;
    onProgress(index + 1, images.length);
  }));
}

function interactiveRuntime() {
  return String.raw`(() => {
  const slides = Array.from(document.querySelectorAll('.presentation-slide-print'));
  const count = document.querySelector('[data-slide-count]');
  let active = 0;
  const show = (index) => {
    active = Math.max(0, Math.min(index, slides.length - 1));
    slides.forEach((slide, i) => { slide.hidden = i !== active; });
    if (count) count.textContent = (active + 1) + ' / ' + slides.length;
    window.scrollTo({ top: 0, behavior: 'auto' });
  };
  document.querySelector('[data-prev]')?.addEventListener('click', () => show(active - 1));
  document.querySelector('[data-next]')?.addEventListener('click', () => show(active + 1));
  document.querySelector('[data-fullscreen]')?.addEventListener('click', () => document.documentElement.requestFullscreen?.());
  document.addEventListener('keydown', (event) => {
    if (event.key === 'ArrowLeft' || event.key === 'PageDown') show(active + 1);
    if (event.key === 'ArrowRight' || event.key === 'PageUp') show(active - 1);
  });
  const fit = () => {
    const scale = Math.min(1, (window.innerWidth - 32) / 1536, (window.innerHeight - 96) / 864);
    document.documentElement.style.setProperty('--offline-slide-scale', String(Math.max(scale, .25)));
  };
  window.addEventListener('resize', fit); fit(); show(0);

  document.querySelectorAll('[data-project-map]').forEach((map) => {
    const tooltip = document.createElement('div');
    tooltip.className = 'project-tooltip';
    document.body.appendChild(tooltip);
    const base = map.viewBox.baseVal;
    const origin = { x: base.x, y: base.y, width: base.width, height: base.height };
    let view = { ...origin }, drag = null;
    const clamp = () => {
      view.x = Math.max(origin.x, Math.min(origin.x + origin.width - view.width, view.x));
      view.y = Math.max(origin.y, Math.min(origin.y + origin.height - view.height, view.y));
    };
    const apply = () => { clamp(); map.setAttribute('viewBox', view.x + ' ' + view.y + ' ' + view.width + ' ' + view.height); };
    const reset = () => { view = { ...origin }; apply(); };
    const zoom = (ratio) => {
      const centerX = view.x + view.width / 2, centerY = view.y + view.height / 2;
      const width = Math.max(origin.width * .25, Math.min(origin.width, view.width * ratio));
      const height = Math.max(origin.height * .25, Math.min(origin.height, view.height * ratio));
      view.x = centerX - width / 2; view.y = centerY - height / 2; view.width = width; view.height = height; apply();
    };
    const controls = document.createElement('div');
    controls.className = 'project-map-controls';
    controls.innerHTML = '<button type="button" title="بزرگ‌نمایی" data-zoom-in>+</button><button type="button" title="کوچک‌نمایی" data-zoom-out>−</button><button type="button" title="بازنشانی نقشه" data-zoom-reset>↺</button>';
    const host = map.parentElement;
    if (host) { host.classList.add('project-map-host'); host.appendChild(controls); }
    controls.querySelector('[data-zoom-in]')?.addEventListener('click', () => zoom(.8));
    controls.querySelector('[data-zoom-out]')?.addEventListener('click', () => zoom(1.25));
    controls.querySelector('[data-zoom-reset]')?.addEventListener('click', reset);
    map.style.cursor = 'grab';
    map.style.userSelect = 'none'; map.style.webkitUserSelect = 'none'; map.style.touchAction = 'none';
    map.addEventListener('wheel', (event) => {
      event.preventDefault();
      const ratio = event.deltaY < 0 ? .85 : 1.18;
      const point = map.createSVGPoint(); point.x = event.clientX; point.y = event.clientY;
      const location = point.matrixTransform(map.getScreenCTM().inverse());
      view.x = location.x - (location.x - view.x) * ratio;
      view.y = location.y - (location.y - view.y) * ratio;
      view.width = Math.max(origin.width * .25, Math.min(origin.width, view.width * ratio));
      view.height = Math.max(origin.height * .25, Math.min(origin.height, view.height * ratio));
      apply();
    }, { passive: false });
    map.addEventListener('pointerdown', (event) => { if (event.button !== 0) return; event.preventDefault(); drag = { x: event.clientX, y: event.clientY, viewX: view.x, viewY: view.y }; map.setPointerCapture(event.pointerId); map.style.cursor = 'grabbing'; });
    map.addEventListener('pointermove', (event) => {
      const dot = event.target.closest?.('[data-project-dot]');
      if (dot) {
        tooltip.textContent = dot.dataset.projectName + '  |  SPI ' + dot.dataset.projectSpi + '  |  CPI ' + dot.dataset.projectCpi;
        tooltip.style.left = event.clientX + 14 + 'px'; tooltip.style.top = event.clientY + 14 + 'px'; tooltip.hidden = false;
      } else tooltip.hidden = true;
      if (!drag) return;
      const rect = map.getBoundingClientRect();
      view.x = drag.viewX - (event.clientX - drag.x) * view.width / rect.width;
      view.y = drag.viewY - (event.clientY - drag.y) * view.height / rect.height;
      apply();
    });
    map.addEventListener('pointerup', () => { drag = null; map.style.cursor = 'grab'; });
    map.addEventListener('dragstart', (event) => event.preventDefault());
    map.addEventListener('contextmenu', (event) => event.preventDefault());
    map.addEventListener('pointerleave', () => { tooltip.hidden = true; });
    map.addEventListener('dblclick', (event) => { event.preventDefault(); reset(); });
  });
})();`;
}

/** Downloads a self-contained HTML presentation. It embeds page CSS, font and images, so it opens offline in a modern browser. */
export async function downloadInteractivePresentation(fileName: string, onProgress: (done: number, total: number) => void) {
  const source = document.querySelector<HTMLElement>(".presentation-page .print-only-container");
  if (!source) throw new Error("اسلایدی برای خروجی وجود ندارد.");

  const deck = source.cloneNode(true) as HTMLElement;
  deck.removeAttribute("style");
  await inlineImages(deck, onProgress);
  const [css, font] = await Promise.all([collectPageCss(), toDataUrl("/fonts/Vazirmatn-Variable.woff2")]);
  const fontFace = font ? `@font-face{font-family:OfflineVazirmatn;src:url(${font}) format('woff2');font-weight:100 900;font-display:swap;}` : "";
  const shellCss = `
    ${fontFace}
    html{--offline-slide-scale:1;background:#edf0f3} body{margin:0;background:#edf0f3;color:#0f172a;font-family:OfflineVazirmatn,Vazirmatn,Arial,sans-serif}
    .offline-toolbar{height:64px;box-sizing:border-box;display:flex;align-items:center;justify-content:center;gap:12px;padding:10px;background:#fff;border-bottom:1px solid rgba(37,40,80,.12);position:sticky;top:0;z-index:10}
    .offline-toolbar button{border:0;border-radius:10px;background:#252850;color:#fff;padding:9px 16px;font:700 14px inherit;cursor:pointer}.offline-toolbar button:hover{background:#1e2246}.offline-toolbar [data-slide-count]{min-width:70px;text-align:center;font-weight:800;color:#252850}
    .offline-deck{width:100%;display:flex;justify-content:center;padding:16px;box-sizing:border-box}.print-only-container{width:min(1536px,100%);margin:0!important;padding:0!important;gap:0!important}
    .presentation-slide-print{position:relative!important;width:100%!important;height:calc(864px * var(--offline-slide-scale))!important;overflow:hidden!important;border-radius:20px;box-shadow:0 10px 30px rgba(15,23,42,.18)}
    .presentation-slide-print[hidden]{display:none!important}.slide-canvas{position:absolute!important;top:0;left:0;width:1536px!important;height:864px!important;transform:scale(var(--offline-slide-scale))!important;transform-origin:top left!important}
    .project-map-host{position:relative!important;user-select:none;-webkit-user-select:none}.project-map-controls{position:absolute;top:12px;right:12px;z-index:3;display:flex;gap:5px;direction:ltr}.project-map-controls button{width:30px;height:30px;border:1px solid rgba(37,40,80,.15);border-radius:8px;background:#fff;color:#252850;font:900 18px/1 Arial,sans-serif;box-shadow:0 3px 10px rgba(15,23,42,.14);cursor:pointer}.project-map-controls button:hover{background:#f7f7f5}.project-map-host [data-project-map],.project-map-host [data-project-map] *{user-select:none;-webkit-user-select:none}
    .project-tooltip{position:fixed;z-index:20;max-width:320px;border:1px solid rgba(37,40,80,.16);border-radius:10px;background:#fff;padding:8px 11px;box-shadow:0 8px 20px rgba(15,23,42,.2);font-size:13px;font-weight:700;color:#252850;pointer-events:none}.project-tooltip[hidden]{display:none}
  `;
  const html = `<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${fileName}</title><style>${css}\n${shellCss}</style></head><body><nav class="offline-toolbar"><button type="button" data-prev>اسلاید قبل</button><span data-slide-count></span><button type="button" data-next>اسلاید بعد</button><button type="button" data-fullscreen>تمام‌صفحه</button></nav><main class="offline-deck">${deck.outerHTML}</main><script>${interactiveRuntime()}</script></body></html>`;
  const blob = new Blob([html], { type: "text/html;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `${fileName}.html`;
  anchor.click();
  URL.revokeObjectURL(url);
}
