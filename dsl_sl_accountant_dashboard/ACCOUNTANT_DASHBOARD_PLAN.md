# Smart Living Accountant Command Center & Financial Operations Hub
## Comprehensive Architectural Specification & Implementation Plan

> **Target Environment**: Odoo 18.0 Community / Enterprise with Hall Living Extensions  
> **Workspace Path**: `~/odoo18_env/odoo-18.0/hall_final/`  
> **Module Name**: `dsl_sl_accountant_dashboard`  
> **Version**: `18.0.1.0.0`  
> **Target Audience**: Hall Accountants, University Bursar, Financial Officers, Cashiers  
> **Design Philosophy**: High-Contrast FinTech UI (Stripe / Mercury aesthetic), Action-Driven ("See & Do" Architecture), Zero-Lag Responsive Desktop & Mobile UX.

---

## 1. Executive Summary & Objective

In a university residence hall, the accountant is not merely a passive bookkeeper—they are the **financial gatekeeper and operational engine** of the entire residence. Every student room allocation, semester lease renewal, room checkout, dining meal plan, utility cost allocation, and staff payroll passes across the accountant's desk.

Currently, financial operations are fragmented across multiple disparate menus (`dsl_accounting`, `dsl_smart_billing`, `dsl_hall_core`, `dsl_sl_dining`, `dsl_sl_utility`, and `hr_payroll_community`). The accountant must switch back and forth between 6 to 8 different screens, manually searching records, validating payments, issuing clearance notes, and registering journal entries.

### The Objective:
Develop the **Smart Living Accountant Command Center** (`dsl_sl_accountant_dashboard`), a unified, high-performance, single-pane-of-glass workspace where the accountant can:
1. **SEE** real-time financial intelligence: Live cash-in-hand, student receivables aging, pending allocation clearances, unapproved utility bills, dining subscription collections, and bank liquidity.
2. **DO** daily financial operations directly from the dashboard: 1-Click fee collection receipts, 1-click accounts recommendation for seat allocations, 1-click security deposit refund clearances, bulk posting of invoices, quick vendor bill payments, petty cash vouchers, and bank reconciliations.
3. **EXPERIENCE** a modern, trendy, eye-catching visual interface: WCAG AAA high-contrast colors, bold tabular typography, actionable quick-launch modals, smooth responsive desktop and mobile UX, and zero visual clutter.

```
┌─────────────────────────────────────────────────────────────────────────────────────────────┐
│                              ACCOUNTANT COMMAND CENTER                                      │
├───────────────────┬───────────────────┬───────────────────┬───────────────────┬─────────────┤
│ Daily Collections │ Uncollected Dues  │ Tenancy Clearances│ Utility / AP Dues │ Bank Balance│
│   $ 284,500.00    │   $ 842,100.00    │    18 Pending     │    $ 145,200.00   │$ 1,840,250  │
│  [+ Collect Fee]  │ [Send Reminders]  │  [1-Click Clear]  │   [Approve Bills] │ [Reconcile] │
└───────────────────┴───────────────────┴───────────────────┴───────────────────┴─────────────┘
```

---

## 2. In-Depth Audit of Existing Modules & Financial Workflows

Based on our analysis of `~/odoo18_env/odoo-18.0/hall_final`, the following data structures and models form the financial ecosystem:

### 2.1. `dsl_accounting` (Core Financial Backbone)
* **`account.move`**:
  * `out_invoice`: Customer Invoices (Student Seat Rent, Registration Fees, Extra Fines, Dining Subscriptions).
  * `in_invoice`: Vendor Bills (DESCO Electricity, WASA Water, Titas Gas, Internet ISP, Kitchen Grocery Suppliers, Maintenance Contractors).
  * `out_refund`: Customer Credit Notes (Meal-off adjustments, room cancellation deposit returns).
  * `entry`: Journal Entries (Payroll accruals, depreciation, manual adjustments).
* **`account.payment`**:
  * Inbound payments from students (Cash Counter, Bank Wire, SSLCommerz gateway).
  * Outbound payments to vendors and security deposit refunds.
* **`account.journal`**:
  * Cash Journals (Hall Reception Cashier, Main Accounts Office).
  * Bank Journals (University Operating Bank, Student Fee Collection Bank).
  * Miscellaneous & General Journals.
* **`account.bank.statement.line` & `bank_rec_widget`**:
  * Bank statement line matching and automatic reconciliation rules.
