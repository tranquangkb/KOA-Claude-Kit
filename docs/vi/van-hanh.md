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
chỉ đọc, gọi security-reviewer khi file đổi chạm phần nhạy cảm, rebase lên `main`, chạy lại toàn bộ gate nếu `main`
đã đổi, rồi fast-forward. Dừng ở bất kỳ bước nào thì ghi một dòng `OPEN.md` kèm đường dẫn bằng chứng.
Nếu `../wt-T004` là của dự án khác, worktree là `../<tên thư mục này>-wt-T004`.

Thử luồng không tốn tiền: `CLAUDE_BIN=/đường/dẫn/claude-giả python3 tools/orchestrator/run_task.py T004` (script giả
in JSON như `claude -p --output-format json`). Chi tiết: `tools/orchestrator/README.md`.

**Sau khi máy tắt hoặc chương trình bị ngắt:** `run_task.py T004 --resume` giữ các bước agent đã xong và những review
còn đúng với thay đổi. Không có `--resume` thì task bắt đầu lại trong cùng worktree.

**Khi tài khoản Claude hết hạn mức**, task chờ đến giờ có lại rồi tự chạy tiếp; trang tiến độ và terminal ghi rõ giờ đó.
Đặt `"wait_for_limit": false` trong mục `token` của roles.yaml thì task dừng luôn.

### 4. Chạy nhiều task

```bash
python3 tools/orchestrator/run_queue.py run
```

Hàng đợi chạy từng task đã duyệt, mỗi task chỉ chạy khi các task ở dòng `Depends on:` của nó đã được merge. Task nào cũng
qua đủ gate, review và bước duyệt; hàng đợi không có thêm quyền merge.

- Task chờ người duyệt thì vẫn chờ, các task khác chạy tiếp. Sau khi bạn merge (`git merge --ff-only --autostash task/T004`), các task
  phía sau chạy được: chạy lại lệnh, hoặc chạy với `--wait` để nó tự tiếp tục. Nếu `main` đã đổi trong lúc chờ, hàng đợi
  rebase task đó và chạy lại gate để bạn vẫn merge được.
- Task bị chặn thì không tự chạy lại. Hàng đợi dừng khi có hai task bị chặn (`--max-blocked`), hoặc khi lượt chạy đã tốn
  20 USD (`--budget`, `token.queue_budget_usd`); task đang chạy được làm xong trước.
- Sau khi máy tắt thì chạy lại đúng lệnh đó: nó tiếp tục từ chỗ dừng.
- `run_queue.py status` liệt kê mỗi task đang chờ gì; `run_queue.py stop` dừng sau task đang chạy; `--only T001,T004` chỉ
  chạy các task này.

### Workflow giao việc (BPMN)

`.claude/delivery/WORKFLOW.bpmn` (đường dẫn được bảo vệ) vẽ ai làm gì cho một task: các agent, gate và CI, chỗ người
duyệt. `cpk_init init` cho dự án chưa có workflow một mẫu (`--workflow standard|parallel|review-board|docs-only|bugfix|hotfix`; mặc định
standard, dự án tài liệu thì docs-only), dựng từ chính vai và gate của dự án.

- **Vẽ:** xuất file từ màn Workflow (hoặc `delivery_flow.py export --out my.bpmn`), sửa bằng bpmn.io hoặc Camunda
  Modeler. Mỗi làn là một vai; tên mỗi bước bắt đầu bằng `agent:<vai>`, `gate:<GT-TÊN>`, `ci:<tên>` hoặc
  `approve:<người>` rồi đến động từ và danh từ. Gate và CI là sub-process: bên trong, mỗi `step:<chương trình>` là một
  lệnh của gate đó trong `gates/gates.yaml` và có file output (data object đặt tên bằng đường dẫn, `{task}` và `{stamp}`
  thay cho task và lượt chạy gate). Sau mỗi gate, CI và bước duyệt là một cổng có nhánh đạt và nhánh trượt.
  `delivery_flow.py check FILE` liệt kê mọi luật bị sai (K01 đến K09, sau các luật BPMN).
