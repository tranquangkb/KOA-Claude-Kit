# Ví dụ 02: dự án đã có code và tài liệu

[English](README.md) · [Tiếng Việt](README.vi.md) · [Mọi ví dụ](../README.vi.md)

Một kho hàng nhỏ đã có gói Python quản lý tồn kho, kèm test, README và một trang quy tắc nghiệp vụ ([input/](input/)).
Repo còn có file `.env` chứa mật khẩu cơ sở dữ liệu, như nhiều repo khác. Người duyệt là Sam Lee.

## 1. Xem trước

```bash
python3 tools/cpk/cpk_init.py start --target inventory-api --preview
```

`start` thấy code Python nên chọn luồng dự án đã có code. Nội dung in ra: [start-console.txt](output/start-console.txt).
Những điểm cần để ý:

- **Tri thức từ tài liệu và code.** Quy tắc "tồn kho không bao giờ dưới 0" trỏ cả tới quy tắc nghiệp vụ lẫn dòng
  `raise OutOfStock(item.sku)` trong `src/inventory/stock.py`; bản thân module `stock.py` thành MOD-001.
- **Hai nguồn mâu thuẫn.** Quy tắc nói hệ thống tạo yêu cầu đặt hàng lại; code chỉ trả về một cờ. Kit không chọn bên
  nào: mâu thuẫn vào `OPEN.md` cho người duyệt quyết.
- **File `.env` không bao giờ là nguồn.** Claude không được phép đọc nó, và mục duy nhất trỏ tới nó ("Database password")
  mất nguồn đó rồi thành mục không nguồn. Mật khẩu không xuất hiện trong bất kỳ file nào Kit viết ra.
- **Lệnh chỉ lấy từ repo.** `pytest -q` được giữ; `make deploy` bị loại vì repo không có Makefile.

## 2. Áp dụng, kèm kế hoạch

```bash
python3 tools/cpk/cpk_init.py start --target inventory-api --yes --plan --approver "Sam Lee"
```

| Bước | Kết quả | Xem |
|---|---|---|
| Code của bạn | không bị đụng: `git diff` trống sau khi chạy | |
| Tri thức | yêu cầu, ràng buộc và bản đồ code, mỗi mục kèm câu trích | [summary](output/kb/summary.md), [requirements](output/kb/requirements.md), [constraints](output/kb/constraints.md), [code map](output/kb/code-map.md) |
| Kit | luật, vai, agent, gate, hook, CI: 176 file | [CLAUDE.md](output/CLAUDE.example.md), [roles.yaml](output/dot-claude/roles.yaml), [mọi file](output/files-created.txt) |
| `.gitignore` của bạn | không bị ghi đè; các dòng của Kit được đề xuất bên cạnh trong `.gitignore.cpk-new` để gộp tay | [gitignore.cpk-new](output/gitignore.cpk-new) |
| Kế hoạch | 1 mốc: làm code khớp với quy tắc đã ghi | [PLAN.md](output/PLAN.md) |
| Task nháp | T001 tạo yêu cầu đặt hàng lại như quy tắc đòi; T002 chỉ cho quản lý chỉnh tồn kho bằng tay | [T001](output/tasks/T001-create-reorder-requests.md), [T002](output/tasks/T002-manager-only-manual-adjustment.md) |
| Câu hỏi | mâu thuẫn, ai được tính là quản lý, mục không nguồn | [OPEN.md](output/OPEN.md) |

Không có `--plan` thì dự án đã có code chỉ nhận tri thức và Kit, chưa có kế hoạch; chạy `start --plan` lúc nào cũng được.

## 3. Sam làm gì tiếp

1. Quyết mâu thuẫn trong [OPEN.md](output/OPEN.md) (hệ thống có tạo yêu cầu đặt hàng lại không?) và ghi vào
   `DECISIONS.md`; trả lời ai được tính là quản lý.
2. Duyệt các mục tri thức đúng: `python tools/koa/koa.py approve CON-001 REQ-001 REQ-002 MOD-001 --by "Sam Lee"`.
3. Gộp `.gitignore.cpk-new` vào `.gitignore`, rồi xóa file `.cpk-new`.
4. Cài gói để test import được (`pip install -e ".[dev]"`), rồi `bash gates/run_gates.sh --quick`.
5. Duyệt T001 và chạy: `python tools/orchestrator/run_task.py T001`.
