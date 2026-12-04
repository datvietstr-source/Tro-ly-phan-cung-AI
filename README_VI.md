# Trợ lý phần cứng AI — Boardview Visual v1.6 (bản thử nghiệm)

## Thay đổi
- Giữ MCP công khai hiện có tại `/mcp`, không bắt buộc OAuth.
- Bổ sung `boardview_formats_visual`, `boardview_inspect_visual`, `boardview_render_visual`.
- Bổ sung **trang upload trên điện thoại**: `https://tro-ly-phan-cung-ai-mcp.onrender.com/boardview`.
- Hỗ trợ định dạng mà thư viện ngoài Thermetery giải mã được: TVW, FZ, CAD, BRD, BRD2, BV.
- Dựng ảnh **vị trí tâm linh kiện**, tô sáng các LINH KIỆN có chân thuộc net được hỏi.
- Không phải ảnh chụp PCB, không phải bản đồ đồng chính xác, không khẳng định vị trí pad.
- Không ghi file lên kho lưu trữ ứng dụng. File được ghi tạm khi parse và được xóa sau đó.
- FZ mã hóa cần khóa hợp lệ; chế độ công khai KHÔNG nhận hoặc lưu khóa giải mã.

## Cài đặt trên GitHub (quan trọng)

1. **Sao lưu repository GitHub hiện tại trước.**
2. Giải nén ZIP và cập nhật các file/thư mục trong repository. Với GitHub của bạn, thư mục là `Tools` viết hoa; Dockerfile ở bản này đã khớp `COPY Tools ./tools`.
3. `Dockerfile` xây dựng thư viện bên ngoài Thermetery trong `/opt/thermetery-boardview`.
   Thư viện là LGPL-3.0-or-later; xem giấy phép tại repo upstream:
   https://github.com/Thermetery-Technology-LLC/thermetery-boardview
   BẢN NÀY chưa pin mã commit upstream; trước khi công khai rộng rãi hãy pin `THERMETERY_REF` tới commit đã kiểm tra.
4. `requirements-http.txt` pin `mcp>=1.9,<2` để tương thích `mcp.server.fastmcp`.
5. Render → Manual Deploy → Deploy latest commit (không cần đổi URL plugin).
6. Thử `https://tro-ly-phan-cung-ai-mcp.onrender.com/health`, rồi `/boardview` trên điện thoại.
7. Khi sử dụng ChatGPT, gọi `boardview_formats_visual` và chỉ dùng công cụ render nếu client MCP đã chuyển dữ liệu dưới dạng base64. **File đính kèm ChatGPT không tự động truyền sang MCP**.
8. Với file TVW Gigabyte H310M S2V, thử tại `/boardview` trước, chọn `TOP`, nhập net `VCCGT` đúng theo file. Nếu không có net, engine sẽ báo lỗi `NET_NOT_FOUND`.

## Lưu ý kỹ thuật và bảo mật
- Bản này đã kiểm thử cú pháp và renderer với dữ liệu giả lập. **Chưa được thử trên file TVW/FZ thực tế của người dùng hoặc Render**.
- Parser TVW/FZ do dự án Thermetery phát triển; các biến thể và file mã hóa có thể không đọc được.
- Renderer không dùng topology của đường đồng; chỉ hiển thị vị trí tâm linh kiện được kết nối theo bảng net. Không dùng ảnh để nhận định vị trí đầu chân.
- Không upload file thuộc quyền sở hữu khách hàng lên server công khai nếu chưa được họ cho phép.
- `/boardview` là form upload không cần OAuth. Trước khi dùng công khai cần thêm rate limiting, kiểm soát abuse, chính sách lưu log.
- Một số bộ kiểm duyệt/plugin cần xem lại quyền công cụ sau khi MCP đổi schema. Có thể cần refresh/update connector.
- Mặc định bản render chỉ giữ file tạm trong thời gian parse, nhưng trình duyệt, CDN và cơ sở hạ tầng hosting có thể có log theo chính sách riêng.
- Dữ liệu được giới hạn 4 MiB, ảnh xuất tối đa 1024px cho chiều ngang.
- Mặt BOTTOM được phản chiếu để mô phỏng góc nhìn khi lật bo; tọa độ vẫn là tọa độ gốc của nguồn.
- Nếu cần hiển thị boardview tương tác chuẩn footprint/pad/copper, lựa chọn riêng là BoardRipper.
