# KOA Kit for Claude Code

[![CI](https://github.com/tranquangkb/KOA-Claude-Kit/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/tranquangkb/KOA-Claude-Kit/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-0.7.0-informational.svg)](CHANGELOG.md)

**Chạy mọi dự án với Claude Code theo cùng một cách an toàn: tri thức có nguồn, kế hoạch, agent theo tech stack và gate kèm bằng chứng.**

[English](README.md) · [Tiếng Việt](README.vi.md) · Phiên bản 0.7.0 · [Apache 2.0](LICENSE) · [Tài liệu](#tài-liệu)

Trỏ Kit vào một thư mục tài liệu, hoặc vào code sẵn có. Một lệnh đọc nó cùng Claude, biến thành tri thức có nguồn, đề
xuất hoặc nhận ra tech stack, viết code nền khi chưa có code, cài luật, agent và gate, rồi soạn kế hoạch. Người vẫn
quyết mọi việc quan trọng.

> [!NOTE]
> KOA Kit for Claude Code là dự án cộng đồng, không do Anthropic làm hay bảo trợ. Chữ "Claude" trong tên chỉ để nói
> Kit dùng với công cụ nào.
>
> **Bản còn sớm.** Orchestrator đã chạy trọn một task nhỏ trên một dự án Python thật bằng phiên Claude Code thật (agent
> viết code, gate, reviewer, dừng chờ người duyệt), trên Linux trong WSL2. `start`, việc rút tri thức và agent song song
> mới thử bằng Claude giả. Xem [điều chưa thử](docs/vi/an-toan.md#giới-hạn-và-điều-chưa-thử).

## Vì sao dùng KOA Kit

- **Không có nguồn thì không thành sự thật.** Yêu cầu, ràng buộc, thuật ngữ được rút từ tài liệu và code, mỗi mục kèm
  câu trích mà script đã tìm thấy trong nguồn (KOA có sẵn trong Kit). Mục nào không có thì vào `OPEN.md`, không vào kế hoạch.
- **Một chuẩn KOA, ở đây và trong Copilot.** Tri thức còn được ghi thành gói Markdown, báo cáo và tài liệu theo một
  chuẩn đầu ra (chế độ, mẫu, cổng chất lượng 14 mục), giống từng file với
  [KOA-M365-Agent](https://github.com/tranquangkb/KOA-M365-Agent) cho Microsoft 365 Copilot.
- **Mỗi dự án một workflow, từ file BPMN.** Vẽ workflow của dự án bằng BPMN 2.0; Claude chỉ làm bước hiện tại, ghi lại,
  và dừng ở bước cần duyệt, việc duyệt chỉ người làm. Kit làm theo file, không phải engine BPMN.
- **Agent có giới hạn.** Mỗi tech stack một vai agent, chỉ được sửa thư mục của mình; hook, sandbox và reviewer chỉ đọc
  giữ thêm một lớp.
- **Xong nghĩa là có bằng chứng.** Gate (build, code sạch, độ phủ, bảo mật, tri thức...) ghi log theo task; gate chưa
  chạy là `NOT_RUN`, không bao giờ tính là đạt.
- **Người quyết.** Tri thức, task brief, việc gộp code và mọi thứ gửi ra ngoài chờ người duyệt ghi trong `roles.yaml`.
- **File của bạn vẫn là của bạn.** Lớp Kit được thay khi nâng cấp; lớp dự án (CLAUDE.md, luật riêng, tri thức, kế
  hoạch, task, code) không bao giờ bị ghi đè.

## Cài đặt

**Cần có:** git, Python 3.9+, và [Claude Code](https://code.claude.com/docs) 2.1.295 trở lên, đã đăng nhập. Linux và
WSL2 cần thêm `bubblewrap` và `socat` cho sandbox. Tùy chọn: `markitdown` để đọc PDF và tài liệu Office.

```bash
git clone https://github.com/tranquangkb/KOA-Claude-Kit ~/cpk   # hoặc giải nén Kit ở đâu cũng được
python3 ~/cpk/tools/cpk/cpk_init.py start --target ../du-an --preview   # xem trước: chỉ ghi kb/sources/ và .cpk/start/
python3 ~/cpk/tools/cpk/cpk_init.py start --target ../du-an --yes       # áp dụng câu trả lời của lần xem trước
```

<details>
<summary>Windows, macOS, công cụ gate và mọi tùy chọn</summary>

Windows: làm trong WSL2 (`wsl --install`), ở đó sandbox chạy được. Windows thuần chạy không có sandbox. macOS không cần
gói thêm. Công cụ gate theo stack (ruff, eslint, gitleaks, trivy...) là tùy chọn: thiếu thì gate đó ghi `NOT_RUN`. Tất
cả những điều này, cùng mọi tùy chọn của `start` và `init`, ở [docs/vi/cai-dat.md](docs/vi/cai-dat.md).
</details>

Lệnh và thư mục giữ tên ngắn `cpk` của Kit (`cpk_init.py`, `/cpk-init`, `.cpk/`, `CPK_HOME`), để các dự án cài trước
khi đổi tên vẫn nâng cấp được như cũ.

**Kiểm đã cài đúng chưa:**

```bash
cd ../du-an
python3 tools/cpk/cpk_init.py check --target .     # liệt kê phần còn thiếu; mã thoát 0 là Kit đủ
python3 tools/koa/koa.py check                     # GT-KB PASS: tri thức khớp với nguồn
```

## Cách hoạt động

`start` xem thư mục rồi chọn luồng:

| Dự án của bạn | Luồng |
|---|---|
| **Mới chỉ có tài liệu** | tài liệu → tri thức → stack đề xuất từ tri thức → bạn xác nhận stack và model từng vai → code nền → Kit → kế hoạch và task nháp |
| **Đã có code và tài liệu** | tài liệu và code → tri thức → stack nhận từ code → bạn xác nhận stack và model từng vai → Kit (không ghi đè gì) → kế hoạch khi có `--plan` |

Sau đó mọi việc đi theo cùng một vòng:

**Duyệt tri thức → duyệt task → agent làm trong worktree riêng → gate → review chỉ đọc → gộp → trang trạng thái**

1. Đọc `kb/summary.md`, trả lời `OPEN.md`, duyệt các mục tri thức bạn đồng ý: `python tools/koa/koa.py approve REQ-001 --by "<tên>"`.
2. Đọc `PLAN.md` và task brief nháp trong `tasks/`; đổi `status: approved` ở task muốn bắt đầu.
3. Chạy một task: `python tools/orchestrator/run_task.py T001`, hoặc làm trong Claude Code. Chạy mọi task đã duyệt theo thứ
   tự phụ thuộc: `python tools/orchestrator/run_queue.py run`.
4. Xem tiến độ, gate và chi phí trực tiếp: `python3 tools/status/serve.py`, rồi mở http://127.0.0.1:8765 (xem bên dưới).
5. Cứ 20 lần chạy, audit agent gợi ý model rẻ hơn hoặc mạnh hơn cho từng vai và rule nên gọn lại (`cpk_init.py audit`);
   không gì đổi tới khi bạn chạy lệnh `cpk_init.py models` mà nó đưa. Xem [model từng vai và audit](docs/vi/van-hanh.md#model-cho-từng-vai).

Trong Claude Code, `/cpk-init` dẫn qua `start` ngay trong khung chat.

**Xem trọn một lượt:** [examples/](examples/README.vi.md) có một dự án chỉ có tài liệu và một dự án đã có code chạy
qua `start`, kèm mọi file Kit viết ra và script chạy lại không cần mạng.

## Trang tiến độ

`python3 tools/status/serve.py` mở một trang trực tiếp ở http://127.0.0.1:8765, đọc những gì Kit đã ghi ra và tự
cập nhật 5 giây một lần:

![Bảng: task chia bốn cột kèm kết quả gate](docs/images/progress-board.png)

![Workflow của một task: làn theo vai, gate có nhánh đạt và trượt, CI, người duyệt](docs/images/progress-workflow.png)

*Hai ảnh dùng dữ liệu bịa của bản demo.*

- **Bảng:** task chia bốn cột (chưa chạy, đang chạy, bị chặn, xong) kèm kết quả gate, số vòng sửa và chi phí; có ô
  tìm kiếm, menu trái thu gọn thành biểu tượng, nút quay lại, giao diện sáng và tối.
- **Task:** sơ đồ các bước theo kiểu BPMN (bấm vào một ô để xem đầu vào, đầu ra), lịch sử, các agent, các lượt gate
  và các lượt GitHub Actions.
- **Agent, lượt gate, lượt CI:** agent con đã làm gì từng bước; mỗi lệnh gate kèm công cụ, mã thoát, thời gian và lỗi
  tìm thấy; mỗi job CI trong `ci.yml` kèm các bước, gate và artifact. Gate không chạy ghi "not run" kèm lý do.
- **Workflow:** workflow giao việc của dự án (`.claude/delivery/WORKFLOW.bpmn`) kèm các phiên bản và lần duyệt, sáu
  mẫu, nút xuất file cho bpmn.io hoặc Camunda, kiểm một file bạn chọn, orchestrator sẽ chạy gì (agent lần lượt hay
  song song) và một lượt tốn bao nhiêu. Nhập phiên bản mới là lệnh của người duyệt ở terminal, hoặc `tools/delivery/propose.py` cho một agent review hình vẽ rồi gói workflow, gate mới và CI vào một pull request; mỗi task giữ phiên bản
  lúc nó bắt đầu. Cách vẽ: [docs/vi/workflow-giao-viec.md](docs/vi/workflow-giao-viec.md).
- **Gates:** mọi gate theo thứ tự chạy, chạy khi nào, job CI nào chạy nó, lệnh theo từng stack và file nó ghi ra, đọc
  từ `gates/` và `.github/workflows/ci.yml`.

Trang không gọi model nên không tốn token. Trang chỉ mở trên máy này (`--lan` cho điện thoại trong cùng mạng vào, cần
mã truy cập), chỉ đọc, che bí mật trước khi hiện, và log trực tiếp trong `.cpk/live/` không vào git. Dữ liệu CI lấy
bằng `gh api` (chỉ đọc) khi `gh` đã đăng nhập. Trang tĩnh (`tools/status/build_status.py`, rồi mở
`status/index.html`) vẫn dùng được khi không chạy server. Chi tiết:
[docs/vi/van-hanh.md](docs/vi/van-hanh.md#5-xem-kết-quả).

## Bên trong có gì

| Phần | Số lượng | Ở đâu |
|---|---|---|
| Tech stack, mỗi stack có luật, lệnh kiểm và code nền | 9: Python, TypeScript + React, Node, Go, Java, Terraform, Docker, MQL5, docs | `tools/cpk/library/stacks/` |
| Gói chất lượng | 9: token, security, performance, pentest, license, accessibility, observability, reliability, privacy | `tools/cpk/library/packs/` |
| Gate | 17 tên dùng chung (dự án tài liệu dùng GT-CHECK thay GT-BUILD); kết quả PASS, FAIL, NOT_RUN, STALE | `gates/`, [docs/vi/cau-hinh.md](docs/vi/cau-hinh.md#gate) |
| Skill | `/cpk-init`, `/cpk-kb`, `/cpk-stack`, `/write-task-brief`, `/run-gates` | `.claude/skills/` |
| Công cụ | khởi tạo, tri thức (KOA), model từng vai và audit agent, orchestrator, trang trạng thái, sinh CI | `tools/` |
| Chuẩn KOA dùng chung với KOA-M365-Agent | chuẩn tri thức và công cụ kiểm, workflow BPMN, chuẩn đầu ra và mẫu | `tools/koa/`, `templates/koa-output/`, `koa-shared.json` |
| Self-test | 225 ca | `python3 tools/cpk/selftest.py` |

Ngôn ngữ chưa có trong thư viện thành một khung, hoàn thiện bằng `/cpk-stack`.

## Nâng cấp

```bash
python3 <Kit mới>/tools/cpk/cpk_init.py upgrade --target <dự án> --dry-run   # xem sẽ đổi gì
python3 <Kit mới>/tools/cpk/cpk_init.py upgrade --target <dự án>
```

File Kit bạn đã sửa được sao lưu vào `.cpk/backup/<ngày>/` trước khi thay. Bản cài cũ tự chuyển sang cách xếp mới. Chi
tiết: [docs/vi/cai-dat.md](docs/vi/cai-dat.md#nâng-cấp-kit).

## Tài liệu

| Cần | File |
|---|---|
| Hai dự án chạy qua `start`, kèm kết quả | [examples/](examples/README.vi.md) |
| Cài theo hệ điều hành, công cụ gate, mọi tùy chọn, dự án đã có Kit, nâng cấp | [docs/vi/cai-dat.md](docs/vi/cai-dat.md) |
| Hai lớp, ai sửa gì, làm việc hằng ngày, trang trạng thái, token và chi phí | [docs/vi/van-hanh.md](docs/vi/van-hanh.md) |
| Stack, gói, `roles.yaml`, thêm stack, gate, CI, SharePoint | [docs/vi/cau-hinh.md](docs/vi/cau-hinh.md) |
| Workflow giao việc (BPMN): mẫu, luật vẽ kèm ví dụ, agent song song, thêm gate và job CI | [docs/vi/workflow-giao-viec.md](docs/vi/workflow-giao-viec.md) |
| Tri thức (KOA): mã, trạng thái, câu trích, duyệt, gói Markdown, workflow dự án (BPMN), chuẩn đầu ra, GT-KB | [docs/vi/koa.md](docs/vi/koa.md) |
| Lớp bảo vệ, việc chờ người duyệt, xử lý sự cố, giới hạn | [docs/vi/an-toan.md](docs/vi/an-toan.md) |
| Orchestrator chi tiết, thử bằng Claude giả (tiếng Anh) | [tools/orchestrator/README.md](tools/orchestrator/README.md) |

## Bộ mẫu này

Các file riêng của dự án (CLAUDE.md, luật dự án, `kb/`, task T001–T003, `evidence/`, `state/`, `status/`) điền sẵn cho
một dự án giả, **invoice-reader**: công cụ Python đọc hóa đơn PDF và xuất CSV, người duyệt giả tên "Alex". Không có dữ
liệu thật hay khóa bí mật. Cài vào dự án thật thì Kit chỉ chép phần chung và sinh file riêng mới.

## Đóng góp

`main` chỉ nhận thay đổi qua pull request đã qua CI. Đọc [CONTRIBUTING.md](CONTRIBUTING.md) trước (tiếng Anh; issue và
PR viết tiếng Việt cũng được); lỗ hổng bảo mật báo riêng theo [SECURITY.md](SECURITY.md). Các thay đổi ghi trong
[CHANGELOG.md](CHANGELOG.md).

## Giấy phép

[Apache License 2.0](LICENSE). Bạn được dùng, sửa và chia sẻ Kit, kể cả cho mục đích thương mại, miễn là giữ giấy phép
và file [NOTICE](NOTICE), và ghi rõ file nào đã sửa. Giấy phép cũng cấp quyền dùng bằng sáng chế từ người đóng góp.