* **Financial Reports**:
  * Aged Partner Balance (`account.aged.partner.balance`), General Ledger (`account.general.ledger`), Trial Balance, Cash Flow, and Profit & Loss.

### 2.2. `dsl_smart_billing` (Student Fee & Cashier Management)
* **`dsl.smart.billing.fee`**: Master student fee records linking `dsl.student`, `dsl.sl` (Hall), `dsl.semester`, and `fee_structure_id`. Tracks `base_fee_amount`, `amount_paid`, `amount_due`, `due_date`, and `state` (`draft`, `unpaid`, `partial`, `paid`, `cancel`).
* **`dsl.smart.billing.collection`**: Daily Cashier Money Receipts. Creates `account.payment` linked to student invoices and marks fee records as paid.
* **`dsl.smart.billing.extra.fee`**: Late fees, damage penalties, administrative fines, and fee adjustments.

### 2.3. `dsl_hall_core` (Tenancy Allocations & Security Deposits)
* **`dsl.sl.allocation.request`**:
  * Seat allocation workflow: `requested` → `submitted` → `sl_recommended` → **`accounts_recommended`** → `provost_approved`.
  * Generates `account.move` with `sl_allocation_id`.
  * **Accountant Action**: Accountant must review payment proof/registration cost and execute `action_accounts_recommend` before the Provost can approve the student's room.
* **`dsl.sl.allocation.renew`**:
  * Semester tenancy renewal workflow with required `accounts_recommended` gate.
  * Generates renewal seat rent invoices (`sl_allocation_renew_id`).
* **`dsl.sl.allocation.cancel`**:
  * Resident checkout and vacating clearance.
  * Workflow: `requested` → `submitted` → `sl_recommended` → **`accounts_recommended`** → `provost_approved`.
  * **Accountant Action**: The accountant must verify that the resident has **0 unpaid dues** (rent, dining, utility, fines), calculate the **Security Deposit Refund**, deduct any damage charges, and issue Accounts Recommendation.
* **`dsl.sl.room.transfer`**:
  * Room transfer adjustments (`sl_transfer_id`) for rent differences between room categories.

### 2.4. `dsl_sl_dining` (Cafeteria Billing & Subscriptions)
* **`dsl.sl.dining.registration`**: Monthly resident meal subscriptions. Generates automated monthly recurring customer invoices (`dining_registration_id`).
* **`dsl.sl.dining.guest.meal`**: Guest meal logs and vouchers billed to residents.
* **`dsl.sl.dining.meal.off`**: Meal skip requests requiring credit note refunds or invoice adjustments.
* **Cafeteria Procurement**: Kitchen vendor bills (`in_invoice`) for raw rice, meat, oil, vegetables, and cooking gas.

### 2.5. `dsl_sl_utility` (Utility Cost Apportionment & AP Bills)
* **`dsl.sl.utility.bill`**: Monthly utility consumption records for electricity, water, gas, and internet.
* **Accountant Security Group**: `dsl_sl_utility.group_utility_accountant`.
* **Accountant Action**: Reviews floor meter consumption spikes, approves utility bills, and creates official Vendor Bills (`in_invoice` linked via `utility_bill_id`) to pay utility companies.

### 2.6. `hr_payroll_community` & `diu_payroll_report` (Staff Compensation)
* **`hr.payslip.run` & `hr.payslip`**: Monthly hall staff payroll batches (wardens, guards, cleaners, administrative staff).
* **Accountant Action**: Review gross pay, allowances, deductions, post salary journal entries, and disburse bank payments.

### 2.7. `payment_sslcommerz_ssl` (Online Gateways & Automated Clearing)
* Online student portal fee payments via SSLCommerz gateway (Card, bKash, Nagad, Rocket).
* Automated webhook confirmation and invoice payment reconciliation.

---

## 3. The Accountant Persona & "See & Do" Operational Matrix

