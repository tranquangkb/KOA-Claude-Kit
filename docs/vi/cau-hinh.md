# Cấu hình: stack, gói, vai, gate, CI, tài liệu

Tra cứu khi đổi `.claude/roles.yaml`, thêm stack, đọc kết quả gate.
Lối vào: [README](../../README.vi.md). [English](../configuration.md)

## Tech stack, gói chất lượng và vai

Thư viện là dữ liệu: mỗi stack là `tools/cpk/library/stacks/<id>/` (`stack.yaml`, `rules.md`, `scaffold/` nếu có), mỗi
gói là `tools/cpk/library/packs/<id>/`. Thứ tự tìm: `<dự án>/.cpk/` > `$CPK_LIBRARY` > `~/.cpk/` > thư viện của Kit.

- **Stack (9), đều có code nền:** python, typescript-react, node, go, java, terraform, docker, mql5, docs.
- **Gói (9):** token, security (mặc định cho code), performance, pentest, license, accessibility, observability,
  reliability, privacy.
- **Luật code:** `.claude/rules/kit/15-clean-code.md` cho mọi ngôn ngữ, `kit/stack-<id>.md` cho từng stack (chỉ nạp
  khi làm với file của stack), `kit/pack-<id>.md` cho từng gói. Phần thêm của bạn đặt trong
  `.claude/rules/project/stack-<id>.md` (cùng phần đầu `paths:`).
- **Code nền:** dự án nhỏ nhất qua được lệnh kiểm của stack (một module, một test), tên dự án đã điền sẵn.
  `stack.yaml` → `starter.next` là lệnh chạy sau đó (ví dụ `npm install`); `starter.generator` là trình tạo chính
  thức, chỉ dùng khi có `--generator`.

### roles.yaml

`.claude/roles.yaml` là nguồn chung (cú pháp JSON để không cần thư viện; có PyYAML thì viết YAML thường được):

