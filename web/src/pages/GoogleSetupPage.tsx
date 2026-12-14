// One-time Google Calendar OAuth setup for the app running on this machine (was /static/google-setup.html).
import { useState } from "react";
import { Shell } from "../layout/Shell";
import { ClientFileUpload, REDIRECT } from "./ClientSetup";

export function GoogleSetupPage() {
  const [saved, setSaved] = useState(false);
  return (
    <Shell active="/connections" className="connections-shell">
      <section className="connections-panel">
        <header className="connections-topbar"><a href="/connections" className="back-link">← Trình kết nối</a><span>Không gian cá nhân</span></header>
        <div className="connections-content google-setup">
          <div className="connections-heading"><div>
            <p className="section-label">THIẾT LẬP MỘT LẦN</p><h1>Kết nối Google Calendar</h1>
            <p>Các sự kiện được gửi vào lịch chính của tài khoản bạn cấp quyền.</p>
          </div></div>
          <ol>
            <li>Mở <a href="https://console.cloud.google.com/" target="_blank" rel="noopener noreferrer">Google Cloud Console</a>, tạo hoặc chọn dự án rồi bật <b>Google Calendar API</b>.</li>
            <li>Trong <b>Google Auth Platform</b>, cấu hình màn hình đồng ý (tài khoản Gmail cá nhân chọn loại <b>External</b>). Sau đó mở mục <b>Audience</b> → <b>Test users</b> → <b>Add users</b> và thêm email Google bạn sẽ kết nối. <b>Chủ dự án cũng phải tự thêm mình</b>: khi ứng dụng ở chế độ Testing, Google chặn mọi tài khoản không có trong danh sách này với lỗi <i>403 access_denied</i> (“chưa hoàn tất quy trình xác minh của Google”). Lúc đăng nhập, màn hình “Google chưa xác minh ứng dụng này” là bình thường: bấm <b>Tiếp tục</b>.</li>
            <li>Tạo OAuth client loại <b>Web application</b> và thêm chính xác Authorized redirect URI: <pre>{REDIRECT.google}</pre></li>
            <li>Bấm <b>Download JSON</b> trên trang client đó, rồi chọn tệp vừa tải ở đây. Ứng dụng kiểm tra tệp và lưu mã hóa trên máy; bạn không cần chép tệp vào thư mục nào. Không dán client secret hay mật khẩu Google vào chat.
              <ClientFileUpload endpoint="/v1/google/client" onSaved={() => setSaved(true)} />
              {saved && <a className="chat-action" href="/connections">Mở Trình kết nối</a>}</li>
            <li>Vào <a href="/connections">Trình kết nối</a> và bấm <b>Kết nối</b> ở Google Calendar. Nếu mở bằng trình duyệt, dùng địa chỉ <b>http://127.0.0.1:8000</b> (không dùng localhost: Google chỉ trả về địa chỉ này).</li>
            <li>Từ đó, khi bạn nhờ tạo lịch Google trong chat và bấm xác nhận, sự kiện được gửi lên Google. Bật thông báo của Google Calendar trên các thiết bị bạn muốn nhận nhắc.</li>
          </ol>
          <p>Gửi lại cùng lịch sẽ cập nhật đúng sự kiện do ứng dụng đã tạo. Sửa trên Google chưa đồng bộ ngược về máy. Xóa lịch Google trong chat luôn hiện danh sách và chờ bạn xác nhận.</p>
          <p>Ngắt kết nối xóa phiên OAuth lưu trên máy và giữ nguyên lịch đã gửi. Bạn có thể thu hồi quyền tại <a href="https://myaccount.google.com/connections" target="_blank" rel="noopener noreferrer">các kết nối tài khoản Google</a>.</p>
          <p className="muted">Trên Windows, phiên OAuth được mã hóa bằng DPAPI theo tài khoản Windows hiện tại. Ở chế độ Testing, Google cho refresh token hết hạn sau 7 ngày nên bạn sẽ phải kết nối lại hằng tuần; muốn tránh, bấm <b>Publish app</b> trong mục Audience (dùng cá nhân không cần Google xác minh). Đổi cổng chạy cần cập nhật redirect URI trong mã và trong cấu hình Google.</p>
        </div>
      </section>
    </Shell>
  );
}