| Operational Area | What the Accountant Needs to **SEE** (Real-Time Intelligence) | What the Accountant Needs to **DO** (1-Click Actions & Direct Workflows) |
| :--- | :--- | :--- |
| **Cashier & Fee Collections** | • Daily Cash In vs Bank vs Online collection totals<br>• Outstanding student dues by Hall & Semester<br>• Unpaid student fee records (`draft` / `unpaid` / `partial`)<br>• High-risk overdue debtors list (30d, 60d, 90d+) | • **Quick Fee Collection Receipt**: Instant modal to record payment, print Money Receipt, and auto-reconcile invoice.<br>• **Bulk Post Invoices**: 1-Click post draft invoices.<br>• **Send Payment Reminders**: 1-Click WhatsApp / Email reminder to overdue students.<br>• **Add Late Fine / Adjustment**: Apply extra fee or waiver directly. |
| **Hall Tenancy Clearances** | • Allocations waiting for Accounts Recommendation (`sl_recommended`)<br>• Tenancy renewals waiting for Accounts Recommendation<br>• Room cancellations waiting for Deposit Refund Clearance<br>• Student payment proof attachments | • **1-Click Recommend Allocation**: Verify registration fee & approve.<br>• **1-Click Recommend Renewal**: Verify semester rent & clear.<br>• **Security Deposit Settlement**: Verify 0 dues, calculate deposit refund, generate refund payment voucher. |
| **Vendor Bills & Accounts Payable** | • Utility bills pending verification (DESCO, WASA, Titas, ISP)<br>• Cafeteria food supplier bills pending approval<br>• Maintenance vendor requisitions pending payment<br>• AP aging & bills due this week | • **1-Click Approve Utility Bill**: Validate and generate `in_invoice`.<br>• **Pay Vendor Bill**: 1-Click register vendor payment from Bank/Cash.<br>• **Quick Petty Cash Voucher**: Rapid entry for emergency hall repairs. |
| **Treasury & Bank Liquidity** | • Live balances of all Cash & Bank journals<br>• Unreconciled bank statement lines count<br>• Today's Net Cash Flow (Cash In minus Cash Out)<br>• Online gateway clearing balance | • **Quick Internal Transfer**: Transfer Cashier cash to Main Bank.<br>• **Launch Bank Reconciliation**: 1-Click jump into `bank_rec_widget`.<br>• **Upload Bank Statement**: Rapid bank CSV/OFX import. |
| **Dining & Cafeteria Settlement** | • Total monthly meal plan billing vs collections<br>• Unbilled guest meals count<br>• Pending meal-off credit adjustments<br>• Cafeteria gross margin (Revenue vs Food Purchases) | • **Run Monthly Dining Invoicing**: Trigger automated batch invoice run.<br>• **Approve Meal Off Credits**: Apply refund vouchers.<br>• **Bill Guest Meals**: Post guest meal charges to resident accounts. |
| **Staff Payroll & Journal Entries** | • Monthly hall staff payroll batch status<br>• Total Gross Salary, Deductions, and Net Payable<br>• Unposted miscellaneous journal entries | • **Post Payroll Batch**: Create salary journal entry (`entry`).<br>• **Disburse Salary**: Generate bank transfer payment batch.<br>• **Quick Adjusting Journal Entry**: Rapid debit/credit voucher. |

---

## 4. Functional Architecture & Dashboard Tabs

The Accountant Dashboard will be structured around **6 Actionable Command Hubs**:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│               Smart Living Accountant Command Center (dsl_sl_accountant_dashboard)    │
└────────────────────────────────────────────────────────────────────────────────────────┘
          │
          ├── Tab 1: Cashier & Collection Hub (AR) ──► Quick Receipt Modal / Bulk Invoicing
          ├── Tab 2: Tenancy Clearance Desk        ──► Bed Allocation & Deposit Settlement
          ├── Tab 3: Vendor Bills & AP Hub         ──► Utility Bill Approval & Petty Cash
          ├── Tab 4: Treasury & Bank Liquidity     ──► Bank Rec Widget & Cash Sweep Transfer
          ├── Tab 5: Dining & Meal Settlements     ──► Monthly Dining Billing & Meal Off
          └── Tab 6: Financial Reports & Aging     ──► 4-Bucket Aging & GL Direct Links
