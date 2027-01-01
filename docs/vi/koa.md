# Tri thức (KOA)

Cách Kit biến tài liệu và code thành tri thức có nguồn, và cách tri thức đó được duyệt, kiểm và dùng.
Lối vào: [README](../../README.vi.md). [English](../koa.md)

Logic theo KOA 0.7.0 (Knowledge Orchestration & Assurance): có thẩm quyền rồi mới làm, có nguồn rồi mới khẳng định,
đổi theo kiểu sao chép (không sửa đè), thiếu thì dừng. KOA nằm sẵn trong Kit ở `tools/koa/` (không cần Microsoft 365
hay Copilot). Kit và agent Copilot [KOA-M365-Agent](https://github.com/tranquangkb/KOA-M365-Agent) dùng chung một
chuẩn tri thức, một chuẩn đầu ra và cùng bộ kiểm tra, giống nhau từng file (xem [Dùng chung với
KOA-M365-Agent](#dùng-chung-với-koa-m365-agent)).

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
koa.py export-md       →  kb/10_KOA_Standard_Knowledge/: cùng tri thức đó dưới dạng gói Markdown (chuẩn dùng chung)
koa.py check (GT-KB)   →  mục đã duyệt còn khớp nguồn; yêu cầu bắt buộc có task; gói Markdown đạt kiểm tra
```

`cpk_init.py start` làm sẵn ba bước đầu. Làm tay:

```bash
python tools/kb/build_kb.py --src docs
python tools/koa/koa.py extract [--code] [--lang vi]     # Claude chỉ đọc; câu trả lời lưu ở .cpk/start/knowledge.raw.json
python tools/koa/koa.py write [--code]                   # kiểm câu trích, gộp, ghi kb/ và dòng OPEN.md
python tools/koa/koa.py list [--type requirement] [--status candidate]
python tools/koa/koa.py approve REQ-001 CON-002 --by "<tên>"
python tools/koa/koa.py link CON-002 --up REQ-001        # mục này xuất phát từ mục nào (trace_up trong gói)
python tools/koa/koa.py export-md                        # ghi hoặc làm mới gói Markdown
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

## Gói tri thức Markdown

`koa.py export-md` ghi `kb/knowledge.json` thành một gói theo chuẩn tri thức KOA
(`tools/koa/standard/KOA_KNOWLEDGE_STANDARD.md`): mỗi mục một file Markdown có front matter, tiêu đề cố định, câu
trích từ nguồn, liên kết truy vết, các sổ đăng ký và mục lục. Đây là chuẩn agent Copilot cũng dùng, nên gói làm ở đây
mở và kiểm ở bên kia theo cùng cách. `kb/knowledge.json` vẫn là kho làm việc; sau `write`, `approve` và `link`, gói
được làm mới nếu đã có. Không sửa tay các file được sinh ra; người dùng có thể thêm tài liệu, bài học, kết quả gate,
báo cáo review và workflow, phần xuất ra để nguyên các file đó.

| Mục trong Kit | Trong gói |
|---|---|
| REQ, DEC, API | mục REQ, DEC, API |
| CON (ràng buộc) | một quy tắc RUL cùng số; nối nó với yêu cầu bằng `koa.py link` |
| MOD (module) | một thành phần CMP |
| TERM | một dòng của `GLOSSARY.md` |
| RISK, ASM | dòng RSK, ASM của `RAID_REGISTER.md` |
| mục chưa có nguồn, mâu thuẫn, câu hỏi | dòng của `GAP_REGISTER.md` |

## Workflow riêng của dự án (BPMN 2.0)

Mỗi dự án có thể có workflow riêng mà không phải sửa Kit. Vẽ bằng BPMN 2.0 (bpmn.io hoặc Camunda Modeler): mỗi vai
một lane, tên task là động từ + danh từ, bước cần duyệt đánh dấu `koa:approval="true"`, rồi lưu thành
`kb/10_KOA_Standard_Knowledge/00_Project_Profile/WORKFLOW.bpmn` (mục 8 của chuẩn; có ví dụ trong
`tools/koa/standard/example-pack/`). File BPMN là bản gốc và là đường dẫn được bảo vệ: người duyệt mới đổi được.

```bash
python3 tools/koa/workflow.py sync        # WORKFLOW.md: bảng bước sinh ra từ file BPMN
python3 tools/koa/workflow.py status      # các bước, sổ ghi, và bước đang được làm
python3 tools/koa/workflow.py start|done|block <bước> --evidence "..."
python3 tools/koa/workflow.py approve|reject <bước> --by "<tên>"     # người duyệt, tự chạy trong terminal
```

Claude đọc bước hiện tại, chỉ làm bước đó và ghi lại bằng `workflow.py`. Script từ chối bước làm sai thứ tự và từ chối
ghi DONE cho bước cần duyệt; hook chặn Claude chạy `approve`, `reject` và sửa tay sổ ghi; GT-KB kiểm lại sổ ghi. Đây là
làm theo file, không phải engine BPMN: không có gì tự chạy task, hẹn giờ hay gửi thông điệp.

## Chuẩn đầu ra

Báo cáo, quyết định, thiết kế và tài liệu công việc theo `templates/koa-output/KOA_OUTPUT_STANDARD.md`: một chế độ
(Brief tối đa 250 chữ cho cấp quản lý, Working mặc định, Audit khi được yêu cầu), một trong bốn mẫu (báo cáo ngắn, hồ
sơ quyết định, ghi chú thiết kế, tài liệu công việc), luật viết rõ ràng, kiểm soát tài liệu (mã, phiên bản, lịch sử
sửa) và cổng chất lượng 14 mục ghi thành một dòng `QA:`. Luật lõi (`.claude/rules/kit/00-core.md`) chỉ Claude tới đó.

## GT-KB

`koa.py check` là gate GT-KB:
- **FAIL** khi file nguồn của một mục đã duyệt bị đổi hoặc mất (duyệt lại nếu câu trích còn đó, hoặc rút lại).
- **FAIL** khi đã có gói Markdown mà gói không giống cái `export-md` sẽ ghi lúc này, hoặc trượt một kiểm tra của chuẩn
  (`check_knowledge.py`, KC-01 đến KC-20: liên kết, câu trích có trong nguồn, tài liệu và phiên bản, luật BPMN, bảng
  bước, thứ tự và người duyệt trong sổ ghi workflow).
- **Ghi chú** khi nguồn của candidate đổi, khi có mục unsourced, khi một yêu cầu bắt buộc chưa có task nào trỏ tới
  (`--strict` biến điều này thành trượt với yêu cầu bắt buộc đã duyệt).

Task brief trỏ mã tri thức trong mục Evidence; kế hoạch của `start` liệt kê yêu cầu bắt buộc nào chưa có task.

## Đối chiếu với KOA

`gates/koa-gate-map.yaml` nối module (K00–K14, theo tên trong gói), gate (G00–G11), trạng thái và 7 nguyên tắc của KOA
với gate và file của Kit. Tên module và gate lấy từ spec của KOA-M365-Agent, đã kiểm với phần lõi của gói KOA.

| KOA | Kit |
|---|---|
| K01 nhận nguồn và nguồn gốc | `build_kb.py`: `kb/sources/`, SHA-256, manifest, mục lục |
| K02 sổ đăng ký, K03 mô hình và vòng đời tri thức | mã ổn định; candidate → approved → stale → superseded; mục lục của gói |
| K04 rút tri thức | `koa.py extract` + `write` có kiểm câu trích |
| K08 review và bảo đảm | agent review; `check_knowledge.py` |
| K09 tách dự án và adapter | mỗi dự án một repo; gói Markdown |
| K11 hợp đồng sản phẩm và mẫu | `templates/`, `templates/koa-output/` |
| Hợp đồng prompt COMPACT_V3 | task brief 7 trường bắt buộc; GT-IN |
| G02, G03 tri thức và truy vết | GT-KB |
| G10 nghiệm thu có thẩm quyền | GT-HUMAN, `DECISIONS.md`; bước duyệt trong workflow do người làm |
| PASS, FAIL, NOT_RUN, STALE | cùng các kết quả gate |

## Dùng chung với KOA-M365-Agent

`koa-shared.json` (cùng một file ở cả hai repo) liệt kê phần dùng chung: `tools/koa/check_knowledge.py`,
`tools/koa/koa_bpmn.py`, `tools/koa/check_shared.py`, `tools/koa/standard/` (chuẩn tri thức, mẫu và gói ví dụ), bốn
mẫu trong `templates/koa-output/` và năm mục của `KOA_OUTPUT_STANDARD.md`. `python3 tools/koa/check_shared.py` báo lỗi
khi một file trong đó chỉ đổi ở đây; `--other <bản checkout>` so với repo kia. Sửa file dùng chung thì sửa ở cả hai repo.
