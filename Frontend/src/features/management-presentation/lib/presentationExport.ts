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
