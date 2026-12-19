# -*- coding: utf-8 -*-
import logging

_logger = logging.getLogger(__name__)

OBSOLETE_PATTERNS = (
    '%supply_category_ids%',
    '%supply_category_id%',
    '%product_id_domain%',
    '%is_supply_stream%',
)


def migrate(cr, version):
    """
    Clean up obsolete Supply Category views and record rules BEFORE Odoo loads
    security/requisition_security.xml (which triggers res.groups._update_user_groups_view()
    and validates all active res.users views immediately).
    """
    if not version:
        return

    _logger.info(
        "dsl_general_requisition pre-migrate (%s -> 18.0.2.0.0): cleaning obsolete supply_category views & rules",
        version,
    )

    # 1. Remove obsolete res.users view(s) from this module referencing supply_category_ids
    cr.execute(
        """
        SELECT v.id, imd.id, imd.name
        FROM ir_ui_view v
        JOIN ir_model_data imd
          ON imd.res_id = v.id
         AND imd.model = 'ir.ui.view'
         AND imd.module = 'dsl_general_requisition'
        WHERE v.model = 'res.users'
          AND v.arch_db::text LIKE %s
        """,
        ('%supply_category_ids%',),
    )
    user_view_rows = cr.fetchall()
    if user_view_rows:
        view_ids = tuple(r[0] for r in user_view_rows)
        imd_ids = tuple(r[1] for r in user_view_rows)
        _logger.info(
            "Deleting obsolete res.users view(s) %s before security XML load",
            [r[2] for r in user_view_rows],
        )
        cr.execute("DELETE FROM ir_ui_view WHERE id IN %s", (view_ids,))
        cr.execute("DELETE FROM ir_model_data WHERE id IN %s", (imd_ids,))

    # 2. Temporarily neutralize any OTHER inherited views owned by dsl_general_requisition
    #    that still reference removed fields so intermediate view validations succeed;
    #    load_data immediately overwrites them with the updated XML definitions.
    cr.execute(
        """
        UPDATE ir_ui_view v
        SET arch_db = jsonb_build_object('en_US', '<data/>')
        FROM ir_model_data imd
        WHERE imd.res_id = v.id
          AND imd.model = 'ir.ui.view'
          AND imd.module = 'dsl_general_requisition'
          AND v.inherit_id IS NOT NULL
          AND (
              v.arch_db::text LIKE %s
              OR v.arch_db::text LIKE %s
              OR v.arch_db::text LIKE %s
              OR v.arch_db::text LIKE %s
          )
        """,
        OBSOLETE_PATTERNS,
    )
    if cr.rowcount:
        _logger.info(
            "Neutralized %d inherited view(s) from dsl_general_requisition pending XML reload",
            cr.rowcount,
        )

    # 3. Ensure dsl_general_requisition views referencing removed fields are not stuck with noupdate=True
    cr.execute(
        """
        UPDATE ir_model_data imd
        SET noupdate = FALSE
        FROM ir_ui_view v
        WHERE imd.res_id = v.id
          AND imd.model = 'ir.ui.view'
          AND imd.module = 'dsl_general_requisition'
          AND imd.noupdate = TRUE
          AND (
              v.arch_db::text LIKE %s
              OR v.arch_db::text LIKE %s
              OR v.arch_db::text LIKE %s
              OR v.arch_db::text LIKE %s
          )
        """,
        OBSOLETE_PATTERNS,
    )

    # 4. Deactivate any manual/debug-mode custom inherited view (not owned by a module)
    #    that references the removed Supply Category fields
    cr.execute(
        """
        UPDATE ir_ui_view v
        SET active = FALSE
        WHERE v.inherit_id IS NOT NULL
          AND v.active = TRUE
          AND NOT EXISTS (
              SELECT 1 FROM ir_model_data imd
              WHERE imd.model = 'ir.ui.view' AND imd.res_id = v.id
          )
          AND (
              v.arch_db::text LIKE %s
              OR v.arch_db::text LIKE %s
              OR v.arch_db::text LIKE %s
              OR v.arch_db::text LIKE %s
          )
        """,
        OBSOLETE_PATTERNS,
    )
    if cr.rowcount:
        _logger.info(
            "Deactivated %d custom/debug inherited view(s) referencing removed supply_category fields",
            cr.rowcount,
        )

    # 5. Delete obsolete Supply Category ir.rule records before security XML runs
    cr.execute(
        """
        SELECT r.id, imd.id, imd.name
        FROM ir_rule r
        JOIN ir_model_data imd
          ON imd.res_id = r.id
         AND imd.model = 'ir.rule'
         AND imd.module = 'dsl_general_requisition'
        WHERE imd.name LIKE %s
           OR r.domain_force LIKE %s
        """,
        ('rule_supply_cat_%', '%supply_category_id%'),
    )
    rule_rows = cr.fetchall()
    if rule_rows:
        rule_ids = tuple(r[0] for r in rule_rows)
        imd_ids = tuple(r[1] for r in rule_rows)
        _logger.info(
            "Deleting %d obsolete supply_category ir.rule record(s): %s",
            len(rule_rows),
            [r[2] for r in rule_rows],
        )
        cr.execute("DELETE FROM ir_rule WHERE id IN %s", (rule_ids,))
        cr.execute("DELETE FROM ir_model_data WHERE id IN %s", (imd_ids,))
