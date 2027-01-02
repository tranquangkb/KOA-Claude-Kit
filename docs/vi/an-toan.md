# An toàn, sự cố và giới hạn

Lớp bảo vệ, việc luôn chờ người duyệt, xử lý sự cố, điều chưa thử.
Lối vào: [README](../../README.vi.md). [English](../safety.md)

## Lớp bảo vệ

| Lớp | Chặn gì | Khi nào có |
|---|---|---|
| Orchestrator (chạy từ `main`) | nhánh task đụng vùng cấm thì dừng trước gate và không bao giờ gộp; agent sửa file mà hook không chạy thì dừng | mọi lần chạy không người |
| Hook `block_protected.py` | sửa vùng cấm, lệnh cấm | mọi phiên |
| Hook `enforce_roles.py` | vai ghi ngoài `write` (Edit, Write và lệnh Bash đọc được, kể cả sau `cd`, `>|`, `git diff --output`), lệnh không tách được mà nhắc tới vùng cấm, pentester gọi mục tiêu ngoài danh sách | mọi phiên; hook lỗi thì chặn. Đây là lớp nhắc, không phải lớp chặn cuối |
| `permissions` | chỉ lệnh cụ thể trong `allow`; cấm `git push`, `curl`, đọc `.env` | mọi phiên |
| Sandbox theo vai | lệnh Bash ghi ra ngoài thư mục của vai hoặc vào vùng cấm; mạng ngoài `allowed_domains` | orchestrator trên macOS, Linux, WSL2 |
| GT-SCOPE, GT-GUARD | file đổi ngoài phạm vi, đụng vùng cấm | sau mỗi lần agent làm, và ở CI |
| Reviewer, security-reviewer | lỗi logic, ra ngoài phạm vi, lỗ hổng; chỉ có Read, Grep, Glob (không Bash); orchestrator đưa diff và tóm tắt gate vào đầu vào | orchestrator |
| Khởi tạo (`start`, `propose`, `koa.py`) | Claude chỉ đọc và trả lời theo JSON schema; lệnh, đường dẫn, câu trích, người làm, gate và mã được kiểm trước khi ghi | mỗi lần khởi tạo |

Lệnh được phép là lệnh công cụ cụ thể (`ruff *`, `pytest *`, `go test *`, `npm run lint`), không có mẫu chạy code bất
kỳ như `python -m *`, `npm run *`, `uv *`. Agent chạy lệnh kiểm qua `bash gates/run_gates.sh`.

Security-reviewer chạy khi gói security bật và file đổi khớp `security_review.triggers` (mặc định: auth, login,
session, token, crypt, secret, password, `*.tf`, Dockerfile, compose, workflow CI, file phụ thuộc, `*.sql`, IAM, k8s,
helm). Kết quả: `evidence/<task>/security-review.json`.

## Việc luôn chờ người duyệt

Người duyệt là `humans.approver` trong `.claude/roles.yaml`.

1. Sửa luật, vùng cấm, `roles.yaml`, hook, settings, workflow CI.
2. Duyệt mục tri thức (`koa.py approve`) và giải quyết mâu thuẫn, câu hỏi trong `OPEN.md`.
3. Duyệt task brief (`status: approved`), kể cả bản nháp do `start` soạn.
4. Chốt kết quả (champion, baseline) và đổi gate.
5. Gửi bất cứ thứ gì ra ngoài (`deliverables/`, email, tài liệu khách hàng).
6. Pentest: chỉ mục tiêu trong `security/targets.yaml`; production cần `approved_by`, `approved_on`, `expires` cho từng lần.
7. Nhận stack mới từ `stacks-draft/` (`adopt-stack`).
8. Chạy trình tạo chính thức (`start --generator`), cài bộ chuyển tài liệu hoặc công cụ gate.

Agent không `git push`; chỉ orchestrator gộp vào `main`, sau khi đủ gate và review.

Tài liệu và code có thể chứa thông tin của công ty hoặc khách hàng. Kiểm quy định của tổ chức trước khi chuyển chúng
vào `kb/` hay gửi cho Claude; muốn giữ `kb/sources/` ngoài git thì thêm vào `.gitignore` và ghi quyết định vào `DECISIONS.md`.

## Xử lý sự cố

