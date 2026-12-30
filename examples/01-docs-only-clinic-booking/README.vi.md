# Ví dụ 01: dự án mới chỉ có tài liệu

[English](README.md) · [Tiếng Việt](README.vi.md) · [Mọi ví dụ](../README.vi.md)

Một phòng khám nhỏ muốn đặt lịch trực tuyến. Chưa có code, chỉ có tài liệu yêu cầu và biên bản buổi họp khởi động
([input/docs/](input/docs/)). Người duyệt là Sam Lee.

## 1. Xem trước

```bash
python3 tools/cpk/cpk_init.py start --target clinic-booking --preview
```

`start` không thấy code nên chọn luồng chỉ có tài liệu. Nó chuyển hai tài liệu vào `kb/sources/`, hỏi Claude về tri
thức và tech stack, và không ghi gì khác. Nội dung in ra: [start-console.txt](output/start-console.txt). Những điểm cần để ý:

- **Rút được 11 mục, 10 mục có nguồn.** Mục "Online payment" trích một câu không có trong tài liệu yêu cầu, nên bị đánh
  dấu không nguồn. Nó vào `OPEN.md` thành câu hỏi và không bao giờ vào kế hoạch.
- **2 câu hỏi mở** từ biên bản họp (cho chọn bác sĩ hay chỉ chọn giờ; dùng nhà cung cấp SMS nào).
- **Stack đề xuất từ tri thức:** Python trong `backend/` vì dữ liệu bệnh nhân phải nằm trong cơ sở dữ liệu của phòng
  khám (CON-001), TypeScript + React trong `frontend/` vì trang phải dùng được trên điện thoại (CON-002). Mỗi lý do trỏ
  tới mã tri thức mà nó dựa vào.
- **Gói:** token và security mặc định, thêm privacy và accessibility vì có dữ liệu bệnh nhân và trang trên điện thoại.

Muốn đổi stack trước khi áp dụng: `--stack "python:api,typescript-react:web"`.

## 2. Áp dụng

```bash
python3 tools/cpk/cpk_init.py start --target clinic-booking --yes --approver "Sam Lee"
```

Lệnh dùng lại câu trả lời của lần xem trước (không gọi Claude lần nữa cho phần đó), rồi:

| Bước | Kết quả | Xem |
|---|---|---|
| Tri thức | `kb/knowledge.json` và các trang đọc được, mỗi mục kèm câu trích và nguồn | [summary](output/kb/summary.md), [requirements](output/kb/requirements.md), [constraints](output/kb/constraints.md), [glossary](output/kb/glossary.md), [decisions](output/kb/decisions-in-sources.md) |
| Code nền | 4 file trong `backend/`, 8 file trong `frontend/`, tên dự án đã điền; mỗi phần qua được lệnh kiểm của stack | [backend/pyproject.toml](output/backend/pyproject.toml), [core.py](output/backend/src/clinic_booking/core.py), [App.tsx](output/frontend/src/App.tsx) |
| Kit | luật, vai, agent, gate, hook, CI: tổng 197 file | [CLAUDE.md](output/CLAUDE.example.md), [roles.yaml](output/dot-claude/roles.yaml), [luật riêng](output/dot-claude/rules/project/00-project.md), [mọi file](output/files-created.txt) |
| Kế hoạch | 2 mốc, task nào phủ yêu cầu nào, yêu cầu nào chưa có task (REQ-006) | [PLAN.md](output/PLAN.md) |
| Task nháp | T001–T004 theo khung COMPACT_V3, mỗi task trỏ mã tri thức, trạng thái `draft` | [T001](output/tasks/T001-slot-model-and-free-slot-api.md), [T002](output/tasks/T002-booking-api.md), [T003](output/tasks/T003-booking-page.md), [T004](output/tasks/T004-front-desk-day-view.md) |
| Câu hỏi | câu hỏi về tri thức, mục không nguồn và câu hỏi của kế hoạch trong một danh sách | [OPEN.md](output/OPEN.md) |

Bước kiểm kế hoạch bắt được một lỗi: T004 (người làm `frontend-react`) liệt kê cả `backend/src/`, là chỗ vai đó không
được sửa. Task brief giữ nguyên như Claude viết, cảnh báo nằm ở mục "Corrected by the script" trong `PLAN.md`; người
duyệt sửa brief (hoặc tách task) trước khi duyệt.

## 3. Sam làm gì tiếp

1. Đọc [kb/summary.md](output/kb/summary.md), trả lời bốn dòng trong [OPEN.md](output/OPEN.md), duyệt các mục tri thức
   đúng: `python tools/koa/koa.py approve REQ-001 REQ-002 REQ-004 CON-001 CON-002 --by "Sam Lee"`.
2. Sửa phạm vi của T004, rồi đổi `status: approved` ở T001.
3. Cài gói của code nền (`pip install -e ".[dev]"` trong `backend/`, `npm install` trong `frontend/`) rồi chạy
   `bash gates/run_gates.sh --quick`.
4. `python tools/orchestrator/run_task.py T001`.