```

### 4.1. Top Master Control & Live Filter Strip
* **Hall Filter Selector**: Filter all financial figures by "All Halls", specific male halls, or female halls.
* **Period Filter Selector**: "Today", "This Week", "This Month", "This Quarter", "Fiscal Year", "Custom Range".
* **Journal Quick Switcher**: "All Journals", "Cash Counter", "Main Bank Account", "Gateway Account".
* **Action Launcher Buttons**:
  * `[+ Quick Fee Receipt]` (Opens instant collection modal).
  * `[+ Petty Cash Voucher]` (Opens quick cash expense modal).
  * `[Clearance Queue (18)]` (Direct jump to pending tenancy approvals).
  * `[↻ Refresh Live Data]`

---

### 4.2. Tab 1: Cashier & Fee Collection Hub (Accounts Receivable)
* **Primary KPI Cards (4 Cards)**:
  * **Today's Collections**: Total collected today broken down by Cash vs Bank vs Gateway with trend indicator.
  * **Month-to-Date Collections**: Total fees realized vs Monthly Collection Target with % progress bar.
  * **Total Outstanding Dues**: Unpaid student receivables with risk color code.
  * **Overdue Students Count**: Number of students past payment deadline.
* **Actionable Operational Lists**:
  * **Table A: Pending Student Fee Invoices (`draft` & `unpaid`)**:
    * Columns: Student ID, Student Name, Hall & Room, Fee Type (Seat Rent, Utility, Admission), Due Date, Amount, Status, Actions.
    * 1-Click Action: `[Collect Payment]` (opens quick receipt modal pre-filled), `[Post Invoice]`, `[Send Reminder]`.
  * **Table B: High-Risk Overdue Debtors (30d, 60d, 90d+)**:
    * Categorized aging pills, student phone number, parent/guardian contact, total overdue amount, 1-click WhatsApp/SMS reminder trigger.
* **Visual Chart**:
  * **Daily Collection Velocity Chart**: Stacked bar chart showing Daily Invoicing vs Actual Realized Collections over the last 30 days.

---

### 4.3. Tab 2: Tenancy Clearance Desk (Hall Core Approvals)
* **Primary KPI Cards (3 Cards)**:
  * **Allocations Pending Accounts**: New bed allocation requests in `sl_recommended` waiting for fee validation.
  * **Renewals Pending Accounts**: Tenancy renewals waiting for semester fee clearance.
  * **Checkouts Pending Deposit Settlement**: Room cancellations waiting for security deposit refund approval.
* **Actionable Operational Lists**:
  * **Queue 1: New Room Allocations Pending Accounts Recommendation**:
    * Columns: Ref, Student Name, Registration No, Assigned Hall & Room, Registration Cost, Rent Cost, Attached Payment Slip, Actions.
    * Actions: `[Verify & Recommend]` (1-click recommendation with note modal), `[Inspect Full Request]`.
  * **Queue 2: Lease Renewals Pending Accounts Recommendation**:
    * Columns: Ref, Student Name, Hall & Room, Semester, Renewal Fee, Paid Status, Actions.
    * Actions: `[1-Click Approve Renewal]`, `[Reject / Request Payment]`.
  * **Queue 3: Resident Checkouts & Security Deposit Settlement**:
    * Columns: Ref, Student Name, Hall & Room, Original Deposit Paid, Outstanding Dues (Rent, Dining, Damages), Net Refundable Amount, Status.
    * Actions: `[Settle & Release Deposit]` (Automatically verifies 0 dues, generates refund payment voucher, marks clearance).

---

### 4.4. Tab 3: Vendor Bills & Disbursements Hub (Accounts Payable)
* **Primary KPI Cards (4 Cards)**:
  * **Vendor Bills Due This Week**: Total payable commitments in the next 7 days.
  * **Utility Bills Pending Approval**: Total amount of unapproved DESCO/WASA/Gas utility bills.
  * **Total Unpaid AP**: Total liabilities owed to vendors.
  * **Petty Cash Balance**: Live balance in the hall office petty cash drawer.
* **Actionable Operational Lists**:
  * **Table A: Utility Bills Clearance Queue (`dsl.sl.utility.bill`)**:
    * Columns: Bill Ref, Hall Name, Utility Type (Electric, Water, Gas, Net), Billing Month, Amount, Tariff Variance, Attached Bill Copy, Actions.
    * Actions: `[Approve & Generate Bill]` (Creates official `in_invoice`), `[View Bill Scan]`.
  * **Table B: Open Vendor Bills Pending Payment (`account.move` with `in_invoice`)**:
    * Columns: Vendor Name, Bill Number, Date, Due Date, Total, Balance Due, Status.
    * Actions: `[Register Payment]` (1-click pay bill modal), `[Inspect Bill]`.
  * **Quick Petty Cash Action**:
    * Button `[+ Record Petty Cash Voucher]` (Record repair supplies, plumbing parts, tea/refreshments directly from petty cash).

---

### 4.5. Tab 4: Treasury, Bank & Liquidity Control
* **Treasury Account Cards (Dynamic Grid of Cash & Bank Journals)**:
  * Card for each Bank Account: Bank Name, Account Number, Live Ledger Balance, Statement Balance, Unreconciled Items Count, `[Reconcile]` button.
  * Card for Cash Counter: Cashier In-Hand Balance, Today's Inflow, Today's Outflow, `[Transfer to Bank]` button.
  * Card for Online Gateway Clearing (SSLCommerz): Settlement pending payout balance.
* **Actionable Workflows**:
  * **1-Click Bank Reconciliation Launcher**: Direct launch into `account.bank.statement.line` matching interface.
  * **Internal Fund Transfer Modal**: Instant transfer voucher from Cash Counter to Main Bank Account.
* **Visual Chart**:
  * **30-Day Liquidity & Cash Flow Trend**: Line chart tracking Cash In vs Cash Out with running net liquidity.

---

### 4.6. Tab 5: Dining & Meal Settlements
* **Primary KPI Cards (3 Cards)**:
  * **Active Dining Subscribers**: Number of active meal plans for the current month.
  * **Uncollected Dining Fees**: Outstanding meal subscription invoices.
  * **Guest Meals Revenue Today**: Realized guest meal sales.
* **Actionable Operational Lists**:
  * **Dining Invoicing Control**:
    * Action button: `[Generate Monthly Dining Invoices Batch]` (Triggers automated subscription invoicing).
  * **Meal-Off Credits Verification Queue**:
    * Resident meal skip requests; 1-click verify and generate credit note adjustments.
  * **Cafeteria Food Procurement vs Revenue**:
    * Compares monthly food grocery invoices against meal collections to display cafeteria gross margin.

---

### 4.7. Tab 6: Financial Reports, Aging & Compliance
* **Aged Receivables Matrix (Interactive 4-Bucket Grid)**:
  * Bucket 1: 0 - 30 Days (Current)
  * Bucket 2: 31 - 60 Days (Moderate Risk)
  * Bucket 3: 61 - 90 Days (High Risk)
  * Bucket 4: 90+ Days (Critical / Default Risk)
  * Clicking any bucket filters the debtors table below to immediately inspect that cohort.
* **Top 10 Resident Debtors Ledger**:
  * Full breakdown with historical room number, program, guardian contact, and last payment date.
* **Financial Health Summary (Quick Peek)**:
  * Income Statement snapshot: Total Hall Revenue, Total Operating Expenses, Net Operating Surplus.
  * 1-Click links to open official Odoo General Ledger, Trial Balance, and Profit & Loss reports.

---

## 5. UI/UX Design System, Color Tokens & Accessibility

To satisfy the user's explicit directive for **trendy, eye-catching design with standard user experience concerns and proper visibility**:

### 5.1. Color Palette (Modern FinTech High-Contrast Palette)

| Semantic Role | Hex Code | Purpose & Contrast Application |
| :--- | :--- | :--- |
| **Canvas Background** | `#f8fafc` | Soft slate white reducing eye strain for all-day operational use. |
| **Card Surface** | `#ffffff` | Pure white cards with subtle multi-layer drop shadows (`0 2px 10px rgba(15,23,42,0.05)`). |
| **Primary Executive Brand** | `#0b1e36` | Deep Oxford Navy for headers, titles, and active tabs (WCAG AAA contrast 14.2:1 against white). |
| **Positive / Collections** | `#059669` / `#10b981` | Emerald Green for realized payments, cash inflows, and approved recommendations. |
| **Danger / Liabilities / Overdue**| `#dc2626` / `#ef4444` | Vibrant Red for overdue dues, high-risk debtors, unpaid bills, and rejection actions. |
| **Action / Invoicing** | `#0b5db5` / `#2563eb` | Royal Blue for invoices, receipt generation, primary buttons, and link drills. |
| **Warning / Pending Clearances** | `#d97706` / `#f59e0b` | Deep Amber for pending approval queues, draft vouchers, and unverified bills (ensuring white text remains sharp and legible). |
| **Treasury / Bank Balances** | `#7c3aed` / `#8b5cf6` | Regal Violet for bank accounts, liquidity registers, and reconciliation widgets. |

