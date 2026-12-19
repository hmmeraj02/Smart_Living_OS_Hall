# DSL Bank API - IBBPLC Integration Documentation (Version 3.2)

This document provides complete details on how Islami Bank Bangladesh PLC (IBBPLC) integrates with the DSL Bank API. The API uses strictly `application/json` with SHA-512 authentication to fetch student invoices and process IPN payments.

---

## 1. Get Fee Info API

Fetch student details and their oldest unpaid invoice.

**Endpoint:** `/v1/getFeeInfo`  
**Method:** `POST`  
**Content-Type:** `application/json`

### Request Body (JSON)
| Field | Type | Description |
|---|---|---|
| `userId` | string | **Required.** The assigned API username. |
| `password` | string | **Required.** SHA-512 hash of `(api_password + random + referenceId)`. |
| `operation` | string | **Required.** Must be `"FEE_INFO"`. |
| `iid` | string | **Required.** Must be `"dci"`. |
| `referenceId` | string | **Required.** Student ID or Student Registration Number. |
| `random` | string | **Required.** Random salt string used in the hash. |
| `billMonth` | string | *Optional.* Will be ignored by the system. |

```json
{
    "userId": "bank_api@creative-bd.com",
    "password": "d76f4708ec724a1b3f0667122e4d17ad93df3d7b26900828d3ac1d973e725039940acbf7f3364c97d17dff573fdcf63e011c8693a2a31cf7b93abf100df6e56d",
    "operation": "FEE_INFO",
    "iid": "dci",
    "referenceId": "15",
    "random": "12345"
}
```

### Success Response (`200 OK`)
```json
{
    "referenceId": "15",
    "dateTime": "2026-08-20T11:45:41.000Z",
    "responseCode": "00",
    "responseMsg": "SUCCESS",
    "feeDetails": {
        "studentId": "15",
        "instituteName": "Creative International (Daffodil Group)",
        "branchName": "",
        "shift": "",
        "className": "CSE",
        "sectionName": "",
        "invoiceNo": "INV/Hall/2025/HAREQ-00001/STU15",
        "studentName": "Jakia jahan Joya",
        "fatherName": "",
        "month": "",
        "academicYear": "",
        "fee": 5000.0,
        "waiver": 0.0,
        "totalDue": 5000.0
    }
}
```

---

## 2. IPN Payment Webhook

Receive payment confirmations directly from the bank.

**Endpoint:** `/v1/payment`  
**Method:** `POST`  
**Content-Type:** `application/json`

### Request Body (JSON)
| Field | Type | Description |
|---|---|---|
| `userId` | string | **Required.** The assigned API username. |
| `password` | string | **Required.** SHA-512 hash of `(api_password + trId + invoiceNo)`. |
| `iid` | string | **Required.** Must be `"dci"`. |
| `invoiceNo` | string | **Required.** The exact Invoice Number returned in Fee Info. |
| `referenceId` | string | **Required.** Student ID or Student Registration Number. |
| `trId` | string | **Required.** Bank's unique Transaction ID. |
| `status` | string | **Required.** Payment status (Must be `"APPROVED"` to process). |
| `cr_amount` | float | **Required.** The amount being paid against the invoice. |

```json
{
    "userId": "bank_api@creative-bd.com",
    "password": "8bfe331d7869bb88f66af026c124323b8839f17439f3456a11f7b976519d5c8f4a08d1653a2144841de2d14b6cb0ac3c24e4bf3a61af9fd8864ce1df4928dc19",
    "iid": "dci",
    "invoiceNo": "INV/Hall/2025/HAREQ-00001/STU15",
    "referenceId": "15",
    "trId": "TEST-TRX-001",
    "status": "APPROVED",
    "date_time": "2026-08-20T11:45:41.000Z",
    "tr_amount": 200.0,
    "cr_amount": 200.0,
    "source_of_fund": "CELLFIN",
    "billMonth": ""
}
```

### Success Response (`200 OK`)
```json
{
    "responseCode": "00",
    "responseMsg": "success"
}
```

### Error Response (e.g., Auth Failed)
```json
{
    "responseCode": "90",
    "responseMsg": "Authentication failed"
}
```
