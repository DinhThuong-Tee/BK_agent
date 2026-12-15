import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ConnectionsPage } from "./ConnectionsPage";

function server(routes: Record<string, unknown>) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    calls.push({ url, init });
    const key = `${init?.method ?? "GET"} ${url}`;
    return key in routes ? new Response(JSON.stringify(routes[key]), { status: 200 })
      : new Response('{"detail": "Không có"}', { status: 404 });
  });
  return calls;
}

const assign = vi.fn();
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); assign.mockReset(); });
const stubLocation = (search = "") => vi.stubGlobal("location", { ...window.location, search, pathname: "/connections", assign });

describe("ConnectionsPage", () => {
  it("shows connected services first and everything under Khám phá", async () => {
    stubLocation();
    server({ "GET /v1/google/status?check=true": { configured: true, connected: true }, "GET /v1/telegram/status": { connected: false },
             "GET /v1/student-requests/mail/status?check=true": { enabled: false, providers: [] } });
    render(<ConnectionsPage />);
    expect(await screen.findByText("Google Calendar")).toBeTruthy();
    expect(screen.queryByText("Telegram")).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: "Khám phá" }));
    expect(screen.getByText("Telegram")).toBeTruthy();
    expect(screen.getByRole("tabpanel")).toBeTruthy();
  });

  it("lists the mailboxes when sending is on (K3) and connects through OAuth", async () => {
    stubLocation();
    const calls = server({
      "GET /v1/google/status?check=true": { configured: true, connected: false }, "GET /v1/telegram/status": { connected: false },
      "GET /v1/student-requests/mail/status?check=true": { enabled: true, providers: [
        { id: "gmail", label: "Gmail", configured: true, connected: false, account: "" }] },
      "POST /v1/student-requests/mail/gmail/connect": { url: "https://login.example/authorize" },
    });
    render(<ConnectionsPage />);
    fireEvent.click(await screen.findByRole("tab", { name: "Khám phá" }));
    const row = screen.getByText("Gmail").closest("article")!;
    fireEvent.click(row.querySelector("button")!);
    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://login.example/authorize"));
    expect(calls.some(call => call.url === "/v1/student-requests/mail/gmail/connect")).toBe(true);
  });

  it("sends an unconfigured Google to the setup guide", async () => {
    stubLocation();
    server({ "GET /v1/google/status?check=true": { configured: false, connected: false }, "GET /v1/telegram/status": { connected: false },
             "GET /v1/student-requests/mail/status?check=true": { enabled: false, providers: [] } });
    render(<ConnectionsPage />);
    fireEvent.click(await screen.findByRole("tab", { name: "Khám phá" }));
    fireEvent.click(screen.getByRole("button", { name: "Kết nối Google Calendar" }));
    expect(assign).toHaveBeenCalledWith("/connections/google");
  });

  it("reports the OAuth result carried back in the query string", async () => {
    stubLocation("?google=connected");
    vi.spyOn(window.history, "replaceState").mockImplementation(() => {});
    server({ "GET /v1/google/status?check=true": { configured: true, connected: true }, "GET /v1/telegram/status": { connected: false },
             "GET /v1/student-requests/mail/status?check=true": { enabled: false, providers: [] } });
    render(<ConnectionsPage />);
    expect(await screen.findByText("Google Calendar: Đã kết nối.")).toBeTruthy();
  });

  it("keeps an expired Google session under Của bạn with Kết nối lại and Gỡ", async () => {
    stubLocation();
    const calls = server({
      "GET /v1/google/status?check=true": { configured: true, connected: false, expired: true },
      "GET /v1/telegram/status": { connected: false },
      "GET /v1/student-requests/mail/status?check=true": { enabled: false, providers: [] },
      "POST /v1/google/connect": { url: "https://accounts.example/authorize" },
    });
    render(<ConnectionsPage />);
    expect(await screen.findByText("Hết phiên đăng nhập")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Của bạn" }).getAttribute("aria-selected")).toBe("true");
    fireEvent.click(screen.getByRole("button", { name: "Kết nối lại Google Calendar" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://accounts.example/authorize"));
    expect(calls.some(call => call.url === "/v1/google/disconnect")).toBe(false);
  });

  it("removes an expired mailbox from Của bạn with Gỡ", async () => {
    stubLocation();
    const calls = server({
      "GET /v1/google/status?check=true": { configured: true, connected: false },
      "GET /v1/telegram/status": { connected: false },
      "GET /v1/student-requests/mail/status?check=true": { enabled: true, providers: [
        { id: "gmail", label: "Gmail", configured: true, connected: false, expired: true, account: "" }] },
      "POST /v1/student-requests/mail/gmail/disconnect": { connected: false },
    });
    render(<ConnectionsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Gỡ Gmail" }));
    fireEvent.click(within(await screen.findByRole("dialog", { name: "Gỡ kết nối?" })).getByRole("button", { name: "Gỡ" }));
    await waitFor(() => expect(screen.getByText("Đã gỡ Gmail.")).toBeTruthy());
    expect(calls.some(call => call.url === "/v1/student-requests/mail/gmail/disconnect")).toBe(true);
  });
});