- **Kiểm:** màn Workflow kiểm file bạn chọn và đánh dấu ô sai luật; không lưu gì.
- **Import:** chỉ người duyệt, ở terminal: `python3 tools/delivery/delivery_flow.py import my.bpmn --by "Tên"`. Lệnh
  kiểm file, hỏi xác nhận, giữ bản cũ trong `.claude/delivery/versions/` và ghi một dòng vào
  `.claude/delivery/APPROVALS.md`. Hook chặn Claude chạy lệnh này hoặc ghi vào `.claude/delivery/`.
- **Task:** khi task bắt đầu, orchestrator chép workflow vào `evidence/<task>/workflow.bpmn` và task giữ phiên bản
  đó; task mới dùng bản mới. Orchestrator chạy các bước agent đúng như hình vẽ (agent viết lần lượt, hoặc một lần tách
  song song, mỗi nhánh một worktree và một phạm vi file, gộp lại trước các gate), gate trong hình là gate bắt buộc,
  gate trượt thì agent mà nhánh trượt trỏ tới sửa, chạy các review trong hình, và chờ người duyệt khi có bước duyệt.
  Luật vẽ, ví dụ và chi phí: [docs/vi/workflow-giao-viec.md](workflow-giao-viec.md).
- **Trang tiến độ:** sơ đồ của task vẽ từ chính file workflow của nó, mỗi ô tô màu theo việc đã xảy ra. Bấm vào gate
  hoặc CI để mở các công đoạn, tô màu theo kết quả từng lệnh, và từng file output; file mà công đoạn phải tạo nhưng
  không có sẽ được đánh dấu "not produced".

### 4. Làm trong phiên có người

Mở `claude` trong repo. Luật, hook, vùng cấm vẫn áp dụng. Gọi đúng vai bằng subagent ("dùng agent backend-python")
hoặc `claude --agent backend-python`. Hook Stop chạy gate nhanh và không cho dừng khi gate trượt (trong task của orchestrator: chỉ các gate task đòi). Chạy tay:
`bash gates/run_gates.sh --quick --task T004`.

### 5. Xem kết quả

`python3 tools/status/build_status.py` dựng `status/index.html` (một file, không cần máy chủ) và `status/status.txt`:
tiến độ, việc chờ người duyệt, từng task với gate, vòng sửa, review, token và tiền theo task và theo vai, lý do bị
chặn, 5 quyết định gần nhất. Trên điện thoại: tải artifact `status` của job CI, hoặc
`python3 -m http.server -d status 8000` rồi mở bằng địa chỉ của máy trong cùng mạng.

**Trang tiến độ trực tiếp.** `python3 tools/status/serve.py` hiện cùng dữ liệu thành bảng trực tiếp ở
http://127.0.0.1:8765, tự đọc lại 5 giây một lần:
- **Bảng:** task chia bốn cột (chưa chạy, đang chạy, bị chặn, xong), kèm kết quả gate, vòng sửa, chi phí và agent
  đang chạy. Ô tìm kiếm lọc bảng, danh sách và log.
- **Sơ đồ workflow (ký hiệu BPMN):** ở task có các làn orchestrator, agent, gate và CI, reviewer, người duyệt; mỗi
  lượt agent, lượt gate, lượt CI là một ô task, mỗi kết quả là một cổng (đạt hay không, kèm vòng sửa), các bước chưa
  tới vẽ nét đứt. Ở agent, cùng ký hiệu cho các bước đọc, sửa, chạy lệnh. Màu theo trạng thái xong, đang chạy, lỗi,
  chưa chạy. Bấm vào một ô để mở popup xem đầu vào và
  đầu ra (trên điện thoại là khung trượt từ dưới lên); nút phóng to ở góc mở trang chi tiết đầy đủ. Đóng bằng nút X,
  bấm ra ngoài, phím Esc hoặc nút quay lại. Trang tự cập nhật 5 giây một lần nhưng chờ khi bạn đang chạm, kéo
  hoặc cuộn, và giữ nguyên chỗ bạn đang xem; nút Current step đưa sơ đồ về bước đang chạy. Vẽ bằng SVG ngay trong trang từ log, trên điện thoại thì vuốt ngang, sơ đồ mở sẵn ở bước
  đang chạy. Sơ đồ nằm trên cùng ở màn task, màn agent và màn Agents (task đang chạy).
