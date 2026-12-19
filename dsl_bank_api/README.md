# DSL Bank API

A lightweight Odoo 13 module custom-built to integrate with the **Islami Bank Bangladesh PLC (IBBPLC) API Version 3.2**. It exposes authenticated endpoints for the bank to fetch student fee information and process IPN payment notifications.

## Features

- **IBBPLC V3.2 Compliance**: Fully conforms to the bank's strict API specifications.
- **SHA-512 Security**: Replaces standard token authentication with high-security dynamic SHA-512 hashing `SHA512(password + random + referenceId)`.
- **`application/json` Support**: Includes a safe HTTP routing monkey-patch to bypass Odoo 13's native JSON-RPC restriction, allowing flat JSON payloads to be received directly.
- **Automated Payment Processing**: IPN webhook automatically creates and posts `account.payment` records directly against the correct student invoices.
- **Idempotency Built-In**: Automatically prevents duplicate payments from being created if the bank sends the same Transaction ID (`trId`) multiple times due to network retries.

## Module Information

- **Author**: DSL
- **Contributors**: Rasel Ali, Ibrahim Khalil, Meraj Serker
- **Depends**: `account`, `op_student` (implicitly)

## Installation & Configuration

1. Copy `dsl_bank_api` into your custom addons directory.
2. Restart your Odoo server.
3. Go to Apps -> Update Apps List, then search for `DSL Bank API` and install/upgrade it.
4. **Configuration**:
   Navigate to **Settings -> Technical -> Parameters -> System Parameters** (requires Developer Mode).
   The module automatically creates two parameters:
   - `dsl_bank_api.api_userid`
   - `dsl_bank_api.api_password`
   
   *Update these values to the production credentials provided by the bank.*

## API Documentation

For full request and response schemas (including how to generate the SHA-512 hashes), please see the **[API_DOCUMENTATION.md](./API_DOCUMENTATION.md)** file included in this module.
