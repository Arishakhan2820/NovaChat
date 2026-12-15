import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

/**
 * Model output is UNTRUSTED. react-markdown builds React elements (never raw HTML), and on top of that:
 *  - skipHtml drops any HTML tags the model writes,
 *  - javascript:/data: links are removed by react-markdown's default URL filter,
 *  - links open in a new tab without leaking the page (noopener noreferrer),
 *  - images are not rendered at all (a remote image URL could be used to track the reader).
 */
const components: Components = {
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noopener noreferrer nofollow">
      {children}
    </a>
  ),
  img: () => null,
};

export function MarkdownContent({ text }: { text: string }) {
  return (
    <div className="prose-nova">
      <ReactMarkdown skipHtml components={components} remarkPlugins={[remarkGfm]}>
        {text}
      </ReactMarkdown>
    </div>
  );
}
