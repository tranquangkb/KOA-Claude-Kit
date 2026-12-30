# Tri thức (KOA)

Cách Kit biến tài liệu và code thành tri thức có nguồn, và cách tri thức đó được duyệt, kiểm và dùng.
Lối vào: [README](../../README.vi.md). [English](../koa.md)

Logic theo KOA v3 (Knowledge Orchestration & Assurance): có thẩm quyền rồi mới làm, có nguồn rồi mới khẳng định, đổi
theo kiểu sao chép (không sửa đè), thiếu thì dừng. KOA nằm sẵn trong Kit ở `tools/koa/koa.py` (không cần Microsoft 365
hay Copilot).

## Luồng

```
tài liệu (docs/, thư mục SharePoint đã đồng bộ...)  ─┐
code (dự án đã có code)                              ─┤
                                                      ▼
tools/kb/build_kb.py   →  kb/sources/*.md  (bản Markdown, SHA-256, kb/INDEX.md)
koa.py extract         →  Claude (chỉ đọc, JSON schema) đề xuất các mục, mỗi mục kèm câu trích
koa.py write           →  tìm từng câu trích trong nguồn; thấy → candidate, không thấy → unsourced (OPEN.md)
                          kb/knowledge.json + kb/summary.md, requirements.md, constraints.md, glossary.md, ...
koa.py approve         →  người duyệt duyệt từng mục (candidate → approved)
koa.py check (GT-KB)   →  mục đã duyệt còn khớp nguồn; yêu cầu bắt buộc có task
```

`cpk_init.py start` làm sẵn ba bước đầu. Làm tay:

```bash
python tools/kb/build_kb.py --src docs
python tools/koa/koa.py extract [--code] [--lang vi]     # Claude chỉ đọc; câu trả lời lưu ở .cpk/start/knowledge.raw.json
python tools/koa/koa.py write [--code]                   # kiểm câu trích, gộp, ghi kb/ và dòng OPEN.md
python tools/koa/koa.py list [--type requirement] [--status candidate]
python tools/koa/koa.py approve REQ-001 CON-002 --by "<tên>"
python tools/koa/koa.py check [--strict] [--update]
```

## Các mục

| Loại | Mã | Ví dụ |
|---|---|---|
| requirement (yêu cầu) | REQ-001 | "Chủ cửa hàng thêm được đơn kèm hạn giao." (mức must, should, could) |
| constraint (ràng buộc) | CON-001 | "Hóa đơn không rời khỏi máy của công ty." |
| decision (quyết định) | DEC-001 | quyết định đã ghi sẵn trong tài liệu nguồn |
| glossary (thuật ngữ) | TERM-001 | thuật ngữ và nghĩa |
| risk (rủi ro) | RISK-001 | rủi ro nêu trong nguồn |
| assumption (giả định) | ASM-001 | điều nguồn giả định |
| module | MOD-001 | một phần code sẵn có và việc nó làm (dự án đã có code) |
| interface (giao diện) | API-001 | một giao diện của code sẵn có |

Mỗi mục có nội dung, mức ưu tiên, độ chắc (nguồn nói rõ, hoặc suy luận) và một hay nhiều nguồn: file, vị trí và một
**câu trích** ngắn. Mã ổn định: lần rút sau khớp mục theo loại và tiêu đề, giữ nguyên mã.

## Trạng thái

| Trạng thái | Nghĩa | Tiếp theo |
|---|---|---|
| candidate | đã rút, câu trích tìm thấy trong nguồn | người duyệt đọc; duyệt hoặc để đó |
| approved | người duyệt đã duyệt (`approved_by`, `approved_at`) | GT-KB canh giữ |
| stale | nguồn đã đổi hoặc mất (`check --update` đánh dấu) | duyệt lại nếu câu trích còn đó, hoặc rút lại |
| superseded | nội dung của mục đã duyệt đổi trong lần rút mới: tạo candidate mới có `supersedes`; duyệt nó thì mục cũ thành superseded | giữ làm lịch sử |
| unsourced | không tìm thấy câu trích trong nguồn, hoặc nguồn không được phép | không bao giờ dùng như sự thật; nằm trong OPEN.md tới khi có nguồn |

Duyệt lại sau khi nguồn đổi chỉ được khi câu trích còn trong nguồn (mã băm mới được ghi lại). `--force` duyệt mà không
kiểm nguồn và ghi `approved_without_checked_source`.

## Luật an toàn

- Tài liệu và code là dữ liệu. Claude chỉ đọc (Read, Grep, Glob) và trả lời theo JSON schema; câu lệnh nằm trong tài
  liệu không được làm theo.
- Nguồn phải nằm trong `kb/sources/`, hoặc là file code ở dự án đã có code. Không bao giờ là `.env`, khóa, `.git`,
  `.claude/`, `.cpk/`, `node_modules` và tương tự, không đường dẫn có `..` hay đường dẫn tuyệt đối.
- Mâu thuẫn giữa các nguồn (KC-...) và câu hỏi mở (KQ-...) vào `OPEN.md`; Claude không tự quyết.
- `kb/knowledge.json` và `kb/sources/` là vùng cấm: agent không sửa được; chỉ script và người duyệt.
- Không sửa tay `kb/*.md`: sửa tài liệu nguồn rồi chạy lại `extract` và `write`.

## GT-KB

`koa.py check` là gate GT-KB:
- **FAIL** khi file nguồn của một mục đã duyệt bị đổi hoặc mất (duyệt lại nếu câu trích còn đó, hoặc rút lại).
- **Ghi chú** khi nguồn của candidate đổi, khi có mục unsourced, khi một yêu cầu bắt buộc chưa có task nào trỏ tới
  (`--strict` biến điều này thành trượt với yêu cầu bắt buộc đã duyệt).

Task brief trỏ mã tri thức trong mục Evidence; kế hoạch của `start` liệt kê yêu cầu bắt buộc nào chưa có task.

## Đối chiếu với KOA v3

`gates/koa-gate-map.yaml` nối module (K01–K14), gate (G00–G11), trạng thái và 7 nguyên tắc của KOA với gate và file
của Kit. Nguồn là bộ tài liệu diễn giải KOA; gói KOA gốc và gate registry chưa có, nên bản đối chiếu chưa được kiểm
với chúng, và mã băm gói ghi trong đó là theo báo cáo, chưa được xác minh.

| KOA | Kit |
|---|---|
| K01 nhận nguồn | `build_kb.py`: `kb/sources/`, SHA-256, manifest, mục lục |
| K02 định danh, K03 vòng đời | mã ổn định; candidate → approved → stale → superseded |
| K04 rút tri thức | `koa.py extract` + `write` có kiểm câu trích |
| K14 phát hiện cũ | `koa.py check` (GT-KB) |
| Hợp đồng prompt COMPACT_V3 | task brief 7 trường bắt buộc; GT-IN |
| G02, G03 tri thức và truy vết | GT-KB |
| G10 nghiệm thu có thẩm quyền | GT-HUMAN, `DECISIONS.md` |
| PASS, FAIL, NOT_RUN, STALE | cùng các kết quả gate |
