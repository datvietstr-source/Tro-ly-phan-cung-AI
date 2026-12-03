# Trợ lý phần cứng AI – v1.5.0 (OAuth tùy chọn)

**Mục tiêu:** Dùng miễn phí, không cần đăng nhập cho các công cụ công khai. Giữ khả năng OAuth khi người dùng cần thao tác với Boardview riêng tư.

## Hai đường kết nối độc lập

| Endpoint | Đăng nhập | Chức năng |
|---|---|---|
| `https://YOUR-DOMAIN/mcp` | **Không** | `boardview_supported_formats` và `boardview_inspect_inline` (xử lý một lần, không lưu dữ liệu) |
| `https://YOUR-DOMAIN/private/mcp` | **OAuth bắt buộc** khi được kích hoạt | 8 công cụ boardview của v1.4; tải Base64, giữ RAM tạm, tìm pin/net, phân quyền tài khoản |

Đây là **hai MCP endpoint riêng trên một máy chủ**. Để dùng cả hai trong ChatGPT, giao diện phải cho phép khai báo hai kết nối; một kết nối vào `/mcp` KHÔNG tự chuyển sang `/private/mcp`. Cách này đơn giản và không có nguy cơ mở nhầm dữ liệu private. Mô hình per-tool `noauth` + `oauth2` trong **một** endpoint có thể phát triển sau khi kiểm tra SDK/host hỗ trợ.

## Công cụ công khai

- `boardview_supported_formats()`: trả định dạng hỗ trợ thật.
- `boardview_inspect_inline(filename, content_base64, operation, reference, pin, net)`:
  - `operation`: `summary`, `component`, `pin`, hoặc `net`.
  - Hỗ trợ **GenCAD ASCII 1.x** đã xác minh header.
  - Chỉ nhận tối đa **2 MiB** dữ liệu gốc; 50 node đầu cho net, không giữ Boardview trong bộ nhớ sau cuộc gọi.
  - Tạo file tạm trong quá trình phân tích và xóa trong `finally`; tránh in/log toàn bộ nội dung.
  - **Không có bridge** tự chuyển file đính kèm ChatGPT thành Base64. Cần ứng dụng phía client hỗ trợ truyền nội dung.
  - Nếu bản Boardview là tài liệu bí mật, **không gửi vào endpoint công khai**. Dù không lưu theo thiết kế ứng dụng, HTTPS hosting/reverse proxy vẫn có chính sách log và lưu trữ riêng.
  - Không hỗ trợ `.FZ` mã hóa và `.BRD` nhị phân.

## Bật OAuth khi cần

Mặc định chạy được không cần cấu hình OAuth. Muốn bật endpoint riêng, thiết lập **đủ cả ba** biến môi trường:

```
ARIES_MCP_URL=https://YOUR-DOMAIN/private/mcp
ARIES_OAUTH_ISSUER=https://YOUR-ISSUER
ARIES_OAUTH_JWKS_URL=https://YOUR-JWKS-URL
```

Nếu thiếu một trong ba biến, server **từ chối khởi động**, không âm thầm bỏ qua lớp bảo vệ. Khi đủ cấu hình, endpoint `/private/mcp` dùng logic verify JWT RS256, JWKS, issuer, exact audience, expiry và scope `boardview:read` của v1.4.

**Cần nhà cung cấp OAuth tương thích**, ví dụ một tenant Auth0/Keycloak/Entra được cấu hình đúng Authorization Code + PKCE, discovery và resource audience. Bạn không cần nhập credential để sử dụng các công cụ công khai.

## Triển khai

1. Đẩy mã nguồn lên Git repository riêng; chạy Render Blueprint (`render.yaml`) hoặc Dockerfile.
2. Chưa có OAuth: chỉ cấu hình `/mcp`, bỏ trống tất cả 3 biến `ARIES_*`.
3. Kiểm tra `/health` có `"private_mcp": "disabled"`.
4. Nếu muốn riêng tư, cấu hình 3 biến và triển khai lại; kiểm tra `private_mcp` xuất hiện, unauthenticated private tools nhận 401.
5. Kiểm tra `/private/mcp` chỉ xác thực token hợp lệ, sai `aud`, `scope` hay `issuer` đều bị từ chối.
6. Dùng MCP Inspector để kiểm tra luồng đăng nhập OAuth với nhà cung cấp thật trước khi liên kết ChatGPT.

### Chạy cục bộ

```
python -m pip install -r requirements-http.txt
uvicorn mcp_server.http_server:application --host 127.0.0.1 --port 8000
```

Docker/Render cần HTTPS proxy. Kết nối công khai: `https://YOUR-DOMAIN/mcp`.
Kết nối OAuth tùy chọn: `https://YOUR-DOMAIN/private/mcp`.
`mcp.json` là mẫu cấu hình, URL vẫn là placeholder.

## Cảnh báo trước production

- Mã đã kiểm tra tĩnh và unit test; **chưa chạy end-to-end với ChatGPT hoặc nhà cung cấp OAuth**.
- Tính năng công khai cần bổ sung **rate limiting, giới hạn tài nguyên CPU/RAM, kiểm tra file độc hại, giám sát lạm dụng, logging tối thiểu** trước khi mở rộng.
- `MAX_BOARDS=3` cache RAM của private endpoint; mất dữ liệu khi restart.
- Metadata OAuth tại well-known path và đường dẫn sau reverse proxy phải thử thực tế; không coi token-check test là chứng nhận OAuth production.
- Chưa có cơ chế tự chuyển file ChatGPT sang MCP và chưa giải mã `.FZ` hay `.BRD`.
- Gói này **không tự triển khai hosting** hoặc tự cài vào tài khoản ChatGPT.

## Cơ sở kỹ thuật
- https://developers.openai.com/plugins/build/auth
- https://developers.openai.com/api/docs/guides/custom-mcp-server
- https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization/
