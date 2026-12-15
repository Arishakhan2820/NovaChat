import { render, screen, within } from "@testing-library/react";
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
    const { container } = render(<MessageBubble message={{ role: "user", content: "<b>hi</b> <script>alert(1)</script>" }} />);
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

  it("renders GFM tables as semantic tables", () => {
    render(
      <MessageBubble message={assistant("| Feature | Value |\n| --- | --- |\n| Chat | Ready |")} />,
    );

    const table = screen.getByRole("table");
    expect(within(table).getByRole("columnheader", { name: "Feature" })).toBeInTheDocument();
    expect(within(table).getByRole("cell", { name: "Chat" })).toBeInTheDocument();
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
  it("keeps historical answers readable without exposing document source UI", () => {
    render(<MessageBubble message={assistant("About 25 years [1].", [SOURCE])} />);
    expect(screen.getByText("About 25 years [1].")).toBeInTheDocument();
    expect(screen.queryByText("solar.pdf")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Sources/ })).not.toBeInTheDocument();
  });
});
