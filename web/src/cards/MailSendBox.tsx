// "Gửi bằng tài khoản email của bạn" under an email draft. Shown only when the operator switched sending on
// (STUDENT_MAIL_SEND_ENABLED). Nothing is sent until the student presses "Xác nhận gửi" on the reviewed plan. For a
// template the server rebuilds recipient, subject and body itself; for a free message (``message``, plan 5h) it binds
// the reviewed text after checking it (one school address, no attachments). This is the only file of the web client
// that calls /mail/confirm (tests/structure/test_web_client_guard.py checks that).
import { useEffect, useRef, useState } from "react";
import { startOAuth } from "../desktop";
import { askConfirm } from "../layout/popup";
import { Select } from "../layout/Select";
import { MailSummary } from "./MailSummary";
import {
  mailAttachment, mailConfirm, mailConnect, mailDisconnect, mailPrepare, mailPrepareMessage, mailStatus,
  type MailMessage, type MailPlan, type MailReceipt, type MailStatus,
} from "../api/studentRequests";

export function MailSendBox({ templateId = "", fields = {}, message, onStatus, sessionId }: {
  templateId?: string; fields?: Record<string, string>; message?: MailMessage; onStatus: (text: string) => void;
  sessionId?: string;
}) {
  const [state, setState] = useState<MailStatus | null>(null);
  const [provider, setProvider] = useState("");
  const [plan, setPlan] = useState<MailPlan | null>(null);
  const [receipt, setReceipt] = useState<MailReceipt | null>(null);
  const [working, setWorking] = useState<"prepare" | "send" | null>(null);
  const [unlinked, setUnlinked] = useState(false);
  const files = useRef<HTMLInputElement>(null);

  useEffect(() => {
    mailStatus().then(value => {
      setState(value);
      setProvider(value.providers.find(item => item.connected)?.id ?? "");
    }).catch(() => setState(null));  // the box is optional: no status, no box
  }, []);

  if (!state?.enabled) return null;
  if (unlinked) return <div className="chat-request-send"><p>Đã ngắt kết nối. Mở lại mẫu để dùng tài khoản khác.</p></div>;
  const connected = state.providers.filter(item => item.connected);
  const fail = (error: unknown) => onStatus((error as Error).message);

  if (!connected.length) {
    const configured = state.providers.filter(item => item.configured);
    return (
      <div className="chat-request-send">
        <strong>Gửi bằng tài khoản email của bạn</strong>
        <p>{configured.length
          ? "Chưa kết nối tài khoản email. Sau khi đồng ý trên trang của Google, bạn sẽ quay lại trang chat; BK-Agent chỉ xin quyền gửi thư, không đọc hộp thư."
          : "Chưa thiết lập Gmail trên máy này."}</p>
        {!configured.length && <a className="chat-action primary" href="/connections">Thiết lập trong Trình kết nối</a>}
        {configured.map(item => (
          <button key={item.id} type="button" className={`chat-action${configured.length === 1 ? " primary" : ""}`}
                  onClick={() => mailConnect(item.id).then(result => startOAuth(result)).catch(fail)}>
            Kết nối {item.label}
          </button>
        ))}
      </div>
    );
  }

  const chosen = connected.find(item => item.id === provider) ?? connected[0];
  const { max_files: maxFiles, max_total_bytes: maxBytes } = state.limits;

  const unlink = async () => {
    if (!await askConfirm(`Ngắt ${chosen.label} (${chosen.account})? Muốn gửi thư tiếp thì phải đăng nhập lại.`,
                          { title: "Ngắt kết nối?", confirmLabel: "Ngắt kết nối", danger: true })) return;
    await mailDisconnect(chosen.id).then(() => setUnlinked(true)).catch(fail);
  };
  const prepare = async () => {
    setWorking("prepare");
    setPlan(null);
    onStatus("Đang chuẩn bị bản gửi…");
    try {
      const picked = Array.from(files.current?.files ?? []);
      if (picked.length > maxFiles) throw new Error(`Chỉ đính kèm tối đa ${maxFiles} tệp.`);
      const attachments = await Promise.all(picked.map(mailAttachment));
      if (attachments.reduce((sum, item) => sum + item.size, 0) > maxBytes) throw new Error("Tổng dung lượng tệp đính kèm quá lớn.");
      setPlan(message ? await mailPrepareMessage(message, chosen.id) : await mailPrepare(templateId, fields, chosen.id, attachments));
      onStatus("");
    } catch (error) {
      fail(error);
    } finally {
      setWorking(null);  // the button opens again after an error (the old page left it locked)
    }
  };
  const send = async (reviewed: MailPlan) => {
    setWorking("send");
    onStatus("Đang gửi…");
    try {
      setReceipt(await mailConfirm(reviewed, sessionId));
      setPlan(null);
      onStatus("");
    } catch (error) {
      // The plan is single-use and the server has taken it (docs/student_mail.md): never offer it again.
      setPlan(null);
      onStatus(`${(error as Error).message} Bản xác nhận này đã dùng; kiểm tra mục Thư đã gửi trước khi bấm «Chuẩn bị gửi» lại.`);
    } finally {
      setWorking(null);
    }
  };

  return (
    <div className="chat-request-send">
      <strong>Gửi bằng tài khoản email của bạn</strong>
      {connected.length > 1
        ? <Select className="chat-request-provider" label="Tài khoản gửi" value={chosen.id} onChange={setProvider}
                  options={connected.map(item => ({ value: item.id, label: `${item.label} · ${item.account}` }))} />
        : <p>Gửi từ: {chosen.label} · {chosen.account}</p>}
      {chosen.school_account === false &&
        <p className="chat-request-warning">Ban Đào tạo yêu cầu dùng email trường; thư gửi từ tài khoản này có thể không được xử lý.</p>}
      {receipt ? (
        <div className="chat-request-confirm">
          <p className="chat-request-receipt">
            Đã gửi lúc {receipt.sent_at} từ {receipt.from} tới {receipt.to}. Thư nằm trong mục Thư đã gửi của bạn.
          </p>
        </div>
      ) : <>
        {!message && <label className="chat-request-field">
          <span>Đính kèm ảnh đơn đã ký và ảnh thẻ sinh viên (tối đa {maxFiles} tệp JPG/PNG/PDF, tổng {(maxBytes / 1e6).toLocaleString("vi-VN")} MB)</span>
          <input ref={files} type="file" multiple accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf" />
        </label>}
        <button type="button" className={`chat-action${plan ? "" : " primary"}`} disabled={working !== null} onClick={prepare}>Chuẩn bị gửi</button>
        {plan && (
          <div className="chat-request-confirm">
            <MailSummary from={`${plan.from} · ${plan.provider}`} to={plan.to} subject={plan.subject} body={plan.body}
                         attachments={plan.attachments} />
            <pre className="chat-request-body">{plan.body}</pre>
            <p className="chat-request-notice">
              {plan.summary}. Bản xác nhận dùng một lần, hết hạn sau {Math.round(plan.expires_in / 60)} phút.{plan.warning ? ` ${plan.warning}` : ""}
            </p>
            <button type="button" className="chat-action primary chat-request-send-button" disabled={working !== null}
                    onClick={() => send(plan)}>Xác nhận gửi tới {plan.to}</button>
            <button type="button" className="chat-action" disabled={working !== null}
                    onClick={() => { setPlan(null); onStatus("Đã hủy; thư chưa được gửi."); }}>Hủy</button>
          </div>
        )}
      </>}
      <button type="button" className="chat-action chat-request-unlink" disabled={working !== null} onClick={() => void unlink()}>
        Ngắt kết nối {chosen.label}
      </button>
    </div>
  );
}
