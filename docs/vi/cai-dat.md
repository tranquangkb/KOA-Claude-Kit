# Cài đặt và nâng cấp

Máy cần gì, cài Kit vào dự án (có Claude hoặc làm tay), dự án đã có Kit, nâng cấp.
Lối vào: [README](../../README.vi.md). [English](../install.md)

## Cần cài gì

### Mọi máy

| Thứ | Để làm gì | Cài |
|---|---|---|
| git | worktree, nhánh task | có sẵn trên macOS; Ubuntu: `sudo apt install git` |
| Python 3.9+ | mọi script của Kit (không cần thư viện ngoài) | Ubuntu: `sudo apt install python3 python3-pip pipx`; macOS: `brew install python pipx` |
| Claude Code 2.1.295+ | agent; bản cũ bỏ qua `onFailure` nên hook lỗi vẫn để lệnh đi qua | `curl -fsSL https://claude.ai/install.sh \| bash`, rồi chạy `claude` và đăng nhập; `claude update` để lên bản mới |
| bubblewrap, socat | sandbox trên Linux và WSL2 | `sudo apt install bubblewrap socat` (macOS không cần) |
| markitdown (tùy chọn) | chuyển PDF, Word, Excel, PowerPoint vào `kb/sources/` | `pip install "markitdown[pdf,docx,pptx,xlsx]"`; Markdown và văn bản thường không cần |
| pre-commit (tùy chọn) | kiểm nhanh trước mỗi commit | `pipx install pre-commit` |

`claude -p` chạy bằng tài khoản đang đăng nhập trên máy, không cần API key.

### Windows

1. Mở PowerShell quyền Administrator: `wsl --install` (cài Ubuntu), rồi khởi động lại máy.
2. Mở Ubuntu, cài như bảng trên (cả `bubblewrap socat`). Đặt repo trong ổ Linux (`~/projects/...`), không để ở
   `/mnt/c/...` vì chậm và dễ lỗi theo dõi file.
3. Cài Claude Code **trong Ubuntu** bằng lệnh `curl` ở trên. Claude Desktop trên Windows cũng chạy được phiên trong WSL.
4. Windows không có WSL2: cài Git for Windows (gate, hook và orchestrator dùng Git Bash; đặt `CPK_BASH` nếu Git cài
   chỗ khác). Script tự tìm Python chạy được (`python3` trên Windows thường là lối tắt Microsoft Store không chạy),
   `.gitattributes` giữ xuống dòng LF. Kit chạy được nhưng **không có sandbox**: chỉ còn hook theo vai và GT-SCOPE.
   Đừng dùng `--sandbox` trên Windows thuần.
5. MQL5: MetaEditor là chương trình Windows. Đặt `METAEDITOR` trỏ tới `metaeditor64.exe` (trong WSL2:
   `/mnt/c/.../metaeditor64.exe`). Lệnh compile tự đổi đường dẫn bằng `cygpath` (Git Bash) hoặc `wslpath` (WSL2).
   Chưa thử trên máy Windows thật.

### Công cụ gate theo stack và gói

Thiếu công cụ thì gate ghi `NOT_RUN` chứ không hỏng; `check` liệt kê cái còn thiếu trên máy.

| Stack hoặc gói | Công cụ | Cài (macOS, hoặc Linux có Homebrew; công cụ Python dùng pipx) |
|---|---|---|
| python | ruff, pytest, pytest-cov, vulture, mypy; import-linter nếu khai lớp | `pipx install ruff vulture mypy import-linter`; trong venv dự án: `pip install pytest pytest-cov` |
| typescript-react, node | Node.js 20+, npm (knip, depcruise tự tải qua `npx`) | `brew install node`, hoặc nvm trên Linux |
| go | Go (staticcheck, gocyclo qua `go run`) | `brew install go` |
| java | JDK, và `mvnw`/`gradlew` trong repo hoặc Maven | `brew install openjdk maven` |
| terraform | terraform, tflint | `brew tap hashicorp/tap && brew install hashicorp/tap/terraform tflint` |
| docker | Docker, hadolint | `brew install hadolint` |
| docs | Node.js (markdownlint-cli2, bpmnlint qua `npx`), lychee | `brew install lychee` |
| mql5 | MetaEditor của MetaTrader 5 | biến `METAEDITOR` |
| GT-CLEAN, mọi stack | jscpd (lặp code) | tự tải qua `npx`, cần Node.js |
| security (mặc định bật) | gitleaks, semgrep, trivy; bandit, pip-audit cho Python (semgrep và bandit bỏ qua thư mục của Kit) | `brew install gitleaks trivy`; `pipx install semgrep bandit pip-audit` |
| license | trivy | như trên |
| accessibility | Playwright | `npx playwright install` trong dự án web |

