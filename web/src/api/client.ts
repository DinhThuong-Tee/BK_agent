// The one HTTP helper of the web client. Checks the status before reading the body and turns every failure into
// a Vietnamese message (the old pages showed "Failed to fetch", a JSON SyntaxError or the backend's English text).

export class ApiError extends Error {
  /** ``detail``: the server's own words when they were replaced by ours, for «Sao chép chi tiết lỗi». */
  constructor(message: string, readonly status: number, readonly detail?: string) {
    super(message);
  }
}

export const NETWORK = "Không kết nối được tới BK-Agent trên máy. Kiểm tra ứng dụng còn chạy rồi thử lại.";
const BY_STATUS: Record<number, string> = {
  404: "Không tìm thấy dữ liệu phù hợp.",
  409: "Dữ liệu đã thay đổi hoặc đang được xử lý ở nơi khác. Hãy tải lại rồi thử lại.",
  413: "Tệp hoặc nội dung quá lớn.",
  415: "Định dạng không được hỗ trợ.",
  422: "Thông tin gửi đi chưa hợp lệ. Hãy kiểm tra lại các trường.",
  429: "Bạn thao tác quá nhanh. Hãy chờ một lát rồi thử lại.",
};
const SERVER = "Ứng dụng gặp lỗi khi xử lý. Hãy thử lại; nếu vẫn lỗi, đóng rồi mở lại BK-Agent.";
// Backend details written in English are replaced; Vietnamese ones are shown as they are.
const ENGLISH = /^[\x20-\x7E]+$/;

export function messageFor(status: number, detail: unknown): string {
  if (typeof detail === "string" && detail.trim() && !ENGLISH.test(detail)) return detail;
  return BY_STATUS[status] ?? (status >= 500 ? SERVER : "Yêu cầu chưa thực hiện được. Hãy thử lại.");
}

/** An ApiError for a failed answer: the sentence to show, and the server's own words when that sentence hides them. */
export function apiError(status: number, detail: unknown): ApiError {
  const message = messageFor(status, detail);
  return new ApiError(message, status, typeof detail === "string" && detail.trim() && detail !== message ? detail.trim() : undefined);
}

/** The same call for an answer that is a file, not JSON (``json`` gives a string body: its type is set here). */
export async function apiBytes(path: string, init: RequestInit = {}): Promise<Uint8Array> {
  let response: Response;
  try {
    response = await fetch(path, { ...init, headers: { "Content-Type": "application/json" } });
  } catch {
    throw new ApiError(NETWORK, 0);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => undefined) as { detail?: unknown } | undefined;
    throw apiError(response.status, body?.detail);
  }
  return new Uint8Array(await response.arrayBuffer());
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body !== undefined && typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let response: Response;
  try {
    response = await fetch(path, { ...init, headers });
  } catch {
    throw new ApiError(NETWORK, 0);
  }
  const text = await response.text();
  let body: unknown = undefined;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = undefined;
    }
  }
  if (!response.ok) {
    const detail = body && typeof body === "object" && "detail" in body ? (body as { detail: unknown }).detail : undefined;
    throw apiError(response.status, detail);
  }
  return body as T;
}

export const json = (value: unknown): RequestInit => ({ method: "POST", body: JSON.stringify(value) });
