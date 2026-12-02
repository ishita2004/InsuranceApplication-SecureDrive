# customer-service — Database Schema

Database: `customer.db` (SQLite dev) — owned exclusively by customer-service.

## customers
| Column | Type | Constraints |
|---|---|---|
| id | VARCHAR(36) | PK, UUID4 |
| email | VARCHAR(254) | UNIQUE, NOT NULL, lower-case |
| password_hash | VARCHAR(255) | NOT NULL, `pbkdf2_sha256$iter$salt$hash` |
| full_name | VARCHAR(100) | NOT NULL |
| phone | VARCHAR(16) | NOT NULL |
| date_of_birth | DATE | NULL for staff |
| address | VARCHAR(300) | NULL |
| role | VARCHAR(16) | NOT NULL, `CUSTOMER`/`ADJUSTER`/`ADMIN` |
| is_active | BOOLEAN | NOT NULL, default TRUE |
| created_at | DATETIME (UTC) | NOT NULL |
| updated_at | DATETIME (UTC) | NOT NULL |

Indexes: `ux_customers_email` (unique).
