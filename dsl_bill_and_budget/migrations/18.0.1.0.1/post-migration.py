# -*- coding: utf-8 -*-
"""One-time data fix: approved amount follows the net payable amount.

Before 18.0.1.0.1 `bill.adjustment.approved_amount` was copied from `subtotal`.
It is now derived from `payable_amount` (subtotal +/- VAT/AIT - advance), so
existing records whose approved amount still equals the subtotal (or is empty)
are aligned once here. Plain SQL: no ORM write(), mail tracking or recompute side
effects. Idempotent: records already aligned are not selected again.
"""
import logging

_logger = logging.getLogger(__name__)

EPS = 0.005


def migrate(cr, version):
    if not version:
        return

    cr.execute("""
        SELECT id, name, COALESCE(approved_amount, 0), COALESCE(subtotal, 0), payable_amount, invoice_id
          FROM bill_adjustment
         WHERE COALESCE(payable_amount, 0) <> 0
           AND ABS(payable_amount - COALESCE(subtotal, 0)) > %(eps)s
           AND (COALESCE(approved_amount, 0) = 0
                OR ABS(approved_amount - COALESCE(subtotal, 0)) <= %(eps)s)
    """, {'eps': EPS})
    rows = cr.fetchall()

    for rec_id, name, old_amt, subtotal, payable, invoice_id in rows:
        cr.execute("UPDATE bill_adjustment SET approved_amount = %s WHERE id = %s", (payable, rec_id))
        cr.execute("""
            UPDATE bill_adjustment_approver
               SET approved_amount = %(new)s
             WHERE approver_id = %(id)s
               AND option IN ('recommendation', 'approve')
               AND (COALESCE(approved_amount, 0) = 0
                    OR ABS(approved_amount - %(old)s) <= %(eps)s
                    OR ABS(approved_amount - %(sub)s) <= %(eps)s)
        """, {'new': payable, 'id': rec_id, 'old': old_amt, 'sub': subtotal, 'eps': EPS})
        lines = cr.rowcount
        invoices = 0
        if invoice_id:
            cr.execute("""
                UPDATE account_move
                   SET receive_amount = %(new)s
                 WHERE id = %(inv)s
                   AND (COALESCE(receive_amount, 0) = 0
                        OR ABS(receive_amount - %(old)s) <= %(eps)s
                        OR ABS(receive_amount - %(sub)s) <= %(eps)s)
            """, {'new': payable, 'inv': invoice_id, 'old': old_amt, 'sub': subtotal, 'eps': EPS})
            invoices = cr.rowcount
        _logger.info(
            "dsl_bill_and_budget migration: %s approved %.2f -> %.2f (approver lines: %s, invoices: %s)",
            name, old_amt, payable, lines, invoices,
        )
    _logger.info("dsl_bill_and_budget migration: %s bill adjustment(s) aligned", len(rows))
