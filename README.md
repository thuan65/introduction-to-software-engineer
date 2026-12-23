# SmartLib Booking

Hệ thống đặt phòng học nhóm thông minh cho thư viện trường đại học (**SmartLib Booking**), được xây dựng theo kiến trúc **Layered Modular Monolith** với **Django MVT (Server-Side Rendering)** và **PostgreSQL**



## 1. Giới thiệu & Kiến trúc hệ thống

- **Kiến trúc:** Layered Modular Monolith (Django MVT + Tailwind CSS) tách biệt 4 tầng: Presentation (`views/`, `urls_*.py`, `middleware.py`), Business Logic (`services/`), Integration Adapters (`adapters/`), và Data Access (`models.py`).
- **Tính năng cốt lõi (`UC-01` – `UC-16`):**
  - Sinh viên: Đăng nhập qua University IdP, tìm kiếm phòng trống theo bộ lọc/tầng/thiết bị, đặt phòng nhóm, xem/hủy/đổi lịch, và hỏi đáp sơ đồ bằng qua trợ lý AI cục bộ.
  - Thủ thư: Quản lý danh mục phòng & thiết bị, thiết lập lịch bảo trì, chuyển đổi chế độ duyệt thủ công hoặc tự động (FCFS), và xét duyệt yêu cầu đặt phòng.

---

## 2. Cấu trúc thư mục (Repository Structure)

SmartLib-Booking/                  # gốc Repo
├── .github/
│   └── workflows/ci.yml           # CI/CD tự động chạy Pytest & Flake8 trên PostgreSQL 16
├── .specify/                      # Cấu hình Spec-Driven Development & constitution.md
├── specs/                         # Tài liệu đặc tả kỹ thuật (dành cho ai dùng SDD (Spec-Driven Development))
├── docs/                          # Tài liệu quản lý dự án, thiết kế (ADR) & AI Usage Logs
├── pa/                            # Hồ sơ nộp bài theo từng mốc (PA00 – PA04)
├── README.md                      
└── src/                           # Toàn bộ mã nguồn ứng dụng Django (Execution Root)
    ├── config/                    # Cấu hình dự án Django (settings tách env, root urls)
    ├── smartlib/                  # Ứng dụng chính (Layered Modular Monolith)
    │   ├── models.py              # 12 thực thể PostgreSQL & GiST ExclusionConstraint (BR-05)
    │   ├── migrations/            # Migration bật extension btree_gist & khởi tạo CSDL
    │   ├── services/              # Tầng nghiệp vụ (Booking, Room, Auth, AI, Approval Strategy)
    │   ├── adapters/              # Tầng tích hợp ngoài (University IdP, Email Outbox, Local VLM)
    │   ├── views/                 # Tầng giao diện & điều hướng (Student, Librarian, Auth, AI)
    │   ├── urls_*.py              # Định tuyến tách biệt theo từng phân hệ chức năng
    │   └── middleware.py          # Kiểm soát xác thực và phân quyền (RBAC)
    ├── tests/                     # Kiểm thử đơn vị (unit) và tích hợp PostgreSQL (integration)
    ├── manage.py                  # Điểm khởi chạy CLI của Django
    ├── pyproject.toml             # Khai báo thư viện dự án (uv)
    ├── uv.lock                    # Khóa phiên bản thư viện chuẩn xác
    ├── pytest.ini                 # Cấu hình kiểm thử tự động
    └── .flake8                    # Cấu hình kiểm tra chuẩn mã nguồn PEP 8

## 3. Yêu cầu môi trường & Cài đặt

