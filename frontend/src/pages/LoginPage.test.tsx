import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../services/http";
import LoginPage from "./LoginPage";

const login = vi.fn();
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ login }) }));

function renderLogin() {
  return render(
    <MemoryRouter initialEntries={["/login"]}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/" element={<p>Home page</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  login.mockClear();
});

describe("LoginPage", () => {
  it("shows the updated authentication form and NovaChat identity", () => {
    renderLogin();
    expect(screen.getByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(screen.getByLabelText("NovaChat")).toBeInTheDocument();
    expect(screen.getByText("Private by design")).toBeInTheDocument();
  });

  it("asks for missing fields instead of calling the server", async () => {
    renderLogin();
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    expect(screen.getByText("Please enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText("Please enter your password.")).toBeInTheDocument();
    expect(login).not.toHaveBeenCalled();
  });

  it("logs in and goes to the app", async () => {
    login.mockResolvedValue(undefined);
    renderLogin();
    await userEvent.type(screen.getByLabelText("Email"), "  alice@example.com ");
    await userEvent.type(screen.getByLabelText("Password"), "Str0ngPassw0rd");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(login).toHaveBeenCalledWith("alice@example.com", "Str0ngPassw0rd");
    expect(await screen.findByText("Home page")).toBeInTheDocument();
  });

  it("shows the server's message when login fails", async () => {
    login.mockImplementation(async () => { throw new ApiError("Invalid email or password", 401); });
    renderLogin();
    await userEvent.type(screen.getByLabelText("Email"), "alice@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong-password1");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password");
    expect(screen.queryByText("Home page")).not.toBeInTheDocument();
  });

  it("can show and hide the password", async () => {
    renderLogin();
    const input = screen.getByLabelText("Password");
    expect(input).toHaveAttribute("type", "password");
    await userEvent.click(screen.getByRole("button", { name: "Show password" }));
    expect(input).toHaveAttribute("type", "text");
    await userEvent.click(screen.getByRole("button", { name: "Hide password" }));
    expect(input).toHaveAttribute("type", "password");
  });
});
