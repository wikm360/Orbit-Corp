import type { Root } from "hast";
import ReactMarkdown from "react-markdown";
import rehypeRaw from "rehype-raw";
import rehypeSanitize, { defaultSchema } from "rehype-sanitize";
import remarkGfm from "remark-gfm";
import { visit } from "unist-util-visit";

// The LLM sometimes wraps supplementary content in raw <details>/<summary>
// HTML (not just markdown), so raw HTML needs to be parsed (rehypeRaw) and
// then sanitized (rehypeSanitize) rather than escaped or dropped.
const schema = {
  ...defaultSchema,
  tagNames: [...(defaultSchema.tagNames ?? []), "details", "summary"],
};

// The model never emits the `open` attribute, so every <details> renders
// collapsed by default (native HTML behavior) - requiring an extra click to
// see content that's often the actual answer. Force them all open instead.
function rehypeForceDetailsOpen() {
  return (tree: Root) => {
    visit(tree, "element", (node) => {
      if (node.tagName === "details") {
        node.properties.open = true;
      }
    });
  };
}

// The typography plugin's default greys are tuned for light pages: bold, quotes, list markers and
// table text came out dark-on-dark. Every prose colour is bound to the app tokens instead.
const PROSE_CLASSES = [
  "prose prose-sm max-w-none break-words prose-headings:mt-3 prose-headings:mb-1 prose-p:my-1 prose-table:my-2",
  "[--tw-prose-body:var(--text-primary)] [--tw-prose-headings:var(--text-primary)] [--tw-prose-lead:var(--text-secondary)]",
  "[--tw-prose-bold:var(--text-primary)] [--tw-prose-links:var(--accent-hover)] [--tw-prose-bullets:var(--text-muted)]",
  "[--tw-prose-counters:var(--text-muted)] [--tw-prose-quotes:var(--text-secondary)] [--tw-prose-quote-borders:var(--border-strong)]",
  "[--tw-prose-captions:var(--text-muted)] [--tw-prose-code:var(--accent-hover)] [--tw-prose-hr:var(--divider)]",
  "[--tw-prose-th-borders:var(--border-soft)] [--tw-prose-td-borders:var(--divider)]",
].join(" ");

export function Markdown({ content }: { content: string }) {
  return (
    <div className={PROSE_CLASSES}>
      <div className="overflow-x-auto">
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          rehypePlugins={[rehypeRaw, [rehypeSanitize, schema], rehypeForceDetailsOpen]}
        >
          {content}
        </ReactMarkdown>
      </div>
    </div>
  );
}