- **Task:** việc đang chạy, lịch sử các bước (đổi trạng thái, lượt agent, lượt gate, review), các agent, các lần chạy
  gate trên máy và các lần chạy GitHub Actions.
- **Gates:** mọi gate của dự án theo đúng thứ tự `gates/run_gates.sh` chạy, rồi các gate của orchestrator (GT-IN,
  GT-SCOPE, GT-REVIEW, GT-HUMAN): gate kiểm gì, chạy khi nào (mọi lần, chỉ lần chạy đủ, hay khi task yêu cầu), job CI
  nào chạy nó, lệnh theo từng stack và công cụ, file nó ghi ra và gate KOA tương ứng. Bên dưới là các job CI trong
  `.github/workflows/ci.yml` theo thứ tự, kèm job phải chờ, điều kiện, giới hạn thời gian, gate, các bước và
  artifact. Tất cả đọc từ chính các file đó, nên đúng là thứ đang chạy.
- **Lượt gate và lượt CI:** mỗi lượt hiện đủ mọi gate của dự án; gate không chạy ghi "not run" kèm lý do (`--quick`,
  thiếu công cụ, job CI này không chạy gate đó). Lượt CI hiện mọi job mà ci.yml khai báo, theo thứ tự, gate của mỗi
  job đọc từ log của job; job không chạy thì ghi lý do (không stack nào đổi, còn chờ job khác).
- **Agent:** phần tóm tắt ở trên cùng: kết quả (dòng đầu câu trả lời), số file đã sửa, số lệnh đã chạy, test và gate
  đạt hay trượt, số lỗi, thời gian và token. Bên dưới là các bước agent đã làm (đọc, sửa, chạy), bước lỗi được tô đỏ;
  các bước lấy từ transcript của agent con khi Claude Code cho biết đường dẫn, nếu không thì lấy từ lệnh và file có
  trong câu trả lời. Câu trả lời và yêu cầu đầy đủ được gập ở cuối. Tất cả đọc từ log, không gọi model.
- **Gate:** mỗi lệnh có gate, công cụ và phiên bản, mã thoát, thời gian, số đạt và trượt, danh sách lỗi (file:dòng,
  rule, mức độ, nội dung), đọc từ `evidence/<task>/<stamp>.log`; `run_gates.sh` ghi mã thoát và thời gian sau mỗi lệnh.
  Log đầy đủ tải dần từng trang.
- **CI:** lượt chạy GitHub Actions kèm workflow, trigger, nhánh, commit, lần chạy lại và thời gian; từng job với các
  bước, thời gian và chú thích; artifact; log job tải dần từng trang. Đọc bằng `gh api` (chỉ GET; cần `gh` đã đăng nhập).
- **Tự cập nhật:** server đánh dấu mỗi câu trả lời (ETag), nên lần cập nhật không có gì mới thì trang giữ nguyên.
- **Bố cục:** menu trái hiện icon kèm tên, hoặc chỉ icon (nút menu để chuyển; trên điện thoại menu mở đè lên trang).
  Nút mặt trời hoặc mặt trăng đổi giữa theme sáng và tối; khi bạn chưa chọn, trang theo hệ thống. Cả hai lựa chọn được
  nhớ trong trình duyệt này.
- Menu trái (bảng, việc chờ duyệt, agent, CI, quyết định) thu gọn được thành icon; nút Quay lại về trang trước.

Output lấy từ đâu: orchestrator ghi mỗi lượt `claude -p`, hook `.claude/hooks/log_agent.py` ghi mỗi agent con (công cụ
Task) của một phiên Claude Code, vào `.cpk/live/<task>/`. Phiên trên nhánh `task/T004` ghi vào T004, phiên khác vào
`adhoc`.

**Không tốn token.** Trang, hook và log chỉ đọc ghi file; không gọi model nào.

**An toàn.** Bí mật được che (`tools/status/redact.py`: key, token, mật khẩu, private key, URL có mật khẩu) trước khi
lưu hay hiện; cách này bắt các dạng phổ biến, không phải mọi bí mật. Log chỉ nằm trên máy: `.cpk/live/` bị git bỏ qua,
không bao giờ commit và không vào artifact của CI. Server chỉ nghe ở 127.0.0.1, từ chối Host lạ và không có thao tác
ghi. `--lan` mở cho mạng của bạn kèm khoá truy cập nó in ra; chỉ bật trong mạng tin cậy và tắt khi xong.
`build_status.py` vẫn dựng trang tĩnh như cũ.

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

