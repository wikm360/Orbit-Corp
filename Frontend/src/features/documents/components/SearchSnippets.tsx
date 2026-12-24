import { toFaDigits } from "@/shared/lib/utils";
import { highlightParts } from "../lib/searchHighlight";
import type { SearchSnippet } from "../types";

/** Matching passages of one document; clicking one opens the document on that page. */
export function SearchSnippets({ snippets, onOpen }: { snippets: SearchSnippet[]; onOpen: (page: number | null) => void }) {
  if (snippets.length === 0) return null;
  return <ul className="mt-1.5 space-y-1 ps-7 font-normal" aria-label="عبارت‌های یافت‌شده">
    {snippets.map((snippet, index) => <li key={index}>
      <button
        type="button"
        onClick={() => onOpen(snippet.page)}
        title={snippet.page ? `باز کردن صفحهٔ ${toFaDigits(snippet.page)}` : "باز کردن سند"}
        className="flex w-full items-start gap-2 rounded-lg bg-gray-50 px-2.5 py-1.5 text-start text-xs leading-6 text-gray-700 hover:bg-teal-50"
      >
        {snippet.page !== null && <span className="mt-0.5 shrink-0 rounded-md bg-white px-1.5 text-[11px] leading-5 text-teal-700 ring-1 ring-teal-200">صفحهٔ {toFaDigits(snippet.page)}</span>}
        <span className="break-words"><bdi>…{highlightParts(snippet.text, snippet.highlights).map((part, i) => part.mark
          ? <mark key={i} className="rounded bg-yellow-200 px-0.5 text-gray-900">{part.text}</mark>
          : <span key={i}>{part.text}</span>)}…</bdi></span>
      </button>
    </li>)}
  </ul>;
}