| Khóa | Nội dung |
|---|---|
| `project` | tên, loại, lệnh đo, `lang` (ngôn ngữ viết cho người) |
| `stack` | stack, thư mục gốc, mẫu file, lệnh cho GT-BUILD, GT-CLEAN, độ phủ |
| `packs` | gói đang bật |
| `agents` | vai: `write` (được sửa), `tools`, `allow` (lệnh Bash cụ thể), `model`, `effort`, `max_turns`, `job` (hướng dẫn cho vai ghi file), `own_file` (dự án tự viết file agent; Kit không sinh ra), `review` ([Thêm reviewer](#thêm-reviewer)) |
| `token` | trần token và tiền ([Token và chi phí](van-hanh.md#token-và-chi-phí)) |
| `sandbox` | `enabled`, `allowed_domains` |
| `project.known_findings` | `base`: lệnh kiểm tra của GT-CLEAN hay GT-SEC bị trượt thì chạy lại trên commit gốc của nhánh, gate chỉ trượt khi có lỗi mới (`tools/cpk/known.py`). `init` đặt sẵn khi dự án đã có code. So sánh được: ruff, vulture, jscpd, semgrep, bandit. Lộ bí mật và gói có lỗ hổng luôn trượt. Bỏ dòng này: lỗi nào cũng trượt |
| `project.coverage_when` | `task`: GT-COVERAGE chạy khi đề bài yêu cầu, khi gọi `--only GT-COVERAGE`, và trong CI do Kit sinh. `init` đặt sẵn khi dự án đã có code, vì gate này chạy lại toàn bộ test. Bỏ dòng này: chạy ở mọi lượt đầy đủ |
| `security_review` | `enabled`, `agent`, `triggers` (mẫu file nhạy cảm) |
| `shared_write`, `enforce`, `humans` | file mọi vai được sửa; chế độ hook; người duyệt, người gộp, người nhận báo cáo |
| `models` | hồ sơ model và người duyệt đã xác nhận chưa ([Model cho từng vai](van-hanh.md#model-cho-từng-vai)) |
| `custom_gates` | gate dự án tự thêm: `name`, `what`, `run` (`stack`, `command`), `when` (every, full, task), `ci`, `ci_install` (gói `pip` hoặc `npm` đã ghim phiên bản); do [propose.py](workflow-giao-viec.md#agent-review-và-một-pull-request) ghi, được sinh vào `gates/` và CI |

Sửa xong chạy `apply` (riêng model thì `cpk_init.py models` làm cả hai). Ví dụ: đổi model của tester sang sonnet, cho một vai chạy thêm một lệnh, thêm thư mục được
sửa, tắt sandbox.

### Thêm reviewer

Task nào cũng có `reviewer` chung, còn file nhạy cảm thì gọi `security-reviewer`. Muốn soát kỹ một mặt (kiến trúc,
test, cách ly dữ liệu...), thêm một vai vào `agents` trong `.claude/roles.yaml` rồi chạy `apply`:

```json
{"name": "arch-reviewer", "read_only": true, "model": "sonnet", "keep_model": true,
 "review": {"focus": "Module boundaries: src/core never imports src/web. ADRs match the code.",
            "when": ["src/**", "docs/adr/**"]}}
```

- `focus` (bắt buộc): vai này kiểm gì trước. Nội dung được đưa vào file agent và vào câu lệnh review.
- **Dự án có workflow giao việc thì phải vẽ thêm vai đó**: hình vẽ quyết định ai review, reviewer chỉ có trong
  `roles.yaml` thì không chạy (`apply` có cảnh báo). `delivery_flow.py show-template review-board` vẽ đủ các vai.
- `when`: mẫu file; orchestrator chỉ gọi khi có file đổi khớp một mẫu. Bỏ trống khóa này thì soát mọi task. Reviewer
  không được gọi sẽ được nêu tên khi chạy và trong `state.json` (`reviewers_not_called`).
- `model`: mỗi reviewer một model. `keep_model` giữ nguyên model khi áp [hồ sơ model](van-hanh.md#model-cho-từng-vai);
  không có khóa này thì theo model reviewer của hồ sơ.
- Chính `reviewer` cũng đặt được `focus`, nhưng không có `when`. `security-reviewer` vẫn dùng `security_review.triggers`.
- Các reviewer chạy lần lượt trong phiên chỉ đọc; FAIL đầu tiên dừng task nên các vai sau không chạy. Kết quả:
  `evidence/<task>/review.json` (vai đầu) và `review-<vai>.json`. Mỗi vai tốn gần bằng lượt review chung, nên hãy dùng
  `when`.
- [examples/03-four-reviewers](../../examples/03-four-reviewers/README.vi.md) thêm sẵn bốn reviewer như vậy kèm checklist, sửa lại là dùng.
- Khai sai (gõ nhầm khóa, `when` không phải danh sách, vai không `read_only`) thì `apply` từ chối, còn orchestrator
  dừng trước khi chạy agent nào.

### Thêm stack

- Ngôn ngữ chưa có trong thư viện (Rust, C#, Kotlin...): init và apply tự tạo khung trong `.cpk/stacks/<id>/`;
  GT-BUILD trượt có chủ ý tới khi có lệnh thật.
- Gõ `/cpk-stack`: Claude soạn `stack.yaml`, `rules.md` và có thể cả `scaffold/` từ nguồn chính thức vào
  `stacks-draft/<id>/`.
- Người duyệt đọc xong: `python3 tools/cpk/cpk_init.py adopt-stack stacks-draft/rust --target .`, hoặc thêm `--user`
  để ghi vào `~/.cpk/stacks/` dùng cho mọi dự án (hoặc đặt thư viện của nhóm ở `$CPK_LIBRARY`). Rồi `apply`.

## Gate

| Gate | Kiểm gì | Nguồn |
|---|---|---|
| GT-IN | task brief đủ trường và đã duyệt | orchestrator |
| GT-BUILD | format, lint, typecheck, test, build của từng stack | stack |
| GT-CLEAN | độ phức tạp, code chết, lặp code, chiều phụ thuộc | stack |
| GT-COVERAGE | độ phủ test (mặc định 80%, biến `COV_MIN`) | stack |
| GT-COMMIT | thông điệp commit (Conventional Commits hoặc `T###:`) | chung |
| GT-KB | tri thức đã duyệt còn khớp nguồn; mục không nguồn và yêu cầu bắt buộc chưa có task được ghi chú; workflow giao việc và bản các task đang mở giữ vẫn khớp gate và CI ([workflow-giao-viec.md](workflow-giao-viec.md#khi-gate-hoặc-ci-thay-đổi)) | chung ([koa.md](koa.md)) |
| GT-MEASURE | lệnh đo của dự án | dự án |
| GT-CONTEXT | phần luôn nạp (CLAUDE.md, luật) dưới trần token | gói token |
| GT-SEC, GT-PERF, GT-PENTEST, GT-LICENSE, GT-A11Y | theo gói | gói |
| GT-GUARD | không đụng vùng cấm so với `main` | chung |
| GT-SCOPE | file đổi nằm trong phạm vi của vai | orchestrator |
| GT-REVIEW | reviewer PASS (và security-reviewer, các reviewer khai thêm nếu có chạy) | orchestrator |
| GT-HUMAN | người duyệt: task đòi gate này thì dừng trước khi gộp; người duyệt tự gộp | người |

```bash
bash gates/run_gates.sh                     # đủ
bash gates/run_gates.sh --quick             # bỏ gate chậm
bash gates/run_gates.sh --task T004 --require GT-BUILD,GT-SEC
bash gates/run_gates.sh --only GT-CLEAN --stacks python
bash gates/run_gates.sh --all               # cả gate chỉ chạy khi task đòi (GT-PENTEST)
```

Bốn kết quả: **PASS**, **FAIL**, **NOT_RUN** (thiếu công cụ hoặc bị bỏ qua), **STALE** (bằng chứng hoặc review gắn với
commit khác commit hiện tại). Chỉ gate ghi trong "Required gates" của task (cộng GT-GUARD) làm task trượt; với gate đó,
NOT_RUN và STALE cũng tính là trượt, và gate mà `run_gates.sh` không có lệnh (ví dụ GT-MEASURE khi dự án chưa có lệnh
đo) ghi NOT_RUN và trượt. Trước khi gộp, orchestrator đọc lại `summary.md` và đòi mỗi gate task đòi phải PASS cho đúng
commit đang gộp. Log và `summary.md` ở `evidence/<task>/`.
Bí mật trong log được che theo một danh sách mẫu (`tools/status/redact.py`), không phải bảo đảm tuyệt đối: đừng dùng
mật khẩu thật trong test. GT-GUARD cần nhánh gốc: đặt `BASE_REF` khi nhánh đó không phải `main`.

## CI và pre-commit

- `.github/workflows/ci.yml` sinh từ roles.yaml: một job tìm stack có thay đổi, mỗi stack một job, một job chung (bảo
  mật, giấy phép...), một job tổng hợp in bảng gate. Action ghim theo mã commit (`tools/cpk/library/ci-pins.json`);
  Dependabot cập nhật. Stack không chạy được trên CI (MQL5) được ghi kèm lý do.
- `.github/workflows/claude.yml`: gọi Claude khi nhắc `@claude` trong issue hoặc PR, chỉ khi người nhắc có tên trong
  biến repo `CLAUDE_ALLOWED_USERS` (các login cách nhau bằng dấu phẩy, không dấu cách), hoặc là tài khoản chủ repo khi
  chưa đặt biến. Repo của tổ chức thì cần đặt biến. Cần Claude GitHub App (`/install-github-app` trong Claude Code) và secret
  `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`); không dùng secret thì xóa file này.
- Bảo vệ `main` để nhánh này chỉ nhận thay đổi qua pull request đã qua CI: trong Settings > Branches của repo (hoặc
  Rules > Rulesets), bật yêu cầu pull request trước khi gộp, yêu cầu status check `summary`, và chặn force push.
  Orchestrator gộp task vào `main` trên máy; khi có luật này, hãy đẩy nhánh task lên và mở pull request thay vì đẩy `main`.
- GT-GUARD làm trượt pull request có sửa vùng cấm. Khi thay đổi đó là cố ý (rule mới, gate, công cụ của Kit), người có
  quyền ghi gắn nhãn `protected-change-approved` vào PR và CI chạy lại. Có commit mới thì gỡ rồi gắn lại nhãn, để mỗi
  thay đổi đều được xem.
- `ci.yml` dùng `pull_request`, không dùng `pull_request_target`, token chỉ đọc và không có secret, nên PR từ fork vẫn
  chạy CI mà không chạm được gì của bạn.
- Pre-commit: `pipx install pre-commit && pre-commit install --hook-type pre-commit --hook-type commit-msg`. Kiểm nhanh
  format, lint, khóa bí mật, thông điệp commit; kiểm đủ vẫn là `run_gates.sh`.

## Tài liệu, OneDrive và SharePoint

```bash
pip install "markitdown[pdf,docx,pptx,xlsx]"
python3 tools/kb/build_kb.py --src "<thư mục tài liệu>" --source-url-base "<link SharePoint của thư mục đó>"
```

Chuyển PDF, Word, Excel, PowerPoint, HTML, CSV, Markdown thành Markdown trong `kb/sources/`; mỗi file ghi nguồn, link,
ngày, SHA-256, kèm mục lục `kb/INDEX.md`. Lần sau chỉ chuyển file mới hoặc đã đổi. PDF scan hoặc bảng khó:
`--engine docling`. `start` tự chạy bước này; `/cpk-kb` chạy cả quy trình tri thức và hỏi trước quy định công ty có
cho chép tài liệu không.

Tài liệu trên SharePoint: cách đơn giản nhất là đồng bộ thư viện bằng OneDrive rồi dùng thư mục đó (`--docs` khi chạy
`start`). Connector Microsoft 365 của Claude và Work IQ MCP của Microsoft cần admin của tenant; so sánh trong
`templates/mcp/README.md`.
