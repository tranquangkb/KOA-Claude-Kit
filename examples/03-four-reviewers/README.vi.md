# Ví dụ 03: bốn reviewer

[English](README.md)

Reviewer chung đọc thay đổi một lượt cho mọi chuyện. Ví dụ này cho dự án bốn reviewer, mỗi vai một mối lo và một
checklist: **test**, **kiến trúc**, **bảo mật** và **cách ly dữ liệu**. Tất cả chỉ là cấu hình; code của Kit không biết
gì về các vai này. Checklist là những luật chung rút từ một dự án thật.

| File | Là gì |
|---|---|
| `roles-part.json` | bốn vai cho `.claude/roles.yaml` (model, effort, nhìn vào đâu) |
| `review/common.md` | cách mọi reviewer làm việc: thử phá từng luật, mức độ nặng nhẹ, điều gì để người quyết |
| `review/tests.md`, `architecture.md`, `security.md`, `isolation.md` | các checklist; dự án sửa cho hợp |
| `add.py` | ghép các vai và chép checklist; phần dự án đã có được giữ nguyên |
| `workflow.bpmn` | workflow giao việc có các reviewer này, vẽ cho một dự án Python |

## Cách dùng

```bash
python3 <Kit>/examples/03-four-reviewers/add.py --target .          # xem sẽ đổi gì
python3 <Kit>/examples/03-four-reviewers/add.py --target . --yes    # ghi
python3 tools/cpk/cpk_init.py apply --target .                      # sinh file agent
```

Sau đó sửa `.claude/review/*.md` cho hợp dự án, trước hết là `isolation.md`: trong dự án của bạn, một chủ dữ liệu là gì?

- `reviewer` chung thành reviewer về test, dùng Sonnet; ba vai còn lại dùng Opus.
- `app-security-reviewer` review mọi task nên `security_review` (chỉ cho file nhạy cảm) được tắt. Nếu như vậy là đủ
  với bạn thì cứ để nó bật và bỏ `app-security-reviewer`.
- Reviewer bảo mật đọc `.claude/rules/kit/pack-security.md`; không dùng gói `security` thì bỏ phần đó khỏi focus.
- `.claude/` là vùng bảo vệ: người commit thay đổi này.

## Workflow

![coder, tester, ba gate, bốn reviewer, CI, người duyệt](workflow.png)

**Dự án có workflow giao việc thì bắt buộc làm bước này**: hình vẽ quyết định ai chạy, nên reviewer không có trong hình
thì không review. `workflow.bpmn` để đọc. Gate và job CI mỗi dự án một khác, nên hãy để Kit vẽ từ chính các vai của dự án
bạn:

```bash
python3 tools/delivery/delivery_flow.py show-template review-board > my.bpmn   # muốn thì sửa bằng bpmn.io
python3 tools/delivery/delivery_flow.py check my.bpmn
python3 tools/delivery/delivery_flow.py import my.bpmn --by "Tên"              # người làm, ở terminal
```

Các reviewer chạy lần lượt và FAIL đầu tiên dừng task, nên một thay đổi hỏng không tốn tiền cho cả bốn.

## Tìm được gì, tốn bao nhiêu

Một lần đo bằng phiên Claude thật: một thay đổi nhỏ (một file Python, test của nó, một bản ghi quyết định) có năm lỗi cài
sẵn: một giá trị lọt vào log, một lệnh ghi bị đưa ra ngoài transaction, một hằng số sai, một test bị nới lỏng, và một tài
liệu nói ngược với code. Cả bốn reviewer đều tìm ra đủ năm lỗi. Tổng cộng tốn 1,86 USD (0,25, 0,54, 0,57 và 0,50), mỗi
vai dưới một phút.

Vậy với thay đổi nhỏ, một reviewer có thể đủ, bốn vai phần lớn nói trùng nhau. Hãy giữ vai nào ứng với mối lo có thật của
dự án, hoặc đặt `when` để chỉ các file liên quan mới gọi nó ([Thêm reviewer](../../docs/vi/cau-hinh.md#thêm-reviewer)).
