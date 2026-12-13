import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { UploadButton } from "./UploadButton";

function setup(overrides: Partial<Parameters<typeof UploadButton>[0]["documents"]> = {}) {
  const documents = { upload: vi.fn().mockResolvedValue(true), uploading: false, uploadError: null, clearUploadError: vi.fn(), ...overrides };
  render(<UploadButton documents={documents} />);
  return documents;
}

describe("UploadButton", () => {
  it("only offers PDF files in the file picker", () => {
    setup();
    expect(screen.getByLabelText("Choose a PDF file")).toHaveAttribute("accept", "application/pdf,.pdf");
  });

  it("hands the chosen file to the upload function", async () => {
    const documents = setup();
    const pdf = new File(["%PDF-1.4"], "notes.pdf", { type: "application/pdf" });
    await userEvent.upload(screen.getByLabelText("Choose a PDF file"), pdf);
    expect(documents.upload).toHaveBeenCalledWith(pdf);
  });

  it("shows progress while uploading", () => {
    setup({ uploading: true });
    expect(screen.getByRole("button", { name: /Reading your PDF/ })).toBeDisabled();
    expect(screen.getByText(/can take a little while/)).toBeInTheDocument();
  });

  it("shows an error and lets the user dismiss it", async () => {
    const documents = setup({ uploadError: "That file is too large. The limit is 5 MB." });
    expect(screen.getByRole("alert")).toHaveTextContent("too large");
    await userEvent.click(screen.getByRole("button", { name: "Dismiss message" }));
    expect(documents.clearUploadError).toHaveBeenCalled();
  });
});
