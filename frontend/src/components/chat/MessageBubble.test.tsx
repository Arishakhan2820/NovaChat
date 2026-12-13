import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Source } from "../../services/types";
import { MessageBubble } from "./MessageBubble";

const SOURCE: Source = {
  ref: 1,
  document_id: "d1",
  document_name: "solar.pdf",
  page_number: 3,
  chunk_index: 0,
  snippet: "Most solar panels last about 25 years.",
  relevance: 0.76,
};

function assistant(content: string, sources: Source[] = []) {
  return { role: "assistant" as const, content, sources };
}

describe("MessageBubble: safety", () => {
  it("shows what the user typed as plain text, never as markup", () => {
    const { container } = render(<MessageBubble message={{ role: "user", content: "<b>hi</b> <script>alert(1)</script>", sources: [] }} />);
    expect(screen.getByText("<b>hi</b> <script>alert(1)</script>")).toBeInTheDocument();
    expect(container.querySelector("b, script")).toBeNull();
  });

  it("renders markdown from the model but never raw HTML", () => {
    const { container } = render(
      <MessageBubble message={assistant('**bold** text <script>alert(1)</script><img src="x" onerror="alert(1)"><iframe src="https://evil.test"></iframe>')} />,
    );
    expect(container.querySelector("strong")).toHaveTextContent("bold");
    expect(container.querySelector("script, iframe, img:not([alt='NovaChat AI Assistant'])")).toBeNull();
    expect(container.innerHTML).not.toContain("onerror");
  });

  it("does not render markdown images (no tracking pixels from model output)", () => {
    const { container } = render(<MessageBubble message={assistant("![x](https://evil.test/pixel.png)")} />);
    expect(container.querySelector('img[src="https://evil.test/pixel.png"]')).toBeNull();
  });

  it("strips javascript: links and opens real links safely", () => {
    const { container } = render(
      <MessageBubble message={assistant("[bad](javascript:alert(1)) and [good](https://example.com/page)")} />,
    );
    const links = Array.from(container.querySelectorAll("a"));
    const bad = links.find((a) => a.textContent === "bad");
    const good = links.find((a) => a.textContent === "good");
    expect(bad?.getAttribute("href") ?? "").not.toMatch(/javascript/i);
    expect(good).toHaveAttribute("href", "https://example.com/page");
    expect(good).toHaveAttribute("target", "_blank");
    expect(good?.getAttribute("rel")).toContain("noopener");
    expect(good?.getAttribute("rel")).toContain("noreferrer");
  });
});

describe("MessageBubble: content", () => {
  it("shows the special 'not found' state", () => {
    render(<MessageBubble message={assistant("I cannot answer this from your uploaded documents. I could not find relevant information in them.")} />);
    expect(screen.getByText("Not found in your documents")).toBeInTheDocument();
    expect(screen.getByText(/upload a PDF that covers this topic/)).toBeInTheDocument();
  });

  it("lists sources collapsed by default and opens them on click", async () => {
    render(<MessageBubble message={assistant("About 25 years [1].", [SOURCE])} />);
    const toggle = screen.getByRole("button", { name: /Sources \(1\)/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("solar.pdf")).not.toBeInTheDocument();

    await userEvent.click(toggle);

    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("solar.pdf")).toBeInTheDocument();
    expect(screen.getByText(/page 3/)).toBeInTheDocument();
    expect(screen.getByText("Most solar panels last about 25 years.")).toBeInTheDocument();
    expect(screen.getByText("match 76%")).toBeInTheDocument();
  });

  it("opens the sources straight away for the newest answer", () => {
    render(<MessageBubble message={assistant("About 25 years [1].", [SOURCE])} sourcesOpen />);
    expect(screen.getByText("solar.pdf")).toBeInTheDocument();
  });

  it("limits long source text to a short preview", () => {
    const source = { ...SOURCE, snippet: "Relevant passage. ".repeat(100) };
    render(<MessageBubble message={assistant("About 25 years [1].", [source])} sourcesOpen />);

    const preview = screen.getByRole("blockquote").textContent ?? "";
    expect(preview.length).toBeLessThanOrEqual(240);
    expect(preview).toMatch(/…$/);
  });

  it("has no sources button when there are no sources", () => {
    render(<MessageBubble message={assistant("Hello")} />);
    expect(screen.queryByRole("button", { name: /Sources/ })).not.toBeInTheDocument();
  });
});