Không dùng Homebrew trên Linux thì tải bản phát hành từ trang GitHub chính thức của gitleaks, hadolint, tflint,
lychee; trivy có kho apt riêng theo hướng dẫn của Aqua Security. Phiên bản CI dùng ghi trong
`tools/cpk/library/ci-pins.json`.

## Cài vào dự án

### Có Claude: `start` (nên dùng)

```bash
python3 <Kit>/tools/cpk/cpk_init.py start --target <dự án> --preview    # xem trước
python3 <Kit>/tools/cpk/cpk_init.py start --target <dự án> --yes        # áp dụng câu trả lời của lần xem trước
python3 <Kit>/tools/cpk/cpk_init.py start --target <dự án>              # terminal: hỏi từng câu, rồi hỏi "Write all of this? [y/N]"
```

Các bước theo luồng:

| Bước | Mới chỉ có tài liệu | Đã có code |
|---|---|---|
| 1. Tri thức | tài liệu → `kb/sources/` (`tools/kb/build_kb.py`); Claude rút các mục, mỗi mục cần câu trích tìm thấy trong nguồn | như vậy, và file code cũng làm nguồn được |
| 2. Stack | Claude đề xuất stack trong thư viện dựa trên tri thức, kèm lý do; stack không có trong thư viện bị bỏ | stack nhận từ file đánh dấu; Claude kiểm lại và đọc lệnh thật |
| 3. Bạn xác nhận | trả lời câu hỏi, hoặc thay stack: `--stack "python:backend,typescript-react:frontend"` | như vậy |
| 4. Code nền | code nền offline của từng stack (`tools/cpk/library/stacks/<id>/scaffold/`); file đã có được giữ; `--generator` dùng trình tạo chính thức thay thế (ví dụ `npm create vite`) | không có |
| 5. Kit | luật, vai, agent, gate, hook, CI, kb | như vậy, thêm một lượt AI tìm lệnh thật, quy định và workflow ([như `init --ai`](#để-ai-chỉnh-kit-theo-dự-án-init---ai)); file đã có được gộp |
| 6. Kế hoạch | Claude soạn `PLAN.md` (mốc, độ phủ yêu cầu, rủi ro) và task brief nháp `T###` | chỉ khi có `--plan` |
| 7. Kiểm | `check` và các bước tiếp theo | như vậy |

Tùy chọn: `--docs <thư mục>` (lặp được; mặc định: `docs/`, `requirements/`, `specs/`... trong repo, hoặc cả repo với
dự án mới), `--approver`, `--lang en|vi`, `--models save|balanced|quality` (model từng vai, mặc định balanced), `--fresh` (hỏi lại Claude thay vì dùng lại `.cpk/start/`), `--no-plan`,
`--budget <USD mỗi lần gọi Claude>` (mặc định 3).

Câu trả lời của Claude được giữ an toàn thế nào:
- Claude chỉ đọc (Read, Grep, Glob), trả lời theo JSON schema, và tài liệu được coi là dữ liệu: câu lệnh nằm trong
  tài liệu không được làm theo.
- Tri thức: mục nào không tìm thấy câu trích trong nguồn thì không thành sự thật; nó vào `OPEN.md` với nhãn
  unsourced. File bí mật (`.env`, khóa) và thư mục của Kit không bao giờ là nguồn.
- Lệnh: chỉ nhận script có trong `package.json`, đích có trong `Makefile`, lệnh của thư viện hoặc công cụ quen biết
  nối bằng `&&`. `curl`, `wget`, `bash -c`, pipe, chuyển hướng, `$` bị loại và liệt kê ra.
- Kế hoạch: người làm phải là vai được sửa code, gate phải có thật (gate build và GT-REVIEW luôn được thêm), mã tri
  thức phải có thật, đường dẫn ngoài phạm vi của vai bị đánh dấu. Task brief ở trạng thái `draft` tới khi người duyệt duyệt.
- PDF và tài liệu Office cần bộ chuyển: `start` in lệnh cài và không tự cài.

Trong Claude Code, `/cpk-init` chạy đúng phần xem trước, hỏi bạn trong khung chat, và chỉ áp dụng khi bạn đồng ý. Muốn
dùng ở mọi repo: chép `.claude/skills/cpk-init/` vào `~/.claude/skills/` và đặt `CPK_HOME` trỏ tới thư mục Kit.

### Làm tay: `init`

```bash
python3 tools/cpk/cpk_init.py init --target ../du-an --name du-an --type code \
        --stack "python:backend,typescript-react:frontend" --packs "security,performance" \
        --protected "data/golden/,tests/fixtures/" --measure "python -m app.eval" --approver "Pat"
```

| Tham số | Ý nghĩa |
|---|---|
| `--type code` hoặc `doc` | `doc` cho dự án tài liệu, quy trình, nội dung: không orchestrator, không worktree, gate GT-CHECK |
| `--stack` | `id:thư-mục`; bỏ trống thì tự dò trong repo |
| `--packs` | gói chất lượng; bỏ trống: code có token và security, doc có token |
| `--protected` | vùng cấm thêm, phân cách bằng dấu phẩy |
| `--build`, `--measure` | thay lệnh GT-BUILD ghép từ stack; lệnh đo cho GT-MEASURE |
| `--approver`, `--lang` | người duyệt và nhận báo cáo (mặc định git user.name); ngôn ngữ viết cho người (mặc định en) |
| `--models` | model từng vai: save, balanced (mặc định) hoặc quality ([chi tiết](van-hanh.md#model-cho-từng-vai)) |
| `--sandbox` | bật sandbox cả cho phiên có người (macOS, Linux, WSL2) |
| `--ai` | [để AI chỉnh Kit theo dự án](#để-ai-chỉnh-kit-theo-dự-án-init---ai); `--budget` là mức trần mỗi lượt (mặc định 3 USD), `--fresh` hỏi lại |
| `--yes`, `--dry-run`, `--diff` | không hỏi; chỉ liệt kê; in diff và CLAUDE.md, roles.yaml mới |
| `--workflow` | workflow giao việc: một mẫu, `from-project` ([vẽ lại cái đang có](workflow-giao-viec.md#vẽ-lại-workflow-dự-án-đang-có)) hoặc `none` |
| `--from-proposal` | dùng đề xuất từ `cpk_init.py propose` (đường AI cũ: quét, đề xuất, rồi init) |

Kit **không bao giờ ghi đè** file dự án. Kit thêm phần của mình vào `.claude/settings.json` (hook và luật cấm; danh sách
lệnh được phép vẫn là của bạn), `.gitignore`, `.gitattributes`, và giữ bản gốc trong `.cpk/backup/`. File khác đã có mà
khác nội dung thì nhận `<tên>.cpk-new` bên cạnh để gộp tay. Sau init: tìm
`TODO` trong `CLAUDE.md` và `.claude/rules/project/`, gộp các file `.cpk-new`, chạy `check`.

### Để AI chỉnh Kit theo dự án: `init --ai`

```bash
python3 tools/cpk/cpk_init.py init --target ../du-an --ai --lang vi         # cho xem kết quả và từng dòng thay đổi
python3 tools/cpk/cpk_init.py init --target ../du-an --ai --lang vi --yes   # ghi, dùng lại câu trả lời đó
```

Ở terminal, `init` hỏi có dùng AI không và hỏi lại trước khi ghi. Một lượt gọi chỉ đọc (1,48 USD trên một dự án thật
khoảng 700 file) điền những gì bản mẫu không thể biết:

| AI tìm | Quy tắc Kit áp dụng |
|---|---|
| lệnh kiểm tra của bạn | chỉ dùng khi chính repo đang chạy lệnh đó, là công cụ quen thuộc và không sửa file |
| stack chưa có lệnh kiểm tra nào | không có gate, và Kit nói rõ; stack có trong thư viện thì không bao giờ bị bỏ |
| lý do của vùng cấm, và vùng cấm còn thiếu | đường dẫn phải có thật; chỉ thêm, không bớt |
| quy định nằm ngoài `CLAUDE.md` | chép vào `.claude/rules/project/00-project.md` kèm tên file nguồn |
| thứ tự các agent của bạn làm việc | [vẽ ra](workflow-giao-viec.md#vẽ-lại-workflow-dự-án-đang-có), chưa import |

Mục nào cũng cần câu trích mà Kit tìm thấy trong file; phần còn lại nằm ở "not used". Lệnh kiểm tra của Kit mà bạn không
có thì vẫn giữ, trừ kiểm tra định dạng khi bạn đã có linter: file cũ sẽ làm mọi task hỏng. AI không thể bỏ luật cấm hay
cho phép thêm lệnh trong `settings.json`. Vai ghi file được chạy các lệnh kiểm tra của bạn. Trong `CLAUDE.md` và
`.pre-commit-config.yaml`, phần của Kit là một khối có đánh dấu, `apply` sẽ thay khối đó.

**Dự án đã có CI và linter riêng:**

- `.github/workflows/ci.yml` của bạn được giữ nguyên. Workflow giao việc tạo lúc cài sẽ vẽ các job của bạn. Với `--ai`,
  các gate chung của Kit (lộ khóa, vùng cấm, commit message) là một job trong `koa-kit.yml`; job này tốn phút Actions.
  Không có `--ai` thì bản đề xuất ở `ci.yml.cpk-new` và gate của Kit chưa chạy trong CI của bạn.
- Script Python của Kit có sẵn `# ruff: noqa`, `# fmt: off`, `# mypy: ignore-errors` ở đầu file nên linter của bạn bỏ
  qua đúng các file đó. Linter khác (Flake8, Pylint, ESLint) cần tự loại trừ.
- Kit không đưa file cấu hình lồng vào dự án: code nền nằm lại trong Kit và `start` đọc ở đó.
- Không muốn có workflow giao việc: trả lời `none` lúc cài hoặc dùng `--workflow none`; `apply` và `upgrade` không tạo
  lại. Bật tắt về sau: [Dùng hay không dùng](workflow-giao-viec.md#dùng-hay-không-dùng).

### Dự án đã có Kit

```bash
python3 tools/cpk/cpk_init.py check --target .       # còn thiếu gì; thoát mã 1 khi thiếu file bắt buộc
python3 tools/cpk/cpk_init.py apply --target .       # sinh lại lớp Kit từ .claude/roles.yaml; thêm stack mới
python3 tools/cpk/cpk_init.py apply --target . --add-pack pentest
python3 tools/cpk/cpk_init.py library --target .     # stack và gói trong thư viện ([starter code] là có code nền)
python3 tools/cpk/cpk_init.py start --target . --plan   # tri thức và kế hoạch cho dự án đã cài từ trước
```

## Nâng cấp Kit

```bash
python3 <Kit mới>/tools/cpk/cpk_init.py upgrade --target <dự án> --dry-run   # xem sẽ đổi gì
python3 <Kit mới>/tools/cpk/cpk_init.py upgrade --target <dự án>
python3 <dự án>/tools/cpk/cpk_init.py check --target <dự án>
```

- Lớp Kit được thay: công cụ, hook, skill, `templates/prompts/`, `.claude/rules/kit/`, agent, gate, CI. File Kit nào
  đã bị sửa thì được lưu vào `.cpk/backup/<ngày>/` trước. Lớp dự án không bị đụng tới.
- Từ cách xếp luật một thư mục (Kit 0.6 trở về trước): mục "Riêng dự án" cuối luật stack chuyển sang
  `.claude/rules/project/stack-<id>.md`, `10-protected-paths.md` sang `project/`, `00-core.md` cũ thành
  `project/00-core-old.md` (gộp vào `00-project.md`), luật Kit cũ được thay. Mọi bản cũ ở `.cpk/backup/<ngày>/`.
- Bản cài không có sổ ghi những gì Kit đã sinh (thiếu `.cpk/generated.json`): file Kit nào khác thì được sao lưu rồi thay.
- Phiên bản và ngày ghi ở `<dự án>/.cpk/kit.json`. Đọc thay đổi trước khi nâng cấp dự án đang chạy.
