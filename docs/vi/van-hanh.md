# Vận hành hằng ngày

Cây thư mục và hai lớp, ai sửa gì, vòng làm việc, token và chi phí.
Lối vào: [README](../../README.vi.md). [English](../operations.md)

## Hai lớp

| Lớp | Gồm | Khi nâng cấp |
|---|---|---|
| **Kit** (nền) | `.claude/rules/kit/` (luật lõi, code sạch, luật stack và gói), `.claude/agents/`, `.claude/hooks/`, `.claude/skills/`, `.claude/settings.json`, `gates/`, `templates/`, `tools/`, CI và pre-commit | Kit mới thay; file đã bị sửa được sao lưu vào `.cpk/backup/<ngày>/` trước |
| **Dự án** | `CLAUDE.md`, `.claude/rules/project/` (luật riêng, lý do vùng cấm, phần thêm cho từng stack), `.claude/roles.yaml`, `.claude/protected-paths.txt`, `kb/`, `PLAN.md`, `tasks/`, `DECISIONS.md`, `OPEN.md`, `state/`, `evidence/`, code của bạn | không bao giờ bị ghi đè; đề xuất của Kit mới ghi thành `<tên>.cpk-new` |

Luật riêng đặt trong `.claude/rules/project/` (ví dụ `00-project.md`, hoặc `stack-python.md` có phần đầu `paths:` để
chỉ nạp khi làm với file Python). Không sửa `.claude/rules/kit/`: đổi `roles.yaml` rồi chạy `apply`.

## Cây thư mục và ai sửa gì

Trong `.claude/` là thứ Claude Code tự nạp; ở gốc repo là phần của dự án mà người cũng đọc. Cột "Lớp" theo 7 lớp của
Kit: 1 luật, 2 tri thức có nguồn, 3 trạng thái, 4 hợp đồng việc, 5 agent, skill, điều phối, 6 gate và bằng chứng,
7 bàn giao.

| File | Lớp | Ai sửa |
|---|---|---|
| `CLAUDE.md`, `.claude/rules/project/` | 1. Luật | người duyệt |
| `.claude/rules/kit/` | 1. Luật (Kit) | không ai sửa tay: sinh ra, thay khi nâng cấp |
| `.claude/settings.json`, `.claude/hooks/`, `.claude/protected-paths.txt` | 1, 6. Luật, gate | người duyệt |
| `.claude/roles.yaml` | tech stack, vai agent, vai người | người duyệt |
| `.claude/agents/*.md` | 5. Agent (sinh từ roles.yaml) | sinh ra; người duyệt xem lại |
| `.claude/skills/*/SKILL.md`, `.claude/workflows/` | 5. Skill, workflow | Claude đề xuất, người duyệt duyệt |
| `.mcp.json` | 5. Công cụ MCP (phải ở gốc) | người duyệt |
| `kb/` | 2. Tri thức có nguồn | script (`build_kb.py`, `koa.py`); người duyệt duyệt từng mục |
| `PLAN.md` | 4. Kế hoạch | Claude soạn, người duyệt sửa |
| `DECISIONS.md`, `OPEN.md` | 3. Trạng thái | Claude ghi, người duyệt quyết |
| `state/` | 3. Trạng thái, ý đã thử, kết quả đo, chi phí | orchestrator hoặc Claude |
| `tasks/` | 4. Hợp đồng việc | Claude viết, người duyệt duyệt |
| `gates/` | 6. Gate (sinh từ roles.yaml) | người duyệt (đổi gate cần duyệt) |
| `evidence/` | 6. Bằng chứng | gate và orchestrator tự ghi |
| `templates/`, `templates/prompts/` | 4, 5, 7. Mẫu task, prompt, bàn giao | Kit |
| `tools/orchestrator/`, `tools/cpk/`, `tools/koa/`, `tools/kb/`, `tools/status/` | điều phối, khởi tạo, tri thức, trạng thái | Kit; người chạy |
| `.github/workflows/`, `.pre-commit-config.yaml` | 6. CI | sinh ra; người duyệt |
| `agent-memory/` | 3. Bộ nhớ agent | chỉ orchestrator |
| `deliverables/` | 7. Đầu ra | Claude; người duyệt duyệt trước khi gửi |
| `.cpk/` | sổ file sinh ra, phiên bản Kit, stack riêng của dự án, bộ nhớ đệm của `start`, bản sao lưu | script |

Vùng cấm mặc định: `.claude/` (luật, hook, settings, agent, skill, roles.yaml), `tools/` (orchestrator và script mà gate
gọi), `gates/`, `templates/prompts/`, `CLAUDE.md`, `.mcp.json`, `.pre-commit-config.yaml`, `.gitattributes`,
`.github/workflows/`, `.cpk/`, `kb/knowledge.json`, `kb/sources/`, cộng phần `--protected`. Lý do: agent sửa được
những file này là tự nới luật kiểm chính mình. Người duyệt đổi chúng bằng tay trên `main`; nhánh task nào đụng tới thì
orchestrator dừng trước gate và không bao giờ gộp.

