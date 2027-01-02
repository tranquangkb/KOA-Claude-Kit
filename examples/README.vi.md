# Ví dụ

[English](README.md) · [Tiếng Việt](README.vi.md)

Hai dự án chạy qua `cpk_init.py start`, kèm các file Kit đã viết ra. Đọc để biết mình sẽ nhận được gì, hoặc chạy lại
trên máy của bạn.

| Ví dụ | Bạn có | Cho thấy |
|---|---|---|
| [01 Đặt lịch phòng khám](01-docs-only-clinic-booking/README.vi.md) | hai tài liệu, chưa có code | tri thức có nguồn, một mục bị loại vì không có nguồn, stack chọn từ tri thức, code nền Python và React, kế hoạch và bốn task nháp, một đường dẫn mà người làm không được sửa bị đánh dấu |
| [02 API kho hàng](02-existing-code-inventory-api/README.vi.md) | code Python, test và một tài liệu | tri thức từ code và tài liệu, một chỗ hai nguồn mâu thuẫn, file `.env` không bao giờ bị đọc, lệnh không có thật bị loại, file của bạn không bị đụng, kế hoạch khi có `--plan` |
| [03 Bốn reviewer](03-four-reviewers/README.vi.md) | dự án đã có Kit | reviewer cho test, kiến trúc, bảo mật và cách ly dữ liệu, thêm chỉ bằng cấu hình, và workflow BPMN vẽ chúng |

Ví dụ 01 và 02 có:
- `input/`: dự án trước khi cài Kit.
- `claude-answers/`: câu trả lời của Claude, viết tay cho ví dụ, đúng dạng Claude phải trả về. Script của Kit kiểm
  chúng như câu trả lời thật; ngoài phần này, không có gì trong kết quả được viết tay.
- `output/`: các file chính Kit đã viết, toàn bộ nội dung in ra màn hình (`start-console.txt`) và danh sách mọi file
  được tạo (`files-created.txt`). `CLAUDE.md` được lưu thành `CLAUDE.example.md` và `.claude/` thành `dot-claude/`, để
  Claude Code không nạp chúng như luật khi bạn làm việc với chính Kit.

## Chạy lại một ví dụ

Không cần mạng, không tốn tiền: bản chạy lại dùng câu trả lời đã ghi thay cho Claude.

```bash
bash examples/replay.sh 01-docs-only-clinic-booking /tmp/try
bash examples/replay.sh 02-existing-code-inventory-api /tmp/try2
```

Muốn chạy với Claude thật: chép một thư mục `input/` ra chỗ khác, `git init`, rồi chạy
`python3 tools/cpk/cpk_init.py start --target <thư mục> --preview`. Câu chữ của Claude sẽ khác.
