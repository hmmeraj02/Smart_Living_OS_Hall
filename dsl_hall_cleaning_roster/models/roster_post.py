# -*- coding: utf-8 -*-
import re
from odoo import _, api, fields, models
from .roster_constants import floor_bn_label, to_bn_num

POST_TYPES = [
    ('ground', 'Ground Floor (Common Areas)'),
    ('floor_1', 'Floor 1 (Residential & Offices)'),
    ('residential', 'Residential Floor'),
    ('exterior', 'Exterior Zone'),
    ('reliever', 'Reliever Pool'),
    ('squad', 'Deep Clean Squad'),
]

REGULAR_POST_TYPES = ('ground', 'floor_1', 'residential', 'exterior')
FLOOR_POST_TYPES = ('ground', 'floor_1', 'residential')


class DslHallCleaningPost(models.Model):
    _name = 'dsl.hall.cleaning.post'
    _description = 'Hall Cleaning Post / Zone'
    _order = 'hall_id, sequence asc, id asc'

    hall_id = fields.Many2one('dsl.sl', string='Hall / Building', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one('res.company', related='hall_id.company_id', store=True, readonly=True)
    sequence = fields.Integer(default=10)
    code = fields.Char(string='Post Key / Code', required=True, index=True)
    short_code = fields.Char(string='Matrix Code', compute='_compute_short_code', store=True)
    name = fields.Char(string='Post Name (EN)', required=True)
    name_bn = fields.Char(string='Post Name (BN)')
    post_type = fields.Selection(POST_TYPES, string='Post Category', required=True, default='residential')
    level_id = fields.Many2one(
        'dsl.level',
        string='Linked Hall Floor',
        domain="[('sl_id', '=', hall_id)]",
        ondelete='set null',
    )
    fallback_room_count = fields.Integer(
        string='Default Room Count',
        default=29,
        help="Used when no dsl.room records are linked to this floor yet.",
    )
    fallback_common_rooms = fields.Char(
        string='Common Rooms (Comma-separated)',
        help="Used for Ground Floor if dsl.room records are not defined.",
    )
    office_zones = fields.Char(
        string='Daily Office / Zone Slots',
        default='Office-101 & Office-102, Office-103, Office-104 & Lobby',
    )
    inspection_group = fields.Selection([
        ('A', 'Group A'),
        ('B', 'Group B'),
        ('C', 'Group C'),
    ], string='Supervisor Inspection Group', default='A')
    preferred_post_ids = fields.Many2many(
        'dsl.hall.cleaning.post',
        'dsl_hall_cleaning_post_pref_rel',
        'post_id',
        'target_post_id',
        string='Preferred Relief Posts',
        domain="[('hall_id', '=', hall_id), ('post_type', 'in', ('ground', 'floor_1', 'residential', 'exterior'))]",
    )
    squad_zone_post_ids = fields.Many2many(
        'dsl.hall.cleaning.post',
        'dsl_hall_cleaning_post_squad_rel',
        'squad_post_id',
        'floor_post_id',
        string='Squad Assigned Floors',
        domain="[('hall_id', '=', hall_id), ('post_type', 'in', ('ground', 'floor_1', 'residential'))]",
    )
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('hall_code_unique', 'unique(hall_id, code)', 'Post Code must be unique per Hall!'),
    ]

    @api.depends('code', 'post_type')
    def _compute_short_code(self):
        for rec in self:
            c = rec.code or ''
            if c == 'G':
                rec.short_code = 'গ্রা'
            elif c == 'EXT_FRONT':
                rec.short_code = 'সা'
            elif c == 'EXT_BACK':
                rec.short_code = 'পে'
            elif c.startswith('REL_'):
                rec.short_code = 'রি'
            elif c.startswith('SQUAD_'):
                rec.short_code = 'সি' + to_bn_num(c[6:])
            else:
                rec.short_code = to_bn_num(c)

    @property
    def is_regular(self):
        return self.post_type in REGULAR_POST_TYPES

    @property
    def is_floor(self):
        return self.post_type in FLOOR_POST_TYPES

    def get_rooms_list(self, lang='bn'):
        """Return ordered room labels from linked dsl.room records, or generate fallback list."""
        self.ensure_one()
        if self.level_id:
            rooms = self.env['dsl.room'].search([
                ('level_id', '=', self.level_id.id),
                ('active', '=', True),
                ('room_category', '!=', 'office'),
            ], order='name asc')
            if rooms:
                return [r.name for r in rooms]

        if self.post_type == 'ground':
            if self.fallback_common_rooms:
                return [x.strip() for x in self.fallback_common_rooms.split(',') if x.strip()]
            return (
                ['Common Space', 'Study Room', 'Prayer Room', 'TV Room']
                if lang == 'en'
                else ['কমন স্পেস', 'স্টাডি রুম', 'নামাজের রুম', 'টিভি রুম']
            )
        if self.post_type == 'floor_1':
            cnt = self.fallback_room_count or 14
            return [f"1{i:02d}" for i in range(1, cnt + 1)]
        if self.post_type == 'residential':
            try:
                fnum = int(self.code)
            except (TypeError, ValueError):
                fnum = 2
            cnt = self.fallback_room_count or 29
            return [f"{fnum}{i:02d}" for i in range(1, cnt + 1)]
        return []

    @api.model
    def _infer_floor_code(self, level):
        if level.floor_code:
            return level.floor_code.strip()
        name = (level.name or '').strip()
        low = name.lower()
        if 'ground' in low or 'গ্রাউন্ড' in name or low == 'g':
            return 'G'
        m = re.search(r'(\d+)', name)
        if m:
            return str(int(m.group(1)))
        return name

    @api.model
    def sync_posts_from_hall(self, hall, include_exterior=True, reliever_count=3, squad_count=3):
        """Auto-discover/create cleaning posts from dsl.level for ANY hall."""
        levels = self.env['dsl.level'].search([('sl_id', '=', hall.id), ('active', '=', True)], order='id asc')
        existing = {p.code: p for p in self.search([('hall_id', '=', hall.id), ('active', 'in', [True, False])])}
        created_floors = []

        # Create/link posts for each dsl.level
        parsed_levels = []
        for lvl in levels:
            code = self._infer_floor_code(lvl)
            parsed_levels.append((code, lvl))

        def sort_key(item):
            c = item[0]
            if c == 'G':
                return (0, 0)
            if c.isdigit():
                return (1, int(c))
            return (2, 0)

        parsed_levels.sort(key=sort_key)
        total_floors = len(parsed_levels)
        seq = 10
        for idx, (code, lvl) in enumerate(parsed_levels):
            grp = 'A' if idx < max(2, total_floors // 3) else ('B' if idx < max(3, (2 * total_floors) // 3) else 'C')
            ptype = lvl.floor_category or ('ground' if code == 'G' else ('floor_1' if code == '1' else 'residential'))
            post = existing.get(code)
            vals = {
                'hall_id': hall.id,
                'code': code,
                'name': f"Floor {code}" if code.isdigit() else ('Ground Floor' if code == 'G' else lvl.name),
                'name_bn': floor_bn_label(code),
                'post_type': ptype,
                'level_id': lvl.id,
                'inspection_group': lvl.inspection_group or grp,
                'sequence': seq,
                'active': True,
            }
            if post:
                post.write(vals)
            else:
                post = self.create(vals)
            created_floors.append(post)
            seq += 10

        if include_exterior:
            for ext_code, ext_en, ext_bn, grp in [
                ('EXT_FRONT', 'Exterior Front Zone', 'সামনের অংশ', 'B'),
                ('EXT_BACK', 'Exterior Back Zone', 'পেছনের অংশ', 'C'),
            ]:
                if ext_code not in existing:
                    self.create({
                        'hall_id': hall.id,
                        'code': ext_code,
                        'name': ext_en,
                        'name_bn': ext_bn,
                        'post_type': 'exterior',
                        'inspection_group': grp,
                        'sequence': seq,
                    })
                seq += 10

        regular_posts = self.search([
            ('hall_id', '=', hall.id),
            ('post_type', 'in', list(REGULAR_POST_TYPES)),
            ('active', '=', True),
        ], order='sequence asc')

        # Relievers with round-robin preferred posts
        for r_i in range(1, reliever_count + 1):
            r_code = f'REL_{r_i}'
            prefs = [p.id for idx, p in enumerate(regular_posts) if idx % max(1, reliever_count) == (r_i - 1)]
            if r_code not in existing:
                self.create({
                    'hall_id': hall.id,
                    'code': r_code,
                    'name': f'Reliever {r_i}',
                    'name_bn': f'রিলিভার-{to_bn_num(r_i)}',
                    'post_type': 'reliever',
                    'preferred_post_ids': [(6, 0, prefs)],
                    'sequence': seq,
                })
            seq += 10

        # Squads split evenly across floor posts
        floor_posts = [p for p in regular_posts if p.post_type in FLOOR_POST_TYPES]
        chunk = max(1, (len(floor_posts) + max(1, squad_count) - 1) // max(1, squad_count))
        for s_i in range(1, squad_count + 1):
            s_code = f'SQUAD_{s_i}'
            zone = floor_posts[(s_i - 1) * chunk: s_i * chunk]
            if s_code not in existing:
                self.create({
                    'hall_id': hall.id,
                    'code': s_code,
                    'name': f'Deep Clean Squad {s_i}',
                    'name_bn': f'সহায়ক কর্মী-{to_bn_num(s_i)}',
                    'post_type': 'squad',
                    'squad_zone_post_ids': [(6, 0, [p.id for p in zone])],
                    'preferred_post_ids': [(6, 0, [p.id for p in zone])],
                    'sequence': seq,
                })
            seq += 10
        return self.search([('hall_id', '=', hall.id), ('active', '=', True)], order='sequence asc')