## Làm việc hằng ngày

### 1. Tri thức và kế hoạch

Sau `start`, đọc `kb/summary.md` và `PLAN.md`. Duyệt các mục tri thức bạn đồng ý
(`python tools/koa/koa.py approve REQ-001 CON-002 --by "<tên>"`), trả lời `OPEN.md`. Khi tài liệu nguồn đổi:
`python tools/kb/build_kb.py --src <thư mục>`, `python tools/koa/koa.py extract` rồi `write` (hoặc `/cpk-kb`).
Chi tiết: [koa.md](koa.md).

### 2. Viết task

Duyệt bản nháp từ `start`, hoặc gõ `/write-task-brief`, hoặc chép `templates/task-brief.md` thành `tasks/T004-ten.md`.
Bảy trường bắt buộc (COMPACT_V3): mục tiêu, giai đoạn, phạm vi (được sửa, không được sửa), bằng chứng (trỏ mã tri
thức), cách làm, đầu ra, nghiệm thu (gate phải qua, điều kiện đạt). Tiêu đề mục viết tiếng Anh hoặc tiếng Việt đều
được. `owner` là tên vai trong `.claude/roles.yaml`. Thiếu trường thì GT-IN chặn. Người duyệt đọc rồi đổi `status: approved`.

### 3. Chạy task

```bash
python3 tools/orchestrator/run_task.py T004
```

Orchestrator tạo worktree `../wt-T004` trên nhánh `task/T004`, gọi agent của vai `owner` bằng `claude -p` (sandbox
theo vai nếu bật), chạy gate, trượt thì gửi log cho cùng phiên sửa (tối đa `max_rounds`, mặc định 3), gọi reviewer
chỉ đọc, gọi security-reviewer khi file đổi chạm phần nhạy cảm, rebase lên `main`, chạy lại toàn bộ gate rồi
fast-forward. Dừng ở bất kỳ bước nào thì ghi một dòng `OPEN.md` kèm đường dẫn bằng chứng.

Thử luồng không tốn tiền: `CLAUDE_BIN=/đường/dẫn/claude-giả python3 tools/orchestrator/run_task.py T004` (script giả
in JSON như `claude -p --output-format json`). Chi tiết: `tools/orchestrator/README.md`.

### 4. Làm trong phiên có người

Mở `claude` trong repo. Luật, hook, vùng cấm vẫn áp dụng. Gọi đúng vai bằng subagent ("dùng agent backend-python")
hoặc `claude --agent backend-python`. Hook Stop chạy gate nhanh và không cho dừng khi gate trượt. Chạy tay:
`bash gates/run_gates.sh --quick --task T004`.

### 5. Xem kết quả

`python3 tools/status/build_status.py` dựng `status/index.html` (một file, không cần máy chủ) và `status/status.txt`:
tiến độ, việc chờ người duyệt, từng task với gate, vòng sửa, review, token và tiền theo task và theo vai, lý do bị
chặn, 5 quyết định gần nhất. Trên điện thoại: tải artifact `status` của job CI, hoặc
`python3 -m http.server -d status 8000` rồi mở bằng địa chỉ của máy trong cùng mạng.

### 6. Quyết định

Người duyệt trả lời các dòng trong `OPEN.md`; quyết định chốt ghi vào `DECISIONS.md` (Claude chỉ ghi điều đã được quyết).

## Token và chi phí

Khối `token` trong roles.yaml (gói token):

| Khóa | Mặc định | Ý nghĩa |
|---|---|---|
| `max_turns` | 40 | trần lượt mỗi lần gọi agent |
| `max_budget_usd` | 3.0 | trần tiền mỗi lần gọi |
| `task_budget_usd` | 10.0 | trần cho cả task; vượt thì orchestrator dừng và ghi OPEN.md |
| `max_rounds` | 3 | số vòng sửa khi gate trượt |
| `claude_md_lines`, `always_loaded_tokens` | 200, 3000 | trần phần luôn nạp (GT-CONTEXT) |
| `trim_lines` | 80 | số dòng cuối giữ lại khi bật hook lọc output |

Thêm: tester dùng haiku, reviewer dùng opus; cấm đọc `node_modules`, `.venv`, `dist`...; output Bash tối đa 15.000 ký
tự. `start` giới hạn mỗi lần gọi Claude bằng `--budget` (mặc định 3 USD) và in chi phí. Chi phí từng lần gọi ghi ở
`state/effort.csv` và `evidence/<task>/claude-runs.jsonl`.
