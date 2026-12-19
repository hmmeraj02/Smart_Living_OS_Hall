# Hall Smart Billing workflow

## Roles and daily path

1. **Hall Admin** configures fee elements, a fee structure for a hall and semester, amount, deadline, late-fee policy and payment journals. The admin reviews the approved allocation list before generating.
2. **Generate Fees** creates one posted customer invoice and one fee record per eligible student and fee structure. Duplicate student allocations are counted once. Existing fees are skipped. Students without a linked contact are listed in the result notice. The batch remarks remain on each fee record and in its chatter.
3. **Hall Officer** opens the dashboard or Collections and searches a student by name, Student ID or Registration No. The form shows the student's contact details, halls, semesters, combined outstanding balance and due invoices. The officer enters an amount and cash or bank journal. Collect Payment posts one Odoo payment across the student's outstanding fee invoices and records the actual amount allocated to each invoice. A receipt can then be printed. The collection chatter logs the action, amount, method and collector.
4. **Hall Admin** can also collect, view every report and cancel a collection. A posted collection is immutable. Cancellation reverses the linked accounting payment through Odoo and is logged in chatter.
5. **Reports** provide collector sales, student-wise and admin-only hall-wise views. Collector sales counts only collected receipts, grouped by the user who actually posted payment. Draft and cancelled receipts are excluded. Student-wise shows invoices, balances and collections; hall-wise summarizes billed, paid, due and collected by hall.

## Example

| Event | Student | Officer | Amount | Result |
| --- | --- | --- | ---: | --- |
| Generate semester fee | Ayesha | Admin | 5,000 | Posted invoice, 5,000 due |
| Cash collection | Ayesha | Officer Rahim | 2,000 | Partially paid, 3,000 due |
| Bank collection | Ayesha | Officer Rahim | 3,000 | Paid, zero due |

For that date, Rahim's collector sales report shows **2 payments and 5,000 collected**. Ayesha's student report shows **5,000 billed, 5,000 paid, zero due**. If one collection is cancelled, it is removed from collector sales after its accounting reversal.

## Accounting and access boundaries

The invoice and payment are the accounting source of truth. Fee totals are derived from posted invoice residuals. Collection reports use collected receipts; direct accounting payments outside this module will affect fee balances but will not appear in this module's collector sales report. Hall Officers can see fees and collections for halls assigned to them; Hall Admin has all-hall access. Only Hall Admin can configure fees, generate invoices, apply late fees or cancel collections.

## Operating notes

A cash/bank journal and its outstanding account must be configured in Odoo Accounting before the first collection. The student needs a linked contact. Fee generation requires Provost Approved allocations. The Admin dashboard shows hall-wide totals and fee generation; the Officer dashboard shows the officer's own receipts and assigned-hall dues. Both dashboard work lists have independent paging. Reports remain in the Reports menu. Chatter is retained on fee and collection records; the raw mail relationship tables shown in the reference screenshot are internal fields and are not part of the collection form.