### 5.2. Typography & Numerical Visibility
* **Font Family**: Inter, -apple-system, BlinkMacSystemFont, Segoe UI, Roboto, sans-serif.
* **Tabular Numbers**: `font-variant-numeric: tabular-nums` on all currencies, balances, and counts so columns align with financial precision.
* **Badge Text Color**: **Pure White (`#ffffff !important;`)** on all colored badges (`bg-success`, `bg-danger`, `bg-warning`, `bg-primary`, `bg-info`) with solid, rich backgrounds.
* **Hierarchy**:
  * Header Titles: `18px`, `font-weight: 800`
  * Card Titles: `15px`, `font-weight: 700`
  * Metric Values: `24px - 28px`, `font-weight: 800`
  * Table Text: `12.5px`, `font-weight: 600`
  * Secondary Metadata: `11px`, `color: #64748b`

### 5.3. Interactive "See & Do" Action Modals
Instead of redirecting the accountant away to standard forms for simple tasks, the dashboard incorporates **Fast Action Modals**:
1. **Quick Money Receipt Modal (`ecd-modal-receipt`)**:
   * Search student by ID/Name → auto-pulls unpaid invoices → enter amount → select Cash Counter or Bank Journal → `[Confirm & Print Receipt]`.
2. **Quick Tenancy Recommendation Modal (`ecd-modal-recommend`)**:
   * Displays student room details, rent/registration cost, and attached payment proof → enter optional note → `[Approve Accounts Recommendation]`.
