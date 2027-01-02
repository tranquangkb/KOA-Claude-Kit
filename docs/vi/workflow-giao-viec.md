# Workflow giao việc: cách vẽ

English: [docs/delivery-workflow.md](../delivery-workflow.md)

Mỗi dự án mô tả cách giao một task trong một file BPMN 2.0, `.claude/delivery/WORKFLOW.bpmn`: agent nào viết, lần
lượt hay cùng lúc, gate và CI nào kiểm, ai review và người nào duyệt ở đâu. Orchestrator
(`tools/orchestrator/run_task.py`) chạy các bước agent đúng như hình vẽ. File được kiểm trước khi dùng, và mọi thứ
orchestrator không chạy được đều bị từ chối, nên hình vẽ không bao giờ hứa một bước không xảy ra.

![Một task dùng mẫu parallel: coder và tester cùng lúc, rồi gate, review, CI và người duyệt](../images/workflow-parallel.png)

## Tóm tắt

1. **Bắt đầu từ một mẫu.** `cpk_init init` tạo sẵn (`--workflow standard|parallel|review-board|docs-only|bugfix|hotfix`). Màn
   Workflow của trang tiến độ hiện file hiện tại và mọi mẫu.
2. **Xuất và vẽ.** Xuất file từ màn Workflow, hoặc `python3 tools/delivery/delivery_flow.py export --out my.bpmn`,
   rồi sửa bằng [bpmn.io](https://demo.bpmn.io) hoặc Camunda Modeler.
3. **Kiểm.** Nút "Check a file…" trên màn Workflow, hoặc `python3 tools/delivery/delivery_flow.py check my.bpmn`.
   Mỗi luật sai được liệt kê kèm ô liên quan, trang tô đỏ ô đó. Kiểm không lưu gì. Trang cũng cho biết orchestrator
   sẽ chạy gì và một lượt tốn bao nhiêu, theo các lượt đã chạy.
4. **Import (chỉ người duyệt).** Ở terminal: `python3 tools/delivery/delivery_flow.py import my.bpmn --by "Tên"`, rồi
   gõ `yes`. File còn lỗi bị từ chối, không đổi gì. Bản cũ được giữ trong `.claude/delivery/versions/` và một dòng
   được ghi vào `.claude/delivery/APPROVALS.md`. Claude không chạy được lệnh này: hook chặn nó và chặn mọi lần ghi vào
   `.claude/delivery/`.
   Hoặc, khi hình vẽ cần gate mới: `python3 tools/delivery/propose.py my.bpmn --by "Tên"` cho một agent review hình vẽ
   và soạn workflow, gate và CI thành một pull request ([bên dưới](#agent-review-và-một-pull-request)).
5. **Task.** Khi bắt đầu, task chép workflow vào `evidence/<task>/workflow.bpmn` và giữ bản đó tới cuối. Bản mới chỉ
   áp dụng cho task mới.

## Các mẫu

| Mẫu | Vẽ gì |
|---|---|
| `standard` | coder, rồi gate build, code health và bảo mật, reviewer, CI, người duyệt |
| `parallel` | coder và tester cùng lúc, mỗi người một nhánh và một phần file, gộp lại trước cùng các gate, review, CI và duyệt |
| `review-board` | coder, rồi tester, cùng các gate đó, rồi reviewer chung và mọi reviewer khai trong `roles.yaml`, CI, duyệt ([ví dụ bốn reviewer](../../examples/03-four-reviewers/README.vi.md)) |
| `docs-only` | người viết, gate tri thức và tiêu đề commit, review, duyệt |
| `bugfix` | tester viết test đang trượt, rồi coder sửa lỗi, gate build, review, CI |
| `hotfix` | coder, gate build và bảo mật, duyệt, CI, lần duyệt thứ hai để xác nhận phát hành (không có reviewer) |

Mẫu dựng từ chính các vai (`.claude/roles.yaml`) và gate (`gates/gates.yaml`) của dự án.

## Orchestrator chạy gì

Orchestrator đi theo đường từ sự kiện bắt đầu, theo các nhánh "passed" và "approved", theo thứ tự:

1. **Agent viết**: các bước `agent:` của vai được ghi file (coder, tester, vai của một stack), lần lượt trong worktree
   của task, hoặc **một lần tách song song**: một cổng song song (`+`) mở hai nhánh trở lên, mỗi nhánh chỉ có agent
   viết, và một cổng song song gộp lại.
2. **Gate**: các bước `gate:`, chạy bằng `gates/run_gates.sh`; mọi gate trong hình đều bắt buộc. Gate trượt thì đi
   theo nhánh trượt về agent mà nhánh đó trỏ tới, agent này sửa phần đã gộp (tối đa `max_rounds` vòng).
3. **Review**: các bước `agent:` của vai chỉ đọc (reviewer, security-reviewer). Không vẽ review nào thì reviewer vẫn
   chạy khi task brief yêu cầu GT-REVIEW. **Hình vẽ quyết định ai review**: xóa một
   reviewer khỏi hình thì nó không chạy nữa, thêm vào thì chạy, theo đúng thứ tự vẽ và với đúng chữ ghi trong hình.
   Reviewer có khai trong `roles.yaml` mà hình không vẽ sẽ được nêu tên ở `check`, `apply`, màn Workflow và trong task
   (`reviewers_not_drawn`). Reviewer được vẽ mà có `review.when` thì chỉ được gọi khi đổi file của nó
   ([Thêm reviewer](cau-hinh.md#thêm-reviewer)). Có một lượt không vẽ: review bảo mật cho file nhạy cảm, bật tắt bằng
   `security_review` trong `roles.yaml`.
4. **CI và duyệt**: `ci:` hiện lượt GitHub Actions của nhánh đã đẩy (orchestrator không chờ); `approve:` làm task chờ
   người duyệt trước khi merge.

Các gate bắt buộc trong task brief vẫn giữ nguyên. Không có file workflow thì vai owner trong brief viết và reviewer
review, như trước.

## Dùng hay không dùng

Workflow là tùy chọn. Không dùng thì vai owner trong brief viết, rồi reviewer và các reviewer trong `roles.yaml` soát.

| Cho | Dùng | Không dùng |
|---|---|---|
| dự án mới | lúc cài Kit hỏi chọn mẫu, hoặc `--workflow standard` | trả lời `none`, hoặc `--workflow none` |
| dự án đã có workflow | `python3 tools/delivery/delivery_flow.py on --by "Tên"` | `python3 tools/delivery/delivery_flow.py off --by "Tên"` |
| một task | `workflow: on` ở đầu brief | `workflow: off` ở đầu brief |

- `off` giữ nguyên hình và các bản cũ. Cả hai lệnh đều hỏi `yes` ở terminal và ghi một dòng vào `APPROVALS.md`; Claude
  không chạy được. Màn Workflow cho biết đang dùng hay không.
- **Khi `off`, gate và bước duyệt chỉ có trong hình không còn bắt buộc**: chỉ tính những gì brief ghi ở mục Required gates,
  nên hãy thêm GT-HUMAN vào đó nếu cần bạn duyệt trước khi merge. Lệnh `off` nêu tên chúng trước khi hỏi.
- Task đã bắt đầu thì giữ nguyên cách chạy. Dòng trong brief được ưu tiên hơn công tắc của dự án.
- `on` kiểm tra lại hình và từ chối hình còn lỗi.

## Vẽ lại workflow dự án đang có

Dành cho dự án đã có agent, script hay quy định riêng về cách làm tới lúc merge. Chạy được khi chưa cài Kit:

```
python3 tools/cpk/cpk_init.py redraw --target ../my-project --lang vi                # chỉ xem
python3 tools/cpk/cpk_init.py init --target ../my-project --workflow from-project    # cài Kit kèm workflow đó
```

Một lượt gọi AI chỉ đọc (khoảng 1 USD với repo 700 file) tìm thứ tự các bước. Mỗi bước phải nêu file và một câu trích
từ file đó; Kit tự dò lại câu trích, không thấy thì không vẽ. Trong `.cpk/redraw/`:

| File | Là gì |
|---|---|
| `report.md` | từng bước kèm bằng chứng, Kit có chạy được không, agent nằm ngoài luồng, câu hỏi chỉ bạn trả lời được |
| `as-is.bpmn` | toàn bộ quy trình hiện tại, để xem; không import được |
| `workflow.bpmn` | phần Kit chạy được, có sau `init`; sửa rồi import |

- **Chưa có người import `workflow.bpmn` thì chưa dùng gì cả.** Tới lúc đó task mới chạy không có workflow.
- File agent của bạn giữ nguyên và Kit gọi chính chúng. Trong `roles.yaml` chúng có `"own_file": true`, chỉ để nói được
  sửa file nào; công cụ và lệnh theo Kit. Hãy xem lại các mẫu file ở `write`.
- Kit chạy agent viết, gate, reviewer chỉ đọc, CI, một lần duyệt. Bước lập kế hoạch trước khi code, và agent cần đầu ra
  của agent khác, được ghi trong báo cáo chứ không vẽ vào `workflow.bpmn`. Lệnh kiểm tra riêng của bạn cũng được ghi lại;
  gate của Kit chạy thay.
- Điều kiện Kit không tự xét được (ví dụ "khi hợp đồng nêu vai này") thì reviewer chạy ở mọi task và tốn hơn; hãy thêm
  [`review.when`](cau-hinh.md#thêm-reviewer) với mẫu file. Review bảo mật của Kit cho file nhạy cảm vẫn chạy; nếu hình đã có
  reviewer bảo mật của riêng bạn thì đặt `"enabled": false` trong `security_review` để khỏi soát hai lần.
- Câu trích chứng minh chữ đó có trong file, không chứng minh AI hiểu đúng. Hãy đọc báo cáo trước khi import.

## Vai chưa có

Vẽ một agent mà `roles.yaml` chưa có thì `check` và màn Workflow báo ngay (K03), và chưa import được file. Hãy mô tả vai
đó ở terminal:

```
python3 tools/delivery/describe.py my.bpmn
```

Lệnh cho biết hình dùng vai này ở đâu và hỏi agent làm gì. **Không mô tả được thì gõ `?` rồi viết vài dòng note**: một
lượt gọi AI (chỉ đọc) xem repo và soạn mô tả, kèm những câu chỉ bạn trả lời được. Bạn giữ, viết thêm note để soạn lại,
hoặc bỏ; chưa gõ `yes` thì chưa ghi gì. Ví dụ note: "xem cách tính tiền, luôn là cent kiểu int, làm tròn xuống, không âm".

- Trước gate đầu tiên thì vai được ghi file, và bạn hoặc bản soạn nói rõ file nào; sau gate thì chỉ đọc. Vùng bảo vệ hay
  cả repo đều bị từ chối. Công cụ, lệnh và model do Kit đặt, không lấy từ bản soạn.
- Vai được ghi vào `.claude/roles.yaml` và `apply` sinh file agent. Commit phần đó (thay đổi vùng bảo vệ) rồi import
  hình. Claude không chạy được lệnh này; hook chặn.
- Gõ nhầm tên cũng hiện ra như vai mới. Khi đó hãy sửa lại hình.

## Nhánh song song

![Mẫu parallel](../images/workflow-parallel-template.png)

- Mỗi nhánh chạy trong worktree riêng `../wt-T###-partN` trên nhánh git riêng, tách từ nhánh của task. Agent trong
  nhánh chạy lần lượt; cùng lúc tối đa `max_parallel` nhánh (tools/orchestrator/state.json, mặc định 3).
- Mỗi agent trong nhánh cần **`koa:scope`**: các file nó được sửa, dạng glob, ví dụ
  `koa:scope="src/export/**, docs/export.md"`. Phạm vi của các nhánh khác nhau không được chồng nhau, và phải nằm
  trong phần vai đó được ghi trong `roles.yaml`. bpmn.io không có ô nhập cho thuộc tính này: thêm trong XML (các mẫu
  đã có sẵn) hoặc trong khung XML của Camunda Modeler.
- Nhánh nào sửa file ngoài phạm vi thì task dừng. File dùng chung mọi vai được ghi (`shared_write` trong roles.yaml,
  như `OPEN.md`) vẫn được sửa, và hai nhánh cùng sửa một file đó sẽ xung đột.
- **Lúc gộp**, các nhánh lần lượt được merge vào nhánh của task. Xung đột thì task dừng và giữ các nhánh
  `task/T###-partN` để người merge tay. Sau khi gộp, gate chạy trên phần đã gộp.
- **Chi phí**: mỗi nhánh là một phiên Claude riêng, nên hai nhánh tốn khoảng gấp đôi, bốn nhánh khoảng gấp bốn. Màn
  Workflow hiện số phiên và ước tính từ `state/effort.csv`.

## Luật vẽ

Tám luật đầu (B01–B08) là luật BPMN dùng chung với KOA-M365-Agent; K01–K11 là luật của Kit.

| Luật | Yêu cầu | Sai | Đúng |
|---|---|---|---|
| B01 | XML BPMN 2.0, không DOCTYPE hay entity, dưới giới hạn dung lượng | file có `<!DOCTYPE` | file lưu từ bpmn.io |
| B03 | có sự kiện bắt đầu và kết thúc | thiếu sự kiện kết thúc | "Task approved" … "Change merged" |
| B04, B05 | mỗi bước nằm trong một làn, tên gồm động từ và danh từ | bước tên "Coder" | "agent:coder Write the change" |
| B06 | mỗi chỗ rẽ nhánh đặt tên cho từng nhánh | cổng có hai nhánh không tên | "passed" và "failed, repair" |
| B07, B08 | bước nào cũng có đường tới và có hình | bước không có đường vào | |
| K01 | mỗi làn là một vai trong roles.yaml, một người, `orchestrator` hoặc `ci` | làn "developers" | làn "coder" |
| K02 | tên bắt đầu bằng `agent:`, `gate:`, `ci:`, `approve:`, và `step:` bên trong sub-process | "Write the change" | "agent:coder Write the change" |
| K03 | agent đã được mô tả trong `roles.yaml` ([vai mới](#vai-chưa-có)) và nằm đúng làn của nó | `agent:coder` trong làn tester | |
| K04 | gate có trong `gates/gates.yaml` và có lệnh trong `gates/run_gates.sh`; gate là sub-process | `gate:GT-SECURITY` | `gate:GT-SEC` |
| K05 | CI là sub-process; các bước của nó là job trong `.github/workflows/ci.yml` | `step:deploy` | `step:stack` |
| K06 | bước duyệt thuộc làn của một người và có `koa:approval="true"` | bước duyệt trong làn coder | |
| K07 | sau mỗi gate, CI và bước duyệt là một cổng có nhánh đạt và nhánh trượt | gate nối thẳng sang reviewer | |
| K08 | mỗi `step:` của gate là một chương trình mà lệnh của gate chạy | `step:eslint` ở gate Python | `step:ruff` |
| K09 | mỗi bước có file output nằm trong repo | không có data object | `evidence/{task}/{stamp}.log` |
| K10 | đúng thứ tự orchestrator chạy (ở trên) | coder sau một gate, cổng inclusive, gate bên trong nhánh song song, hai lần tách song song | |
| K11 | mỗi agent trong nhánh song song có `koa:scope` không chồng với nhánh khác | `src/**` ở nhánh này và `src/export/**` ở nhánh kia | `src/export/**` và `tests/export/**` |

Lệnh kiểm in ra với một file sai:

```
FAIL K02 Activity_agent_1: 'Write the change' must start with agent:, gate:, ci: or approve: and then a verb and a noun
FAIL K07 Activity_gate_2: needs a gateway right after it with a pass path and a fail path (name the flows e.g. passed / failed)
FAIL K04 Activity_gate_4: gate GT-SECURITY is not in gates/gates.yaml (GT-BUILD, GT-CLEAN, …). A new gate is defined first in gates/gates.yaml and gates/run_gates.sh …
FAIL K10 Activity_agent_9: agent:coder writes files; the orchestrator runs the writing agents before the first gate, not after gates, reviews or approvals
FAIL K11 Activity_agent_2_1: koa:scope src/** of 'Write the change' overlaps src/export/** of 'Write the export' in another branch: parallel branches change different files
```

## Thêm gate hoặc job CI mới

Hình vẽ chỉ dùng được gate và job CI đã có:

- **Gate mới** phải được định nghĩa trước trong `gates/gates.yaml` (kiểm gì, lệnh theo từng stack, CI có chạy không)
  và `gates/run_gates.sh` (chính lệnh đó). Cả hai là đường dẫn được bảo vệ: người duyệt sửa qua một pull request có
  nhãn `protected-change-approved`. Sau đó hình vẽ mới dùng được `gate:GT-NEW`, và K08 đối chiếu các tên `step:` với
  lệnh mới.
- **Job CI mới** do `cpk_init` tạo (roles.yaml và thư viện stack ghi ra `.github/workflows/ci.yml`), cũng là thay
  đổi được bảo vệ. Workflow không bao giờ sửa ci.yml.

Màn Gates của trang tiến độ liệt kê mọi gate và job CI dự án đang có, kèm lệnh.

## Agent review và một pull request

`propose.py` dùng khi hình vẽ cần gate chưa có, hoặc khi bạn muốn có thêm một lượt xem. Người chạy lệnh ở terminal;
hook chặn Claude chạy lệnh này.

```
python3 tools/delivery/propose.py my.bpmn --by "Tên"      # hỏi trước khi review và trước khi đẩy nhánh
python3 tools/delivery/propose.py my.bpmn --by "Tên" --no-review   # không tốn token
```

1. **Kiểm luật** (không tốn token). Gate và bước CI hình vẽ dùng mà dự án chưa có được liệt kê là cần tạo. Lỗi khác
   thì dừng ở đây, không đổi gì.
2. **Review** (bước duy nhất tốn token, một lần mỗi lần chạy). Vai `workflow-reviewer` đọc kế hoạch, chỉ ra chỗ thiếu
   và rủi ro (không có review hay duyệt, nhánh song song có thể sửa cùng file, thiếu đường sửa lỗi, chi phí cao) và đề
   xuất từng gate còn thiếu: lệnh, khi nào chạy, CI có chạy không và gói CI cần cài (đã ghim phiên bản). Vai này chỉ
   đọc: không Bash, không sửa file. Trước khi chạy, lệnh cho biết một lượt review tốn bao nhiêu, theo các lượt trước
   trong `state/effort.csv`.
3. **Kiểm an toàn** (không tốn token). Lệnh gate đề xuất phải có dạng `need <tool> && <tool> <tham số>`: không tải
   file, không pipe, không chuyển hướng, không thay lệnh, không đường dẫn ra ngoài repo, không biến nào ngoài `$OUT` và
   `$PYTHON`. CI chỉ cài gói đã ghim phiên bản (`pip name==1.2.3`, `npm name@1.2.3`). Tên `step:` trong hình phải là
   chương trình mà lệnh chạy. Mọi thứ khác, và mọi bước CI không phải job có sẵn của CI Kit, được ghi vào báo cáo là
   việc làm tay.
4. **Một nhánh** `workflow/<version>` chứa toàn bộ thay đổi: gate trong `.claude/roles.yaml` (`custom_gates`),
   `gates/gates.yaml`, `gates/run_gates.sh` và `.github/workflows/ci.yml` sinh lại bằng bộ tạo của Kit (action ghim
   theo commit, quyền chỉ đọc, không secret), workflow và phiên bản của nó, một dòng trong `APPROVALS.md`, và báo cáo
   trong `.claude/delivery/reviews/<version>.md`. Nhánh phải qua `delivery_flow.py verify`.
5. **Pull request** lấy báo cáo làm mô tả. Lệnh không bao giờ merge. Người duyệt đọc, gắn nhãn
   `protected-change-approved` và merge; từ đó task mới dùng workflow, gate và CI cùng lúc, task đang chạy giữ bản cũ.

Màn Workflow hiện lượt review gần nhất: phát hiện, gate mới, việc làm tay và chi phí. Dự án cài trước bản này nhận vai
mới bằng `python3 tools/cpk/cpk_init.py apply --target .`.

## Khi gate hoặc CI thay đổi

- **Ai được sửa:** `gates/` và `.github/workflows/` là đường dẫn được bảo vệ. Hook chặn Claude sửa, và CI (GT-GUARD)
  đánh trượt pull request sửa chúng cho tới khi người duyệt gắn nhãn `protected-change-approved`.
- **Đổi tên hoặc xoá một gate hay job CI:** GT-KB chạy `delivery_flow.py verify` ở mỗi lần chạy gate và trong CI. Lệnh
  này kiểm workflow hiện tại và bản mà mỗi task đang mở giữ (`evidence/<task>/workflow.bpmn`, task chưa `done` hay
  `merged` trong `tools/orchestrator/state.json`) với gate và CI hiện có, và trượt kèm từng bước bị hỏng:

  ```
  FAIL .claude/delivery/WORKFLOW.bpmn (the current workflow) step 'gate:GT-SEC Scan for security problems': K04 …
  FAIL evidence/T014/workflow.bpmn (the version task T014 keeps (doing)) step 'step:changes Find changed stacks': K05 …
  ```

  Sửa bằng cách khôi phục gate hoặc job, hoặc import một workflow không dùng nó nữa. Task đang mở vẫn giữ bản của nó;
  nếu task chạy lại trước khi sửa, orchestrator dừng task và ghi đúng lỗi đó vào `OPEN.md`, và gate bắt buộc mà
  `run_gates.sh` không còn lệnh sẽ trượt với NOT_RUN.
- **Gate mới chưa vẽ trong hình:** vẫn chạy. `run_gates.sh` chạy mọi gate nó có, ở mỗi lần chạy task và trong các job
  CI có tên gate trong danh sách `--only`. Với task, chỉ gate trong brief và gate có trong hình mới chặn task; gate khác
  trượt thì được ghi FAIL nhưng không dừng task. Trong CI, gate nào job chạy đều chặn pull request. Vẽ gate vào hình để
  mọi task đều bắt buộc qua gate đó.
- **Job CI mới:** chạy trên GitHub dù có vẽ hay không; vẽ nó thành một `step:` trong sub-process CI để hiện trên sơ đồ
  của task.

## Khi có lỗi

- File có lỗi: `check` liệt kê lỗi, `import` từ chối, không gì thay đổi.
- Task đang chạy giữ phiên bản của nó. Nếu bản đó không còn qua luật (ví dụ một gate nó dùng đã bị bỏ), orchestrator
  dừng task, ghi lỗi đầu tiên vào `OPEN.md`; GT-KB đã đánh trượt pull request bỏ gate đó từ trước.
- Một nhánh song song bị lỗi, sửa ngoài phạm vi hoặc xung đột lúc gộp thì task dừng và nhánh đó được giữ lại.
