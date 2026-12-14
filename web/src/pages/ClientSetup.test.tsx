import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ClientFileUpload, readClientFile } from "./ClientSetup";
import { ConnectionsPage } from "./ConnectionsPage";

function server(routes: Record<string, unknown>) {
  const calls: { url: string; body?: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    calls.push({ url, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    const key = `${init?.method ?? "GET"} ${url}`;
    return key in routes ? new Response(JSON.stringify(routes[key]), { status: 200 })
      : new Response('{"detail": "Client này chưa có Authorized redirect URI."}', { status: 400 });
  });
  return calls;
}

const CLIENT = { web: { client_id: "1-a.apps.googleusercontent.com", client_secret: "s", redirect_uris: ["x"] } };
const jsonFile = (text: string) => new File([text], "client_secret_1-a.json", { type: "application/json" });

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("readClientFile", () => {
  it("parses the downloaded JSON and refuses other files in Vietnamese", async () => {
    expect(await readClientFile(jsonFile(JSON.stringify(CLIENT)))).toEqual(CLIENT);
    await expect(readClientFile(jsonFile("<html>"))).rejects.toThrow(/không phải JSON/);
    await expect(readClientFile(jsonFile("x".repeat(100_001)))).rejects.toThrow(/quá lớn/);
  });
});

describe("ClientFileUpload", () => {
  it("sends the chosen file's content and shows the server's answer", async () => {
    const calls = server({ "POST /v1/google/client": { configured: true, message: "Đã lưu cấu hình Google trên máy." } });
    const saved = vi.fn();
    render(<ClientFileUpload endpoint="/v1/google/client" onSaved={saved} />);
    fireEvent.change(screen.getByLabelText("Chọn tệp JSON của OAuth client"),
                     { target: { files: [jsonFile(JSON.stringify(CLIENT))] } });
    expect(await screen.findByText("Đã lưu cấu hình Google trên máy.")).toBeTruthy();
    expect(calls[0]).toEqual({ url: "/v1/google/client", body: { config: CLIENT } });
    expect(saved).toHaveBeenCalledWith("Đã lưu cấu hình Google trên máy.");
  });

  it("shows what to fix when the server refuses the file", async () => {
    server({});
    const saved = vi.fn();
    render(<ClientFileUpload endpoint="/v1/google/client" onSaved={saved} />);
    fireEvent.change(screen.getByLabelText("Chọn tệp JSON của OAuth client"),
                     { target: { files: [jsonFile(JSON.stringify(CLIENT))] } });
    expect(await screen.findByText(/chưa có Authorized redirect URI/)).toBeTruthy();
    expect(saved).not.toHaveBeenCalled();
  });
});

describe("ConnectionsPage mailbox setup", () => {
  it("opens the setup box for a mailbox that is not set up, then reloads the list", async () => {
    vi.stubGlobal("location", { ...window.location, search: "", pathname: "/connections", assign: vi.fn() });
    const calls = server({
      "GET /v1/google/status?check=true": { configured: true, connected: false }, "GET /v1/telegram/status": { connected: false },
      "GET /v1/student-requests/mail/status?check=true": { enabled: true, providers: [
        { id: "gmail", label: "Gmail", configured: false, connected: false, account: "" }] },
      "POST /v1/student-requests/mail/gmail/client": { configured: true, message: "Đã lưu cấu hình Gmail trên máy." },
    });
    render(<ConnectionsPage />);
    fireEvent.click(await screen.findByRole("tab", { name: "Khám phá" }));
    fireEvent.click(screen.getByRole("button", { name: "Kết nối Gmail" }));
    expect(screen.getByRole("region", { name: "Thiết lập Gmail" })).toBeTruthy();
    expect(screen.getByText("http://127.0.0.1:8000/v1/student-requests/mail/gmail/callback")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Chọn tệp JSON của OAuth client"),
                     { target: { files: [jsonFile(JSON.stringify(CLIENT))] } });
    expect(await screen.findByText("Đã lưu cấu hình Gmail trên máy.")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Thiết lập Gmail" })).toBeNull();
    await waitFor(() => expect(calls.filter(call => call.url === "/v1/student-requests/mail/status?check=true").length).toBe(2));
  });
});