3. **Quick Petty Cash Expense Modal (`ecd-modal-petty-cash`)**:
   * Select expense category (Hardware, Plumbing, Cleaning, Office) → enter amount → attach receipt → `[Post Expense Voucher]`.
4. **Quick Internal Fund Transfer Modal (`ecd-modal-transfer`)**:
   * Transfer from Cash Counter to Main University Bank → auto-creates internal transfer voucher.

### 5.4. Responsive Layout & Mobile Excellence
* **Desktop (≥ 992px)**:
  * Full 6-hub segmented ribbon navigation.
  * 4-column KPI matrix.
  * 12-column Bento Grid for charts and operational queues.
* **Mobile & Tablet (≤ 991.98px)**:
  * Dedicated stylesheet `accountant_dashboard_mobile.css`.
  * **Sticky Top Hamburger Navigation Bar**: Pinned at `top: 0` with frosted glass backdrop for instant switching between accounting hubs anywhere on the page.
  * **Compact 2-Column KPI Matrix**: Large legible numbers without endless vertical scrolling.
  * **Isolated Table Horizontal Scrolling**: Tables scroll smoothly inside cards without wobbling the phone screen.
  * **Sticky First Column**: Student name / reference stays pinned on the left while horizontal swiping through table details.
  * Minimum 44px touch targets on all buttons (Apple HIG compliance).

---

## 6. Technical Architecture & File Layout

```
dsl_sl_accountant_dashboard/
├── __init__.py
├── __manifest__.py
├── models/
│   ├── __init__.py
│   └── accountant_dashboard.py          # Master RPC controller & data aggregator
├── security/
│   ├── security.xml                     # Access groups & security rules
│   └── ir.model.access.csv              # Model permissions
├── views/
│   ├── dashboard_views.xml              # Client action & backend view definition
│   └── menus.xml                        # Menu item under Accounting & Hall Management
└── static/
    └── src/
        ├── css/
        │   ├── accountant_dashboard.css         # Desktop FinTech stylesheet
        │   └── accountant_dashboard_mobile.css  # Dedicated mobile responsive stylesheet
        ├── js/
        │   └── accountant_dashboard.js          # Owl 2 reactive component & action handler
        └── xml/
            └── accountant_dashboard.xml         # QWeb template with 6 hubs & action modals
```

### 6.1. Backend Controller (`models/accountant_dashboard.py`)
Provides high-performance, single-query RPC methods decorated with `@api.model`:
* `get_accountant_dashboard_data(hall_id, period, journal_id)`:
  * Returns full state bundle in a single network request (<120ms execution time).
  * Computes collection totals, dues, aging breakdown, pending clearance counts, utility liabilities, and cash balances.
