---
id: connections
name: Kết nối dịch vụ
description: |
  Mở thẻ quản lý kết nối Google Calendar, Telegram và hộp thư Gmail/Outlook; kết nối hay ngắt kết nối làm trên thẻ hoặc trang Kết nối, qua luồng xác thực riêng, không chia sẻ mật khẩu trong chat.
  Dùng khi:
  - kết nối, ngắt kết nối hoặc kiểm tra trạng thái kết nối của app với Google Calendar, Telegram, hộp thư Gmail/Outlook: chat mở thẻ quản lý kết nối, việc kết nối hay ngắt làm trên thẻ đó
  - gửi Telegram User ID khi app đang chờ để ghép Telegram
  - hỏi app đã kết nối với dịch vụ nào chưa
  Không dùng khi:
  - đọc, tạo, xóa lịch trên Google hay Telegram → Lịch cá nhân
  - hỏi cách kết nối wifi, mạng, email trường, tài khoản Office 365, cổng QLĐT → Hỏi đáp sinh viên
  - gửi mật khẩu hoặc token trong chat: không bao giờ nhận; đăng nhập qua cửa sổ xác thực riêng
actions:
- order: 50
  text: 'google_connect: kết nối Google cho app. telegram_pair: chỉ khi đang chờ ID và người dùng cung cấp ID. Hỏi cách kết nối wifi/mạng/tài khoản của Trường là advisory.'
---

# Kết nối dịch vụ

Mở thẻ quản lý kết nối Google Calendar, Telegram và hộp thư Gmail (gửi qua Outlook đã bỏ); kết nối hay ngắt kết nối làm trên thẻ hoặc trang Kết nối, qua luồng xác thực riêng, không chia sẻ mật khẩu trong chat.

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill: dòng đầu là câu tóm tắt, rồi tới «Dùng khi» và «Không dùng khi»; cả đoạn đi vào prompt hiểu ý định (khối "Các skill").
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Route từ khóa hoặc action mở bước kết nối Google/Telegram.
2. Đăng nhập Google/mail hoàn tất trong trình duyệt hệ thống.

## Action và tool

- Action `google_connect` → `TaskAgent.google_connect`
- Action `telegram_pair` → `TaskAgent.telegram_pair`
- Route từ khóa (thứ tự 10), chạy trước mô hình hiểu ý định
- Tool của vòng agent (chỉ khi bật `AGENT_MAIN_PATH`, `app/skill_runtime/connections/agent_tools.py`): `open_connections` mở đúng thẻ mà
  route từ khóa mở (Kết nối, hoặc hộp thư); tool không kết nối hay ngắt gì, sinh viên tự bấm trên thẻ

## Code (`app/skill_runtime/connections/`)

Việc của từng tệp ghi ở docstring đầu tệp.

- `agent_tools.py`
- `google_calendar.py`
- `routing.py`
- `skill.py`