### Yêu cầu hệ thống
- **Python:** 3.11 trở lên
- **Trình quản lý gói:** [`uv`](https://docs.astral.sh/uv/)
- **Cơ sở dữ liệu:** PostgreSQL 15 hoặc 16 (hỗ trợ extension `btree_gist`) hoặc Docker Desktop

### Các bước cài đặt cục bộ
1. **Clone repository và chuyển sang nhánh phát triển `develop`:**
   ```bash
   git clone <repository-url>
   cd SmartLib-Booking
   git checkout dev

2. Cài đặt toàn bộ thư viện dự án trong thư mục /src:
   ```bash
   cd src
   uv sync --all-groups

3. Khởi chạy PostgreSQL 16 (chọn 1 trong 2 cách):
* Cách A — Dùng Docker:
   ```bash
   docker run --name smartlib-postgres -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=smartlib_db -p 5432:5432 -d postgres:16
* Cách B — Cài PostgreSQL trực tiếp: Tạo database tên smartlib_db trên cổng mặc định 5432 với user postgres.
* Khởi động docker database:
   ```bash
   docker start smartlib-postgres

4. Cấu hình biến môi trường: Tạo file .env bên trong thư mục src/ (src/.env):

5. Chạy migration khởi tạo 12 bảng và extension btree_gist:
   ```bash
   uv run python manage.py migrate

6. Seeding database trong thu mục /src:
* Thêm dữ liệu còn thiếu (giữ nguyên dữ liệu cũ):
   ```bash
   uv run python seed.py

* Xóa sạch dữ liệu cũ và tạo lại từ đầu:
   ```bash
   uv run python seed.py --reset

* Tài khoản seed
   ```bash
   "Library Admin A", "librarian1@hcmus.edu.vn", "LIB-001"
   "Nguyen Van An", "student1@student.hcmus.edu.vn", "24127106"
   ```

7. **Cài đặt và cấu hình Ollama (để sử dụng AI Assistant):**
   * **Cài đặt Ollama:**
     * **Windows (PowerShell):**
       ```powershell
       winget install Ollama.Ollama
       ```
     * **Linux:**
       ```bash
       curl -fsSL https://ollama.com/install.sh | sh
       ```
   * **Tải model theo giá trị biến `VLM_MODEL` trong file `src/.env`:**
     * **Windows (PowerShell / CMD):**
       ```powershell
       ollama pull <VLM_MODEL>
       ```
     * **Linux:**
       ```bash
       ollama pull <VLM_MODEL>
       ```
   * **Cấu hình port (mặc định của Ollama là `11434`):**
     * Nếu giữ nguyên port mặc định, không cần chỉnh thêm. Nếu có thay đổi internal port của Ollama, hãy cập nhật lại giá trị `VLM_BASE_URL` trong file `src/.env` cho khớp (ví dụ: `VLM_BASE_URL=http://localhost:<new-port>`).
   

## 4. Các lệnh vận hành chính

| Tác vụ | Lệnh thực thi |
| :--- | :--- |
| Chạy máy chủ web phát triển | `uv run python manage.py runserver` |
| Kiểm tra cấu hình hệ thống Django | `uv run python manage.py check` |
| Tạo & áp dụng migration mới | `uv run python manage.py makemigrations && uv run python manage.py migrate` |
| Chạy toàn bộ kiểm thử (Unit + PostgreSQL) | `uv run pytest` |
| Chạy riêng kiểm thử đơn vị (không cần DB) | `uv run pytest tests/unit/` |
| Chạy kiểm thử đơn vị (chi tiết từng test) | `uv run pytest tests/unit -v` |
| Kiểm tra độ phủ kiểm thử (Coverage) | `uv run pytest --cov=smartlib` |
| Kiểm tra branch coverage tầng nghiệp vụ (Business Layer) | `uv run pytest --cov=smartlib.services --cov=smartlib.models --cov-branch --cov-report=term-missing` |
| Kiểm tra chuẩn mã nguồn (PEP 8) | `uv run flake8` |
| Tự động định dạng mã nguồn (Black) | `uv run black .` |

## 5. Quy trình làm việc Git (Workflow)
### Cấu trúc nhánh
* main: Nhánh sản phẩm ổn định dùng để báo cáo và nghiệm thu cuối kỳ (chỉ nhận merge qua Pull Request từ nhánh develop).
* dev: Nhánh tích hợp chính của cả nhóm (chứa sẵn khung kiến trúc /src).
* feat/<tên-chức-năng>: Nhánh phát triển tính năng riêng của từng thành viên tách từ dev (ví dụ: feat/booking-engine, feat/auth-rbac, feat/student-portal, feat/librarian-admin, feat ai-assistant).
* doc: Nhánh chuyên biệt dùng để cập nhật tài liệu báo cáo trong /docs và /pa.

### Quy tắc
1. Nếu tách nhánh, tách từ nhánh develop mới nhất
  lệnh cho những ai cần:)
    ```bash
    git checkout develop
    git pull origin develop
    git checkout -b feat/<ten-chuc-nang>

2. Phạm vi chỉnh sửa: Thành viên làm việc trong các file thuộc module phụ trách (services/, adapters/, views/, urls_*.py, templates/<module>/). Tránh tự ý sửa models.py, migrations/, config/settings.py hoặc config/urls.py (thông báo lên group để thống nhất trước khi sửa).

3. Điều kiện trước khi Pull Request vào develop:
* Chạy uv run flake8 và uv run pytest tại local.
* Đảm bảo GitHub Actions CI (ci.yml) báo xanh sau khi tạo Pull Request.