* Action execution RPC methods:
  * `action_quick_collect_fee(student_id, fee_id, amount, journal_id, notes)`
  * `action_approve_tenancy_recommendation(record_model, record_id, note)`
  * `action_settle_security_deposit(cancel_id, refund_amount, journal_id)`
  * `action_quick_pay_vendor_bill(bill_id, journal_id, amount)`
  * `action_create_petty_cash_voucher(category_id, amount, notes, attachment)`
  * `action_internal_fund_transfer(from_journal_id, to_journal_id, amount, ref)`

### 6.2. Frontend Owl Component (`static/src/js/accountant_dashboard.js`)
* Reactive `useState` managing:
  * `activeHub`: `'collections'` | `'clearances'` | `'payables'` | `'treasury'` | `'dining'` | `'reports'`
  * Filter states: `selectedHall`, `selectedPeriod`, `selectedJournal`
  * Action modal states: `showReceiptModal`, `showRecommendModal`, `showPettyCashModal`, `showTransferModal`
* Seamless integration with Odoo `useService("orm")`, `useService("action")`, and `useService("notification")`.
* Chart.js lifecycle management with automatic canvas destruction and re-rendering on tab switch.

---

## 7. Step-by-Step Execution Roadmap

```
[Phase 1: Architecture & Backend]
  - Module Scaffolding & Manifest Configuration
  - Backend RPC Data Aggregator (models/accountant_dashboard.py)
  - Security Access Groups & Menu Items

[Phase 2: UI & Frontend Component]
  - Desktop CSS & FinTech Design Tokens (accountant_dashboard.css)
  - Owl 2 Component & Reactive State Engine (accountant_dashboard.js)
  - QWeb Template with 6 Operational Hubs (accountant_dashboard.xml)

[Phase 3: "See & Do" Action Modals]
  - Quick Fee Collection & Receipt Modal
  - Tenancy Clearance & Deposit Settlement
  - Petty Cash & Bank Transfer Modals

[Phase 4: Mobile & Responsiveness]
  - Dedicated Mobile Stylesheet with Sticky Hamburger Bar (accountant_dashboard_mobile.css)
  - Sticky Table Column & Touch UX Polish

[Phase 5: Testing & Verification]
  - End-to-End Operational Testing
  - Asset Bundle Verification, Cache Busting & Review
```

### Detailed Phase Milestones:
1. **Phase 1: Module Scaffolding, Models & Backend Engine**
   - Create `dsl_sl_accountant_dashboard` module structure.
   - Configure dependencies: `['base', 'web', 'account', 'dsl_accounting', 'dsl_hall_core', 'dsl_smart_billing', 'dsl_sl_dining', 'dsl_sl_utility']`.
   - Implement `models/accountant_dashboard.py` with aggregated queries and caching.
   - Configure security access groups (`account.group_account_user`, `account.group_account_manager`, `dsl_sl_utility.group_utility_accountant`).
2. **Phase 2: Visual System & QWeb Operational Template**
   - Design FinTech desktop stylesheet (`accountant_dashboard.css`).
   - Implement the 6 operational command hubs in `accountant_dashboard.xml`.
   - Wire Chart.js visual charts (Collection velocity, Aging breakdown, Liquidity trend).
3. **Phase 3: "See & Do" Interactive Action Modals**
   - Implement Quick Fee Receipt generator with print voucher support.
   - Implement 1-Click Tenancy Recommendation and Deposit Refund Settlement.
   - Implement Petty Cash expense recording and Internal Fund Transfer.
4. **Phase 4: Dedicated Mobile Responsiveness**
   - Create `accountant_dashboard_mobile.css` with sticky top hamburger bar.
   - Implement 2-column mobile KPI matrix and sticky 1st column on operational tables.
5. **Phase 5: Verification & Delivery**
   - Run complete Python, XML, and JS syntax test suite.
   - Validate asset bundles and bust browser cache.
   - Deliver comprehensive user documentation and operational guide.

---

## 8. Summary of Value Delivered to the Accountant

* **90% Reduction in Click Burden**: Instead of navigating 8 menus to check allocations, approve bills, and collect fees, everything is achievable in 1-click from a single workspace.
* **Zero Overlooked Dues**: Tenancy checkout clearance automatically cross-checks rent, dining, utility, and damage penalties before releasing security deposits.
* **Instant Cashier Reconciliation**: Daily cash receipts vs bank deposits reconciled in real time.
* **Uncompromising Visual Clarity**: High-contrast, bold tabular figures, pure white badge text, and modern FinTech styling that elevates the accountant's daily working experience.
