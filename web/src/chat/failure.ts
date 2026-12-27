// What to tell the student after a turn that failed: the tail of the error message and whether the same request is
// worth sending again, by the kind of error. Sending it again is safe: the server keeps the answer under the request_id.
import { ApiError } from "../api/client";

export type Failure = {
  text: string;
  /** «Thử lại» would help: false when the server refused what was asked, which it would again. */
  retry: boolean;
  /** For «Sao chép chi tiết lỗi»: only for failures of the app itself. */
  report?: string;
};

export function failureOf(error: Error, requestId: string, now = new Date()): Failure {
  const status = error instanceof ApiError ? error.status : -1;
  const detail = error instanceof ApiError ? error.detail : undefined;
  if (status === 409) return { text: `${error.message} Đợi vài giây rồi bấm «Thử lại», hoặc nhắn “tiếp tục” để kiểm tra.`, retry: true };
  if ([400, 413, 415, 422].includes(status)) return { text: `${error.message} Hãy sửa câu hỏi rồi gửi lại.`, retry: false };
  if (status > 0 && status < 500) return { text: error.message, retry: true };
  return {
    text: `${error.message} Thử lại không làm việc nào hai lần.`, retry: true,
    report: [`Lỗi BK-Agent: ${error.message}`, `Lúc: ${now.toISOString()}`,
             status > 0 ? `Mã HTTP: ${status}` : "Mất kết nối, không có mã HTTP", `request_id: ${requestId}`,
             detail && `Chi tiết: ${detail}`].filter(Boolean).join("\n"),
  };
}