| Gặp | Làm |
|---|---|
| `check` báo thiếu file, thoát mã 1 | chạy lại `init` hoặc `upgrade` (file dự án không bao giờ bị ghi đè) |
| `start` báo thiếu Claude Code | cài Claude Code và đăng nhập; hoặc đặt `CLAUDE_BIN` trỏ tới nó |
| `start` báo có tài liệu không chuyển được | cài bộ chuyển mà nó in ra (`markitdown[...]`), hoặc đổi sang PDF/Markdown trước |
| Mục tri thức thành unsourced | không tìm thấy câu trích trong nguồn (thường là PDF scan): thử `build_kb.py --engine docling`, rồi `koa.py extract` và `write` |
| GT-KB trượt: nguồn của mục đã duyệt bị đổi | nếu câu trích còn đó, chạy lại `koa.py approve <MÃ> --by <tên>`; nếu không, `extract` và `write` rồi duyệt candidate mới |
| GT-SEC báo lịch sử git chưa đầy đủ | lấy đủ lịch sử: `git fetch --unshallow` (trong GitHub Actions dùng `fetch-depth: 0`); nếu bản clone bị hỏng thì clone lại |
| Gate `NOT_RUN` | cài công cụ ([công cụ gate](cai-dat.md#công-cụ-gate-theo-stack-và-gói)); gate bắt buộc thì task trượt tới khi cài |
| Gate `STALE` | code đổi sau khi gate hoặc review chạy: chạy lại gate, hoặc chạy lại orchestrator cho task |
| Hook chặn khi sửa file | file thuộc vùng cấm hoặc ngoài phạm vi của vai: đổi `write` trong roles.yaml rồi `apply`, hoặc chia task |
| Lần chạy không người dừng ngay, báo sandbox | Linux, WSL2: `sudo apt install bubblewrap socat`; Ubuntu 24.04 có thể cần hồ sơ AppArmor (trang Sandbox của Claude Code); Windows thuần: chạy trong WSL2, hoặc đặt `sandbox.enabled` là `false` (mất lớp này) |
| Lệnh bị từ chối trong lần chạy không người | xem `denials` trong `evidence/<task>/claude-runs.jsonl`; thêm đúng lệnh đó vào `allow` của vai rồi `apply` |
| Lệnh cần mạng bị chặn trong sandbox | thêm tên miền vào `sandbox.allowed_domains` |
| Task dừng vì hết tiền | dòng trong `OPEN.md`; tăng `task_budget_usd` hoặc chia task nhỏ |
| Review hoặc soát bảo mật FAIL | đọc `evidence/<task>/review.json` hoặc `security-review.json`, sửa brief hoặc code, chạy lại |
| Rebase lên `main` xung đột | orchestrator hủy và dừng; gộp tay trong `../wt-<task>` rồi chạy lại |
| Còn file `.cpk-new` | so với file gốc, giữ phần muốn giữ, xóa `.cpk-new` |
| Sau nâng cấp có `project/00-core-old.md` | chuyển các dòng còn muốn giữ sang `project/00-project.md`, xóa file cũ |
| GT-BUILD trượt ở stack khung | có chủ ý: dùng `/cpk-stack` để có lệnh thật |
| Hook gọi `python3` trên Windows thuần | init trên Windows ghi `python`; cài từ máy khác thì sửa trong `.claude/settings.json` |
| Task dừng: "hook không chạy" | Claude Code cũ hoặc chạy `--bare`: `claude update`, kiểm `.claude/settings.json` có khối hooks |
| Task dừng: "đụng vùng cấm" | agent sửa `tools/`, `gates/`, `.claude/`...: không bao giờ gộp; cần đổi thì người duyệt sửa trên `main` rồi chạy lại |
| `check` báo thiếu Git Bash (Windows) | cài Git for Windows, hoặc đặt `CPK_BASH` trỏ tới `bash.exe` của Git |
| Kiểm Kit sau khi sửa | `python3 tools/cpk/selftest.py` (gồm ca cho từng lỗi Cao của bản soát độc lập, cả hai luồng `start` với Claude giả, KOA, hai lớp và nâng cấp) |

## Giới hạn và điều chưa thử

- Hook chỉ đọc chữ của lệnh: ghi file qua `python -c`, `conftest.py` khi chạy `pytest`, script npm hay chương trình con
  thì hook không thấy, nên orchestrator kiểm lại diff của cả nhánh trước gate và trước khi gộp. Sandbox chặn được trong
  lần chạy không người trên macOS, Linux, WSL2; phiên có người chỉ khi bật `--sandbox`; Windows thuần không có.
- Trong sandbox, công cụ đọc được gói đã cài và kết quả build (`node_modules`, `.venv`, `dist`...), còn Read thì không;
  gói đã cài chỉ đọc, không sửa được. Cache của uv, pip, npm, Go, ruff và mypy là riêng của từng task (`.cpk-runs/<task>/cache`).
- Sandbox chỉ áp cho Bash; Edit, Write do quyền và hook chặn; MCP và hook không qua sandbox. Sandbox không phải ranh
  giới bảo mật tuyệt đối: chạy không người lâu dài nên đặt trong container hoặc máy ảo.
- GT-HUMAN không có code chặn: duyệt là bước của người.
- Reviewer và việc Claude rút tri thức là mô hình, có thể sót; câu trích tìm thấy chỉ chứng minh đoạn chữ có thật,
  không chứng minh Claude hiểu đúng. Việc người duyệt đọc mới làm một mục thành approved.
- Đã thử bằng phiên Claude Code thật: một task nhỏ trên một dự án Python thật, orchestrator chạy trong WSL2 có bật sandbox
  (agent viết code, gate, reviewer, rebase, dừng chờ người duyệt; gate đã chỉnh cho hợp dự án đó), và một lượt gọi
  reviewer khai trong `roles.yaml`. Thêm một task nhỏ trong một dự án Python mẫu, chạy theo workflow đã sửa (tester,
  agent viết code, gate, và một reviewer do AI mô tả từ hai dòng note), tới lúc merge. Chừng đó chưa đủ để kết luận cho
  task lớn hơn.
- Mới thử bằng Claude giả: `start`, `koa.py extract`, security-reviewer, việc review của workflow-reviewer, vòng sửa lỗi và agent
  song song.
- Chưa thử: MetaEditor, tflint, terraform. Trên Windows thuần, self-test dừng vì lỗi; hãy dùng WSL2. CI trên GitHub với gitleaks, semgrep, trivy, bandit, pip-audit đã chạy
  trên chính repo này (chỉ stack Python). Code nền đã build và
  test cho Python, Node, TypeScript + React, Go, Java; code nền Terraform, Docker, MQL5 và docs chưa chạy.
- Không dùng merge queue của GitHub (cần repo tổ chức); orchestrator gộp từng task một.