Thêm: cấm đọc `node_modules`, `.venv`, `dist`...; output Bash tối đa 15.000 ký tự. `start` giới hạn mỗi lần gọi Claude
bằng `--budget` (mặc định 3 USD) và in chi phí. Chi phí từng lần gọi ghi ở `state/effort.csv` và
`evidence/<task>/claude-runs.jsonl`. `audit_every_runs` (mặc định 20) là số lần chạy giữa hai lần orchestrator viết
báo cáo audit agent.

### Model cho từng vai

Mỗi vai lấy model và effort theo một hồ sơ (profile). Loại vai quyết định: writer (viết code cho một stack), tester,
reviewer (cả security-reviewer và pentester) hoặc checker (các vai chỉ đọc khác).

| Hồ sơ | Writer | Tester | Reviewer | Checker | Khi nào |
|---|---|---|---|---|---|
| `save` | sonnet / low | haiku / low | sonnet / high | haiku / medium | việc thường, ngân sách chặt |
| `balanced` (mặc định) | sonnet / medium | haiku / low | opus / high | sonnet / medium | đa số dự án |
| `quality` | opus / high | sonnet / medium | opus / high | opus / medium | code khó hoặc rủi ro |

`start` và `init` hỏi hồ sơ (hoặc nhận `--models save|balanced|quality`) và in bảng. Chạy `--yes` mà không có
`--models` thì dùng balanced, và mục `MODELS` nằm trong OPEN.md tới khi người duyệt xác nhận. Xem hoặc đổi:

```bash
python tools/cpk/cpk_init.py models                                  # bảng: vai, model, effort, số lần chạy, chi phí
python tools/cpk/cpk_init.py models --profile save                   # in thay đổi, chưa ghi gì
python tools/cpk/cpk_init.py models --set tester=sonnet:medium --yes # một vai; giữ nguyên khi đổi hồ sơ sau này
```

`--yes` ghi roles.yaml, sinh lại file agent và đóng mục `MODELS`. Giá thay đổi theo thời gian nên Kit chỉ so model
là rẻ hơn hay mạnh hơn; xem bảng giá của Anthropic để biết con số.

### Audit agent

Sau một thời gian làm, audit đọc `state/effort.csv`, kết quả gate trong `evidence/` và phần mọi phiên luôn nạp, rồi
ghi `evidence/audit/agent-audit-<ngày>.md` (và `.json`) cùng một dòng OPEN.md (`AUD-...`) cho mỗi gợi ý:

- theo vai: số task, số lần chạy, chi phí và tỷ lệ, chi phí mỗi task, số vòng mỗi task, tỷ lệ qua gate ngay lần đầu,
  lỗi (chạm trần lượt hoặc tiền);
- vai qua gate ngay lần đầu ở 80% task: thử rẻ hơn một nấc (giảm effort, rồi model nhỏ hơn);
- vai hay bị trả lại (dưới 50% qua lần đầu, hoặc 2,5 vòng mỗi task): mạnh hơn một nấc, hoặc chia task nhỏ hơn;
- reviewer chiếm từ 40% chi phí; task gần `task_budget_usd`; gate trượt nhiều nhất;
- ngữ cảnh: phần luôn nạp gần trần, rule không có `paths:` dài hơn khoảng 800 token, rule có paths không khớp file nào;
  vai chưa chạy lần nào.

Chỉ gợi ý đổi model khi vai đó đã chạy 5 lần (`--min-runs`). Audit không bao giờ sửa roles.yaml: mỗi gợi ý kèm lệnh
`models --set ... --yes` để người duyệt chạy. Chạy tay: `python tools/cpk/cpk_init.py audit` (`--since 2027-01-01`,
`--no-open`); orchestrator tự chạy sau mỗi `audit_every_runs` lần chạy. Việc làm tay trong phiên không có trong
`effort.csv` trừ khi bạn thêm dòng (xem `/usage`).
